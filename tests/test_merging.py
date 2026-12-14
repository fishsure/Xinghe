import json,unittest,copy,struct
from pathlib import Path
from unittest.mock import patch
import test_control,test_campaigns
from test_onpolicy import model
from ai4ai.merge_inspection import inventory,require_compatible
from ai4ai.control import parse_metrics

class MergeTests(unittest.TestCase):
    write_config=test_control.ControlTests.write_config
    def setUp(self):
        test_control.ControlTests.setUp(self)
        model(self.root);model(self.root,'other');self.cfg['models']['other']={'path':'other'};self.cfg['max_runtime_seconds']=600;self.write_config()

    def test_deleted_exports_are_not_available_as_merge_inputs(self):
        run=self.control.start({'method':'merge','merge_source':'model:other'},'retained-export')
        exported='runs/'+run['run_id']+'/model';model(self.root,exported)
        run.update(status='succeeded',output_path=exported);self.control.save(run)
        self.assertIn(run['run_id'],self.control.merge_sources())
        (self.root/exported/'model.safetensors').unlink()
        run['artifact_cleanup']={'weights_deleted':True};self.control.save(run)
        self.assertNotIn(run['run_id'],self.control.merge_sources())
        with self.assertRaisesRegex(ValueError,'source'):self.control.merge_source(run['run_id'])
        self.assertIn('model:small',self.control.merge_sources())
        self.assertTrue((self.root/'model/model.safetensors').exists())
        self.assertEqual(self.control.get(run['run_id'])['status'],'succeeded')

    def test_cpu_plan_and_input_bounds(self):
        self.resources['chips'][0]['utilization']=100
        plan=self.control.plan({'method':'merge','merge_source':'model:other'})
        self.assertEqual(plan['devices'],'cpu');self.assertEqual(plan['steps'],0);self.assertEqual(plan['optimizer_steps'],0)
        for changes in [{'merge_source':'../../private'},{'merge_source':'model:small'},{'merge_alpha':0},{'merge_alpha':1},{'merge_alpha':True},{'merge_alpha':float('nan')},{'merge_algorithm':'shell'},{'steps':1}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.control.plan({'method':'merge','merge_source':'model:other',**changes})
        with patch('ai4ai.merging.available_memory_bytes',return_value=1),self.assertRaisesRegex(ValueError,'RAM'):self.control.plan({'method':'merge','merge_source':'model:other'})

    def test_shape_architecture_and_tokenizer_checks(self):
        a,_=inventory(self.root/'model');b,_=inventory(self.root/'other');require_compatible(a,b)
        b['architecture']['layer_types']=['sliding_attention']
        with self.assertRaisesRegex(ValueError,'architectures'):require_compatible(a,b)
        b,_=inventory(self.root/'other');b['tokenizer_signature']='other'
        with self.assertRaisesRegex(ValueError,'token IDs'):require_compatible(a,b)
        # An invalid tensor offset must fail before framework allocation.
        header=json.dumps({'weight':{'shape':[4,8],'dtype':'F32','data_offsets':[0,64]}}).encode();(self.root/'other/model.safetensors').write_bytes(struct.pack('<Q',len(header))+header+b'\0'*64)
        with self.assertRaisesRegex(ValueError,'offsets'):inventory(self.root/'other')

    def test_only_inert_bytelevel_metadata_is_normalized(self):
        from ai4ai.merge_inspection import tokenizer_behavior
        a={'pre_tokenizer':{'type':'ByteLevel','add_prefix_space':False,'trim_offsets':False,'use_regex':False},'decoder':{'type':'ByteLevel','trim_offsets':False,'use_regex':False}}
        b=copy.deepcopy(a);b['pre_tokenizer']['trim_offsets']=True;b['decoder']['trim_offsets']=True;b['decoder']['add_prefix_space']=True
        self.assertEqual(tokenizer_behavior(a),tokenizer_behavior(b))
        b['pre_tokenizer']['add_prefix_space']=True
        self.assertNotEqual(tokenizer_behavior(a),tokenizer_behavior(b))
        b=copy.deepcopy(a);b['pre_tokenizer']['use_regex']=True
        self.assertNotEqual(tokenizer_behavior(a),tokenizer_behavior(b))
        b=copy.deepcopy(a);b['model']={'merges':[['a','b']]}
        self.assertNotEqual(tokenizer_behavior(a),tokenizer_behavior(b))

    def test_rope_migration_and_tied_weight_canonicalization(self):
        from ai4ai.math_policy import build_suite
        for name,duplicate,rope in [('tied-base',True,{'rope_theta':1000000}),('tied-export',False,{'rope_parameters':{'rope_type':'default','rope_theta':1000000}})]:
            model(self.root,name);target=self.root/name;cfg=json.loads((target/'config.json').read_text());cfg.update(tie_word_embeddings=True,**rope);(target/'config.json').write_text(json.dumps(cfg))
            header={'model.embed_tokens.weight':{'shape':[4,4],'dtype':'F32','data_offsets':[0,64]}}
            if duplicate:header['lm_head.weight']={'shape':[4,4],'dtype':'F32','data_offsets':[64,128]}
            data=json.dumps(header).encode();(target/'model.safetensors').write_bytes(struct.pack('<Q',len(data))+data+b'\0'*(128 if duplicate else 64))
        a,_=inventory(self.root/'tied-base');b,_=inventory(self.root/'tied-export');require_compatible(a,b)
        self.assertEqual(a['tensor_count'],1);self.assertEqual(a['parameters'],16);self.assertEqual(len(a['stored_tied_aliases']),1)
        target=self.root/'suite';build_suite(target,42);known={json.loads(l)['prompt'] for p in [target/'dev.jsonl',target/'guard.jsonl',target/'sealed/test.jsonl'] for l in p.read_text().splitlines()}
        manifest=build_suite(target,42,known);self.assertEqual(manifest['known_source_excluded_prompts'],96)
        self.assertFalse(known&{json.loads(l)['prompt'] for p in [target/'dev.jsonl',target/'guard.jsonl',target/'sealed/test.jsonl'] for l in p.read_text().splitlines()})

    def test_queue_cancel_manifest_and_observed_merge_metrics(self):
        run=self.control.start({'method':'merge','merge_source':'model:other'},'merge');self.assertEqual(run['kind'],'merge')
        path=self.control.merge_worker_plan(run['plan'],self.root/'runs'/run['run_id'],'model');self.assertEqual(json.loads(path.read_text())['source_signature'],run['plan']['source_signature'])
        self.control.cancel(run['run_id']);self.control.execute(self.control.get(run['run_id']));self.assertIsNone(self.control.active_process)
        self.assertEqual(parse_metrics('merging started'),[])
        metrics=parse_metrics('step:8 - merge/progress:50 - merge/tensors:8 - merge/total_tensors:16 - merge/delta_l2:0.02')[0]
        self.assertEqual(metrics['merge/progress'],50);self.assertNotIn('train/loss',metrics)

    def test_merge_progress_cannot_overwrite_evaluation(self):
        run=self.control.start({'method':'merge','merge_source':'other'},'phase');run.update(status='running',stage='merging');self.control.save(run)
        target=self.root/'runs'/run['run_id'];(target/'merge-progress.json').write_text(json.dumps({'phase':'exporting','completed_tensors':1,'total_tensors':1}))
        self.control.observe_merge_phase(run);self.assertEqual(self.control.get(run['run_id'])['stage'],'exporting')
        run=self.control.get(run['run_id']);run['stage']='candidate_eval';self.control.save(run);self.control.observe_merge_phase(run)
        self.assertEqual(self.control.get(run['run_id'])['stage'],'candidate_eval')

    def test_data_provenance_follows_merged_source_parents(self):
        self.root.joinpath('known.jsonl').write_text(json.dumps({'prompt':'remembered','answer':1})+'\n')
        first='run-'+'a'*12;second='run-'+'b'*12
        with self.control.db() as db:
            for rid,plan in [(first,{'dataset_path':'known.jsonl','model_path':'model'}),(second,{'model_path':'model','merge_primary':{'run_id':first},'merge_source':{'run_id':first}})]:
                db.execute('INSERT INTO runs VALUES (?,?,?)',(rid,rid,json.dumps({'run_id':rid,'plan':plan})))
        known,count=self.control.merge_eval_known_prompts({'method_plans':{'merge':{'merge_source':{'run_id':second}}}})
        self.assertEqual(known,{'remembered'});self.assertEqual(count,1)

    def test_merge_rounds_have_no_optimizer_or_loss_and_adjust_alpha(self):
        helper=test_campaigns.CampaignTests();helper.root=self.root;helper.control=self.control;helper.calls=[];helper.parent_models=[];helper.fail_round=None;helper.cancel_round=None;helper.timeout_round=None;helper.resource_round=None;helper.flat=True;helper.test_improves=True;helper.ceiling=False
        original=helper.fake_stage
        def stage(command,env,rid,log,started,timeout):
            if 'engines/merge_models.py' not in command:return original(command,env,rid,log,started,timeout)
            helper.calls.append(command);p=json.loads(Path(command[-1]).read_text());target=self.root/p['output_path'];out=target/'model';out.mkdir();(out/'config.json').write_text('{}');(out/'model.safetensors').write_bytes(b'fake export');(out/'model.safetensors.index.json').write_text('{}')
            (target/'merge-result.json').write_text(json.dumps({'tensors_completed':1,'total_tensors':1,'delta_l2':.1,'changed_elements':1}))
            log.write(b'step:1 - merge/progress:100 - merge/tensors:1 - merge/total_tensors:1 - merge/delta_l2:0.1\n');return 0,None
        self.control.stage_process=stage
        args={'objective':'数学模型融合验证','steps':1,'methods':['merge'],'merge_source':'other','max_rounds':2,'patience':2,'seed':12345}
        run=self.control.start_campaign(args,'merge-campaign');self.control.execute(run);saved=self.control.get(run['run_id'])
        self.assertEqual(saved['status'],'succeeded',saved.get('error'));rounds=saved['campaign']['rounds']
        self.assertEqual([r['strategy']['merge_alpha'] for r in rounds],[.5,.25]);self.assertTrue(all(r['strategy']['training_rows']==0 for r in rounds));self.assertEqual(saved['plan']['total_step_budget'],0)
        self.assertTrue(all('train/loss' not in p for r in rounds for p in r['metrics']));self.assertEqual(saved['evaluation']['decision'],'baseline_retained')
