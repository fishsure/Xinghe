import copy
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import threading
import time
import unittest

from ai4ai.control import Control, parse_metrics

class ControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/'configs').mkdir()
        (self.root/'model').mkdir()
        (self.root/'model/config.json').write_text('{}')
        (self.root/'sample.jsonl').write_text('{"messages": []}\n')
        self.cfg={'training_python':sys.executable,'max_steps':5,'max_runtime_seconds':10,'min_free_disk_gb':1,'models':{'small':{'path':'model'}},'datasets':{'math-demo':{'path':'sample.jsonl'}}}
        self.resources={'free_disk_gb':100,'pid_budget':{'current':10,'max':40000},'chips':[{'id':0,'utilization':0,'hbm_used_mb':1000}]}
        self.write_config()
        self.control=Control(self.root,lambda:copy.deepcopy(self.resources))

    def write_config(self):
        (self.root/'configs/local.json').write_text(json.dumps(self.cfg))

    def test_device_and_step_injection_rejected(self):
        for args in [{'devices':'0; touch /tmp/bad'},{'devices':'0,0'},{'steps':True},{'steps':0},{'steps':6},{'model':'../../private'},{'command':'echo secret'}]:
            with self.subTest(args=args),self.assertRaises(ValueError):self.control.plan(args)

    def test_busy_devices_and_pid_pressure_rejected(self):
        self.resources['chips'][0]['utilization']=80
        with self.assertRaisesRegex(ValueError,'busy'):self.control.plan({})
        self.resources['chips'][0]['utilization']=0
        self.resources['pid_budget']['current']=39900
        with self.assertRaisesRegex(ValueError,'PID'):self.control.plan({})

    def test_idempotent_creation_and_conflict(self):
        a=self.control.start({'steps':1},'call1')
        b=self.control.start({'steps':1},'call1')
        self.assertEqual(a['run_id'],b['run_id'])
        self.assertEqual(len(self.control.list()),1)
        with self.assertRaisesRegex(ValueError,'different request'):self.control.start({'steps':2},'call1')

    def test_queued_cancel_never_launches(self):
        a=self.control.start({},'call1')
        self.assertEqual(self.control.cancel(a['run_id'])['status'],'cancelled')
        self.control.execute(self.control.get(a['run_id']))
        self.assertIsNone(self.control.active_process)

    def test_restart_does_not_claim_completed(self):
        a=self.control.start({},'call1')
        a['status']='running'
        self.control.save(a)
        self.control.recover()
        self.assertEqual(self.control.get(a['run_id'])['status'],'interrupted')

    def test_secrets_removed_from_training_environment(self):
        from unittest.mock import patch
        plan=self.control.plan({})
        with patch.dict(os.environ,{'AI4AI_GATEWAY_API_KEY':'secret','HTTPS_PROXY':'secret','OTHER_TOKEN':'secret'}):
            env,_=self.control.training_env(plan,self.root/'runs/example')
        self.assertNotIn('AI4AI_GATEWAY_API_KEY',env)
        self.assertNotIn('HTTPS_PROXY',env)
        self.assertNotIn('OTHER_TOKEN',env)
        self.assertEqual(env['OMP_NUM_THREADS'],'1')

    def test_run_id_traversal_rejected(self):
        with self.assertRaises(ValueError):self.control.logs('../../credentials')

    def test_metrics_are_observed_and_finite(self):
        self.assertEqual(parse_metrics('initializing ...'),[])
        self.assertEqual(parse_metrics('/env/transformers/loss/loss_for_object_detection.py:27: UserWarning'),[])
        metrics=parse_metrics('\x1b[32mstep: 1 - train/loss: 2.5 - train/lr: 1e-5\x1b[0m')
        self.assertEqual(metrics[0]['train/loss'],2.5)
        self.assertEqual(metrics[0]['step'],1)

    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux training supervisor')
    def test_process_cancel_reaps_owned_child(self):
        a=self.control.start({},'call1')
        result=[]
        with (self.root/'process.log').open('ab') as log:
            t=threading.Thread(target=lambda:result.append(self.control.stage_process([sys.executable,'-c','import time; time.sleep(60)'],os.environ.copy(),a['run_id'],log,time.monotonic(),30)))
            t.start()
            deadline=time.monotonic()+5
            while self.control.active_process is None and time.monotonic()<deadline:time.sleep(.01)
            pid=self.control.active_process.pid
            self.control.cancel(a['run_id'])
            t.join(8)
        self.assertFalse(t.is_alive())
        self.assertEqual(result[0][1],'cancelled')
        self.assertIsNone(self.control.active_process)
        with self.assertRaises(ProcessLookupError):os.kill(pid,0)

if __name__=='__main__':unittest.main()
