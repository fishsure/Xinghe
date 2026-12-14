"""Owned, read-only-source tensor-wise FP32 model interpolation on CPU."""
import argparse,hashlib,json,math,shutil,sys,time
from contextlib import ExitStack
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai4ai.merge_inspection import inventory,require_compatible
from ai4ai.merge_math import interpolate,difference

def atomic(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');temp.replace(path)

def hash_file(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):value.update(block)
    return value.hexdigest()

def merge(plan_path):
    plan_path=Path(plan_path).resolve()
    if ROOT/'runs' not in plan_path.parents:raise ValueError('Merge plan must belong to a workspace run')
    plan=json.loads(plan_path.read_text());target=(ROOT/plan['output_path']).resolve()
    if target!=plan_path.parent:raise ValueError('Merge output must be its owned plan directory')
    alpha=plan['merge_alpha'];algorithm=plan['merge_algorithm']
    if type(alpha)not in {float,int} or not math.isfinite(alpha) or not 0<alpha<1 or algorithm not in {'linear','slerp'}:raise ValueError('Invalid merge configuration')
    primary=(ROOT/plan['model_path']).resolve();source=(ROOT/plan['merge_source']['path']).resolve()
    if primary==source:raise ValueError('Identical merge inputs')
    a_signature,a_inventory=inventory(primary);b_signature,b_inventory=inventory(source);require_compatible(a_signature,b_signature)
    if a_signature!=plan['primary_signature'] or b_signature!=plan['source_signature']:raise ValueError('Merge inputs changed before launch')
    total=len(a_inventory);completed=0;delta_squared=0.;distance_squared=0.;changed=0;changed_tensors=0;fallback=0;started=time.monotonic()
    def progress(phase,name=None):
        value={'phase':phase,'completed_tensors':completed,'total_tensors':total,'percent':completed/total*100,'tensor':name,'changed_elements':changed,'changed_tensors':changed_tensors,'delta_l2':math.sqrt(delta_squared),'merge_algorithm':algorithm,'merge_alpha':alpha,'compute':'cpu'}
        atomic(target/'merge-progress.json',value)
        print(json.dumps({'event':'merge_progress',**value}),flush=True)
        if completed:print(f"step:{completed} - merge/tensors:{completed} - merge/total_tensors:{total} - merge/progress:{value['percent']:.8g} - merge/delta_l2:{value['delta_l2']:.10g}",flush=True)
    progress('validating_models')
    source_hashes={}
    for role,path in [('primary',primary),('source',source)]:source_hashes[role]={p.name:hash_file(p) for p in sorted(path.glob('*.safetensors'))}
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file
    torch.set_num_threads(1)
    output=target/'model.tmp'
    if output.exists() or (target/'model').exists():raise ValueError('Refusing to overwrite a previous merge output')
    output.mkdir();pending={};pending_bytes=0;weight_map={};shard_hashes={};shard_number=0;total_bytes=0
    def flush():
        nonlocal pending,pending_bytes,shard_number
        if not pending:return
        shard_number+=1;name=f'model-{shard_number:05d}.safetensors';save_file(pending,str(output/name),metadata={'format':'pt'})
        shard_hashes[name]=hash_file(output/name)
        for key in pending:weight_map[key]=name
        pending={};pending_bytes=0
    with ExitStack() as stack,torch.no_grad():
        handles={}
        for role,directory,tensors in [('a',primary,a_inventory),('b',source,b_inventory)]:
            for name in {v['file'] for v in [*tensors.values(),*(a_signature if role=='a' else b_signature)['stored_tied_aliases'].values()]}:handles[(role,name)]=stack.enter_context(safe_open(str(directory/name),framework='pt',device='cpu'))
        for role,tensors,signature in [('a',a_inventory,a_signature),('b',b_inventory,b_signature)]:
            for alias,entry in signature['stored_tied_aliases'].items():
                original=handles[(role,entry['file'])].get_tensor(alias);canonical=tensors[entry['target']]
                shared=handles[(role,canonical['file'])].get_tensor(entry['target'])
                if not torch.equal(original,shared):raise ValueError('Stored tied weights disagree: '+alias)
                del original,shared
        progress('merging')
        for name in sorted(a_inventory):
            a=handles[('a',a_inventory[name]['file'])].get_tensor(name).float();b=handles[('b',b_inventory[name]['file'])].get_tensor(name).float()
            if not torch.isfinite(a).all() or not torch.isfinite(b).all():raise ValueError('Non-finite source tensor: '+name)
            merged,used_fallback=interpolate(a,b,alpha,algorithm)
            if not torch.isfinite(merged).all():raise ValueError('Non-finite merged tensor: '+name)
            squared,count=difference(merged,a);distance,_=difference(a,b);delta_squared+=squared;distance_squared+=distance;changed+=count;changed_tensors+=int(count>0);fallback+=int(used_fallback);completed+=1
            size=merged.numel()*4
            if pending and pending_bytes+size>256*1024**2:flush()
            pending[name]=merged.contiguous();pending_bytes+=size;total_bytes+=size
            if pending_bytes>=256*1024**2:flush()
            del a,b,merged
            if completed==1 or completed%8==0 or completed==total:progress('merging',name)
        flush()
    if changed==0 or not delta_squared>0:raise ValueError('Inputs produced no actual weight change; no useful fusion export is claimed')
    progress('exporting')
    for role,directory,signature in [('primary',primary,a_signature),('source',source,b_signature)]:
        if inventory(directory)[0]!=signature:raise ValueError('Source metadata changed during merge')
        if {p.name:hash_file(p) for p in sorted(directory.glob('*.safetensors'))}!=source_hashes[role]:raise ValueError('Source weights changed during merge')
    for name in ['config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','generation_config.json','vocab.json','merges.txt','chat_template.jinja']:
        if (primary/name).is_file():shutil.copyfile(primary/name,output/name)
    config=json.loads((output/'config.json').read_text());config['dtype']='float32'
    if 'torch_dtype' in config:config['torch_dtype']='float32'
    atomic(output/'config.json',config);atomic(output/'model.safetensors.index.json',{'metadata':{'total_size':total_bytes},'weight_map':weight_map})
    exported,export_tensors=inventory(output);require_compatible(a_signature,exported)
    if set(export_tensors)!=set(a_inventory):raise ValueError('Export tensor inventory mismatch')
    output.rename(target/'model')
    report={'method':'merge','algorithm':algorithm,'alpha':alpha,'primary_path':plan['model_path'],'source':plan['merge_source'],'verified_stored_tied_aliases':len(a_signature['stored_tied_aliases'])+len(b_signature['stored_tied_aliases']),'sources_read_only_verified':True,'input_weight_sha256':source_hashes,'export_shard_sha256':shard_hashes,'total_tensors':total,'tensors_completed':completed,'changed_tensors':changed_tensors,'changed_elements':changed,'delta_l2':math.sqrt(delta_squared),'source_distance_l2':math.sqrt(distance_squared),'delta_scope':'full stored tensor inventory, FP64 block accumulation','slerp_linear_fallback_tensors':fallback,'output_dtype':'float32','output_bytes':total_bytes,'model_path':str((target/'model').relative_to(ROOT)),'optimizer_steps':0,'compute':'cpu','elapsed_seconds':round(time.monotonic()-started,3),'claim':'Weight fusion only; capability requires independent evaluation.'}
    atomic(target/'merge-result.json',report);progress('exporting')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);args=p.parse_args()
    try:merge(args.plan)
    except Exception as error:
        path=Path(args.plan).resolve()
        if ROOT/'runs' in path.parents:atomic(path.parent/'merge-error.json',{'error':str(error)})
        raise
