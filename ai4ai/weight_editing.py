"""Owned direct-weight programs, source inspection and paired pilot evaluation."""
import json,time,math
from .edit_spec import indices,read_columns,validate_ops,TARGET
from .merge_inspection import inventory,require_compatible,available_memory_bytes
from .math_policy import rows,write_rows,FAMILIES


def compare_edit_outputs(baseline,candidate):
    if len(baseline)!=len(candidate) or not baseline:raise ValueError('Missing paired evaluation outputs')
    for a,b in zip(baseline,candidate):
        if any(a.get(k)!=b.get(k) for k in ['sample_id','prompt','answer','split','decoding','scorer_version']):raise ValueError('Evaluation pairs or settings differ')
    def score(values,split):
        chosen=[r for r in values if r['split']==split]
        if not chosen:raise ValueError('Missing evaluation split')
        return {'count':len(chosen),'correct':sum(r['correct'] for r in chosen),'accuracy':sum(r['correct'] for r in chosen)/len(chosen),
                'by_family':{f:sum(r['correct'] for r in chosen if r['family']==f) for f in FAMILIES}}
    dev_a,dev_b=score(baseline,'edit-dev'),score(candidate,'edit-dev');guard_a,guard_b=score(baseline,'edit-guard'),score(candidate,'edit-guard')
    accepted=dev_b['correct']>dev_a['correct'] and all(guard_b['by_family'][f]>=guard_a['by_family'][f] for f in FAMILIES)
    return {'accepted':accepted,'development':{'baseline':dev_a,'candidate':dev_b},'guard':{'baseline':guard_a,'candidate':guard_b},'decision':'candidate_better_on_pilot' if accepted else 'baseline_retained',
            'truncated':{'baseline':sum(r['hit_token_limit'] for r in baseline),'candidate':sum(r['hit_token_limit'] for r in candidate),'count':len(baseline)}}

class WeightEditing:
    def edit_summary(self,run_id):
        run=self.get(run_id)
        if run.get('kind')!='edit':raise ValueError('Not a direct weight-edit task')
        root=self.root/'runs'/run_id
        def read(name):
            try:return json.loads((root/name).read_text())
            except (OSError,ValueError):return None
        examples={}
        for phase in ['baseline','candidate']:
            path=root/f'{phase}.jsonl'
            if not path.exists():continue
            for line in path.read_text().splitlines()[:12]:
                try:row=json.loads(line)
                except ValueError:continue
                pair=examples.setdefault(row['sample_id'],{k:row.get(k) for k in ['sample_id','prompt','answer','split','family']})
                pair[phase]={k:row.get(k) for k in ['completion','predicted','correct','hit_token_limit','generated_tokens','decoding']}
        return {**{k:run.get(k) for k in ['run_id','status','stage','error','objective']},'edit_result':read('edit-result.json'),'evaluation':read('evaluation.json'),'examples':list(examples.values()),'scope':'Pilot results are feedback for further explicit edits, not independent general-capability evidence.'}

    def edit_target_options(self):
        result={}
        for model in self.config()['models']:
            try:
                view=self.inspect_weights({'source':'model:'+model})
                result[model]=[{'tensor':k,**v} for k,v in view['targets'].items()]
            except (ValueError,OSError,KeyError):continue
        return result

    def inspect_weights(self,args):
        if set(args)-{'source','tensor','columns','rows'}:raise ValueError('Unknown weight-inspection arguments')
        source=self.merge_source(args.get('source'));signature,tensors=inventory(self.path(source['path']))
        targets={name:{'shape':v['shape'],'dtype':v['dtype']} for name,v in tensors.items() if TARGET.fullmatch(name)}
        if signature['parameters']>2_000_000_000:raise ValueError('Weight editing currently supports Qwen3 up to 2B')
        name=args.get('tensor');result={'source':source['id'],'model':source['model'],'parameters':signature['parameters'],'targets':targets,'operators':['scale_columns','project_out','set_values'],'forward_passes':0}
        if name is not None:
            if name not in targets:raise ValueError('Choose an editable tensor from targets')
            entry=tensors[name];columns=indices(args.get('columns',list(range(min(8,entry['shape'][1])))),entry['shape'][1]);sample_rows=indices(args.get('rows',list(range(min(8,entry['shape'][0])))),entry['shape'][0],16)
            result.update(tensor=name,**read_columns(self.path(source['path']),entry,name,columns,sample_rows))
        return result

    def edit_plan(self,args):
        allowed={'method','objective','model','edit_source','edit_ops','max_relative_delta','devices','seed','max_new_tokens'}
        if set(args)-allowed:raise ValueError('Weight editing accepts source, explicit operations, objective and pilot evaluation settings; no optimizer/dataset/steps')
        objective=args.get('objective')
        if not isinstance(objective,str) or not 1<=len(objective.strip())<=2000:raise ValueError('Provide an edit objective of 1..2000 characters')
        model=args.get('model') or next(iter(self.config()['models']))
        source=self.merge_source(args.get('edit_source','model:'+model))
        base=self.plan({'model':model,'steps':1,'devices':args.get('devices','0')})
        if ',' in base['devices']:raise ValueError('The editing pilot evaluation requires one NPU')
        signature,tensors=inventory(self.path(source['path']));registered,_=inventory(self.path(base['model_path']));require_compatible(signature,registered)
        ops,touched=validate_ops(args.get('edit_ops'),tensors,signature['parameters'])
        limit=args.get('max_relative_delta',.05)
        if type(limit)not in {float,int} or not math.isfinite(limit) or not 0<limit<=.1:raise ValueError('max_relative_delta must be finite in (0,0.1] for each edited tensor')
        seed=args.get('seed',20261124);tokens=args.get('max_new_tokens',96)
        if type(seed)is not int or not 0<=seed<=2**31-1:raise ValueError('Invalid pilot seed')
        if type(tokens)is not int or not 32<=tokens<=256:raise ValueError('Pilot max_new_tokens must be 32..256')
        memory=signature['largest_tensor_elements']*12+1024**3;available=available_memory_bytes()
        if available is not None and memory>available:raise ValueError('Insufficient host RAM for verified weight editing')
        resource=self.resource_reader();chip=next(c for c in resource['chips'] if c['id']==int(base['devices']));estimated=signature['parameters']*2/1024**2+8192
        if not chip.get('hbm_total_mb') or estimated>chip['hbm_total_mb']-chip['hbm_used_mb']-2048:raise ValueError('Insufficient NPU memory for paired edit evaluation')
        if resource['free_disk_gb']*1024**3<signature['parameters']*4+self.config()['min_free_disk_gb']*1024**3:raise ValueError('Insufficient disk for independent edit export and reserve')
        return {k:v for k,v in {**base,'method':'edit','engine':'engines/edit_weights.py','objective':objective.strip(),'model_path':source['path'],'edit_source':source,'source_signature':signature,'edit_ops':ops,'max_relative_delta':float(limit),'seed':seed,'max_new_tokens':tokens,'steps':0,'optimizer_steps':0,'dataset':'generated-edit-pilot','touched_elements_upper_bound':touched,'backend':'cpu-edit-and-single-npu-evaluation','data_generation':{'train_rows':0,'development_rows':6,'guard_rows':6,'heldout_rows':12},'phases':['inspecting_weights','collecting_data','baseline_eval','editing_weights','exporting','candidate_eval','comparing','completed'],'warning':'Experimental explicit weight programming, no gradients or optimizer. Qwen3 only; not a reproduction of the Qwen3.5 MIT result. Twelve-question arithmetic pilot cannot establish general capability improvement.'}.items() if k not in {'dataset_path','dataset_sha256'}}

    def edit_worker_plan(self,plan,target):
        from .control import atomic_json
        value={k:plan[k] for k in ['model_path','edit_source','source_signature','edit_ops','max_relative_delta']};value['output_path']=str(target.resolve().relative_to(self.root));path=target/'edit-plan.json';atomic_json(path,value);return path

    def execute_edit(self,run):
        from .control import atomic_json,utc,redact
        rid=run['run_id'];directory=self.root/'runs'/rid;started=time.monotonic()
        try:
            if self.get(rid)['status'] in {'cancelled','succeeded','failed','interrupted'}:return
            plan=self.recheck_plan(self.edit_plan,run['request'],rid)
            if plan!=run['plan']:raise ValueError('Weight-edit source/configuration changed while queued')
            env,python=self.training_env(plan,directory);env['ASCEND_RT_VISIBLE_DEVICES']=plan['devices']
            def publish(name):
                with self.lock:
                    current=self.get(rid)
                    if current['cancel_requested'] or self.shutdown.is_set():raise InterruptedError('cancelled' if current['cancel_requested'] else 'interrupted')
                    current.update(status='running',stage=name,started_at=current.get('started_at') or utc());self.save(current)
            def stage(name,command,log,cpu=False):
                publish(name);child_env=dict(env)
                if cpu:child_env.pop('ASCEND_RT_VISIBLE_DEVICES',None)
                code,reason=self.stage_process(command,child_env,rid,log,started,plan['max_runtime_seconds'])
                if reason or code:
                    if self.get(rid)['cancel_requested']:raise InterruptedError('cancelled')
                    if reason=='interrupted':raise InterruptedError('interrupted')
                    error=directory/'edit-error.json'
                    raise RuntimeError(reason or (json.loads(error.read_text())['error'] if cpu and error.exists() else f'{name} exited with status {code}'))
            publish('inspecting_weights')
            # The edit program is fixed before creating either evaluation split.
            excluded,_=self.merge_eval_known_prompts({'merge_primary':plan['edit_source']})
            dev=rows(plan['seed']+11,6,1,'edit-dev',excluded);guard=rows(plan['seed']+23,6,1,'edit-guard',excluded|{r['prompt'] for r in dev})
            publish('collecting_data');write_rows(directory/'dev.jsonl',dev);write_rows(directory/'guard.jsonl',guard);write_rows(directory/'math-heldout.jsonl',dev+guard)
            atomic_json(directory/'dataset-manifest.json',{'source':'AI4AI verified arithmetic edit pilot','train_rows':0,'development_rows':6,'guard_rows':6,'heldout_rows':12,'seed':plan['seed'],'known_source_excluded_prompts':len(excluded),'disjoint_prompts':True,'scope':'No training; twelve generated checks, not MATH-500 or a general benchmark'})
            worker=self.edit_worker_plan(plan,directory)
            with (directory/'training.log').open('ab',buffering=0) as log:
                def evaluate(variant,model):
                    stage('baseline_eval' if variant=='baseline' else 'candidate_eval',[str(python),'scripts/evaluate_math.py','--model',str(self.path(model)),'--questions',str(directory/'math-heldout.jsonl'),'--output',str(directory/f'{variant}.jsonl'),'--variant',variant,'--max-new-tokens',str(plan['max_new_tokens'])],log)
                evaluate('baseline',plan['model_path'])
                stage('editing_weights',[str(python),'engines/edit_weights.py','--plan',str(worker)],log,cpu=True)
                report=json.loads((directory/'edit-result.json').read_text())
                if not report.get('unselected_weights_unchanged_verified') or not report.get('sources_read_only_verified') or report['optimizer_steps']!=0 or report['changed_elements']<=0:raise ValueError('Weight edit verification failed')
                with self.lock:
                    current=self.get(rid);current.update(edit_result=report);self.save(current)
                evaluate('candidate',f'runs/{rid}/model')
            publish('comparing')
            values={p:[json.loads(l) for l in (directory/f'{p}.jsonl').read_text().splitlines()] for p in ['baseline','candidate']}
            if any(len(v)!=12 for v in values.values()):raise ValueError('Expected twelve complete paired evaluation outputs')
            comparison=compare_edit_outputs(values['baseline'],values['candidate'])
            summaries={p:json.loads((directory/f'{p}.summary.json').read_text()) for p in ['baseline','candidate']}
            if any(summaries['baseline'].get(k)!=summaries['candidate'].get(k) for k in ['count','questions_sha256','scorer_version','generation_settings']):raise ValueError('Pilot evaluation settings differ')
            evaluation={**comparison,**summaries,'accuracy_delta':summaries['candidate']['accuracy']-summaries['baseline']['accuracy'],'best_model':f'runs/{rid}/model' if comparison['accepted'] else plan['model_path'],'generation_settings_matched':True,'scorer_version':summaries['baseline']['scorer_version'],'claim':'Small arithmetic pilot only; no broad capability claim.','stop_reason':'One explicit weight program evaluated; no automatic further edits.'}
            atomic_json(directory/'evaluation.json',evaluation)
            with self.lock:
                current=self.get(rid)
                if current['cancel_requested']:raise InterruptedError('cancelled')
                current.update(status='succeeded',stage='completed',exit_code=0,finished_at=utc(),edit_result=report,evaluation=evaluation,metrics=self.curves(rid));self.save(current);atomic_json(directory/'result.json',current)
        except Exception as error:
            with self.lock:
                current=self.get(rid);status='cancelled' if current['cancel_requested'] else 'interrupted' if self.shutdown.is_set() or isinstance(error,InterruptedError) else 'failed'
                current.update(status=status,stage=status,error=None if status=='cancelled' else redact(str(error)),finished_at=utc());self.save(current)

    def observe_edit_phase(self,run):
        if run.get('kind')!='edit' or run['status']!='running' or run['stage'] not in {'editing_weights','exporting'}:return
        try:progress=json.loads((self.root/'runs'/run['run_id']/'edit-progress.json').read_text())
        except (OSError,ValueError):return
        if progress.get('phase') not in {'editing_weights','exporting'}:return
        with self.lock:
            current=self.get(run['run_id'])
            if current['status']=='running' and current['stage'] in {'editing_weights','exporting'}:current.update(stage=progress['phase'],edit_progress=progress);self.save(current)
