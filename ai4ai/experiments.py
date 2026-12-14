"""First bounded automatic recipe: arithmetic data, SFT and paired evaluation."""
import json
from pathlib import Path
import re
import time

class Experiments:
    def experiment_plan(self, args):
        if set(args)-{'objective','model','steps','devices','max_runtime_seconds'}:
            raise ValueError('Unknown experiment arguments')
        objective=args.get('objective','').strip()
        if not objective or len(objective)>2000:raise ValueError('Objective must be 1..2000 characters')
        if not re.search(r'数学|算术|math|arithmetic',objective,re.I):
            raise ValueError('Only the math/arithmetic pilot is implemented. Other goals need a new recipe.')
        base_request={k:v for k,v in args.items() if k in {'model','steps','devices'}}
        base_request.setdefault('steps',8)
        base=self.plan(base_request)
        # The registered demo only validates deployment readiness. The recipe
        # generates its own data; do not present the demo's path/hash as its data.
        base.pop('dataset_path',None)
        base.pop('dataset_sha256',None)
        if ',' in base['devices']:raise ValueError('The first paired evaluation recipe currently requires one NPU')
        limit=args.get('max_runtime_seconds',base['max_runtime_seconds'])
        if type(limit)is not int or not 60<=limit<=base['max_runtime_seconds']:
            raise ValueError('Experiment duration must be at least 60 seconds and within the deployment limit')
        return {**base,'recipe':'math-sft-pilot','objective':objective,'dataset':'generated-arithmetic','data_generation':{'script':'scripts/build_math_experiment.py','train_rows':64,'heldout_rows':8,'train_seed':20261118,'heldout_seed':20261119},'resource_preflight':'device visibility, current occupancy, free disk and PID budget checked; not a reservation','max_runtime_seconds':limit,'base_request':base_request,
                'phases':['planning','collecting_data','baseline_eval','preparing_data','sft','candidate_eval','comparing','completed'],
                'stop_conditions':['one candidate only','wall-clock and step budget','keep baseline unless candidate accuracy is higher'],
                'warning':'This recipe tests arithmetic on eight held-out generated questions. It does not claim broad math improvement or statistical significance.'}

    def start_experiment(self,args,idem):
        from .control import atomic_json,utc
        import uuid
        with self.lock:
            if not idem or len(idem)>256:raise ValueError('Idempotency-Key required')
            with self.db() as db:previous=db.execute('SELECT body FROM runs WHERE idem=?',(idem,)).fetchone()
            if previous:
                old=json.loads(previous[0])
                if old['request']!=args:raise ValueError('Idempotency-Key already belongs to another request')
                return old
            plan=self.experiment_plan(args)
            rid='run-'+uuid.uuid4().hex[:12]
            directory=self.root/'runs'/rid;directory.mkdir(mode=0o700)
            atomic_json(directory/'plan.json',plan)
            run={'run_id':rid,'kind':'experiment','objective':plan['objective'],'request':args,'plan':plan,'status':'queued','stage':'queued','created_at':utc(),'updated_at':utc(),'cancel_requested':False,'exit_code':None,'metrics':[],'log_path':f'runs/{rid}/training.log','output_path':f'runs/{rid}/checkpoints'}
            with self.db() as db:db.execute('INSERT INTO runs VALUES (?,?,?)',(rid,idem,json.dumps(run)))
            self.event(rid,'status',{'status':'queued','stage':'queued','message':'数学实验已排队；仅执行一次受预算约束的 SFT 候选实验'})
            return run

    def execute_experiment(self,run):
        from .control import atomic_json,utc,redact
        rid=run['run_id'];directory=self.root/'runs'/rid;plan=run['plan'];started=time.monotonic()
        try:
            fresh=self.experiment_plan(run['request'])
            if fresh!=plan:raise ValueError('Experiment configuration changed while queued')
            env,python=self.training_env(plan,directory)
            env['ASCEND_RT_VISIBLE_DEVICES']=plan['devices']
            model=str(self.path(plan['model_path']))
            questions=str(directory/'math-heldout.jsonl')
            def stage(name,command,log):
                with self.lock:
                    current=self.get(rid)
                    if current['cancel_requested'] or self.shutdown.is_set():raise InterruptedError('cancelled' if current['cancel_requested'] else 'interrupted')
                    current.update(status='running',stage=name,started_at=current.get('started_at',utc()))
                    self.save(current)
                log.write((json.dumps({'event':'stage','stage':name,'at':utc()})+'\n').encode())
                code,reason=self.stage_process(command,env,rid,log,started,plan['max_runtime_seconds'])
                if reason or code:
                    current=self.get(rid)
                    if current['cancel_requested']:raise InterruptedError('cancelled')
                    if reason=='interrupted':raise InterruptedError('interrupted')
                    raise RuntimeError(reason or f'{name} exited with status {code}')
            with (directory/'training.log').open('ab',buffering=0) as log:
                current=self.get(rid);current.update(status='running',stage='planning');self.save(current)
                stage('collecting_data',[str(python),'scripts/build_math_experiment.py',str(directory)],log)
                stage('baseline_eval',[str(python),'scripts/evaluate_math.py','--model',model,'--questions',questions,'--output',str(directory/'baseline.jsonl')],log)
                stage('preparing_data',[str(python),'scripts/prepare_dataset.py',str(directory/'math-train.jsonl'),str(directory/'train.parquet')],log)
                stage('sft',['bash','engines/verl_sft.sh'],log)
                checkpoint=directory/'checkpoints'/f'global_step_{plan["steps"]}'/'model_world_size_1_rank_0.pt'
                if not checkpoint.is_file():raise RuntimeError('Expected single-rank checkpoint not found')
                stage('candidate_eval',[str(python),'scripts/evaluate_math.py','--model',model,'--checkpoint',str(checkpoint),'--questions',questions,'--output',str(directory/'candidate.jsonl')],log)
            current=self.get(rid);current.update(stage='comparing');self.save(current)
            baseline=json.loads((directory/'baseline.summary.json').read_text())
            candidate=json.loads((directory/'candidate.summary.json').read_text())
            gain=candidate['accuracy']-baseline['accuracy']
            report={'baseline':baseline,'candidate':candidate,'accuracy_delta':gain,'decision':'candidate_better_on_pilot' if gain>0 else 'baseline_retained','best_model':str(checkpoint.relative_to(self.root)) if gain>0 else plan['model_path'],
                    'claim':'Only a small arithmetic pilot; no broad capability or significance claim.','stop_reason':'One candidate evaluated; experiment budget completed.','generation_settings_matched':True,'scorer_version':baseline.get('scorer_version')}
            atomic_json(directory/'evaluation.json',report)
            metrics=self.curves(rid)
            if not any('train/loss' in row for row in metrics):raise RuntimeError('No observed optimizer loss')
            with self.lock:
                current=self.get(rid)
                if current['cancel_requested']:raise InterruptedError('cancelled')
                current.update(status='succeeded',stage='completed',exit_code=0,finished_at=utc(),metrics=metrics,evaluation=report)
                self.save(current);atomic_json(directory/'result.json',current)
        except InterruptedError as e:
            current=self.get(rid);current.update(status=str(e),stage=str(e),finished_at=utc());self.save(current)
        except Exception as e:
            current=self.get(rid);current.update(status='failed',stage='failed',error=redact(str(e)),finished_at=utc());self.save(current)
