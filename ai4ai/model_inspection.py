"""Read local model metadata/safetensors headers without importing ML runtimes."""
import hashlib
import json
import math
from pathlib import Path
import struct

def inspect_model(directory):
    directory=Path(directory);config=json.loads((directory/'config.json').read_text())
    if config.get('model_type')!='qwen3' or config.get('is_encoder_decoder') or config.get('quantization_config'):
        raise ValueError('The single-device RL/OPD backend currently supports unquantized Qwen3 causal models')
    files=sorted(directory.glob('*.safetensors'))
    if not files:raise ValueError('RL/OPD requires local safetensors model weights')
    parameters=0;metadata=[]
    for path in files:
        with path.open('rb') as stream:
            length=struct.unpack('<Q',stream.read(8))[0]
            if not 2<=length<=16*1024*1024:raise ValueError('Invalid model tensor header')
            header=json.loads(stream.read(length))
        for name,tensor in header.items():
            if name=='__metadata__':continue
            if tensor['dtype'] not in {'BF16','F16','F32'}:raise ValueError('Unsupported model tensor dtype')
            parameters+=math.prod(tensor['shape'])
        stat=path.stat();metadata.append([path.name,stat.st_size,stat.st_mtime_ns])
    tokenizer=json.loads((directory/'tokenizer.json').read_text())
    vocabulary={'vocab':tokenizer['model']['vocab'],'added_tokens':[[x['id'],x['content']] for x in tokenizer.get('added_tokens',[])]}
    signature=hashlib.sha256(json.dumps(vocabulary,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {'parameters':parameters,'vocab_size':config['vocab_size'],'tokenizer_signature':signature,'eos_token_id':config.get('eos_token_id'),'weight_metadata':metadata,'config_sha256':hashlib.sha256((directory/'config.json').read_bytes()).hexdigest()}

def compatible(student,teacher):
    return all(student[key]==teacher[key] for key in ['vocab_size','tokenizer_signature','eos_token_id'])
