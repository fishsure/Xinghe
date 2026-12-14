import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

@unittest.skipUnless(sys.platform.startswith('linux'),'Linux process ownership integration')
class StageTests(unittest.TestCase):
    def test_cancellation_reaps_separate_process_group(self):
        with tempfile.TemporaryDirectory() as temp:
            pidfile=Path(temp)/'grandchild'
            script=Path(__file__).resolve().parents[1]/'ai4ai/owned_stage.py'
            code=('import subprocess,sys,time,pathlib; '
                  'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(120)"],start_new_session=True); '
                  f'pathlib.Path({str(pidfile)!r}).write_text(str(p.pid)); time.sleep(120)')
            proc=subprocess.Popen([sys.executable,str(script),'--',sys.executable,'-c',code],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            unrelated=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            grandchild=None
            try:
                deadline=time.monotonic()+8
                while not pidfile.exists() and time.monotonic()<deadline:time.sleep(.05)
                self.assertTrue(pidfile.exists())
                grandchild=int(pidfile.read_text())
                proc.send_signal(signal.SIGINT)
                self.assertEqual(proc.wait(timeout=20),130)
                self.assertFalse(Path(f'/proc/{grandchild}').exists())
                self.assertIsNone(unrelated.poll())
            finally:
                if proc.poll() is None:proc.send_signal(signal.SIGTERM);proc.wait(timeout=30)
                unrelated.terminate();unrelated.wait(timeout=5)

if __name__=='__main__':unittest.main()
