"""Verify the public launcher contract without loading a model or calling Torch."""
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('sft_launch',Path(__file__).resolve().parents[1]/'engines/sft_launch.py')
launcher=importlib.util.module_from_spec(spec);spec.loader.exec_module(launcher)

class SFTLaunchTests(unittest.TestCase):
    def test_budget_paths_and_device_count_reach_argv(self):
        env={'ASCEND_RT_VISIBLE_DEVICES':'2,3','MODEL_PATH':'models/Qwen student','TRAIN_FILE':'data/train.parquet','OUTPUT_DIR':'runs/checkpoints','TOTAL_STEPS':'8','TOTAL_EPOCHS':'8','SAVE_FREQ':'8','LEARNING_RATE':'5e-6','MAX_LENGTH':'256'}
        argv=launcher.command(env)
        self.assertIn('--nproc_per_node=2',argv)
        options={k:json.loads(v) for k,v in (a.split('=',1) for a in argv if not a.startswith('--') and '=' in a)}
        self.assertEqual(options['model.path'],'models/Qwen student')
        self.assertEqual(options['trainer.total_training_steps'],8)
        self.assertEqual(options['data.train_batch_size'],2)
        self.assertEqual(options['optim.lr'],5e-6)
        self.assertEqual(options['trainer.resume_mode'],'disable')
        self.assertEqual(options['engine.fsdp_size'],2)
        self.assertEqual(options['data.max_length'],256)

    def test_invalid_devices_counts_and_nonfinite_rate_are_rejected(self):
        base={'ASCEND_RT_VISIBLE_DEVICES':'0','MODEL_PATH':'models/student','TRAIN_FILE':'data/train.parquet','OUTPUT_DIR':'runs/example'}
        for changes in [{'ASCEND_RT_VISIBLE_DEVICES':'0; echo bad'},{'ASCEND_RT_VISIBLE_DEVICES':'0,0'},{'NPROC':'2'},{'TOTAL_STEPS':'0'},{'LEARNING_RATE':'nan'},{'LEARNING_RATE':'inf'},{'FSDP_STRATEGY':'arbitrary'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError): launcher.command({**base,**changes})
