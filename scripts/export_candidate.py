"""Export our single-rank veRL candidate to a standalone reusable HF model."""
import argparse
from pathlib import Path
import json

def export(args):
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    torch.set_num_threads(1)
    target=Path(args.output)
    if target.exists() and any(target.iterdir()):raise ValueError('Refusing to overwrite an existing model export')
    model=AutoModelForCausalLM.from_pretrained(args.model,dtype=torch.bfloat16,local_files_only=True,attn_implementation='eager')
    state=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
    model.load_state_dict(state,strict=True);del state
    model.save_pretrained(target,safe_serialization=True)
    AutoTokenizer.from_pretrained(args.model,local_files_only=True).save_pretrained(target)
    print(json.dumps({'event':'candidate_exported','config_present':(target/'config.json').is_file(),'weight_files':[p.name for p in target.glob('*.safetensors')]}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--model',required=True);p.add_argument('--checkpoint',required=True);p.add_argument('--output',required=True);export(p.parse_args())
