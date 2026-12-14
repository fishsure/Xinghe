import copy
import json
from pathlib import Path
import tempfile
import unittest
import test_control
from ai4ai.math_policy import build_suite,build_round,choose_strategy,promotion,FAMILIES

def summary(per_family,count=16):
    values=per_family if isinstance(per_family,list) else [per_family]*3
    correct=sum(values)
    return {'count':count*3,'correct':correct,'accuracy':correct/(count*3),'scorer_version':'test-scorer','questions_sha256':f'test-questions-{count}','generation_settings':{'max_new_tokens':256,'do_sample':False,'enable_thinking':False},'by_family':{f:{'count':count,'correct':value,'accuracy':value/count} for f,value in zip(FAMILIES,values)}}

class PolicyTests(unittest.TestCase):
    def test_split_and_cross_round_data_are_disjoint(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);build_suite(root,123)
            groups=[]
            for name in ['dev.jsonl','guard.jsonl','sealed/test.jsonl']:
                values=[json.loads(x) for x in (root/name).read_text().splitlines()];groups.append({v['prompt'] for v in values})
            for number in [1,2,3]:
                m=build_round(root,number,123,'multiplication',1)
                values=[json.loads(x) for x in (root/f'rounds/round-{number}/train.jsonl').read_text().splitlines()]
                self.assertEqual(len(values),192)
                self.assertGreater(m['family_counts']['multiplication'],m['family_counts']['composition'])
                prompts={v['prompt'] for v in values}
                for group in groups:self.assertFalse(prompts&group)
                groups.append(prompts)

    def test_strategy_uses_development_and_rejects_regressions(self):
        dev=summary([8,2,6]);plan=choose_strategy(dev,1,2)
        self.assertEqual(plan['focus'],'multiplication');self.assertEqual(plan['learning_rate'],5e-6)
        best={'development':dev,'guard':summary(6,8)}
        self.assertFalse(promotion(best,summary(10),summary([5,8,8],8))[0])
        self.assertFalse(promotion(best,copy.deepcopy(dev),summary(8,8))[0])
        self.assertTrue(promotion(best,summary(10),summary(6,8))[0])
        with self.assertRaisesRegex(ValueError,'settings'):
            promotion(best,{**summary(10),'generation_settings':{'max_new_tokens':512}},summary(6,8))

class CampaignTests(unittest.TestCase):
    write_config=test_control.ControlTests.write_config
    def setUp(self):
        test_control.ControlTests.setUp(self)
        self.cfg['max_runtime_seconds']=600;self.write_config()
        self.args={'objective':'提升数学能力，持续改进','steps':2,'max_rounds':3,'patience':3}
        self.calls=[];self.parent_models=[];self.fail_round=None;self.cancel_round=None;self.timeout_round=None;self.resource_round=None;self.flat=False;self.test_improves=True;self.ceiling=False
        self.control.stage_process=self.fake_stage

    def fake_stage(self,command,env,rid,log,started,timeout):
        self.calls.append(command)
        current=self.control.get(rid);number=current['campaign']['current_round'];root=self.root/'runs'/rid
        if 'scripts/build_improvement_data.py' in command:
            if 'suite' in command:build_suite(root,current['plan']['seed'])
            else:
                build_round(root,number,current['plan']['seed'],command[command.index('--focus')+1],int(command[command.index('--difficulty')+1]))
        elif 'scripts/prepare_dataset.py' in command:Path(command[-1]).write_bytes(b'test parquet placeholder')
        elif command[0]=='bash':
            self.parent_models.append(env['MODEL_PATH'])
            if number==self.cancel_round:self.control.cancel(rid)
            if number==self.timeout_round:return 130,'timeout'
            if number==self.resource_round:return 130,'resource_limit'
            if number==self.fail_round:return 1,None
            checkpoint=Path(env['OUTPUT_DIR'])/f'global_step_{current["plan"]["steps"]}'/'model_world_size_1_rank_0.pt'
            checkpoint.parent.mkdir(parents=True);checkpoint.write_bytes(b'test checkpoint placeholder')
            log.write(f'step:1 - train/loss:{3-number*.2} - train/lr:1e-5\nstep:2 - train/loss:{2-number*.2}\n'.encode())
        elif 'scripts/export_candidate.py' in command:
            target=Path(command[command.index('--output')+1]);target.mkdir();(target/'config.json').write_text('{}');(target/'model.safetensors').write_bytes(b'test export placeholder')
        elif 'scripts/evaluate_math.py' in command:
            questions=Path(command[command.index('--questions')+1]);output=Path(command[command.index('--output')+1])
            if questions.name=='test.jsonl':value=summary(5 if output.name=='best-test.jsonl' and self.test_improves else 4,8)
            elif questions.name=='guard.jsonl':value=summary([5,6,6] if number==2 and output.name.startswith('candidate') and not self.flat else 6,8)
            else:value=summary(16 if self.ceiling else 4 if not output.name.startswith('candidate') or self.flat else {1:5,2:7,3:8}[number])
            samples=[json.loads(x) for x in questions.read_text().splitlines()]
            output.write_text(''.join(json.dumps({**r,'completion':f'Answer: {r["answer"]}','correct':True,'predicted':r['answer']})+'\n' for r in samples))
            output.with_suffix('.summary.json').write_text(json.dumps(value))
        return 0,None

    def execute(self,args=None):
        run=self.control.start_campaign(args or self.args,'test-campaign');self.control.execute(run);return self.control.get(run['run_id'])

    def test_bounds_idempotency_and_queue_cancel(self):
        for changes in [{'max_rounds':4},{'max_rounds':True},{'patience':4},{'max_runtime_seconds':99999},{'max_runtime_seconds':120},{'devices':'0,1'},{'seed':-1},{'command':'touch bad'}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.control.campaign_plan({**self.args,**changes})
        run=self.control.start_campaign(self.args,'idempotent')
        self.assertEqual(run['run_id'],self.control.start_campaign(self.args,'idempotent')['run_id'])
        with self.assertRaises(ValueError):self.control.start_campaign({**self.args,'steps':1},'idempotent')
        self.control.cancel(run['run_id']);self.control.execute(self.control.get(run['run_id']))
        self.assertEqual(self.calls,[])

    def test_promotions_inherit_export_and_guard_rejection_keeps_parent(self):
        run=self.execute();c=run['campaign']
        self.assertEqual(run['status'],'succeeded')
        self.assertEqual([r['accepted'] for r in c['rounds']],[True,False,True])
        self.assertEqual([r['parent_version'] for r in c['rounds']],['base','r1','r1'])
        self.assertEqual(c['final_best']['version'],'r3')
        self.assertEqual(self.parent_models[1],self.parent_models[2]);self.assertIn('round-1/model',self.parent_models[1])
        self.assertEqual(len(self.control.curves(run['run_id'],1)),2)
        self.assertNotEqual(self.control.curves(run['run_id'],1)[0]['train/loss'],self.control.curves(run['run_id'],3)[0]['train/loss'])
        observed=self.control.workbench(run['run_id'],1)['selected']
        self.assertEqual(observed['observed_round'],1);self.assertEqual(len(observed['trajectories']),96)
        self.assertTrue(all(r['split']=='dev' for r in observed['trajectories']))
        test_positions=[i for i,cmd in enumerate(self.calls) if any('sealed/test.jsonl' in str(x) for x in cmd)]
        last_training=max(i for i,cmd in enumerate(self.calls) if cmd[0]=='bash')
        self.assertTrue(all(i>last_training for i in test_positions))

    def test_patience_stops_and_sealed_test_can_retain_baseline(self):
        self.flat=True;run=self.execute({**self.args,'patience':2})
        self.assertEqual(len(run['campaign']['rounds']),2)
        self.assertEqual(run['campaign']['stop_reason'],'no_improvement')
        self.assertEqual(run['campaign']['final_best']['version'],'base')
        self.assertTrue(run['campaign']['sealed_test_used'])

    def test_failed_round_falls_back_to_best_and_next_round_runs(self):
        self.fail_round=2;run=self.execute();rounds=run['campaign']['rounds']
        self.assertEqual([r['status'] for r in rounds],['succeeded','failed','succeeded'])
        self.assertEqual(rounds[2]['parent_version'],'r1')

    def test_final_test_tie_rolls_back_development_best(self):
        self.test_improves=False;run=self.execute()
        self.assertEqual(run['campaign']['best']['version'],'r3')
        self.assertEqual(run['campaign']['final_best']['version'],'base')
        self.assertEqual(run['evaluation']['decision'],'baseline_retained')

    def test_cancel_stops_future_rounds_and_preserves_best(self):
        self.cancel_round=2;run=self.execute()
        self.assertEqual(run['status'],'cancelled');self.assertEqual(len(run['campaign']['rounds']),2)
        self.assertEqual(run['campaign']['best']['version'],'r1')
        self.assertFalse(run['campaign']['sealed_test_used'])
        self.assertEqual(run['campaign']['rounds'][-1]['status'],'cancelled')

    def test_total_budget_applies_across_rounds_and_recovery_keeps_state(self):
        self.timeout_round=2;run=self.execute()
        self.assertEqual(run['status'],'interrupted');self.assertEqual(run['campaign']['stop_reason'],'time_budget_exhausted')
        self.assertEqual(run['campaign']['best']['version'],'r1');self.assertEqual(len(run['campaign']['rounds']),2)
        run.update(status='running',stage='sft');run['campaign']['rounds'][-1]['status']='running';self.control.save(run)
        self.control.recover();saved=self.control.get(run['run_id'])
        self.assertEqual(saved['status'],'interrupted');self.assertEqual(saved['campaign']['stop_reason'],'service_restarted')
        self.assertEqual(saved['campaign']['best']['version'],'r1');self.assertEqual(saved['campaign']['rounds'][-1]['status'],'interrupted')

    def test_resource_pressure_stops_the_entire_task_without_retrying(self):
        self.resource_round=2;run=self.execute()
        self.assertEqual(run['status'],'interrupted')
        self.assertEqual(run['campaign']['stop_reason'],'resource_limit')
        self.assertEqual(len(run['campaign']['rounds']),2)
        self.assertEqual(run['campaign']['best']['version'],'r1')

    def test_development_ceiling_does_not_train_repeatedly(self):
        self.ceiling=True;run=self.execute()
        self.assertEqual(run['status'],'succeeded')
        self.assertEqual(run['campaign']['rounds'],[])
        self.assertEqual(self.parent_models,[])
        self.assertEqual(run['campaign']['stop_reason'],'development_ceiling')
        self.assertEqual(run['campaign']['final_best']['version'],'base')

if __name__=='__main__':unittest.main()
