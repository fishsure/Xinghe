import copy,importlib.util,json,struct,unittest
from unittest.mock import patch
import test_control
from test_onpolicy import model
from ai4ai.edit_spec import validate_ops
from ai4ai.weight_editing import compare_edit_outputs
from ai4ai.control import parse_metrics

NAME='model.layers.0.mlp.down_proj.weight'
class WeightEditingTests(unittest.TestCase):
    write_config=test_control.ControlTests.write_config
    def setUp(self):
        test_control.ControlTests.setUp(self);model(self.root)
        header={NAME:{'shape':[4,256],'dtype':'F32','data_offsets':[0,4096]},'model.embed_tokens.weight':{'shape':[512,4],'dtype':'F32','data_offsets':[4096,12288]}}
        raw=json.dumps(header).encode();values=[i/4096 for i in range(3072)]
        (self.root/'model/model.safetensors').write_bytes(struct.pack('<Q',len(raw))+raw+struct.pack('<3072f',*values))
        self.resources['chips'][0]['hbm_total_mb']=65536;self.cfg['max_runtime_seconds']=600;self.write_config()
        self.request={'method':'edit','objective':'验证直接权重编辑链路','edit_source':'model:small','seed':42,'edit_ops':[{'op':'scale_columns','tensor':NAME,'columns':[1],'factor':.99,'reason':'Integration hypothesis only; not a capability claim'}]}

    def test_plan_and_inspection_are_read_only(self):
        original=(self.root/'model/model.safetensors').read_bytes();plan=self.control.plan(self.request)
        self.assertEqual(plan['steps'],0);self.assertEqual(plan['optimizer_steps'],0);self.assertEqual(plan['touched_elements_upper_bound'],4)
        view=self.control.inspect_weights({'source':'model:small','tensor':NAME,'columns':[0,1],'rows':[0,3]})
        self.assertEqual(view['values'],[[0,1/4096],[768/4096,769/4096]])
        self.assertEqual(view['forward_passes'],0);self.assertEqual(original,(self.root/'model/model.safetensors').read_bytes());self.assertEqual(self.control.list(),[])
        self.assertEqual(self.control.catalog()['edit_targets']['small'][0]['tensor'],NAME)

    def test_invalid_operations_and_protected_tensors_rejected(self):
        for changes in [{'tensor':'lm_head.weight'},{'op':'shell','command':'echo bad'},{'columns':[True]},{'columns':[1,1]},{'columns':[256]},{'factor':float('nan')},{'factor':1},{'factor':3},{'reason':''},{'extra':True}]:
            request=copy.deepcopy(self.request);request['edit_ops'][0].update(changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.control.plan(request)
        with self.assertRaises(ValueError):self.control.plan({**self.request,'steps':1})
        with self.assertRaises(ValueError):self.control.inspect_weights({'source':'../../private'})

    def test_projection_direction_and_overlap(self):
        request=copy.deepcopy(self.request);request['edit_ops'][0].update(op='project_out',direction=[3,0,0,4],strength=.5);request['edit_ops'][0].pop('factor')
        plan=self.control.plan(request);self.assertEqual(plan['edit_ops'][0]['direction'],[.6,0,0,.8])
        for direction in [[0,0,0,0],[1,2],[True,0,0,1],[float('inf'),0,0,1]]:
            request['edit_ops'][0]['direction']=direction
            with self.assertRaises(ValueError):self.control.plan(request)
        request=copy.deepcopy(self.request);request['edit_ops']*=2
        with self.assertRaisesRegex(ValueError,'Overlapping'):self.control.plan(request)

    def test_point_writes_and_total_edit_budget(self):
        request=copy.deepcopy(self.request);request['edit_ops']=[{'op':'set_values','tensor':NAME,'entries':[[0,1,.1],[2,3,-.2]],'reason':'Two specified stored entries'}]
        self.assertEqual(self.control.plan(request)['touched_elements_upper_bound'],2)
        request['edit_ops'][0]['entries']=[[0,1,float('nan')]]
        with self.assertRaises(ValueError):self.control.plan(request)
        request=copy.deepcopy(self.request);request['edit_ops'][0]['columns']=list(range(64))
        with self.assertRaisesRegex(ValueError,'1%'):self.control.plan(request)

    def test_preflight_limits_and_queued_cancel(self):
        for changes in [{'max_relative_delta':.2},{'seed':True},{'max_new_tokens':512},{'edit_source':'missing'},{'devices':'0,1'}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.control.plan({**self.request,**changes})
        with patch('ai4ai.weight_editing.available_memory_bytes',return_value=1),self.assertRaisesRegex(ValueError,'RAM'):self.control.plan(self.request)
        run=self.control.start(self.request,'edit1');self.assertEqual(run['kind'],'edit');self.assertEqual(run['output_path'],f"runs/{run['run_id']}/model")
        self.assertEqual(self.control.start(self.request,'edit1')['run_id'],run['run_id'])
        self.control.cancel(run['run_id']);self.control.execute(self.control.get(run['run_id']));self.assertIsNone(self.control.active_process)

    def test_edit_metrics_have_no_optimizer_loss(self):
        point=parse_metrics('step:8 - edit/progress:50 - edit/delta_l2:0.25 - edit/changed_elements:4')[0]
        self.assertEqual(point['edit/progress'],50);self.assertNotIn('train/loss',point)

    def test_pilot_gate_requires_development_gain_and_no_family_regression(self):
        rows=[]
        for split in ['edit-dev','edit-guard']:
            for family in ['add_sub','multiplication','composition']:
                rows.append({'sample_id':split+family,'prompt':family,'answer':1,'split':split,'decoding':'same','scorer_version':'v1','family':family,'correct':False,'hit_token_limit':False})
        after=copy.deepcopy(rows);after[0]['correct']=True
        self.assertTrue(compare_edit_outputs(rows,after)['accepted'])
        rows[-1]['correct']=True
        self.assertFalse(compare_edit_outputs(rows,after)['accepted'])
        after[-1]['prompt']='different'
        with self.assertRaisesRegex(ValueError,'pairs'):compare_edit_outputs(rows,after)

    def test_edited_export_is_available_as_explicit_source(self):
        run=self.control.start(self.request,'edit1');run.update(status='succeeded',stage='completed');self.control.save(run)
        self.assertEqual(self.control.merge_sources()[run['run_id']]['path'],run['output_path'])
        # Lineage includes direct-edit source data, not only fusion parents.
        (self.root/'runs'/run['run_id']/'dev.jsonl').write_text('{"prompt":"owned pilot prompt"}\n')
        known,_=self.control.merge_eval_known_prompts({'merge_primary':{'run_id':run['run_id']}})
        self.assertIn('owned pilot prompt',known)

    @unittest.skipUnless(importlib.util.find_spec('torch'),'Torch integration runs in the training environment')
    def test_actual_cpu_operators_preserve_unselected_entries(self):
        import torch
        from engines.edit_weights import apply_operation
        original=torch.tensor([[1.,2.,3.],[4.,5.,6.]])
        with torch.no_grad():
            result=apply_operation(original,{'op':'scale_columns','columns':[1],'factor':.5})
            self.assertTrue(torch.equal(result[:,[0,2]],original[:,[0,2]]));self.assertTrue(torch.equal(original,torch.tensor([[1.,2.,3.],[4.,5.,6.]])))
            result=apply_operation(original,{'op':'project_out','columns':[1],'direction':[1.,0.],'strength':1.})
            self.assertEqual(result[0,1],0);self.assertEqual(result[1,1],5)
            result=apply_operation(original,{'op':'set_values','entries':[[0,2,8.]]});self.assertEqual(result[0,2],8)
