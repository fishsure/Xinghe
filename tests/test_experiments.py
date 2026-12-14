import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import test_control

def script(name):
    path=Path(__file__).resolve().parents[1]/'scripts'/name
    spec=importlib.util.spec_from_file_location(name.removesuffix('.py'),path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

class ExperimentTests(unittest.TestCase):
    setUp=test_control.ControlTests.setUp
    write_config=test_control.ControlTests.write_config
    def test_experiment_bounds_and_scope(self):
        for args in [{'objective':'write a poem','steps':2},{'objective':'提高数学','steps':2,'max_runtime_seconds':99999},{'objective':'提高数学','steps':2,'devices':'0,1'}]:
            with self.subTest(args=args),self.assertRaises(ValueError):self.control.experiment_plan(args)

    def test_experiment_idempotency_and_persisted_events(self):
        # Fixture uses a short timeout; production requires a >=60-second budget.
        self.cfg['max_runtime_seconds']=120;self.write_config()
        args={'objective':'提高数学','steps':2}
        plan=self.control.experiment_plan(args)
        self.assertNotIn('dataset_sha256',plan)
        self.assertNotIn('dataset_path',plan)
        self.assertEqual(plan['data_generation']['train_rows'],64)
        a=self.control.start_experiment(args,'experiment-call')
        b=self.control.start_experiment(args,'experiment-call')
        self.assertEqual(a['run_id'],b['run_id'])
        a.update(status='running',stage='collecting_data');self.control.save(a)
        self.control.save(a)
        events=self.control.events(a['run_id'])
        self.assertEqual([e['stage'] for e in events],['queued','collecting_data'])

    def test_observed_curves_do_not_create_fake_points(self):
        a=self.control.start({},'metrics-call')
        self.assertEqual(self.control.curves(a['run_id']),[])
        self.control.index_metrics(a['run_id'],'step:1 - train/loss:2.5 - train/lr:0.01\n')
        self.control.index_metrics(a['run_id'],'step:1 - train/loss:2.5 - train/lr:0.01\nstep:2 - train/loss:2.0\n')
        rows=self.control.curves(a['run_id'])
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['train/loss'],2.5)

class DataTests(unittest.TestCase):
    def test_generated_train_and_eval_are_disjoint_and_provenanced(self):
        module=script('build_math_experiment.py')
        with tempfile.TemporaryDirectory() as temp:
            module.build(temp)
            rows=lambda name:[json.loads(x) for x in (Path(temp)/name).read_text().splitlines()]
            train=rows('math-train.jsonl');held=rows('math-heldout.jsonl')
            self.assertEqual(len(train),64);self.assertEqual(len(held),8)
            self.assertFalse({r['prompt'] for r in train}&{r['prompt'] for r in held})
            self.assertEqual(len({r['prompt'] for r in train}),64)
            manifest=json.loads((Path(temp)/'dataset-manifest.json').read_text())
            self.assertTrue(manifest['disjoint_prompts'])
            self.assertEqual(set(manifest['files']),{'math-train.jsonl','math-heldout.jsonl'})

    def test_answer_extraction(self):
        module=script('evaluate_math.py')
        self.assertEqual(module.parse_answer('Reasoning 5 + 7. Answer: 12'),12)
        self.assertEqual(module.parse_answer('Answer: 56 * 57 = 3192'),3192)
        self.assertEqual(module.parse_answer('Answer: 56 - 57 = -1'),-1)
        self.assertIsNone(module.parse_answer('Answer: 56 * 57'))
        self.assertEqual(module.parse_answer('\\boxed{-3}'),-3)
        self.assertEqual(module.parse_answer('**Answer: 96791**'),96791)
        self.assertEqual(module.parse_answer('### Final Answer:\n$$\n\\boxed{66325}\n$$\n\n**Answer: <66325>**'),66325)
        self.assertEqual(module.parse_answer('Answer: $-1$'),-1)
        self.assertEqual(module.parse_answer('Answer: 1,234'),1234)
        self.assertEqual(module.parse_answer('Answer:\n$$\n\\boxed{42}\n$$'),42)
        self.assertIsNone(module.parse_answer('Answer: 3.14'))
        self.assertIsNone(module.parse_answer('Step 2: Compute 199 * 19'))
        self.assertIsNone(module.parse_answer('\\phantom{0}2'))
        self.assertIsNone(module.parse_answer('I cannot answer.'))
