"""Build the Museum English companion with native Steam voice records."""
from pathlib import Path
import struct, zlib, sys
from pc_packages import inspect, unpack, check

def ci(x):
    v=abs(x)
    out=bytearray([(128 if x<0 else 0)|(v&63)|(64 if v>=64 else 0)])
    v>>=6
    while v:
        out.append((v&127)|(128 if v>=128 else 0))
        v>>=7
    return out

def u(x):
    return struct.pack('<I',x)

def compress(buf):
    chunks=[]
    for p in range(64,len(buf),32768):
        chunk=zlib.compress(buf[p:p+32768])
        chunks.append(u(len(chunk))+chunk)
    table=bytearray(buf[:64])+u(len(chunks))
    pos=68+4*len(chunks)
    for chunk in chunks:
        table+=u(pos)
        pos+=len(chunk)
    return table+b''.join(chunks)

def key(row,rows):
    return rows[row[4]-1][0].casefold(),row[0].casefold(),row[1]

def build(src,donor,dest,media_by_key=None):
    r=inspect(src,True)
    d=inspect(donor,True)
    check(r['import_table']==d['import_table'],'incompatible imports')
    b,_=unpack(src.read_bytes())
    db,_=unpack(donor.read_bytes())
    big=b[:4]==bytes.fromhex('9e2a83c1')
    order='>' if big else '<'
    def swap(data):
        return data[::-1] if big else data
    rows=r['export_table']
    native=d['export_table']
    voices={key(v,native):v for v in native if v[2]==-2}
    check(len(voices)==sum(v[2]==-2 for v in native),'ambiguous donor')
    head=list(struct.unpack_from(order+'16I',b))
    names=r['name_table']
    check(names[:3]==['None','xma' if big else 'mp','CheckpointType'],'unexpected sound names')
    indices={name:i for i,name in enumerate(names)}
    check(len(indices)==len(names),'duplicate name')
    out=bytearray(64)
    records=[]
    count=0
    for v in rows:
        name,num,cls,base,outer,size,off=v
        data=b[off:off+size]
        check(data[:8]==struct.pack(order+'II',4,3),'unexpected object preamble')
        pos=len(out)
        if cls==-2 and media_by_key is not None:
            from museum_sound import encode
            check(big and rows[outer-1][0].lower().startswith('vo_'),'voice package only')
            payload,_=encode('mp',media_by_key[key(v,rows)],['None','mp'],pos)
            count+=1
        elif cls==-2:
            match=voices[key(v,rows)]
            start=match[-1]
            payload=bytearray(db[start:start+match[-2]])
            check(payload[8:18]==bytes(5)+b'\x01'+u(4) and payload[18:22]==u(start+len(payload)),'unexpected donor sound')
            payload[18:22]=u(pos+len(payload))
            count+=1
        elif cls==-4:
            check(size==23 and data[8:14]==b'\x02'+bytes(4)+b'\x22' and data[18:]==bytes(5),'package properties')
            payload=u(4)+u(3)+data[8:14]+swap(data[14:18])+data[18:]
        elif cls==-5:
            check(data[8:13]==bytes(5) and data[13:].startswith(ci(count)),'container')
            payload=u(4)+u(3)+data[8:]
        else:
            raise ValueError(name)
        out+=payload
        records.append((len(payload),pos))
    p=head[4]
    head[4]=len(out)
    for i,name in enumerate(names):
        n=len(name.encode('utf-16le'))//2+1
        check(b[p:p+len(ci(n))]==ci(n),'name length')
        p+=len(ci(n))+2*n
        encoded=('mp' if i==1 else name).encode('utf-16le')+bytes(2)
        out+=ci(len(encoded)//2)+encoded+swap(b[p:p+8])
        p+=8
    check(p==head[8],'name boundary')
    head[8]=len(out)
    for pkg,cls,outer,obj,num in r['import_table']:
        for name in (pkg,cls):
            out+=ci(indices[name])+u(0)
        out+=struct.pack('<i',outer)+ci(indices[obj])+u(num)
    check(out[head[8]:]==db[struct.unpack_from('<I',db,32)[0]:struct.unpack_from('<I',db,24)[0]],'native import encoding')
    head[6]=len(out)
    p=struct.unpack_from(order+'I',b,24)[0]
    for v,(size,pos) in zip(rows,records):
        name,num,cls,base,outer,oldsize,oldpos=v
        prefix=ci(cls)+ci(base)
        check(b[p:p+len(prefix)]==prefix,'class prefix')
        p+=len(prefix)
        out+=prefix+swap(b[p:p+4])+swap(b[p+4:p+8])
        p+=8
        idx=ci(indices[name])
        check(b[p:p+len(idx)]==idx,'export name')
        p+=len(idx)
        out+=idx+u(num)+swap(b[p+4:p+12])
        p+=12
        old=ci(oldsize)+ci(oldpos)
        check(b[p:p+len(old)]==old,'export bounds')
        p+=len(old)
        out+=ci(size)+ci(pos)+swap(b[p:p+4])
        p+=4
    check(p==len(b),'trailing export bytes')
    struct.pack_into('<16I',out,0,*head)
    if not big:
        check(out==db,'PC round trip differs')
    packed=compress(out)
    check(unpack(packed)[0]==out,'compression round trip')
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(packed)
    result=inspect(dest,True)
    check(result['import_table']==r['import_table'] and [v[:5] for v in result['export_table']]==[v[:5] for v in rows],'object graph changed')
    print(dest,count,'voices',len(packed),'bytes',result['sha256'])

if __name__=='__main__':
    from tempfile import TemporaryDirectory
    pc=Path(sys.argv[1])/'Content/Maps/0-Lighthouse_int.bsm'
    with TemporaryDirectory(dir='.') as temp:
        build(pc,pc,Path(temp)/'reference.bsm')
    build(Path('xbox_ure/Maps/museum_int.bsm'),pc,Path('staging/Content/Maps/museum_int.bsm'))
