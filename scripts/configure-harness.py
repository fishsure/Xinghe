"""Install workspace plugin entries without touching credentials or model routes.

Generated runtime config may contain resolved absolute module paths because the
Harness Loader requires them. Tracked source/configuration stays relocatable.
"""
import json
from pathlib import Path
import os
import sys
import subprocess

ROOT=Path(__file__).resolve().parents[1]
# This script uses PyYAML from the existing training environment during setup.
import yaml

p=ROOT/'harness-home/profiles/web/cordis.patch.yml'
if not p.exists():
    raise SystemExit('Start Harness once to initialize the web profile before configuring it.')
rows=yaml.safe_load(p.read_text()) or []
subprocess.run([sys.executable,str(ROOT/'scripts/build-branding.py')],check=True)
subprocess.run([sys.executable,str(ROOT/'scripts/build-workbench.py')],check=True)
manifest_path=p.parent/'package.json'
manifest=json.loads(manifest_path.read_text())
for package,directory in [('harness-branding','branding'),('harness-workbench','workbench')]:
    alias=p.parent/f'node_modules/@ai4ai/{package}'
    alias.parent.mkdir(parents=True,exist_ok=True)
    if alias.is_symlink():alias.unlink()
    elif alias.exists():raise SystemExit(f'{package} path is not a symlink; refusing to replace it.')
    alias.symlink_to(os.path.relpath(ROOT/f'plugins/{directory}',alias.parent),target_is_directory=True)
    manifest.setdefault('dependencies',{})[f'@ai4ai/{package}']='file:'+os.path.relpath(ROOT/f'plugins/{directory}',p.parent)
manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
entries=[{'id':'ai4ai-training','name':str(ROOT/'plugins/training/index.mjs')},
         {'id':'ai4ai-branding','name':'@ai4ai/harness-branding'},
         {'id':'ai4ai-workbench','name':'@ai4ai/harness-workbench'}]
owned={'ai4ai-training','ai4ai-branding','ai4ai-workbench','ui-brand-official'}
clean=[]
for r in rows:
    if r.get('id') in owned:continue
    if isinstance(r.get('insert'),list):
        r['insert']=[x for x in r['insert'] if x.get('id') not in owned]
        if not r['insert']:continue
    clean.append(r)
rows=clean
rows.append({'id':'ui-brand-official','disabled':True})
rows.append({'insert':entries})
temp=p.with_suffix('.tmp')
fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
with os.fdopen(fd,'w') as f:yaml.safe_dump(rows,f,allow_unicode=True,sort_keys=False)
os.replace(temp,p)
print('AI4AI training tools, branding and workbench registered. Restart Harness to activate them.')
