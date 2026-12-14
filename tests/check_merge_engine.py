"""Optional Torch/safetensors CPU integration checks; no NPU or real model."""
import json,sys,tempfile,importlib.util,hashlib,contextlib,io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import torch
from safetensors.torch import save_file,load_file
from ai4ai.merge_inspection import inventory
from ai4ai.merge_math import interpolate

def check():
    torch.set_num_threads(1)
    a=torch.tensor([1.,0.]);b=torch.tensor([0.,1.]);v,fallback=interpolate(a,b,.5,'slerp');assert not fallback and torch.allclose(v,torch.tensor([2**-.5,2**-.5]))
    assert interpolate(torch.ones(2),torch.ones(2)*2,.5,'slerp')[1]
    assert interpolate(torch.zeros(2),torch.ones(2),.5,'slerp')[1]
    spec=importlib.util.spec_from_file_location('owned_merge',ROOT/'engines/merge_models.py');worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);worker.ROOT=root;run=root/'runs/test';run.mkdir(parents=True)
        for name,values in [('a',torch.tensor([[1.,2.],[3.,4.]])),('b',torch.tensor([[5.,6.],[7.,8.]]))]:
            target=root/name;target.mkdir();(target/'config.json').write_text(json.dumps({'model_type':'qwen3','vocab_size':2,'eos_token_id':1}));(target/'tokenizer.json').write_text(json.dumps({'model':{'vocab':{'a':0,'b':1}},'added_tokens':[]}));save_file({'weight':values},str(target/'model.safetensors'))
        before={name:hashlib.sha256((root/name/'model.safetensors').read_bytes()).hexdigest() for name in ['a','b']}
        plan={'model_path':'a','merge_source':{'path':'b','id':'model:b'},'merge_algorithm':'linear','merge_alpha':.25,'output_path':'runs/test','primary_signature':inventory(root/'a')[0],'source_signature':inventory(root/'b')[0]};path=run/'merge-plan.json';path.write_text(json.dumps(plan))
        with contextlib.redirect_stdout(io.StringIO()):worker.merge(path)
        index=json.loads((run/'model/model.safetensors.index.json').read_text());weights=load_file(str(run/'model'/index['weight_map']['weight']))['weight'];assert torch.equal(weights,torch.tensor([[2.,3.],[4.,5.]]))
        report=json.loads((run/'merge-result.json').read_text());assert report['delta_l2']==2 and report['source_distance_l2']==8 and report['changed_elements']==4 and report['optimizer_steps']==0
        for name in ['a','b']:assert hashlib.sha256((root/name/'model.safetensors').read_bytes()).hexdigest()==before[name]
        for fail_name,values,expected in [('same',torch.tensor([[1.,2.],[3.,4.]]),'no actual weight change'),('invalid',torch.tensor([[float('nan'),2.],[3.,4.]]),'Non-finite')]:
            target=root/fail_name;target.mkdir();save_file({'weight':values},str(root/'b/model.safetensors'));owned=root/'runs'/fail_name;owned.mkdir();p={**plan,'output_path':'runs/'+fail_name,'source_signature':inventory(root/'b')[0]};path=owned/'merge-plan.json';path.write_text(json.dumps(p))
            try:
                with contextlib.redirect_stdout(io.StringIO()):worker.merge(path)
            except ValueError as error:assert expected in str(error),str(error)
            else:raise AssertionError('Invalid/no-effect fusion was accepted')
            assert not (owned/'model').exists()
    print('CPU merge checks passed: interpolation, SLERP/fallback, export, full delta, immutable inputs, no-effect and non-finite rejection')
if __name__=='__main__':check()
