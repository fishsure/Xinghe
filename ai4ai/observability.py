"""Persist observed events, metrics and device samples for the workbench."""
from collections import defaultdict
import json
import math
import re
from pathlib import Path
import threading
import time
from datetime import datetime,timezone

METHODS = [
    {'id':'literature','name':'文献辅助决策','state':'available','detail':'公开论文检索与全文读取 · 有引文的 Agent 建议 · 授权方法排序与每轮追踪'},
    {'id':'sft','name':'SFT 监督微调','state':'available','detail':'veRL / Ascend，已验证真实训练'},
    {'id':'math-pilot','name':'数学能力实验','state':'available','detail':'合成数据 → 基线评测 → SFT → 对照评测'},
    {'id':'math-improvement','name':'多轮自动改进','state':'available','detail':'最多 3 轮 · 错误驱动数据策略 · 最佳模型继承 · 最终独立测试'},
    {'id':'rl','name':'RL / GRPO','state':'available','detail':'单 NPU GRPO · 真实分组采样 · 整数答案奖励 · 冻结参考策略'},
    {'id':'opd','name':'On-policy 蒸馏','state':'available','detail':'单 NPU 学生在线采样 · 本地冻结教师逐 token 评分 · reverse-KL'},
    {'id':'merge','name':'模型融合','state':'available','detail':'CPU 线性 / SLERP · 结构与词表检查 · 完整权重差异 · 多轮评测晋升'},
    {'id':'edit','name':'直接权重编辑','state':'available','detail':'实验功能 · Qwen3 MLP 局部编辑 · 无梯度 · 差异审计与前后算术检查'},
]

class Observability:
    def init_observability(self):
        self.telemetry_lock = threading.Lock()
        self.latest_resources = None
        self.last_resource_error = None
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, at TEXT, kind TEXT, body TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS resource_samples (seq INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS run_resource_samples (run_id TEXT, observed_at TEXT, body TEXT, PRIMARY KEY(run_id,observed_at))')
            db.execute('CREATE TABLE IF NOT EXISTS metric_points (run_id TEXT, step REAL, name TEXT, value REAL, PRIMARY KEY(run_id,step,name))')

    @staticmethod
    def compact_resource(resource):
        return {'observed_at':resource.get('observed_at'), 'chips':[
            {k:c[k] for k in ['id','utilization','hbm_used_mb','hbm_total_mb'] if k in c}
            for c in resource.get('chips',[])]}

    def archive_resources(self, run):
        """Backfill only actual samples inside this run's recorded lifetime."""
        if not run.get('started_at'):return
        start=run['started_at'];end=run.get('finished_at') or '9999'
        with self.db() as db:
            samples=[json.loads(r[0]) for r in db.execute('SELECT body FROM resource_samples')]
            for sample in samples:
                at=sample.get('observed_at','')
                if start<=at<=end:
                    db.execute('INSERT OR IGNORE INTO run_resource_samples VALUES (?,?,?)',
                               (run['run_id'],at,json.dumps(self.compact_resource(sample))))

    def resource_observations(self, run):
        self.archive_resources(run)
        with self.db() as db:
            rows=[json.loads(r[0]) for r in db.execute(
                'SELECT body FROM run_resource_samples WHERE run_id=? AND observed_at>=? AND observed_at<=? ORDER BY observed_at',
                (run['run_id'],run.get('started_at') or '9999',run.get('finished_at') or '9999'))]
        grouped=defaultdict(list)
        for row in rows:
            for chip in row['chips']:grouped[chip['id']].append(chip)
        chips=[]
        for device,values in sorted(grouped.items()):
            summary={'id':device,'sample_count':len(values)}
            for field in ['utilization','hbm_used_mb']:
                observed=[c[field] for c in values if isinstance(c.get(field),(int,float)) and math.isfinite(c[field])]
                summary[field]=sum(observed)/len(observed) if observed else None
                summary[field+'_peak']=max(observed) if observed else None
            summary['hbm_total_mb']=next((c['hbm_total_mb'] for c in reversed(values) if c.get('hbm_total_mb')),None)
            chips.append(summary)
        stats={'available':bool(rows),'chips':chips,'sample_count':len(rows),
               'first_at':rows[0]['observed_at'] if rows else None,'last_at':rows[-1]['observed_at'] if rows else None,
               'basis':'arithmetic mean of actual device samples; whole-device, not process-exclusive'}
        # Bound the graph payload while retaining every sample for the mean.
        history=rows if len(rows)<=720 else [rows[round(i*(len(rows)-1)/719)] for i in range(720)]
        return history,stats

    @staticmethod
    def run_summary(run):
        summary={k:run.get(k) for k in ['run_id','kind','status','stage','created_at','started_at','finished_at','error','exit_code','objective']}
        summary.update({k:run.get('plan',{}).get(k) for k in ['model','steps','devices']})
        summary['method']=' → '.join(run['plan'].get('methods') or ['sft']) if run.get('kind')=='campaign' else run.get('plan',{}).get('method','sft')
        return summary

    def related_runs(self, run_id):
        # Native training calls persist session:call in the idempotency key.
        # Match the entire validated session ID, never time proximity.
        with self.db() as db:
            rows=db.execute('SELECT id,idem,body FROM runs ORDER BY rowid').fetchall()
        keys={row[0]:row[1] for row in rows}
        key=keys.get(run_id,'') or ''
        session=key.split(':',1)[0]
        if not re.fullmatch(r'session-[a-f0-9-]{36}',session):return []
        return [self.run_summary(json.loads(body)) for _,idem,body in rows if (idem or '').startswith(session+':')]

    def event(self, run_id, kind, body):
        from .control import utc
        with self.db() as db:
            db.execute('INSERT INTO events(run_id,at,kind,body) VALUES (?,?,?,?)',(run_id,utc(),kind,json.dumps(body,ensure_ascii=False)))

    def events(self, run_id):
        with self.db() as db:
            rows=db.execute('SELECT seq,at,kind,body FROM events WHERE run_id=? ORDER BY seq',(run_id,)).fetchall()
        return [{'seq':r[0],'at':r[1],'kind':r[2],**json.loads(r[3])} for r in rows]

    def index_metrics(self, run_id, text):
        from .control import parse_metrics
        with self.db() as db:
            for point in parse_metrics(text):
                step=point.get('step',point.get('global_step'))
                if step is None:continue
                for name,value in point.items():
                    if name not in {'step','global_step'}:
                        db.execute('INSERT OR REPLACE INTO metric_points VALUES (?,?,?,?)',(run_id,step,name,value))

    def curves(self, run_id, round_number=None):
        run=self.get(run_id)
        if run.get('kind')=='campaign':return self.campaign_curves(run,round_number)
        # Import legacy logs and catch up during live training. No generated values.
        paths=[self.root/run['log_path']]
        for p in paths:
            if p.exists():
                with p.open('rb') as f:
                    f.seek(max(0,p.stat().st_size-4*1024*1024))
                    self.index_metrics(run_id,f.read().decode('utf-8',errors='replace'))
        points=defaultdict(dict)
        with self.db() as db:
            for step,name,value in db.execute('SELECT step,name,value FROM metric_points WHERE run_id=? ORDER BY step',(run_id,)):
                points[step][name]=value
        return [{'step':k,**v} for k,v in sorted(points.items())]

    def telemetry_loop(self):
        while not self.shutdown.is_set():
            try:
                resource=self.resource_reader()
                resource={k:v for k,v in resource.items() if k!='npu_smi'}
                with self.telemetry_lock:
                    self.latest_resources=resource
                    self.last_resource_error=None
                with self.db() as db:
                    db.execute('INSERT INTO resource_samples(body) VALUES (?)',(json.dumps(resource),))
                    db.execute('DELETE FROM resource_samples WHERE seq NOT IN (SELECT seq FROM resource_samples ORDER BY seq DESC LIMIT 720)')
                for run in self.list()[:20]:
                    if run['status'] in {'running','cancelling'}:
                        sample=self.compact_resource(resource)
                        if run.get('started_at') and run['started_at']<=sample.get('observed_at',''):
                            with self.db() as db:db.execute('INSERT OR IGNORE INTO run_resource_samples VALUES (?,?,?)',(run['run_id'],sample['observed_at'],json.dumps(sample)))
                        self.curves(run['run_id']);self.observe_onpolicy_phase(run);self.observe_merge_phase(run);self.observe_edit_phase(run);self.observe_research_phase(run)
            except Exception as e:
                with self.telemetry_lock:self.last_resource_error=type(e).__name__
            self.shutdown.wait(5)

    def trajectories(self, run_id, round_number=None):
        run=self.get(run_id)
        rows=[]
        paths={phase:self.root/'runs'/run_id/f'{phase}.jsonl' for phase in ['baseline','candidate']}
        if run.get('kind')=='campaign':
            number=round_number or run['campaign']['current_round']
            item=next((r for r in run['campaign']['rounds'] if r['number']==number),None)
            if not item:return []
            paths={'baseline':self.root/item['parent_development_path'],'candidate':self.root/'runs'/run_id/'rounds'/f'round-{number}'/'candidate-dev.jsonl'}
        for phase in ['baseline','candidate']:
            path=paths[phase]
            if not path.exists():continue
            with path.open() as f:
                for line in f:
                    if len(rows)>=100:break
                    try:row=json.loads(line)
                    except json.JSONDecodeError:continue
                    rows.append({'phase':phase,**row})
        return rows

    def workbench(self, run_id=None, round_number=None):
        if round_number is not None and (type(round_number)is not int or not 1<=round_number<=3):raise ValueError('Invalid observed round')
        with self.telemetry_lock:
            resource=self.latest_resources
            resource_error=self.last_resource_error
        runs=[self.run_summary(r) for r in self.list()[:100]]
        if run_id is None and runs:run_id=runs[0]['run_id']
        selected=None
        if run_id:
            run=self.get(run_id)
            if round_number is not None and (run.get('kind')!='campaign' or round_number>len(run['campaign']['rounds'])):raise ValueError('Observed round does not exist')
            run['metrics']=self.curves(run_id,round_number)
            log=self.logs(run_id,round_number)
            report_path=self.root/'runs'/run_id/'evaluation.json'
            def read_json(path):
                try:return json.loads(path.read_text())
                except (FileNotFoundError,json.JSONDecodeError):return None
            report=read_json(report_path)
            manifest=self.root/'runs'/run_id/'dataset-manifest.json'
            artifacts=[]
            directory=self.root/'runs'/run_id
            for p in directory.rglob('*'):
                if p.is_file() and '.hydra' not in p.parts:
                    try:size=p.stat().st_size
                    except FileNotFoundError:continue
                    artifacts.append({'path':str(p.relative_to(self.root)),'bytes':size})
                    if len(artifacts)>=80:break
            log_path=self.root/log.get('log_path',run['log_path'])
            try:log_time=datetime.fromtimestamp(log_path.stat().st_mtime,timezone.utc).isoformat()
            except FileNotFoundError:log_time=None
            merge_target=self.merge_target(run,round_number)
            selected={**run,'merge_progress':read_json(merge_target/'merge-progress.json'),'merge_result':read_json(merge_target/'merge-result.json'),'edit_progress':read_json(merge_target/'edit-progress.json'),'edit_result':read_json(merge_target/'edit-result.json'),'events':self.events(run_id),'logs':log['lines'],'log_last_updated':log_time,'onpolicy_rollouts':self.onpolicy_rollouts(run,round_number),'trajectories':self.trajectories(run_id,round_number),'evaluation':report,'dataset_manifest':read_json(manifest),'artifacts':artifacts,'observed_round':round_number or run.get('campaign',{}).get('current_round')}
        if selected:
            research_id=selected['run_id'] if selected.get('kind')=='research' else selected.get('plan',{}).get('literature',{}).get('run_id')
            selected['literature']=self.literature_summary(research_id) if research_id else None
            if selected.get('kind')=='research':
                try:selected['research_progress']=json.loads((self.root/'runs'/selected['run_id']/'research-progress.json').read_text())
                except (OSError,ValueError):selected['research_progress']=None
        history,stats=self.resource_observations(selected) if selected else ([],{'available':False,'chips':[],'sample_count':0})
        related=self.related_runs(run_id) if run_id else []
        return {'runs':runs,'related_runs':related,'selected':selected,'resources':resource,'resource_error':resource_error,'resource_history':history,'resource_stats':stats,'catalog':self.catalog(),'methods':METHODS,'poll_seconds':3,'scope':'single-owner local workspace'}
