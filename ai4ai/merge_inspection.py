"""Strict, framework-free compatibility inspection for owned model merging."""
import hashlib,json,math,struct
from pathlib import Path
from .model_inspection import inspect_model,compatible

ARCH_FIELDS=('model_type','vocab_size','hidden_size','intermediate_size','num_hidden_layers','num_attention_heads','num_key_value_heads','head_dim','hidden_act','rms_norm_eps','rope_theta','rope_scaling','max_position_embeddings','tie_word_embeddings','attention_bias','attention_dropout','sliding_window','use_sliding_window','max_window_layers','bos_token_id','eos_token_id')

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def tokenizer_behavior(tokenizer):
    # ByteLevel trim_offsets changes character-offset metadata, not token IDs.
    # ByteLevel decoding uses only the byte alphabet; its pre-tokenizer flags
    # are not decoder options. Preserve all fields that affect tokenization.
    def normalise(value,decoder=False):
        if isinstance(value,list):return [normalise(x,decoder) for x in value]
        if not isinstance(value,dict):return value
        if decoder and value.get('type')=='ByteLevel':return {'type':'ByteLevel'}
        return {k:normalise(v,decoder) for k,v in value.items() if not (value.get('type')=='ByteLevel' and k=='trim_offsets')}
    return {'model_parameters':{k:v for k,v in tokenizer.get('model',{}).items() if k!='vocab'},'normalizer':tokenizer.get('normalizer'),'pre_tokenizer':normalise(tokenizer.get('pre_tokenizer')),'post_processor':tokenizer.get('post_processor'),'decoder':normalise(tokenizer.get('decoder'),True),'added_tokens':tokenizer.get('added_tokens')}

def architecture(config):
    value={k:config.get(k) for k in ARCH_FIELDS if k not in {'rope_theta','rope_scaling'}}
    rope=dict(config.get('rope_parameters') or config.get('rope_scaling') or {})
    rope.setdefault('rope_theta',config.get('rope_theta',1000000));rope.setdefault('rope_type',rope.pop('type','default'))
    layers=config.get('layer_types')
    if layers is None:
        if config.get('use_sliding_window'):raise ValueError('Windowed Qwen3 merges require explicit layer_types for compatibility checks')
        layers=['full_attention']*config.get('num_hidden_layers',0)
    value['layer_types']=layers
    value['rope_parameters']=rope
    return value

def inventory(directory):
    directory=Path(directory);signature=inspect_model(directory);config=json.loads((directory/'config.json').read_text());tensors={}
    tokenizer=json.loads((directory/'tokenizer.json').read_text())
    for path in sorted(directory.glob('*.safetensors')):
        with path.open('rb') as stream:
            size=struct.unpack('<Q',stream.read(8))[0]
            if not 2<=size<=16*1024*1024:raise ValueError('Invalid safetensors header')
            header=json.loads(stream.read(size))
        for name,tensor in header.items():
            if name=='__metadata__':continue
            if name in tensors:raise ValueError('Duplicate tensor keys across weight files')
            shape=tensor['shape'];offset=tensor['data_offsets']
            if any(type(x)is not int or x<0 for x in shape):raise ValueError('Invalid tensor shape')
            count=math.prod(shape);width={'F32':4,'F16':2,'BF16':2}[tensor['dtype']]
            if len(offset)!=2 or offset[0]<0 or offset[1]-offset[0]!=count*width or offset[1]>path.stat().st_size-8-size:raise ValueError('Invalid tensor offsets')
            tensors[name]={'file':path.name,'shape':shape,'dtype':tensor['dtype'],'elements':count}
    if not tensors:raise ValueError('No mergeable tensors')
    aliases={}
    if config.get('tie_word_embeddings') and 'lm_head.weight' in tensors and 'model.embed_tokens.weight' in tensors:
        if tensors['lm_head.weight']['shape']!=tensors['model.embed_tokens.weight']['shape']:raise ValueError('Tied embedding/head shapes differ')
        aliases['lm_head.weight']={**tensors.pop('lm_head.weight'),'target':'model.embed_tokens.weight'}
    signature['parameters']=sum(v['elements'] for v in tensors.values())
    signature['stored_tied_aliases']=aliases
    signature.update(architecture=architecture(config),tensor_shapes_sha256=digest({k:v['shape'] for k,v in tensors.items()}),tensor_inventory_sha256=digest(tensors),tensor_count=len(tensors),largest_tensor_elements=max(v['elements'] for v in tensors.values()),tokenizer_behavior_sha256=digest(tokenizer_behavior(tokenizer)))
    return signature,tensors

def require_compatible(a,b):
    if not compatible(a,b) or a['tokenizer_behavior_sha256']!=b['tokenizer_behavior_sha256']:raise ValueError('Merge tokenizer token IDs or behavior differ')
    if a['architecture']!=b['architecture'] or a['tensor_shapes_sha256']!=b['tensor_shapes_sha256']:raise ValueError('Merge requires identical architectures, tensor keys and shapes; different model sizes cannot be averaged')
    if max(a['parameters'],b['parameters'])>2_000_000_000:raise ValueError('The first merge adapter supports unquantized Qwen3 models up to 2B')

def available_memory_bytes():
    try:
        fields=dict(line.split(':',1) for line in Path('/proc/meminfo').read_text().splitlines());available=int(fields['MemAvailable'].split()[0])*1024
        # Respect a container memory ceiling when present.
        for base in [Path('/sys/fs/cgroup'),Path('/sys/fs/cgroup/memory')]:
            current,maximum=base/'memory.current',base/'memory.max'
            if current.exists() and maximum.exists() and maximum.read_text().strip()!='max':available=min(available,int(maximum.read_text())-int(current.read_text()))
        return max(0,available)
    except (OSError,KeyError,ValueError):return None
