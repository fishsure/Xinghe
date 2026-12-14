"""Local, authenticated training queue. Standard library only; ML runs in a child.

All generated state lives beneath the repository root. No shell strings from API
callers are evaluated. The service owns and reaps every training process.
"""
from __future__ import annotations

import argparse
from collections import deque
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, parse_qs
import uuid
from .observability import Observability
from .experiments import Experiments
from .campaigns import Campaigns
from .onpolicy import OnPolicy
from .merging import Merging
from .weight_editing import WeightEditing
from .literature import Literature

TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
LOW_THREADS = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1", "RAYON_NUM_THREADS": "1", "TOKENIZERS_PARALLELISM": "false"}

def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def atomic_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)

def redact(text):
    return re.sub(r"sk-[A-Za-z0-9_-]{10,}", "[REDACTED]", ANSI.sub("", text))

def parse_metrics(text):
    """Only report observed, finite trainer metrics; never synthesize curves."""
    result = []
    for line in text.replace("\r", "\n").splitlines():
        line = ANSI.sub("", line)
        pairs = re.findall(r"([A-Za-z][\w/.-]*)\s*[:=]\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)", line)
        values = {k: float(v) for k, v in pairs if math.isfinite(float(v)) and
                  (k in {'step','global_step','reward/mean','policy/entropy','policy/kl','policy/clip_fraction','distill/kl_k1','distill/teacher_logp','rollout/mean_length','rollout/skipped_groups','model/parameter_delta','merge/tensors','merge/total_tensors','merge/progress','merge/delta_l2','edit/progress','edit/delta_l2','edit/changed_elements'} or k.split('/')[-1] in {'loss','grad_norm','lr','learning_rate','epoch'})}
        if any(k.split('/')[-1] in {'loss','grad_norm'} for k in values) or ('step' in values and ('merge/progress' in values or 'edit/progress' in values)):
            result.append(values)
    return result[-200:]

def process_budget():
    for base in [Path('/sys/fs/cgroup/pids'), Path('/sys/fs/cgroup')]:
        if (base/'pids.current').exists():
            current = int((base/'pids.current').read_text())
            limit = (base/'pids.max').read_text().strip()
            events = (base/'pids.events').read_text().strip() if (base/'pids.events').exists() else ''
            return {"current": current, "max": None if limit == 'max' else int(limit), "events": events}
    return {"current": None, "max": None, "events": "unavailable"}

def hardware(root):
    info = "npu-smi is unavailable"
    chips = []
    if shutil.which('npu-smi'):
        out = subprocess.run(['npu-smi', 'info'], capture_output=True, text=True, timeout=8)
        info = out.stdout if out.returncode == 0 else 'npu-smi returned a nonzero status'
        # Each device row has a core-use percentage followed by memory and HBM.
        card = None
        for line in info.splitlines():
            card_match = re.match(r"\|\s*(\d+)\s+Ascend", line)
            if card_match:card=int(card_match[1])
            m = re.search(r"\|\s*(\d+)\s+(\d+)\s+\|\s+[0-9A-Fa-f:.]+\s+\|\s*(\d+)\s+(\d+)\s*/\s*(\d+)\s+(\d+)\s*/\s*(\d+)", line)
            if m:
                chips.append({"id":int(m[2]),"card_id":card,"chip_id":int(m[1]),"utilization":int(m[3]),"hbm_used_mb":int(m[6]),"hbm_total_mb":int(m[7]),"process_ids":[]})
        process_table=info.split('Process id',1)[1] if 'Process id' in info else ''
        for line in process_table.splitlines():
            fields=[x for x in re.split(r'[|\s]+',line.strip()) if x]
            if len(fields)>=3 and all(x.isdigit() for x in fields[:3]):
                card_id,chip_id,pid=map(int,fields[:3])
                for chip in chips:
                    if chip['card_id']==card_id and chip['chip_id']==chip_id:chip['process_ids'].append(pid)
    return {"backend": "ascend", "chips": chips, "npu_smi": info[:15000], "pid_budget": process_budget(), "free_disk_gb": round(shutil.disk_usage(root).free / 1024**3, 2), "observed_at": utc()}

class Control(Observability, Experiments, Campaigns, OnPolicy, Merging, WeightEditing, Literature):
    def __init__(self, root, resource_reader=None):
        self.root = Path(root).resolve()
        self.state = self.root/'state'
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.root/'runs').mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.shutdown = threading.Event()
        self.active_process = None
        self.resource_reader = resource_reader or (lambda: hardware(self.root))
        self.dbpath = self.state/'training.sqlite3'
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, idem TEXT UNIQUE, body TEXT NOT NULL)')
        self.init_observability()
        # Migrate still-retained legacy samples before the global ring expires.
        for run in self.list():self.archive_resources(run)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.dbpath, timeout=10)
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def config(self):
        path = self.root/'configs/local.json'
        if not path.exists():
            path = self.root/'configs/platform.example.json'
        return json.loads(path.read_text())

    def path(self, value):
        return (self.root/value).resolve()

    def catalog(self):
        c = self.config()
        return {"methods": [{"id": m, "engine": "verl" if m=="sft" else "cpu-tensorwise" if m in {"merge","edit"} else "single-device-transformers-npu", "status": "available"} for m in ["sft","rl","opd","merge","edit"]], "merge_sources": self.merge_sources(), "edit_targets": self.edit_target_options(), "literature_reviews": self.literature_reviews(), "literature": {"enabled": True, "skill": "paper-reading", "decision_mode": "Agent-authored, read-range-verified advice; orders authorized campaign methods only"}, "teachers": c.get("teachers",{}), "recipes":[{'id':'math-sft-pilot','status':'available','phases':['collecting_data','baseline_eval','sft','candidate_eval','comparing'],'scope':'bounded arithmetic experiment; one candidate'},{'id':'math-improvement-v1','status':'available','max_rounds':3,'policy':'error-driven-math-v1','scope':'bounded multi-round arithmetic search; final sealed test'}], "models": c['models'], "datasets": c['datasets'], "limits": {k: c[k] for k in ['max_steps','max_runtime_seconds','min_free_disk_gb']}, "scope": "Explicit gradient-free Qwen3 MLP weight editing with paired arithmetic pilot; SFT, single-device mathematical GRPO/OPD, CPU linear/SLERP weight merging and bounded arithmetic improvement; no guaranteed capability improvement"}

    def plan(self, args):
        if args.get('method')=='research':return self.research_plan({k:v for k,v in args.items() if k!='method'})
        if args.get('method')=='edit':return self.edit_plan(args)
        if args.get('method')=='merge':return self.merge_plan(args)
        if args.get('method','sft')!='sft':return self.onpolicy_plan(args)
        args={k:v for k,v in args.items() if k!='method'}
        if set(args)-{'model','dataset','steps','devices'}:
            raise ValueError('Unknown training arguments')
        c = self.config()
        model = args.get('model') or next(iter(c['models']))
        dataset = args.get('dataset') or 'math-demo'
        if model not in c['models'] or dataset not in c['datasets']:
            raise ValueError('Choose a registered model and dataset from the catalog')
        steps = args.get('steps', 1)
        if type(steps) is not int or not 1 <= steps <= c['max_steps']:
            raise ValueError(f"steps must be an integer from 1 to {c['max_steps']}")
        devices = args.get('devices', '0')
        if not isinstance(devices, str) or not re.fullmatch(r'\d+(,\d+)*', devices):
            raise ValueError('devices must be comma-separated integer device IDs')
        ids = [int(d) for d in devices.split(',')]
        if len(ids) != len(set(ids)) or len(ids) > 8:
            raise ValueError('devices must be unique, at most 8')
        python = c['training_python']
        exe = self.path(python) if '/' in python else Path(shutil.which(python) or '/missing-python')
        model_path = self.path(c['models'][model]['path'])
        dataset_path = self.path(c['datasets'][dataset]['path'])
        if not exe.is_file() or not os.access(exe, os.X_OK):
            raise ValueError('Configured training interpreter is missing or not executable')
        if not (model_path/'config.json').is_file():
            raise ValueError('Registered local model is missing config.json')
        if not dataset_path.is_file() or dataset_path.suffix != '.jsonl':
            raise ValueError('Registered dataset must be an existing JSONL file')
        resources = self.resource_reader()
        if resources['free_disk_gb'] < c['min_free_disk_gb']:
            raise ValueError('Insufficient free disk space for training')
        b = resources['pid_budget']
        if b['max'] and b['current'] > b['max']-max(1024,int(b['max']*.1)):
            raise ValueError('PID/task budget is too close to its limit')
        # A snapshot is a readiness check, not a lease on other users resources.
        chips = {d['id']: d for d in resources['chips']}
        for d in ids:
            if d not in chips:
                raise ValueError(f'Device {d} is not visible in npu-smi')
            if chips[d].get('process_ids') or chips[d]['utilization'] > 5 or chips[d]['hbm_used_mb'] > 8192:
                raise ValueError(f'Device {d} appears busy; choose free devices')
        return {'method':'sft', 'model':model, 'dataset':dataset, 'steps':steps, 'devices':','.join(map(str,ids)), 'max_runtime_seconds':c['max_runtime_seconds'], 'model_path':c['models'][model]['path'], 'dataset_path':c['datasets'][dataset]['path'], 'training_python':c['training_python'], 'dataset_sha256':hashlib.sha256(dataset_path.read_bytes()).hexdigest(), 'engine':'engines/verl_sft.sh', 'ready':True, 'warning':'math-demo verifies the training pipeline only. It is not an evaluation set or evidence of improved math ability.'}

    def get(self, run_id):
        if not re.fullmatch(r'run-[a-f0-9]{12}', run_id):
            raise ValueError('Invalid run id')
        with self.db() as db:
            row = db.execute('SELECT body FROM runs WHERE id=?',(run_id,)).fetchone()
        if row is None:
            raise KeyError('Run not found')
        return json.loads(row[0])

    def save(self, run):
        previous=self.get(run['run_id'])
        run['updated_at'] = utc()
        with self.db() as db:
            db.execute('UPDATE runs SET body=? WHERE id=?',(json.dumps(run),run['run_id']))
        if run['status'] in TERMINAL and previous['status'] not in TERMINAL:self.archive_resources(run)
        if (previous['status'],previous['stage']) != (run['status'],run['stage']):
            body={k:run[k] for k in ['status','stage','error'] if k in run}
            if run.get('kind')=='campaign':body['round']=run['campaign']['current_round']
            self.event(run['run_id'],'status',body)
        return run

    def list(self):
        with self.db() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT body FROM runs ORDER BY rowid DESC')]

    def start(self, args, idem):
        with self.lock:
            if not idem or len(idem)>256:
                raise ValueError('A bounded Idempotency-Key is required')
            with self.db() as db:
                previous = db.execute('SELECT body FROM runs WHERE idem=?',(idem,)).fetchone()
            if previous:
                run = json.loads(previous[0])
                if run['request'] != args:
                    raise ValueError('Idempotency-Key already belongs to a different request')
                return run
            plan = self.plan(args)
            run_id = 'run-'+uuid.uuid4().hex[:12]
            directory = self.root/'runs'/run_id
            directory.mkdir(mode=0o700)
            atomic_json(directory/'plan.json', plan)
            run = {'run_id':run_id, 'status':'queued', 'stage':'queued', 'request':args, 'plan':plan, 'created_at':utc(), 'updated_at':utc(), 'log_path':f'runs/{run_id}/training.log', 'output_path':f'runs/{run_id}/checkpoints', 'cancel_requested':False, 'exit_code':None, 'metrics':[]}
            if plan['method']=='research':run.update(kind='research',objective=plan['objective'],output_path=f'runs/{run_id}/papers')
            if plan['method']=='edit':run.update(kind='edit',objective=plan['objective'],output_path=f'runs/{run_id}/model')
            if plan['method']=='merge':run.update(kind='merge',output_path=f'runs/{run_id}/model')
            if plan['method'] in {'rl','opd'}:run.update(kind='onpolicy',output_path=f'runs/{run_id}/model')
            with self.db() as db:
                db.execute('INSERT INTO runs VALUES (?,?,?)',(run_id,idem,json.dumps(run)))
            self.event(run_id,'status',{'status':'queued','stage':'queued'})
            return run

    def cancel(self, run_id):
        with self.lock:
            run = self.get(run_id)
            if run['status'] not in TERMINAL:
                run['cancel_requested'] = True
                if run['status'] == 'queued':
                    run.update(status='cancelled', stage='cancelled', finished_at=utc())
                    if run.get('kind')=='campaign':
                        run['campaign']['stop_reason']='user_cancelled'
                        atomic_json(self.root/'runs'/run_id/'campaign.json',run['campaign'])
                else:
                    run['status'] = 'cancelling'
                self.save(run)
            return run

    def logs(self, run_id, round_number=None):
        run = self.get(run_id)
        p = self.root/run['log_path']
        if run.get('kind')=='campaign':
            number=round_number or run['campaign']['current_round']
            candidate=self.root/'runs'/run_id/'rounds'/f'round-{number}'/'training.log'
            if candidate.exists() and (round_number is not None or run['stage'] not in {'baseline_eval','final_eval'}):p=candidate
        if not p.exists():
            return {'run_id':run_id,'lines':[],'metrics':[]}
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-131072))
            text = redact(f.read().decode('utf-8',errors='replace'))
        return {'run_id':run_id,'lines':text.replace('\r','\n').splitlines()[-100:],'metrics':self.campaign_curves(run,round_number) if run.get('kind')=='campaign' else parse_metrics(text),'log_path':str(p.relative_to(self.root))}

    def recover(self):
        with self.lock:
            for run in self.list():
                if run['status'] in TERMINAL:
                    run['metrics'] = self.logs(run['run_id'])['metrics']
                    self.save(run)
                if run['status'] not in TERMINAL and run['status'] != 'queued':
                    run.update(status='interrupted',stage='interrupted',error='Control service stopped before recording completion; automatic resumption is disabled',finished_at=utc())
                    if run.get('kind')=='campaign':
                        run['campaign']['stop_reason']='service_restarted'
                        for item in run['campaign']['rounds']:
                            if item['status']=='running':item.update(status='interrupted',finished_at=utc())
                        atomic_json(self.root/'runs'/run['run_id']/'campaign.json',run['campaign'])
                    self.save(run)

    def training_env(self, plan, directory):
        # Do not pass the gateway credential or other provider keys to training.
        env = {k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ['TOKEN','SECRET','PASSWORD','API_KEY','AUTHORIZATION','PROXY'])}
        python = self.path(plan['training_python']) if '/' in plan['training_python'] else Path(shutil.which(plan['training_python']))
        env.update(LOW_THREADS)
        env['LEARNING_RATE']='1e-5'
        env.update({'PATH':str(python.parent)+os.pathsep+env.get('PATH',''), 'PYTHONDONTWRITEBYTECODE':'1','PYTHONUNBUFFERED':'1','HF_HUB_OFFLINE':'1','HF_HOME':str(self.root/'runtime/cache/huggingface'),'TORCH_HOME':str(self.root/'runtime/cache/torch'),'TORCH_EXTENSIONS_DIR':str(self.root/'runtime/cache/extensions'),'ASCEND_RT_VISIBLE_DEVICES':plan['devices'],'MODEL_PATH':str(self.path(plan['model_path'])),'TRAIN_FILE':str(directory/'train.parquet'),'OUTPUT_DIR':str(directory/'checkpoints'),'TOTAL_STEPS':str(plan['steps']),'TOTAL_EPOCHS':str(plan['steps']),'MAX_LENGTH':'256','SAVE_FREQ':str(plan['steps']),'TRAIN_BATCH_SIZE':str(len(plan['devices'].split(',')))})
        return env, python

    def stage_process(self, command, env, run_id, log, started, timeout):
        supervisor = Path(__file__).with_name('owned_stage.py').resolve()
        launch = [sys.executable,str(supervisor),'--',*command]
        proc = subprocess.Popen(launch, cwd=self.root, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.active_process = proc
        stopping_at = None
        reason = None
        event_baseline = process_budget().get('events', '')
        checked_at = 0
        try:
            while proc.poll() is None:
                run = self.get(run_id)
                if reason is None and time.monotonic()-checked_at > 2:
                    checked_at = time.monotonic()
                    budget = process_budget()
                    if budget.get('events','') != event_baseline or (budget['max'] and budget['current'] > budget['max']-512):
                        reason = 'resource_limit'
                        stopping_at = time.monotonic()
                        try:os.killpg(proc.pid,signal.SIGINT)
                        except ProcessLookupError:pass
                if reason is None and (self.shutdown.is_set() or run['cancel_requested'] or time.monotonic()-started > timeout):
                    reason = 'interrupted' if self.shutdown.is_set() else ('cancelled' if run['cancel_requested'] else 'timeout')
                    stopping_at = time.monotonic()
                    try:os.killpg(proc.pid,signal.SIGINT)
                    except ProcessLookupError:pass
                if stopping_at and time.monotonic()-stopping_at > 40:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                time.sleep(.2)
            return proc.wait(), reason
        finally:
            # Reap the direct child and remaining members of its owned group.
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait()
            if os.name=='posix':
                for _ in range(50):
                    try:
                        pid,_status=os.waitpid(-proc.pid,os.WNOHANG)
                        if pid==0:time.sleep(.05)
                    except ChildProcessError:break
            self.active_process = None

    def execute(self, run):
        if run.get('kind')=='campaign':
            return self.execute_campaign(run)
        if run.get('kind')=='research':return self.execute_research(run)
        if run.get('kind')=='edit':return self.execute_edit(run)
        if run.get('kind')=='merge':return self.execute_merge(run)
        if run.get('kind')=='onpolicy':return self.execute_onpolicy(run)
        if run.get('kind')=='experiment':
            return self.execute_experiment(run)
        run_id = run['run_id']
        directory = self.root/'runs'/run_id
        started = time.monotonic()
        try:
            # Resources and dataset identity are checked again immediately before launch.
            fresh = self.plan(run['request'])
            if fresh['dataset_sha256'] != run['plan']['dataset_sha256'] or fresh != run['plan']:
                raise ValueError('Configuration or dataset changed while queued; submit a new plan')
            env, python = self.training_env(fresh,directory)
            stages = [('preparing_data',[str(python),'scripts/prepare_dataset.py',str(self.path(fresh['dataset_path'])),str(directory/'train.parquet')]),('sft',['bash','engines/verl_sft.sh'])]
            with (directory/'training.log').open('ab',buffering=0) as log:
                for stage,command in stages:
                    with self.lock:
                        current = self.get(run_id)
                        if current['cancel_requested'] or self.shutdown.is_set():
                            current.update(status='cancelled' if current['cancel_requested'] else 'interrupted',stage='stopped',finished_at=utc())
                            self.save(current)
                            return
                        current.update(status='running',stage=stage,started_at=current.get('started_at',utc()))
                        self.save(current)
                    log.write((json.dumps({'event':'stage','stage':stage,'at':utc()})+'\n').encode())
                    code,reason = self.stage_process(command,env,run_id,log,started,fresh['max_runtime_seconds'])
                    if code or reason:
                        with self.lock:
                            current=self.get(run_id)
                            if current['cancel_requested']:reason='cancelled'
                            current.update(status=reason if reason in {'cancelled','interrupted'} else 'failed',stage='stopped',exit_code=code,error=reason or f'{stage} exited with status {code}',finished_at=utc(),metrics=self.logs(run_id)['metrics'])
                            self.save(current)
                        return
            observed = self.logs(run_id)['metrics']
            if not observed or not any((directory/'checkpoints').rglob('*')):
                raise ValueError('Trainer exited without observed loss metrics or checkpoint artifacts')
            with self.lock:
                current=self.get(run_id)
                if current['cancel_requested']:
                    current.update(status='cancelled',stage='cancelled')
                else:
                    current.update(status='succeeded',stage='completed')
                current.update(exit_code=0,finished_at=utc(),metrics=observed)
                self.save(current)
                atomic_json(directory/'result.json',current)
        except Exception as e:
            with self.lock:
                current=self.get(run_id)
                current.update(status='failed',stage='failed',error=redact(str(e)),finished_at=utc())
                self.save(current)

    def loop(self):
        while not self.shutdown.is_set():
            with self.lock:
                queued = [r for r in reversed(self.list()) if r['status']=='queued']
            if queued:
                self.execute(queued[0])
                # Device accounting may briefly retain the just-reaped job's
                # utilization/HBM snapshot; settle before the next preflight.
                self.shutdown.wait(5)
            else:
                self.shutdown.wait(.3)

def serve(root, port=3090):
    control = Control(root)
    service_lock = (control.state/'service.lock').open('w')
    fcntl.flock(service_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    # Adopt/reap orphaned descendants of torchrun on cancellation, not PID 1.
    if os.uname().sysname=='Linux':
        if ctypes.CDLL(None).prctl(36,1,0,0,0)!=0:
            raise RuntimeError('Cannot enable child subreaper')
    token_file = control.state/'control-token'
    if not token_file.exists():
        fd=os.open(token_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:f.write(secrets.token_urlsafe(32))
    token = token_file.read_text().strip()
    control.recover()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_json(self,status,body):
            raw=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(raw)
        def dispatch(self):
            if not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+token):
                self.send_json(401,{'error':'Unauthorized'})
                return
            parsed=urlsplit(self.path)
            path=parsed.path
            try:
                if self.command=='GET':
                    if path=='/api/workbench':
                        query=parse_qs(parsed.query);number=query.get('round',[None])[0]
                        body=control.workbench(query.get('run_id',[None])[0],int(number) if number is not None else None)
                    elif path=='/api/catalog':body=control.catalog()
                    elif path=='/api/resources':body=control.resource_reader()
                    elif path=='/api/runs':
                        body={'runs':[{k:r.get(k) for k in ['run_id','kind','status','stage','created_at','finished_at','exit_code','error','log_path','output_path']} for r in control.list()[:20]]}
                    elif re.fullmatch(r'/api/campaigns/run-[a-f0-9]{12}/summary',path):body=control.campaign_summary(path.split('/')[3])
                    elif re.fullmatch(r'/api/experiments/run-[a-f0-9]{12}/summary',path):
                        run=control.get(path.split('/')[3])
                        body={k:run.get(k) for k in ['run_id','status','stage','objective','error','exit_code','evaluation']}
                        body.update(metrics=control.curves(run['run_id'])[-10:],events=control.events(run['run_id'])[-10:],workbench='训练工作台')
                    elif re.fullmatch(r'/api/runs/run-[a-f0-9]{12}/literature',path):body=control.literature_summary(path.split('/')[3])
                    elif re.fullmatch(r'/api/runs/run-[a-f0-9]{12}/weight-edit',path):body=control.edit_summary(path.split('/')[3])
                    elif re.fullmatch(r'/api/runs/run-[a-f0-9]{12}/logs',path):body=control.logs(path.split('/')[3])
                    elif re.fullmatch(r'/api/runs/run-[a-f0-9]{12}',path):
                        body=control.get(path.split('/')[3]);body['metrics']=control.curves(body['run_id'])
                    else:raise KeyError('Endpoint not found')
                elif self.command=='POST':
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=65536:raise ValueError('JSON body must be 1..65536 bytes')
                    args=json.loads(self.rfile.read(size))
                    if not isinstance(args,dict):raise ValueError('JSON object required')
                    if path=='/api/literature/plan':body=control.research_plan(args)
                    elif path=='/api/literature':
                        control.research_plan(args)
                        body=control.start({**args,'method':'research'},self.headers.get('Idempotency-Key'))
                    elif path=='/api/literature/read':body=control.read_research_paper(args)
                    elif path=='/api/literature/decision':body=control.record_literature_decision(args)
                    elif path=='/api/weights/inspect':body=control.inspect_weights(args)
                    elif path=='/api/campaigns/plan':body=control.campaign_plan(args)
                    elif path=='/api/campaigns':body=control.start_campaign(args,self.headers.get('Idempotency-Key'))
                    elif path=='/api/experiments/plan':body=control.experiment_plan(args)
                    elif path=='/api/experiments':body=control.start_experiment(args,self.headers.get('Idempotency-Key'))
                    elif path=='/api/plan':body=control.plan(args)
                    elif path=='/api/runs':body=control.start(args,self.headers.get('Idempotency-Key'))
                    elif re.fullmatch(r'/api/runs/run-[a-f0-9]{12}/cancel',path):body=control.cancel(path.split('/')[3])
                    else:raise KeyError('Endpoint not found')
                else:raise KeyError('Endpoint not found')
                self.send_json(200,body)
            except KeyError as e:self.send_json(404,{'error':redact(str(e))})
            except (ValueError,TypeError) as e:self.send_json(400,{'error':redact(str(e))})
            except Exception as e:self.send_json(500,{'error':redact(str(e))})
        do_GET=dispatch
        do_POST=dispatch

    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.timeout=.5
    signal.signal(signal.SIGTERM,lambda *_:control.shutdown.set())
    signal.signal(signal.SIGINT,lambda *_:control.shutdown.set())
    worker=threading.Thread(target=control.loop,name='training-worker')
    telemetry=threading.Thread(target=control.telemetry_loop,name='resource-sampler')
    worker.start()
    telemetry.start()
    print(f'AI4AI control ready on 127.0.0.1:{port}',flush=True)
    try:
        while not control.shutdown.is_set():server.handle_request()
    finally:
        control.shutdown.set()
        worker.join()
        telemetry.join()
        server.server_close()
        service_lock.close()

def main(root):
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['serve','catalog','resources'])
    parser.add_argument('--port',type=int,default=3090)
    args=parser.parse_args()
    if args.command=='serve':serve(root,args.port)
    else:
        control=Control(root)
        print(json.dumps(control.catalog() if args.command=='catalog' else control.resource_reader(),ensure_ascii=False,indent=2))
