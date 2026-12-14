"""Framework-free bounds and read-only tensor views for direct weight edits."""
import json, math, mmap, re, struct
from pathlib import Path

TARGET = re.compile(r'model\.layers\.\d+\.mlp\.down_proj\.weight')
OPERATORS = ['scale_columns', 'project_out', 'set_values']

def finite(value):
    try:return type(value) in {int,float} and math.isfinite(value)
    except OverflowError:return False

def indices(values, limit, maximum=64):
    if not isinstance(values,list) or not 1<=len(values)<=maximum or any(type(i)is not int or not 0<=i<limit for i in values) or len(set(values))!=len(values):
        raise ValueError(f'Choose 1..{maximum} distinct integer indices within the tensor shape')
    return values

def validate_ops(ops, tensors, parameters):
    if not isinstance(ops,list) or not 1<=len(ops)<=4:raise ValueError('Provide 1..4 explicit edit_ops with a reason for every operation')
    result=[];touched=0;occupied=set()
    for op in ops:
        if not isinstance(op,dict):raise ValueError('Each weight edit must be an object')
        kind=op.get('op');name=op.get('tensor')
        if kind not in OPERATORS or not isinstance(name,str) or not TARGET.fullmatch(name) or name not in tensors:
            raise ValueError('Edit only a catalogued Qwen3 MLP down_proj weight using a supported operator')
        shape=tensors[name]['shape']
        if len(shape)!=2:raise ValueError('Expected a matrix')
        reason=op.get('reason')
        if not isinstance(reason,str) or not 1<=len(reason.strip())<=1000:raise ValueError('Every edit needs a reason of 1..1000 characters')
        allowed={'op','tensor','reason'}|({'columns','factor'} if kind=='scale_columns' else {'columns','direction','strength'} if kind=='project_out' else {'entries'})
        if set(op)-allowed:raise ValueError('Unknown edit operation fields')
        value={'op':kind,'tensor':name,'reason':reason.strip()}
        if kind in {'scale_columns','project_out'}:
            columns=indices(op.get('columns'),shape[1]);value['columns']=columns
            coordinates={(name,'column',i) for i in columns}
            # Forbid mixing point writes and column edits on the same matrix.
            if any(k[0]==name and k[1]=='entry' for k in occupied):raise ValueError('Do not overlap edits on one matrix')
            touched+=shape[0]*len(columns)
            if kind=='scale_columns':
                factor=op.get('factor')
                if not finite(factor) or not 0<=factor<=2 or factor==1:raise ValueError('scale_columns factor must be finite in 0..2 and differ from 1')
                value['factor']=float(factor)
            else:
                strength=op.get('strength',1.)
                if not finite(strength) or not 0<strength<=1:raise ValueError('Projection strength must be finite in (0,1]')
                direction=op.get('direction')
                if not isinstance(direction,list) or len(direction)!=shape[0] or not all(finite(x) for x in direction) or not any(direction):
                    raise ValueError('project_out needs an explicit finite nonzero output-space direction matching tensor rows')
                norm=math.hypot(*direction)
                if not math.isfinite(norm) or norm<1e-12:raise ValueError('Direction has invalid norm')
                value.update(strength=float(strength),direction=[float(x)/norm for x in direction])
        else:
            entries=op.get('entries')
            if not isinstance(entries,list) or not 1<=len(entries)<=256:raise ValueError('set_values accepts 1..256 [row,column,value] entries')
            coordinates=set();normal=[]
            if any(k[0]==name and k[1]=='column' for k in occupied):raise ValueError('Do not overlap edits on one matrix')
            for item in entries:
                if not isinstance(item,list) or len(item)!=3 or type(item[0])is not int or type(item[1])is not int or not 0<=item[0]<shape[0] or not 0<=item[1]<shape[1] or not finite(item[2]) or abs(item[2])>100:
                    raise ValueError('Invalid [row,column,value] weight entry')
                key=(name,'entry',item[0],item[1])
                if key in coordinates:raise ValueError('Duplicate weight entries')
                coordinates.add(key);normal.append([item[0],item[1],float(item[2])])
            touched+=len(normal);value['entries']=normal
        if occupied & coordinates:raise ValueError('Overlapping edits are not allowed')
        occupied.update(coordinates);result.append(value)
    if touched>parameters*.01:raise ValueError('This adapter edits at most 1% of canonical stored model weights')
    return result,touched

def read_columns(directory, entry, name, columns, sample_rows):
    """Read only selected columns, without loading Torch or running the model."""
    path=Path(directory)/entry['file'];height,width=entry['shape'];dtype=entry['dtype'];size={'F32':4,'F16':2,'BF16':2}[dtype]
    with path.open('rb') as stream:
        header_size=struct.unpack('<Q',stream.read(8))[0];header=json.loads(stream.read(header_size));offset=8+header_size+header[name]['data_offsets'][0]
        with mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mapped:
            def get(row,col):
                at=offset+(row*width+col)*size
                if dtype=='BF16':return struct.unpack('<f',b'\0\0'+mapped[at:at+2])[0]
                return struct.unpack_from('<f' if dtype=='F32' else '<e',mapped,at)[0]
            stats=[]
            for col in columns:
                values=[get(row,col) for row in range(height)]
                if not all(math.isfinite(v) for v in values):raise ValueError('Non-finite tensor values')
                stats.append({'column':col,'l2':math.sqrt(sum(v*v for v in values)),'mean':sum(values)/height,'min':min(values),'max':max(values)})
            samples=[[get(row,col) for col in columns] for row in sample_rows]
    return {'columns':columns,'column_stats':stats,'sample_rows':sample_rows,'values':samples,'scope':'Exact stored values and column summaries only; no behavioral diagnosis or forward pass.'}
