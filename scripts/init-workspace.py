"""Create example data and local configuration without importing an old project."""
from pathlib import Path
import json
import argparse
import shutil

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--training-python',default='python3')
parser.add_argument('--model-path',default='assets/models/Qwen3-0.6B')
parser.add_argument('--teacher-path',default='assets/models/Qwen3-4B')
args=parser.parse_args()
path=root/'configs/local.json'
if path.exists():raise SystemExit('configs/local.json already exists; edit it explicitly instead of overwriting.')
c=json.loads((root/'configs/platform.example.json').read_text())
c['training_python']=args.training_python
c['models']['qwen3-0.6b']['path']=args.model_path
c['teachers']['qwen3-4b']['path']=args.teacher_path
path.write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n')
path.chmod(0o600)
print('Created configs/local.json')
