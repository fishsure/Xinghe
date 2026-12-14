"""Apply explicit, bounded weight programs; no gradients or optimizer."""
import argparse,json,math,sys,time
from contextlib import ExitStack
from pathlib import Path
import shutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai4ai.edit_spec import validate_ops
from ai4ai.merge_inspection import inventory,require_compatible
from ai4ai.merge_math import difference
from engines.merge_models import atomic,hash_file

def apply_operation(original,op):
    import torch
    value=original.float().clone()
    if op['op']=='scale_columns':value[:,op['columns']]*=op['factor']
    elif op['op']=='project_out':
        direction=torch.tensor(op['direction'],dtype=torch.float32);direction=direction/torch.linalg.vector_norm(direction)
        selected=value[:,op['columns']]
        value[:,op['columns']]=selected-op['strength']*direction[:,None]*(direction@selected)[None,:]
    else:
        for row,col,new in op['entries']:value[row,col]=new
    return value.to(original.dtype)

def edit(plan_path):
    plan_path=Path(plan_path).resolve()
    if ROOT/'runs' not in plan_path.parents:raise ValueError('Edit plan must belong to a workspace run')
    plan=json.loads(plan_path.read_text());target=(ROOT/plan['output_path']).resolve()
    if target!=plan_path.parent:raise ValueError('Output must be its owned plan directory')
    source=(ROOT/plan['model_path']).resolve();signature,tensors=inventory(source)
    if signature!=plan['source_signature']:raise ValueError('Source changed before edit')
    ops,touched=validate_ops(plan['edit_ops'],tensors,signature['parameters'])
    limit=plan['max_relative_delta']
    if not isinstance(limit,(float,int)) or not 0<limit<=.1:raise ValueError('Invalid relative-delta ceiling')
    if (target/'model').exists() or (target/'model.tmp').exists():raise ValueError('Refusing to overwrite an existing model export')
    import torch
    from safetensors import safe_open
    from safetensors.torch import save_file
    torch.set_num_threads(1);began=time.monotonic()
    hashes={p.name:hash_file(p) for p in source.glob('*.safetensors')}
    output=target/'model.tmp';output.mkdir();pending={};weight_map={};pending_bytes=0;total_bytes=0;shards={};patch={};audits=[];delta_squared=0.;changed=0;completed=0
    by_name={}
    for i,op in enumerate(ops):by_name.setdefault(op['tensor'],[]).append((i,op))
    def progress(phase):
        value={'phase':phase,'completed_tensors':completed,'total_tensors':len(tensors),'percent':completed/len(tensors)*100,'changed_elements':changed,'delta_l2':math.sqrt(delta_squared)}
        atomic(target/'edit-progress.json',value);print(json.dumps({'event':'edit_phase',**value}),flush=True)
        if completed:print(f"step:{completed} - edit/progress:{value['percent']:.9g} - edit/delta_l2:{value['delta_l2']:.10g} - edit/changed_elements:{changed}",flush=True)
    def flush():
        nonlocal pending,pending_bytes
        if not pending:return
        name=f'model-{len(shards)+1:05d}.safetensors';save_file(pending,str(output/name),metadata={'format':'pt'});shards[name]=hash_file(output/name)
        for key in pending:weight_map[key]=name
        pending={};pending_bytes=0
    progress('inspecting_weights')
    with ExitStack() as stack,torch.no_grad():
        handles={name:stack.enter_context(safe_open(str(source/name),framework='pt',device='cpu')) for name in {v['file'] for v in [*tensors.values(),*signature['stored_tied_aliases'].values()]}}
        for alias,entry in signature['stored_tied_aliases'].items():
            if not torch.equal(handles[entry['file']].get_tensor(alias),handles[tensors[entry['target']]['file']].get_tensor(entry['target'])):raise ValueError('Stored tied weights disagree')
        for name,entry in sorted(tensors.items()):
            original=handles[entry['file']].get_tensor(name)
            if not torch.isfinite(original).all():raise ValueError('Non-finite source tensor')
            value=original
            for i,op in by_name.get(name,[]):
                value=apply_operation(value,op)
                if not torch.isfinite(value).all():raise ValueError('Non-finite edited weights')
            if name in by_name:
                squared,count=difference(value.float(),original.float());norm=float(torch.linalg.vector_norm(original.float()).item());relative=math.sqrt(squared)/max(norm,1e-12)
                if relative>limit:raise ValueError(f'Edit exceeds tensor relative-delta ceiling: {name} ({relative:g} > {limit:g})')
                coords=torch.nonzero(value!=original,as_tuple=False)
                if len(coords):
                    prefix=f'tensor_{len(audits)}';patch[prefix+'_coordinates']=coords.contiguous();patch[prefix+'_before']=original[coords[:,0],coords[:,1]].contiguous();patch[prefix+'_after']=value[coords[:,0],coords[:,1]].contiguous()
                    audits.append({'tensor':name,'patch_prefix':prefix,'shape':entry['shape'],'dtype':entry['dtype'],'changed_elements':count,'delta_l2':math.sqrt(squared),'relative_delta':relative,'source_norm':norm,'operations':[i for i,_ in by_name[name]]})
                delta_squared+=squared;changed+=count
            size=value.numel()*value.element_size()
            if pending and pending_bytes+size>128*1024**2:flush()
            pending[name]=value.contiguous();pending_bytes+=size;total_bytes+=size;completed+=1
            if pending_bytes>=128*1024**2:flush()
            if completed==1 or completed%8==0 or completed==len(tensors):progress('editing_weights')
        flush()
        if not changed or not delta_squared>0:raise ValueError('No stored weights changed after dtype rounding')
        # Compare every exported tensor. Unselected tensors must remain exact.
        with ExitStack() as exports:
            readers={name:exports.enter_context(safe_open(str(output/name),framework='pt',device='cpu')) for name in shards}
            for name,entry in tensors.items():
                base=handles[entry['file']].get_tensor(name);actual=readers[weight_map[name]].get_tensor(name)
                expected=base
                for _,op in by_name.get(name,[]):expected=apply_operation(expected,op)
                if not torch.equal(expected,actual):raise ValueError('Export verification failed: '+name)
        save_file(patch,str(target/'edit-patch.safetensors'),metadata={'format':'pt','purpose':'sparse exact before/after audit'})
    progress('exporting')
    if inventory(source)[0]!=signature or {p.name:hash_file(p) for p in source.glob('*.safetensors')}!=hashes:raise ValueError('Source weights or metadata changed during editing')
    for name in ['config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','generation_config.json','vocab.json','merges.txt','chat_template.jinja']:
        if (source/name).is_file():shutil.copyfile(source/name,output/name)
    atomic(output/'model.safetensors.index.json',{'metadata':{'total_size':total_bytes},'weight_map':weight_map});require_compatible(signature,inventory(output)[0])
    output.rename(target/'model')
    report={'method':'edit','algorithm':'explicit-gradient-free-weight-program','source':plan['edit_source'],'operations':ops,'tensor_edits':audits,'touched_elements_upper_bound':touched,'changed_elements':changed,'changed_fraction':changed/signature['parameters'],'canonical_parameters':signature['parameters'],'delta_l2':math.sqrt(delta_squared),'delta_scope':'All stored canonical tensors; unchanged tensors verified exactly equal','optimizer_steps':0,'gradients_used':False,'sources_read_only_verified':True,'unselected_weights_unchanged_verified':True,'input_weight_sha256':hashes,'export_shard_sha256':shards,'patch_sha256':hash_file(target/'edit-patch.safetensors'),'verified_stored_tied_aliases':len(signature['stored_tied_aliases']),'model_path':str((target/'model').relative_to(ROOT)),'elapsed_seconds':round(time.monotonic()-began,3),'claim':'Explicit tensor editing only. Mathematical capability requires separate evaluation.'}
    atomic(target/'edit-result.json',report);progress('exporting')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True);args=parser.parse_args()
    try:edit(args.plan)
    except Exception as error:
        path=Path(args.plan).resolve()
        if ROOT/'runs' in path.parents:atomic(path.parent/'edit-error.json',{'error':str(error)})
        raise
