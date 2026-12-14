"""Registered-model single-device GRPO and on-policy distillation adapters."""
import hashlib
import json
import math
import os
import time
from .model_inspection import inspect_model,compatible

class OnPolicy:
    def onpolicy_options(self,args,base):
        method=args['method'];config=self.config()
        if method not in {'rl','opd'}:raise ValueError('Unknown on-policy method')
        if ',' in base['devices']:raise ValueError('The first RL/OPD backend requires one Ascend NPU')
        if base['steps']>20:raise ValueError('RL/OPD is limited to 20 optimizer updates per run/round')
        group=args.get('rollouts',4);length=args.get('max_new_tokens',64)
        if type(group)is not int or not 2<=group<=8:raise ValueError('rollouts must be an integer from 2 to 8')
        if type(length)is not int or not 16<=length<=256:raise ValueError('max_new_tokens must be 16..256')
        lr=args.get('learning_rate',5e-7)
        if type(lr)not in {float,int} or not math.isfinite(lr) or not 1e-8<=lr<=1e-4:raise ValueError('learning_rate must be finite and within 1e-8..1e-4')
        kl=args.get('kl_coef',.01)
        if type(kl)not in {float,int} or not math.isfinite(kl) or not 0<=kl<=.2:raise ValueError('kl_coef must be finite and within 0..0.2')
        student=inspect_model(self.path(base['model_path']))
        if student['parameters']>2_000_000_000:raise ValueError('The first single-device backend supports students up to 2B parameters')
        teacher_id=None;teacher_path=None;teacher=None
        if method=='opd':
            teachers=config.get('teachers',{});teacher_id=args.get('teacher') or next(iter(teachers),None)
            if teacher_id not in teachers:raise ValueError('Choose a registered local OPD teacher')
            teacher_path=teachers[teacher_id]['path']
            if self.path(teacher_path)==self.path(base['model_path']):raise ValueError('OPD teacher and student must not be the identical checkpoint')
            teacher=inspect_model(self.path(teacher_path))
            if not compatible(student,teacher):raise ValueError('Teacher/student token IDs or vocabulary do not match')
        elif args.get('teacher') is not None:raise ValueError('A teacher is used only by OPD')
        resource=self.resource_reader();chip=next(c for c in resource['chips'] if c['id']==int(base['devices']))
        if not chip.get('hbm_total_mb'):raise ValueError('Device capacity is required for the RL/OPD memory preflight')
        # FP32 actor+gradient+Adam states; FP32 frozen RL reference or BF16 OPD
        # teacher, plus a deliberately conservative activation/cache allowance.
        estimated_mb=(student['parameters']*16+(teacher['parameters']*2 if teacher else student['parameters']*4))/1024**2+12288
        if estimated_mb>chip['hbm_total_mb']-chip['hbm_used_mb']-2048:raise ValueError('Estimated RL/OPD memory exceeds available device capacity')
        return {'method':method,'engine':'engines/onpolicy_train.py','backend':'single-device-transformers-npu','rollouts':group,'max_new_tokens':length,'learning_rate':float(lr),'kl_coef':float(kl),'clip_ratio':.2,'max_group_attempts':8,'teacher':teacher_id,'teacher_path':teacher_path,'student_signature':student,'teacher_signature':teacher,'estimated_peak_mb':round(estimated_mb),'optimizer':'AdamW FP32','loss_mode':'grpo outcome + k3 reference KL' if method=='rl' else 'sampled reverse-KL K1 policy gradient; no task-reward optimization','phases':['loading_models','rolling_out',*(['teacher_scoring'] if method=='opd' else []),method,'exporting','completed']}

    def onpolicy_plan(self,args):
        allowed={'method','model','dataset','steps','devices','teacher','rollouts','max_new_tokens','learning_rate','kl_coef'}
        if set(args)-allowed:raise ValueError('Unknown RL/OPD arguments')
        base_args={k:v for k,v in args.items() if k in {'model','dataset','steps','devices'}}
        base_args.setdefault('dataset','math-onpolicy-demo')
        base=self.plan(base_args);options=self.onpolicy_options(args,base)
        data=self.read_onpolicy_data(self.path(base['dataset_path']))
        return {**base,**options,'data_rows':len(data),'reward':'exact final integer match; binary 0/1','warning':'Single-device mathematical training adapter. Rollout reward or distillation loss alone does not establish capability improvement.'}

    def read_onpolicy_data(self,path):
        values=[]
        with path.open() as stream:
            for line in stream:
                if not line.strip():continue
                row=json.loads(line)
                if not isinstance(row,dict):raise ValueError('RL/OPD rows must be JSON objects')
                if not isinstance(row.get('prompt'),str) or not row['prompt'] or type(row.get('answer'))is not int:raise ValueError('RL/OPD data requires prompt and exact integer answer fields')
                values.append(row)
                if len(values)>100000:raise ValueError('RL/OPD dataset exceeds the bounded adapter limit')
        if not values:raise ValueError('RL/OPD dataset is empty')
        return values

    def onpolicy_worker_plan(self,plan,target,model_path,data_path,learning_rate=None,seed=20261120):
        from .control import atomic_json
        value={k:plan[k] for k in ['method','steps','rollouts','max_new_tokens','learning_rate','kl_coef','clip_ratio','max_group_attempts','teacher','teacher_path']}
        value.update(dataset_sha256=hashlib.sha256(data_path.read_bytes()).hexdigest(),model_path=model_path,data_path=os.path.relpath(data_path.resolve(),self.root),output_path=str(target.resolve().relative_to(self.root)),seed=seed,learning_rate=learning_rate if learning_rate is not None else plan['learning_rate'])
        path=target/'onpolicy-plan.json';atomic_json(path,value);return path

    def recheck_plan(self,planner,args,run_id):
        # Device accounting may briefly lag a reaped process. Recheck without
        # bypassing any ordinary resource validation or ignoring a busy chip.
        for attempt in range(6):
            current=self.get(run_id)
            if current['cancel_requested'] or self.shutdown.is_set():raise InterruptedError('cancelled' if current['cancel_requested'] else 'interrupted')
            try:return planner(args)
            except ValueError as error:
                if attempt==5 or 'appears busy; choose free devices' not in str(error):raise
                self.shutdown.wait(1)

    def execute_onpolicy(self,run):
        from .control import atomic_json,utc,redact
        rid=run['run_id'];target=self.root/'runs'/rid;started=time.monotonic()
        try:
            if self.get(rid)['status'] in {'cancelled','succeeded','failed','interrupted'}:return
            fresh=self.recheck_plan(self.plan,run['request'],rid)
            if fresh!=run['plan']:raise ValueError('RL/OPD configuration changed while queued')
            self.read_onpolicy_data(self.path(fresh['dataset_path']))
            env,python=self.training_env(fresh,target)
            path=self.onpolicy_worker_plan(fresh,target,fresh['model_path'],self.path(fresh['dataset_path']))
            with self.lock:
                current=self.get(rid)
                if current['cancel_requested'] or self.shutdown.is_set():return
                current.update(status='running',stage='loading_models',started_at=utc());self.save(current)
            with (target/'training.log').open('ab',buffering=0) as log:
                code,reason=self.stage_process([str(python),'engines/onpolicy_train.py','--plan',str(path)],env,rid,log,started,fresh['max_runtime_seconds'])
            with self.lock:
                current=self.get(rid)
                if current['cancel_requested']:reason='cancelled'
                metrics=self.curves(rid)
                if code or reason:
                    detail=None
                    for line in reversed(self.logs(rid)['lines']):
                        try:event=json.loads(line)
                        except ValueError:continue
                        if isinstance(event,dict) and event.get('event')=='onpolicy_error':detail=redact(event.get('message',''));break
                    current.update(status=reason if reason in {'cancelled','interrupted'} else 'failed',stage=reason if reason in {'cancelled','interrupted'} else 'failed',exit_code=code,error=reason or detail or f'On-policy trainer exited with status {code}')
                else:
                    if not (target/'model/config.json').is_file() or not any((target/'model').glob('*.safetensors')) or not metrics:raise RuntimeError('No observed on-policy metrics or model export')
                    report=json.loads((target/'onpolicy-result.json').read_text())
                    if report['optimizer_steps']!=fresh['steps'] or not report['parameter_delta_l2']>0:raise RuntimeError('No verified model parameter update')
                    current.update(status='succeeded',stage='completed',exit_code=0,onpolicy_result=report)
                current.update(finished_at=utc(),metrics=metrics);self.save(current);atomic_json(target/'result.json',current)
        except Exception as error:
            with self.lock:
                current=self.get(rid)
                status='cancelled' if current['cancel_requested'] else 'interrupted' if self.shutdown.is_set() else 'failed'
                current.update(status=status,stage=status,error=None if status=='cancelled' else redact(str(error)),finished_at=utc());self.save(current)

    def onpolicy_rollouts(self,run,round_number=None):
        from collections import OrderedDict
        target=self.root/'runs'/run['run_id']
        if run.get('kind')=='campaign':target=target/'rounds'/f"round-{round_number or run['campaign']['current_round']}"
        path=target/'onpolicy-rollouts.jsonl'
        if not path.exists():return []
        rows=OrderedDict()
        with path.open() as stream:
            for line in stream:
                try:row=json.loads(line)
                except ValueError:continue
                if not isinstance(row,dict) or not row.get('trace_id'):continue
                key=row['trace_id']
                if row.get('event')=='rollout':
                    rows[key]=row
                    if len(rows)>100:rows.popitem(last=False)
                elif key in rows:rows[key].update({k:v for k,v in row.items() if k!='event'})
        return list(rows.values())

    def observe_onpolicy_phase(self,run):
        phases={'loading_models','rolling_out','rl','opd','teacher_scoring','exporting'}
        if run['status']!='running' or run['stage'] not in phases or run['stage']=='exporting':return
        if run.get('kind') not in {'onpolicy','campaign'}:return
        for line in reversed(self.logs(run['run_id'])['lines']):
            try:event=json.loads(line)
            except (ValueError,TypeError):continue
            if not isinstance(event,dict):continue
            if event.get('event')!='onpolicy_phase' or event.get('phase') not in phases:continue
            with self.lock:
                current=self.get(run['run_id'])
                if current['status']!='running' or current['stage'] not in phases or current['stage']=='exporting':return
                current.update(stage=event['phase'],onpolicy_progress={'step':event.get('step'),'phase':event['phase'],'round':current.get('campaign',{}).get('current_round',0)})
                self.save(current)
            return
