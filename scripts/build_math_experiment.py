"""Create auditable arithmetic train/evaluation splits without teacher APIs."""
import argparse
import hashlib
import json
from pathlib import Path
import random

def generate(seed, count, low, high):
    rng=random.Random(seed)
    rows=[]
    seen=set()
    while len(rows)<count:
        a,b=rng.randint(low,high),rng.randint(low,high)
        op=rng.choice(['+','-','*'])
        key=(a,b,op)
        if key in seen:continue
        seen.add(key)
        answer={'+':a+b,'-':a-b,'*':a*b}[op]
        prompt=f'Calculate {a} {op} {b}. Put the final integer answer after "Answer:".'
        rows.append({'sample_id':f'math-{seed}-{len(rows):03d}','prompt':prompt,'answer':answer,'messages':[{'role':'user','content':prompt},{'role':'assistant','content':f'{a} {op} {b} = {answer}. Answer: {answer}'}]})
    return rows

def build(directory):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    train=generate(20261118,64,2,40)
    heldout=generate(20261119,8,41,59)
    assert not {r['prompt'] for r in train}&{r['prompt'] for r in heldout}
    for name,rows in [('math-train.jsonl',train),('math-heldout.jsonl',heldout)]:
        (directory/name).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    manifest={'source':'AI4AI procedural arithmetic generator','verification':'exact integer arithmetic','train_rows':len(train),'heldout_rows':len(heldout),'train_seed':20261118,'heldout_seed':20261119,'deduplicated':True,'disjoint_prompts':True,'scope':'arithmetic pilot, not broad mathematical reasoning','files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.glob('math-*.jsonl')}}
    (directory/'dataset-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print(json.dumps({'event':'data_ready',**manifest},ensure_ascii=False),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('directory');build(parser.parse_args().directory)
