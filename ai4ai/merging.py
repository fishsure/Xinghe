"""Source registry, read-only preflight and supervised model-merge jobs."""
import json,math,os,re,shutil,time
from pathlib import Path
from .merge_inspection import inventory,require_compatible,available_memory_bytes

class Merging:
    def merge_sources(self):
        sources={f'model:{key}':{'path':value['path'],'model':key,'label':key+' · 注册模型'} for key,value in self.config()['models'].items()}
        for run in self.list()[:30]:
            if run.get('artifact_cleanup',{}).get('weights_deleted'):continue
            if run.get('kind')=='campaign':
                for item in run['campaign']['rounds']:
                    if item['status']=='succeeded' and item.get('model_path'):
                        sources[run['run_id']+':r'+str(item['number'])]={'path':item['model_path'],'model':run['plan']['model'],'run_id':run['run_id'],'label':f"{run['run_id']} · 第 {item['number']} 轮 {item['strategy']['method'].upper()}"}
            elif run['status']=='succeeded' and run.get('kind') in {'onpolicy','merge','edit'}:
                sources[run['run_id']]={'path':run['output_path'],'model':run['plan']['model'],'run_id':run['run_id'],'label':run['run_id']+' · '+run['plan']['method'].upper()}
        for run in self.list()[:30]:
            if run.get('kind')=='edit' and run['run_id'] in sources:
                sources[run['run_id']]['label']+=' · '+('通过小样本检查' if run.get('evaluation',{}).get('accepted') else '编辑候选，未采纳')
        return sources

    def merge_source(self,reference):
        if not isinstance(reference,str):raise ValueError('Choose a merge source from the catalog')
        if reference in self.config()['models']:reference='model:'+reference
        sources=self.merge_sources()
        if reference not in sources:raise ValueError('Merge source must be a registered model or a completed owned HF export from the catalog')
        return {'id':reference,**sources[reference]}

    def merge_options(self,args,base):
        alpha=args.get('merge_alpha',.5);algorithm=args.get('merge_algorithm','linear')
        if type(alpha)not in {int,float} or not math.isfinite(alpha) or not 0<alpha<1:raise ValueError('merge_alpha must be finite, strictly between 0 and 1')
        if algorithm not in {'linear','slerp'}:raise ValueError('merge_algorithm must be linear or slerp')
        source=self.merge_source(args.get('merge_source'))
        if self.path(source['path'])==self.path(base['model_path']):raise ValueError('Merge inputs are the identical checkpoint')
        a,_=inventory(self.path(base['model_path']));b,_=inventory(self.path(source['path']));require_compatible(a,b)
        memory=6*max(a['largest_tensor_elements'],b['largest_tensor_elements'])*4+2*1024**3
        available=available_memory_bytes()
        if available is not None and memory>available:raise ValueError('Insufficient available host RAM for tensor-wise merging')
        output=a['parameters']*4
        if self.resource_reader()['free_disk_gb']*1024**3<output*1.2+self.config()['min_free_disk_gb']*1024**3:raise ValueError('Insufficient disk space for FP32 merge export and reserve')
        return {'method':'merge','engine':'engines/merge_models.py','backend':'cpu-tensorwise','merge_algorithm':algorithm,'merge_alpha':float(alpha),'merge_source':source,'primary_signature':a,'source_signature':b,'estimated_host_memory_mb':round(memory/1024**2),'estimated_output_bytes':output,'phases':['validating_models','merging','exporting','completed'],'optimizer_steps':0}

    def merge_primary(self,args,base):
        reference=args.get('merge_primary')
        if reference:
            source=self.merge_source(reference);a,_=inventory(self.path(base['model_path']));b,_=inventory(self.path(source['path']));require_compatible(a,b)
            return {**base,'model_path':source['path'],'merge_primary':source}
        return base

    def merge_plan(self,args):
        if set(args)-{'method','model','merge_primary','merge_source','merge_alpha','merge_algorithm'}:raise ValueError('Merge has no dataset or optimizer steps; use only model/source/algorithm/alpha arguments')
        config=self.config();model=args.get('model') or next(iter(config['models']))
        if model not in config['models']:raise ValueError('Choose a registered model family')
        exe=self.path(config['training_python']) if '/' in config['training_python'] else Path(shutil.which(config['training_python']) or '/missing-python')
        if not exe.is_file() or not os.access(exe,os.X_OK):raise ValueError('Training interpreter is missing')
        resource=self.resource_reader();budget=resource['pid_budget']
        if budget['max'] and budget['current']>budget['max']-max(1024,int(budget['max']*.1)):raise ValueError('PID/task budget is too close to its limit')
        base=self.merge_primary(args,{'model':model,'model_path':config['models'][model]['path'],'training_python':config['training_python'],'max_runtime_seconds':config['max_runtime_seconds'],'steps':0,'devices':'cpu','dataset':'not-used','ready':True})
        return {**base,**self.merge_options(args,base),'warning':'CPU weight interpolation only; no optimizer update or capability claim. Use a math-improvement campaign with methods=[merge] for development/guard and final sealed evaluation.'}

    def merge_worker_plan(self,plan,target,primary_path,alpha=None):
        from .control import atomic_json
        value={k:plan[k] for k in ['merge_source','merge_algorithm','merge_alpha']}
        primary,_=inventory(self.path(primary_path));source,_=inventory(self.path(value['merge_source']['path']));require_compatible(primary,source)
        if self.path(primary_path)==self.path(value['merge_source']['path']):raise ValueError('Merge inputs are identical')
        value.update(model_path=primary_path,primary_signature=primary,source_signature=source,output_path=str(target.resolve().relative_to(self.root)),merge_alpha=alpha if alpha is not None else plan['merge_alpha'])
        path=target/'merge-plan.json';atomic_json(path,value);return path

    def merge_report(self,target):
        report=json.loads((target/'merge-result.json').read_text())
        if report['tensors_completed']!=report['total_tensors'] or not report['delta_l2']>0 or report['changed_elements']<=0:raise ValueError('No verified complete model fusion')
        if not (target/'model/config.json').exists() or not (target/'model/model.safetensors.index.json').exists():raise ValueError('HF merge export is incomplete')
        return report

    def execute_merge(self,run):
        from .control import utc,atomic_json,redact
        rid=run['run_id'];target=self.root/'runs'/rid;started=time.monotonic()
        try:
            if self.get(rid)['status'] in {'cancelled','succeeded','failed','interrupted'}:return
            plan=self.recheck_plan(self.merge_plan,run['request'],rid)
            if plan!=run['plan']:raise ValueError('Merge sources/configuration changed while queued')
            worker=self.merge_worker_plan(plan,target,plan['model_path']);env,python=self.training_env(plan,target);env.pop('ASCEND_RT_VISIBLE_DEVICES',None)
            with self.lock:
                current=self.get(rid)
                if current['cancel_requested'] or self.shutdown.is_set():return
                current.update(status='running',stage='validating_models',started_at=utc());self.save(current)
            with (target/'training.log').open('ab',buffering=0) as log:code,reason=self.stage_process([str(python),'engines/merge_models.py','--plan',str(worker)],env,rid,log,started,plan['max_runtime_seconds'])
            if code or reason:
                error_path=target/'merge-error.json';detail=json.loads(error_path.read_text())['error'] if error_path.exists() else f'Merge exited with status {code}'
                raise RuntimeError(reason or detail)
            report=self.merge_report(target)
            with self.lock:
                current=self.get(rid);cancel=current['cancel_requested'];current.update(status='cancelled' if cancel else 'succeeded',stage='cancelled' if cancel else 'completed',merge_result=report,merge_progress=json.loads((target/'merge-progress.json').read_text()),metrics=self.curves(rid),exit_code=0,finished_at=utc());self.save(current);atomic_json(target/'result.json',current)
        except Exception as error:
            with self.lock:
                current=self.get(rid);status='cancelled' if current['cancel_requested'] else 'interrupted' if self.shutdown.is_set() else 'failed'
                current.update(status=status,stage=status,error=None if status=='cancelled' else redact(str(error)),finished_at=utc(),metrics=self.curves(rid));self.save(current)

    def merge_target(self,run,round_number=None):
        path=self.root/'runs'/run['run_id']
        return path/'rounds'/f"round-{round_number or run['campaign']['current_round']}" if run.get('kind')=='campaign' else path

    def observe_merge_phase(self,run):
        phases={'validating_models','merging','exporting'}
        if run['status']!='running' or run['stage'] not in phases or run['stage']=='exporting':return
        path=self.merge_target(run)/'merge-progress.json'
        try:progress=json.loads(path.read_text())
        except (OSError,ValueError):return
        if progress.get('phase') not in phases:return
        with self.lock:
            current=self.get(run['run_id'])
            if current['status']=='running' and current['stage'] in phases and current['stage']!='exporting':
                current.update(stage=progress['phase'],merge_progress=progress);self.save(current)

    def merge_eval_known_prompts(self,plan):
        # Only prompt equality is used for deduplication, never past test scores.
        paths=set();visited=set()
        def visit(source):
            rid=(source or {}).get('run_id')
            if not rid or rid in visited:return
            if len(visited)>=100:raise ValueError('Merge-source lineage exceeds the bounded data check')
            visited.add(rid);prior=self.get(rid);root=self.root/'runs'/rid;prior_plan=prior['plan']
            if prior_plan.get('dataset_path'):paths.add(self.path(prior_plan['dataset_path']))
            paths.update(root.glob('rounds/round-*/train.jsonl'))
            paths.update(p for p in [root/'dev.jsonl',root/'guard.jsonl',root/'sealed/test.jsonl'] if p.exists())
            for parent in [prior_plan.get('edit_source'),prior_plan.get('merge_primary'),prior_plan.get('merge_source'),prior_plan.get('method_plans',{}).get('merge',{}).get('merge_source')]:visit(parent)
            model_paths=[prior_plan.get('model_path'),*(i.get('parent_model') for i in prior.get('campaign',{}).get('rounds',[]))]
            for value in model_paths:
                if not value:continue
                try:relative=str(self.path(value).relative_to(self.root))
                except ValueError:continue
                match=re.match(r'runs/(run-[a-f0-9]{12})(?:/|$)',relative)
                if match:visit({'run_id':match[1]})
        for source in [plan.get('merge_primary'),plan.get('method_plans',{}).get('merge',{}).get('merge_source')]:visit(source)
        known=set()
        for path in sorted(paths):
            if path.suffix!='.jsonl' or any(word in path.name.lower() for word in ['api-key','credential']):raise ValueError('Expected an owned/registered JSONL training record')
            for line in path.read_text().splitlines():
                row=json.loads(line)
                if isinstance(row,dict):
                    if isinstance(row.get('prompt'),str):known.add(row['prompt'])
                    else:
                        for message in row.get('messages',[]):
                            if isinstance(message,dict) and message.get('role')=='user' and isinstance(message.get('content'),str):known.add(message['content'])
                if len(known)>200000:raise ValueError('Known source data exceeds the bounded overlap check')
        return known,len(paths)

    def check_merge_eval_overlap(self,plan,directory):
        known,files=self.merge_eval_known_prompts(plan)
        for path in [directory/'dev.jsonl',directory/'guard.jsonl',directory/'sealed/test.jsonl']:
            if any(json.loads(line)['prompt'] in known for line in path.read_text().splitlines()):raise ValueError('Evaluation prompts overlap known merge-source data; choose a fresh seed')
        return {'known_source_data_files':files,'known_source_prompts':len(known),'no_known_prompt_overlap':True,'scope':'Known owned-source records only; registered external model training data may be unknown.'}
