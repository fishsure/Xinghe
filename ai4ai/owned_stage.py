"""Linux subreaper dedicated to a single training stage.

Elastic trainers may create extra process groups. Keeping their supervisor in a
separate process lets us reap all adopted descendants without stealing sensor
subprocess statuses from the HTTP server's other threads.
"""
import ctypes
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

def children(pid):
    result=set()
    for task in Path(f'/proc/{pid}/task').glob('*/children'):
        try:result.update(int(x) for x in task.read_text().split())
        except (FileNotFoundError,ProcessLookupError,PermissionError):pass
    return result

def identity(pid):
    try:return Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
    except (FileNotFoundError,ProcessLookupError):return None

def kill_tree():
    seen=set()
    pending=list(children(os.getpid()))
    identities={}
    while pending:
        pid=pending.pop()
        if pid in seen:continue
        seen.add(pid)
        identities[pid]=identity(pid)
        pending.extend(children(pid))
    for pid,born in reversed(list(identities.items())):
        if born is not None and identity(pid)==born:
            try:os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:pass

def main():
    if not sys.platform.startswith('linux'):
        raise RuntimeError('Owned distributed training stages currently require Linux')
    libc=ctypes.CDLL(None)
    if libc.prctl(36,1,0,0,0)!=0:raise RuntimeError('Cannot enable stage subreaper')
    stopped=[]
    def stop(sig,*_):
        if not stopped:stopped.append((sig,time.monotonic()))
    signal.signal(signal.SIGINT,stop)
    signal.signal(signal.SIGTERM,stop)
    libc.prctl(1,signal.SIGTERM,0,0,0)
    command=sys.argv[1:]
    if command and command[0]=='--':command=command[1:]
    if not command:raise ValueError('A stage command is required')
    process=subprocess.Popen(command,start_new_session=True)
    sent=False
    try:
        while process.poll() is None:
            if stopped and not sent:
                try:os.killpg(process.pid,signal.SIGINT)
                except ProcessLookupError:pass
                sent=True
            if stopped and time.monotonic()-stopped[0][1]>10:kill_tree()
            time.sleep(.1)
        code=process.wait()
    finally:
        if process.poll() is None:
            kill_tree()
            process.wait()
        deadline=time.monotonic()+25
        while True:
            kill_tree()
            try:
                while os.waitpid(-1,os.WNOHANG)[0]:pass
            except ChildProcessError:break
            if time.monotonic()>deadline:raise RuntimeError('Owned descendants have not finished exiting')
            time.sleep(.1)
    return 130 if stopped else (code if code>=0 else 128-code)

if __name__=='__main__':sys.exit(main())
