"""Generate separate development/guard/sealed splits and fresh round data."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai4ai.math_policy import build_suite,build_round,FAMILIES

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['suite','round']);p.add_argument('directory');p.add_argument('--seed',type=int,required=True);p.add_argument('--exclude');p.add_argument('--round',type=int);p.add_argument('--focus',choices=FAMILIES);p.add_argument('--difficulty',type=int,choices=[1,2,3]);a=p.parse_args()
    if a.mode=='round' and (a.round not in [1,2,3] or not a.focus or not a.difficulty):p.error('A bounded round, focus and difficulty are required')
    value=build_suite(a.directory,a.seed,json.loads(Path(a.exclude).read_text()) if a.exclude else None) if a.mode=='suite' else build_round(a.directory,a.round,a.seed,a.focus,a.difficulty)
    print(json.dumps({'event':'improvement_data_ready',**value},ensure_ascii=False),flush=True)
