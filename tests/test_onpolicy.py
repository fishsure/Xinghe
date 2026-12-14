import copy
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import test_control
import test_campaigns
from ai4ai.model_inspection import inspect_model,compatible
from ai4ai.onpolicy_math import exact_reward,grpo_advantages
from ai4ai.control import parse_metrics


def model(root,name='model',vocab=None):
    target=root/name;target.mkdir(exist_ok=True)
    (target/'config.json').write_text(json.dumps({'model_type':'qwen3','vocab_size':4,'eos_token_id':3}))
    (target/'tokenizer.json').write_text(json.dumps({'model':{'vocab':vocab or {'x':0,'y':1}},'added_tokens':[]}))
    header=json.dumps({'weight':{'shape':[4,4],'dtype':'F32','data_offsets':[0,64]}}).encode()
    (target/'model.safetensors').write_bytes(struct.pack('<Q',len(header))+header+b'\0'*64)

class OnPolicyTests(unittest.TestCase):
    write_config=test_control.ControlTests.write_config
    def setUp(self):
        test_control.ControlTests.setUp(self)
        model(self.root);model(self.root,'teacher')
        self.cfg.update(max_runtime_seconds=600,max_steps=100,teachers={'teacher':{'path':'teacher'}})
        self.cfg['datasets']['math-onpolicy-demo']={'path':'integer.jsonl'}
        (self.root/'integer.jsonl').write_text(json.dumps({'prompt':'Calculate 7 * 8. Answer:','answer':56})+'\n')
        self.resources['chips'][0]['hbm_total_mb']=65536;self.write_config()

    def test_registered_methods_and_data_schema(self):
        for method in ['rl','opd']:
            plan=self.control.plan({'method':method,'steps':2})
            self.assertEqual(plan['dataset'],'math-onpolicy-demo');self.assertEqual(plan['data_rows'],1)
            if method=='opd':self.assertEqual(plan['teacher'],'teacher')
        with self.assertRaisesRegex(ValueError,'integer answer'):self.control.plan({'method':'rl','dataset':'math-demo'})
        for args in [{'method':'unknown'},{'method':'rl','steps':21},{'method':'rl','rollouts':True},{'method':'rl','max_new_tokens':1000},{'method':'rl','learning_rate':float('nan')},{'method':'rl','teacher':'teacher'},{'method':'opd','teacher':'missing'},{'method':'rl','kl_coef':-1}]:
            with self.subTest(args=args),self.assertRaises(ValueError):self.control.plan(args)

    def test_token_compatibility_memory_and_quantized_rejection(self):
        student=inspect_model(self.root/'model');self.assertTrue(compatible(student,inspect_model(self.root/'teacher')))
        model(self.root,'teacher',{'x':1,'y':0})
        with self.assertRaisesRegex(ValueError,'token IDs'):self.control.plan({'method':'opd'})
        self.resources['chips'][0]['hbm_total_mb']=10000
        with self.assertRaisesRegex(ValueError,'memory'):self.control.plan({'method':'rl'})
        config=json.loads((self.root/'model/config.json').read_text());config['quantization_config']={"type":"int4"};(self.root/'model/config.json').write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError,'unquantized'):self.control.plan({'method':'rl'})

    def test_queue_cancel_worker_hash_and_rollout_fold(self):
        run=self.control.start({'method':'rl'},'rl');self.assertEqual(run['kind'],'onpolicy')
        target=self.root/'runs'/run['run_id'];plan=self.control.onpolicy_worker_plan(run['plan'],target,'model',self.root/'integer.jsonl')
        self.assertEqual(json.loads(plan.read_text())['dataset_sha256'],run['plan']['dataset_sha256'])
        (target/'onpolicy-rollouts.jsonl').write_text('\n'.join(json.dumps(v) for v in [{'event':'rollout','trace_id':'a','completion':'Answer: 56','reward':1},{'event':'scoring','trace_id':'a','advantage':.5,'used_for_update':None},{'event':'update','trace_id':'a','used_for_update':True,'optimizer_step':1}])+'\n{partial')
        self.assertEqual(self.control.onpolicy_rollouts(run)[0]['advantage'],.5)
        self.assertTrue(self.control.onpolicy_rollouts(run)[0]['used_for_update'])
        self.control.cancel(run['run_id']);self.control.execute(self.control.get(run['run_id']));self.assertIsNone(self.control.active_process)

    def test_telemetry_does_not_overwrite_evaluation_or_parse_scalar(self):
        run=self.control.start({'method':'opd'},'opd');run.update(status='running',stage='opd');self.control.save(run)
        path=self.root/run['log_path'];path.write_text('123\n'+json.dumps({'event':'onpolicy_phase','phase':'teacher_scoring','step':1})+'\n')
        self.control.observe_onpolicy_phase(run);self.assertEqual(self.control.get(run['run_id'])['stage'],'teacher_scoring')
        run=self.control.get(run['run_id']);run['stage']='candidate_eval';self.control.save(run);self.control.observe_onpolicy_phase(run)
        self.assertEqual(self.control.get(run['run_id'])['stage'],'candidate_eval')

    def test_recheck_retries_only_busy_snapshots_and_respects_cancellation(self):
        from unittest.mock import Mock
        run=self.control.start({'method':'rl'},'retry')
        planner=Mock(side_effect=[ValueError('Device 0 appears busy; choose free devices'),{'ready':True}])
        with patch.object(self.control.shutdown,'wait') as wait:
            self.assertEqual(self.control.recheck_plan(planner,{},run['run_id']),{'ready':True});wait.assert_called_once_with(1)
        planner=Mock(side_effect=ValueError('Invalid tokenizer'))
        with self.assertRaisesRegex(ValueError,'tokenizer'):self.control.recheck_plan(planner,{},run['run_id'])
        self.assertEqual(planner.call_count,1)
        self.control.cancel(run['run_id'])
        with self.assertRaises(InterruptedError):self.control.recheck_plan(planner,{},run['run_id'])

    def test_grpo_and_exact_rewards(self):
        values,std=grpo_advantages([0,1,1,0]);self.assertAlmostEqual(sum(values),0);self.assertAlmostEqual(std,(1/3)**.5)
        self.assertEqual(grpo_advantages([1,1])[0],[0,0]);self.assertEqual(exact_reward('Answer: 7 * 8 = 56',56),(1.,56))
        self.assertEqual(exact_reward('7 * 8',8),(0.,None))
        metrics=parse_metrics('step:1 - train/loss:-0.2 - reward/mean:0.5 - distill/kl_k1:-0.01 - model/parameter_delta:1e-5')[0]
        self.assertEqual(metrics['distill/kl_k1'],-.01);self.assertEqual(metrics['reward/mean'],.5)

    def test_mixed_campaign_switches_after_rejection_and_inherits_winner(self):
        # Exercise the complete controller with simulated trainer/assessment
        # boundaries; real NPU smoke evidence is recorded separately.
        helper=test_campaigns.CampaignTests();helper.root=self.root;helper.control=self.control;helper.calls=[];helper.parent_models=[];helper.fail_round=None;helper.cancel_round=None;helper.timeout_round=None;helper.resource_round=None;helper.flat=True;helper.test_improves=True;helper.ceiling=False
        original=helper.fake_stage
        def stage(command,env,rid,log,started,timeout):
            if 'engines/onpolicy_train.py' not in command:return original(command,env,rid,log,started,timeout)
            helper.calls.append(command);plan=json.loads(Path(command[-1]).read_text());target=self.root/plan['output_path'];number=self.control.get(rid)['campaign']['current_round']
            (target/'model').mkdir();(target/'model/config.json').write_text('{}');(target/'model/model.safetensors').write_bytes(b'test')
            (target/'onpolicy-result.json').write_text(json.dumps({'optimizer_steps':2,'parameter_delta_l2':.01}))
            log.write(f'step:1 - train/loss:0.2 - reward/mean:0.5\nstep:2 - train/loss:0.1\n'.encode());return 0,None
        self.control.stage_process=stage
        run=self.control.start_campaign({'objective':'持续提升数学能力','steps':2,'methods':['sft','rl','opd'],'max_rounds':3,'patience':3},'mixed');self.control.execute(run);saved=self.control.get(run['run_id'])
        self.assertEqual(saved['status'],'succeeded',saved.get('error'))
        self.assertEqual([r['strategy']['method'] for r in saved['campaign']['rounds']],['sft','rl','opd'])
        self.assertEqual([r['status'] for r in saved['campaign']['rounds']],['succeeded']*3)
        self.assertTrue(saved['campaign']['sealed_test_used']);self.assertEqual(saved['campaign']['final_best']['version'],'base')
        helper.flat=False
        run=self.control.start_campaign({'objective':'持续提升数学能力','steps':2,'methods':['rl','opd'],'max_rounds':3,'patience':3},'mixed-promote');self.control.execute(run);saved=self.control.get(run['run_id'])
        self.assertEqual(saved['status'],'succeeded',saved.get('error'))
        self.assertEqual([r['strategy']['method'] for r in saved['campaign']['rounds']],['rl','rl','opd'])
        self.assertEqual([r['parent_version'] for r in saved['campaign']['rounds']],['base','r1','r1'])
        self.assertEqual(saved['campaign']['final_best']['version'],'r3')
