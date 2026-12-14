"""Manage only this workspace's services in a private tmux socket."""
import argparse
from pathlib import Path
import shlex
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
(ROOT/'state').mkdir(exist_ok=True,mode=0o700)
(ROOT/'runtime').mkdir(exist_ok=True)
TMUX=['tmux','-S',str(ROOT/'state/tmux.sock')]
COMMANDS={
    'control':'exec python3 scripts/control.py serve >> runtime/control.log 2>&1',
    'harness':'exec bash scripts/start-harness.sh >> runtime/harness.log 2>&1',
}

def running(name):
    return subprocess.run(TMUX+['has-session','-t',name],capture_output=True).returncode==0

def stop(name):
    if not running(name):return
    subprocess.run(TMUX+['send-keys','-t',name,'C-c'],check=True)
    for _ in range(160):
        if not running(name):return
        time.sleep(.2)
    raise RuntimeError(f'{name} is still stopping. Inspect its log; no force-kill was issued.')

parser=argparse.ArgumentParser()
parser.add_argument('action',choices=['start','stop','restart','status'])
parser.add_argument('service',choices=['all','control','harness'],nargs='?',default='all')
args=parser.parse_args()
names=list(COMMANDS) if args.service=='all' else [args.service]
for name in names:
    if args.action in ['stop','restart']:stop(name)
    if args.action in ['start','restart'] and not running(name):
        subprocess.run(TMUX+['new-session','-d','-s',name,'-c',str(ROOT),COMMANDS[name]],check=True)
    print(name+(': running' if running(name) else ': stopped'))
