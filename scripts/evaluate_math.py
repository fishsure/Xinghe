"""Bounded greedy inference with actual completions and exact answer scoring."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai4ai.answers import SCORER_VERSION,parse_answer,integer_value

def evaluate(args):
    import torch
    import torch_npu
    from transformers import AutoModelForCausalLM,AutoTokenizer
    torch.set_num_threads(1)
    limit=getattr(args,'max_new_tokens',96)
    if not 1<=limit<=512:raise ValueError('Evaluation generation limit must be 1..512 tokens')
    tokenizer=AutoTokenizer.from_pretrained(args.model,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(args.model,dtype=torch.bfloat16,local_files_only=True,attn_implementation='eager')
    if args.checkpoint:
        state=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
        model.load_state_dict(state,strict=True)
        del state
    torch.npu.set_device(0)
    model=model.to('npu:0').eval()
    rows=[json.loads(line) for line in Path(args.questions).read_text().splitlines() if line.strip()]
    result=[]
    output=Path(args.output)
    with output.open('w') as f:
        for row in rows:
            prompt=tokenizer.apply_chat_template([{'role':'user','content':row['prompt']}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
            inputs=tokenizer(prompt,return_tensors='pt').to('npu:0')
            started=time.monotonic()
            with torch.inference_mode():
                generated=model.generate(**inputs,max_new_tokens=limit,do_sample=False,pad_token_id=tokenizer.eos_token_id)
            new_tokens=generated[0,inputs['input_ids'].shape[-1]:]
            text=tokenizer.decode(new_tokens,skip_special_tokens=True)
            predicted=parse_answer(text)
            item={'sample_id':row['sample_id'],'prompt':row['prompt'],'completion':text,'answer':row['answer'],'predicted':predicted,'correct':predicted==row['answer'],'answer_found':predicted is not None,'hit_token_limit':len(new_tokens)>=limit,'scorer_version':SCORER_VERSION,'latency_seconds':round(time.monotonic()-started,3),'generated_tokens':len(new_tokens),'split':row.get('split','heldout'),'decoding':f'greedy, thinking disabled, max_new_tokens={limit}',**{k:row[k] for k in ['family','difficulty','suite'] if k in row}}
            f.write(json.dumps(item,ensure_ascii=False)+'\n');f.flush();result.append(item)
            print(json.dumps({'event':'evaluation_sample','sample_id':row['sample_id'],'correct':item['correct']},ensure_ascii=False),flush=True)
    summary={'count':len(result),'correct':sum(r['correct'] for r in result),'accuracy':sum(r['correct'] for r in result)/len(result),'scorer_version':SCORER_VERSION,'model_variant':getattr(args,'variant',None) or ('candidate' if args.checkpoint else 'baseline'),'dataset':'procedural arithmetic heldout','warning':'A small procedural arithmetic pilot does not establish broad capability improvement.','by_family':{}}
    summary.update(questions_sha256=hashlib.sha256(Path(args.questions).read_bytes()).hexdigest(),generation_settings={'max_new_tokens':limit,'do_sample':False,'enable_thinking':False},answer_extraction_count=sum(r['answer_found'] for r in result),truncated_count=sum(r['hit_token_limit'] for r in result),total_generated_tokens=sum(r['generated_tokens'] for r in result),total_latency_seconds=round(sum(r['latency_seconds'] for r in result),3))
    for family in sorted({r['family'] for r in result if 'family' in r}):
        group=[r for r in result if r.get('family')==family];correct=sum(r['correct'] for r in group)
        summary['by_family'][family]={'count':len(group),'correct':correct,'accuracy':correct/len(group)}
    output.with_suffix('.summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps({'event':'evaluation_complete',**summary}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--model',required=True);p.add_argument('--questions',required=True);p.add_argument('--output',required=True);p.add_argument('--checkpoint');p.add_argument('--variant',choices=['baseline','candidate','best']);p.add_argument('--max-new-tokens',type=int,default=96);evaluate(p.parse_args())
