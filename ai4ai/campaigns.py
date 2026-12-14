"""Persistent, bounded multi-round arithmetic improvement over owned stages."""
import json
from pathlib import Path
import shutil
import time
import uuid
from .math_policy import choose_strategy,promotion

class CampaignStageError(RuntimeError):
    def __init__(self,stage,code,reason=None):
        self.reason=reason;super().__init__(reason or f'{stage} exited with status {code}')

class CampaignBudgetError(RuntimeError):pass

class Campaigns:
    def campaign_plan(self,args):
        allowed={'objective','model','steps','devices','max_runtime_seconds','max_rounds','patience','seed','methods','teacher','rollouts','max_new_tokens','kl_coef','merge_primary','merge_source','merge_algorithm','merge_alpha','literature_run_id'}
        if set(args)-allowed:raise ValueError('Unknown improvement arguments')
        rounds=args.get('max_rounds',3)
        if type(rounds)is not int or not 1<=rounds<=3:raise ValueError('max_rounds must be an integer from 1 to 3')
        patience=args.get('patience',min(2,rounds))
        if type(patience)is not int or not 1<=patience<=rounds:raise ValueError('patience must be within the round budget')
        seed=args.get('seed',20261119)
        if type(seed)is not int or not 0<=seed<=2**31-1:raise ValueError('seed must be a bounded integer')
        base=self.experiment_plan({k:v for k,v in args.items() if k in {'objective','model','steps','devices','max_runtime_seconds'}})
        if base['max_runtime_seconds']<300:raise ValueError('Improvement tasks require at least a 300-second total budget')
        methods=args.get('methods',['sft'])
        if not isinstance(methods,list) or not methods or any(m not in {'sft','rl','opd','merge'} for m in methods) or len(set(methods))!=len(methods):raise ValueError('methods must be a unique ordered selection of sft, rl, opd, merge')
        literature=None
        if args.get('literature_run_id'):
            literature=self.literature_for_campaign(args['literature_run_id'],methods);methods=literature['method_order']
        if 'opd' not in methods and args.get('teacher'):raise ValueError('teacher requires OPD in methods')
        if 'merge' not in methods and any(k.startswith('merge_') for k in args):raise ValueError('Merge arguments require merge in methods')
        if 'merge' in methods:base=self.merge_primary(args,base)
        method_plans={}
        for method in methods:
            if method=='merge':method_plans[method]=self.merge_options(args,base)
            elif method!='sft':method_plans[method]=self.onpolicy_options({'method':method,**{k:v for k,v in args.items() if k in {'rollouts','max_new_tokens','kl_coef','merge_primary','merge_source','merge_algorithm','merge_alpha'}},**({'teacher':args['teacher']} if method=='opd' and args.get('teacher') else {})},base)
        base.update(methods=methods,method_plans=method_plans,method_selection='Keep a promoted method; otherwise rotate through allowed methods in order')
        base.update(recipe='math-improvement-v1',dataset='generated-improvement-arithmetic',max_rounds=rounds,patience=patience,seed=seed,total_step_budget=0 if methods==['merge'] else rounds*base['steps'],policy='error-driven-math-v1',
                    phases=['planning','collecting_data','baseline_eval','diagnosing','preparing_data','sft','loading_models','rolling_out','teacher_scoring','rl','opd','validating_models','merging','exporting','candidate_eval','comparing','final_eval','completed'],
                    data_generation={'script':'scripts/build_improvement_data.py','training_rows_per_round':0 if methods==['merge'] else 192,'development_rows':48,'guard_rows':24,'sealed_test_rows':24},evaluation_settings={'max_new_tokens':256,'do_sample':False,'enable_thinking':False},
                    stop_conditions=['round and total wall-clock/step budgets','consecutive non-promotions','development ceiling','cancel or resource pressure','sealed-test gate before final model adoption'],
                    warning='Bounded rule-based arithmetic search. Development scores guide adaptation; sealed-test scores are used only at finalization. No guaranteed or broad capability improvement, no self-modifying planner.')
        if literature:
            base['literature']=literature;base['policy']='literature-assisted-error-driven-v1';base['method_selection']='Prioritize cited research advice within authorized methods; keep local promotions, rotate after non-promotion'
            base['phases'].insert(1,'reviewing_literature')
        return base

    def start_campaign(self,args,idem):
        from .control import atomic_json,utc
        with self.lock:
            if not idem or len(idem)>256:raise ValueError('Idempotency-Key required')
            with self.db() as db:previous=db.execute('SELECT body FROM runs WHERE idem=?',(idem,)).fetchone()
            if previous:
                old=json.loads(previous[0])
                if old.get('kind')!='campaign' or old['request']!=args:raise ValueError('Idempotency-Key already belongs to another request')
                return old
            plan=self.campaign_plan(args);rid='run-'+uuid.uuid4().hex[:12]
            directory=self.root/'runs'/rid;directory.mkdir(mode=0o700)
            campaign={'current_round':0,'max_rounds':plan['max_rounds'],'patience':plan['patience'],'rounds':[],'best':None,'final_best':None,'stalls':0,'stop_reason':None,'policy':plan['policy'],'sealed_test_started':False,'sealed_test_used':False}
            run={'run_id':rid,'kind':'campaign','objective':plan['objective'],'request':args,'plan':plan,'campaign':campaign,'status':'queued','stage':'queued','created_at':utc(),'updated_at':utc(),'cancel_requested':False,'exit_code':None,'metrics':[],'log_path':f'runs/{rid}/training.log','output_path':f'runs/{rid}/rounds'}
            atomic_json(directory/'plan.json',plan);atomic_json(directory/'campaign.json',campaign)
            with self.db() as db:db.execute('INSERT INTO runs VALUES (?,?,?)',(rid,idem,json.dumps(run)))
            self.event(rid,'status',{'status':'queued','stage':'queued','message':f'多轮改进任务已排队，最多 {plan["max_rounds"]} 轮；独立测试只用于最终检查。'})
            return run

    def campaign_curves(self,run,round_number=None):
        from .control import parse_metrics
        number=round_number or run['campaign']['current_round']
        if not number:return []
        p=self.root/'runs'/run['run_id']/'rounds'/f'round-{number}'/'training.log'
        if not p.exists():return []
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-4*1024*1024));points=parse_metrics(f.read().decode('utf-8',errors='replace'))
        indexed={}
        for point in points:
            step=point.get('step',point.get('global_step'))
            if step is not None:indexed.setdefault(step,{}).update(point)
        return [{'step':step,'round':number,**point} for step,point in sorted(indexed.items())]

    def campaign_summary(self,run_id):
        run=self.get(run_id)
        if run.get('kind')!='campaign':raise ValueError('This run is not a multi-round task')
        return {**{k:run.get(k) for k in ['run_id','kind','objective','status','stage','error','exit_code','evaluation','campaign']},'metrics':self.curves(run_id)[-10:],'events':self.events(run_id)[-12:]}

    def execute_campaign(self,run):
        from .control import atomic_json,utc,redact
        rid=run['run_id'];directory=self.root/'runs'/rid;plan=run['plan'];campaign=run['campaign'];started=time.monotonic()
        if self.get(rid)['status'] in {'cancelled','interrupted','succeeded','failed'}:return

        def check():
            current=self.get(rid)
            if current['cancel_requested']:raise InterruptedError('cancelled')
            if self.shutdown.is_set():raise InterruptedError('interrupted')
            if time.monotonic()-started>=plan['max_runtime_seconds']:raise CampaignBudgetError('Total improvement time budget exhausted')
            return current

        def publish(stage=None):
            with self.lock:
                current=check()
                current.update(status='running',campaign=campaign,started_at=current.get('started_at',utc()))
                if stage:current['stage']=stage
                self.save(current);atomic_json(directory/'campaign.json',campaign)
                return current

        def stage(name,command,env,target):
            publish(name)
            event={'event':'stage','stage':name,'round':campaign['current_round'],'at':utc(),'log_path':str((target/'training.log').relative_to(self.root))}
            with (directory/'training.log').open('ab',buffering=0) as rootlog:rootlog.write((json.dumps(event)+'\n').encode())
            with (target/'training.log').open('ab',buffering=0) as log:
                if target!=directory:log.write((json.dumps(event)+'\n').encode())
                code,reason=self.stage_process(command,env,rid,log,started,plan['max_runtime_seconds'])
            if reason=='timeout':raise CampaignBudgetError('Total improvement time budget exhausted')
            if reason in {'cancelled','interrupted'}:raise InterruptedError(reason)
            if code or reason:raise CampaignStageError(name,code,reason)
            check()

        def load_summary(path):return json.loads(path.with_suffix('.summary.json').read_text())
        def evaluation(model,questions,output,env,target,phase,variant):
            command=[str(python),'scripts/evaluate_math.py','--model',str(self.path(model)),'--questions',str(questions),'--output',str(output),'--variant',variant,'--max-new-tokens',str(plan['evaluation_settings']['max_new_tokens'])]
            stage(phase,command,env,target);return load_summary(output)

        try:
            fresh=self.recheck_plan(self.campaign_plan,run['request'],rid)
            if fresh!=plan:raise ValueError('Improvement configuration changed while queued')
            env,python=self.training_env(plan,directory)
            publish('planning')
            if plan.get('literature'):
                publish('reviewing_literature')
                advice=self.literature_for_campaign(plan['literature']['run_id'],plan['methods'])
                if advice!=plan['literature']:raise ValueError('Literature decision changed before execution')
                campaign['literature']=advice;atomic_json(directory/'literature.json',advice)
                self.event(rid,'literature_adopted',{'stage':'reviewing_literature','research_run_id':advice['run_id'],'method_order':advice['method_order'],'message':advice['summary']})
            suite_command=[str(python),'scripts/build_improvement_data.py','suite',str(directory),'--seed',str(plan['seed'])]
            if 'merge' in plan['methods']:
                known,_files=self.merge_eval_known_prompts(plan);excluded=directory/'excluded-source-prompts.json';atomic_json(excluded,sorted(known));suite_command.extend(['--exclude',str(excluded)])
            stage('collecting_data',suite_command,env,directory)
            if 'merge' in plan['methods']:campaign['merge_data_check']=self.check_merge_eval_overlap(plan,directory)
            development=evaluation(plan['model_path'],directory/'dev.jsonl',directory/'baseline.jsonl',env,directory,'baseline_eval','baseline')
            guard=evaluation(plan['model_path'],directory/'guard.jsonl',directory/'baseline-guard.jsonl',env,directory,'baseline_eval','baseline')
            original={'version':'base','model_path':plan['model_path'],'development':development,'guard':guard,'development_path':str((directory/'baseline.jsonl').relative_to(self.root))}
            best=original;campaign.update(baseline=original,best=best,final_best=original)
            publish()
            if development['correct']==development['count']:campaign['stop_reason']='development_ceiling'
            for number in range(1,plan['max_rounds']+1):
                check()
                if campaign['stop_reason']:break
                # Leave a bounded opportunity for the final sealed evaluation.
                if plan['max_runtime_seconds']-(time.monotonic()-started)<90:
                    campaign['stop_reason']='reserved_final_evaluation_budget';break
                if self.recheck_plan(self.campaign_plan,run['request'],rid)!=plan:raise ValueError('Configuration changed between rounds')  # Includes resource readiness.
                campaign['current_round']=number
                target=directory/'rounds'/f'round-{number}';target.mkdir(parents=True)
                previous=campaign['rounds'][-1] if campaign['rounds'] else None
                method=plan['methods'][0] if previous is None else previous['strategy']['method'] if previous['accepted'] else plan['methods'][(plan['methods'].index(previous['strategy']['method'])+1)%len(plan['methods'])]
                strategy=choose_strategy(best['development'],campaign['stalls'],number,method)
                if method=='merge':
                    rejected=sum(1 for r in campaign['rounds'] if r['strategy']['method']=='merge' and not r['accepted'])
                    option=plan['method_plans']['merge'];strategy.update(merge_algorithm=option['merge_algorithm'],merge_source=option['merge_source'],merge_alpha=option['merge_alpha']/(2**rejected))
                    strategy['reason']=f"融合当前最佳版本与 {option['merge_source']['id']}；方法 {option['merge_algorithm']}，来源权重 {strategy['merge_alpha']:g}。未晋升的融合尝试会减半来源权重。"
                if plan.get('literature'):
                    advice=plan['literature'];recommendation=next((r for r in advice['recommendations'] if r['method']==method),None)
                    strategy['literature']={'run_id':advice['run_id'],'decision_sha256':advice['decision_sha256'],'recommendation':recommendation,'role':'Method priority advice; local evaluation determines promotion' if recommendation else 'Authorized fallback; not covered by a cited recommendation'}
                    strategy['policy']='literature-assisted-error-driven-v1'
                    strategy['reason']=(('文献建议：'+recommendation['reason']+'；适配：'+recommendation['local_adaptation']+'。') if recommendation else '文献未覆盖此方法，按授权备选顺序尝试。')+'本地反馈：'+strategy['reason']
                item={'number':number,'version':f'r{number}','parent_version':best['version'],'parent_model':best['model_path'],'parent_development_path':best['development_path'],'strategy':strategy,'status':'running','started_at':utc(),'accepted':False,'metrics':[]}
                campaign['rounds'].append(item);round_started=time.monotonic()
                atomic_json(target/'plan.json',item);publish('diagnosing')
                self.event(rid,'strategy',{'round':number,'stage':'diagnosing','status':'running','message':strategy['reason']})
                round_env,_=self.training_env({**plan,'model_path':best['model_path']},target)
                round_env['LEARNING_RATE']=str(strategy['learning_rate'])
                try:
                    if method!='merge':stage('preparing_data',[str(python),'scripts/build_improvement_data.py','round',str(directory),'--seed',str(plan['seed']),'--round',str(number),'--focus',strategy['focus'],'--difficulty',str(strategy['difficulty'])],round_env,target)
                    exported=target/'model'
                    if method=='sft':
                        stage('preparing_data',[str(python),'scripts/prepare_dataset.py',str(target/'train.jsonl'),str(target/'train.parquet')],round_env,target)
                        stage('sft',['bash','engines/verl_sft.sh'],round_env,target)
                        checkpoint=target/'checkpoints'/f'global_step_{plan["steps"]}'/'model_world_size_1_rank_0.pt'
                        if not checkpoint.is_file():raise RuntimeError('Single-rank candidate checkpoint is missing')
                        stage('exporting',[str(python),'scripts/export_candidate.py','--model',str(self.path(best['model_path'])),'--checkpoint',str(checkpoint),'--output',str(exported)],round_env,target)
                    elif method=='merge':
                        worker=self.merge_worker_plan(plan['method_plans']['merge'],target,best['model_path'],strategy['merge_alpha'])
                        merge_env=dict(round_env);merge_env.pop('ASCEND_RT_VISIBLE_DEVICES',None)
                        stage('merging',[str(python),'engines/merge_models.py','--plan',str(worker)],merge_env,target)
                        item['merge_result']=self.merge_report(target)
                    else:
                        worker=self.onpolicy_worker_plan({**plan,**plan['method_plans'][method]},target,best['model_path'],target/'train.jsonl',strategy['learning_rate'],plan['seed']+number)
                        stage('loading_models',[str(python),'engines/onpolicy_train.py','--plan',str(worker)],round_env,target)
                        report=json.loads((target/'onpolicy-result.json').read_text())
                        if report['optimizer_steps']!=plan['steps'] or not report['parameter_delta_l2']>0:raise RuntimeError('No verified policy update')
                        item['onpolicy_result']=report
                    if not (exported/'config.json').is_file() or not any(exported.glob('*.safetensors')):raise RuntimeError('Reusable candidate model export is missing')
                    model_path=str(exported.relative_to(self.root))
                    candidate_dev=evaluation(model_path,directory/'dev.jsonl',target/'candidate-dev.jsonl',round_env,target,'candidate_eval','candidate')
                    candidate_guard=evaluation(model_path,directory/'guard.jsonl',target/'candidate-guard.jsonl',round_env,target,'candidate_eval','candidate')
                    publish('comparing')
                    accepted,reason=promotion(best,candidate_dev,candidate_guard)
                    item.update(status='succeeded',accepted=accepted,decision_reason=reason,development=candidate_dev,guard=candidate_guard,model_path=model_path)
                    item['metrics']=self.campaign_curves(self.get(rid),number)
                    if method!='merge' and not any('train/loss' in point for point in item['metrics']):raise RuntimeError('No real optimizer loss was observed')
                    if accepted:
                        best={'version':item['version'],'model_path':model_path,'development':candidate_dev,'guard':candidate_guard,'development_path':str((target/'candidate-dev.jsonl').relative_to(self.root))}
                        campaign['stalls']=0
                    else:campaign['stalls']+=1
                except (InterruptedError,CampaignBudgetError):raise
                except Exception as error:
                    if isinstance(error,CampaignStageError) and error.reason=='resource_limit':raise
                    item.update(status='failed',accepted=False,error=redact(str(error)),decision_reason='本轮失败，保留已有最佳版本')
                    item['metrics']=self.campaign_curves(self.get(rid),number);campaign['stalls']+=1
                item.update(finished_at=utc(),runtime_seconds=round(time.monotonic()-round_started,2),best_after=best['version'])
                campaign['best']=best
                atomic_json(target/'result.json',item);publish()
                self.event(rid,'round_finished',{'round':number,'stage':'comparing','status':item['status'],'message':item['decision_reason'],'accepted':item['accepted'],'best_version':best['version']})
                if campaign['stalls']>=plan['patience']:campaign['stop_reason']='no_improvement'
                elif best['development']['correct']==best['development']['count']:campaign['stop_reason']='development_ceiling'
            campaign['stop_reason']=campaign['stop_reason'] or 'max_rounds'
            campaign['sealed_test_started']=True
            publish('final_eval')
            # Test feedback is never followed by another strategy round.
            baseline_test=evaluation(original['model_path'],directory/'sealed/test.jsonl',directory/'baseline-test.jsonl',env,directory,'final_eval','baseline')
            if best['version']=='base':
                shutil.copy2(directory/'baseline-test.jsonl',directory/'best-test.jsonl');best_test={**baseline_test,'model_variant':'best'}
                atomic_json(directory/'best-test.summary.json',best_test)
            else:best_test=evaluation(best['model_path'],directory/'sealed/test.jsonl',directory/'best-test.jsonl',env,directory,'final_eval','best')
            campaign['sealed_test_used']=True
            comparable=all(best_test.get(k)==baseline_test.get(k) for k in ['count','scorer_version','questions_sha256','generation_settings'])
            if not comparable:raise ValueError('Final evaluation settings changed; refusing final adoption')
            confirmed=best['version']!='base' and best_test['correct']>baseline_test['correct']
            campaign['final_best']=best if confirmed else original
            campaign['final_decision']='candidate_confirmed_on_sealed_test' if confirmed else 'baseline_retained'
            report={'baseline':baseline_test,'candidate':best_test,'accuracy_delta':best_test['accuracy']-baseline_test['accuracy'],'decision':campaign['final_decision'],'best_model':campaign['final_best']['model_path'],'search_best_version':best['version'],'final_best_version':campaign['final_best']['version'],'generation_settings_matched':True,'scorer_version':baseline_test['scorer_version'],'claim':'Small sealed procedural arithmetic test only; no broad capability or significance claim.','stop_reason':campaign['stop_reason']}
            atomic_json(directory/'evaluation.json',report)
            with self.lock:
                current=check();current.update(status='succeeded',stage='completed',campaign=campaign,evaluation=report,exit_code=0,finished_at=utc(),metrics=self.campaign_curves(current))
                self.save(current);atomic_json(directory/'campaign.json',campaign);atomic_json(directory/'result.json',current)
        except Exception as error:
            current=self.get(rid)
            if current['cancel_requested'] or isinstance(error,InterruptedError) and str(error)=='cancelled':status,reason='cancelled','user_cancelled'
            elif isinstance(error,InterruptedError):status,reason='interrupted','service_stopped'
            elif isinstance(error,CampaignBudgetError):status,reason='interrupted','time_budget_exhausted'
            elif isinstance(error,CampaignStageError) and error.reason=='resource_limit':status,reason='interrupted','resource_limit'
            else:status,reason='failed','execution_failed'
            campaign['stop_reason']=reason
            if campaign['rounds'] and campaign['rounds'][-1]['status']=='running':
                campaign['rounds'][-1].update(status=status,finished_at=utc(),error=redact(str(error)))
            current.update(status=status,stage=status,campaign=campaign,error=None if status=='cancelled' else redact(str(error)),finished_at=utc(),metrics=self.campaign_curves(current))
            self.save(current);atomic_json(directory/'campaign.json',campaign);atomic_json(directory/'result.json',current)
