"""Compare tiled Xbox texture mip chains with installed PC equivalents."""
from bulk_catalog import *
from pc_packages import unpack,inspect
from functools import lru_cache
import zlib,hashlib

def dimensions(path):
    r=inspect(path,True)
    b,_=unpack(path.read_bytes())
    ex=r['export_table']
    tags=[ci(r['name_table'].index(s))+bytes(4)+b'\x01' for s in ('Format','UBits','VBits')]
    result={}
    for name,num,cls,_,outer,size,off in ex:
        if cls>=0 or r['import_table'][-cls-1][3]!='Texture':continue
        pkg=ex[outer-1]
        while pkg[4]>0:pkg=ex[pkg[4]-1]
        k=((name+(str(num-1) if num else '')).casefold(),pkg[0].casefold(),0)
        data=b[off:off+min(1600,size)]
        if all(t in data for t in tags):
            fmt,u,v=[data[data.index(t)+len(t)] for t in tags]
            result[k]=(fmt,1<<u,1<<v)
    return result

def inflate(f,row):
    f.seek(row[3])
    data=f.read(row[5])
    packed,size=struct.unpack_from('>II',data)
    n=(size+32767)//32768
    p=8+8*n
    check(size==row[4] and packed+p==len(data),'bulk header')
    out=bytearray()
    for i in range(n):
        c,d=struct.unpack_from('>II',data,8+i*8)
        chunk=zlib.decompress(data[p:p+c])
        check(len(chunk)==d,'bulk size')
        out+=chunk
        p+=c
    check(p==len(data) and len(out)==size,'bulk boundary')
    return out

@lru_cache(None)
def addresses(w,h,pitch):
    width=(w+31)&~31
    log=pitch.bit_length()-1
    result=[]
    for y in range(h):
        for x in range(w):
            macro=((x>>5)+(y>>5)*(width>>5))<<(log+7)
            micro=((x&7)+((y&6)<<2))<<log
            a=macro+((micro&~15)<<1)+(micro&15)+((y&8)<<(3+log))+((y&1)<<4)
            result.append(((a&~511)<<3)+((a&448)<<2)+(a&63)+((y&16)<<7)+((((y&8)>>2)+(x>>3))&3)*64)
    return result

def linear(data,shape):
    fmt,w,h=shape
    pitch={3:8,7:16,8:16,12:16}[fmt]
    p=0
    out=bytearray()
    while p<len(data):
        check(min(w,h)>=4,'unexpected mip count')
        a,b=w//4,h//4
        for pos in addresses(a,b,pitch):
            out.extend(data[p+pos:p+pos+pitch])
        p+=((a+31)&~31)*((b+31)&~31)*pitch
        w//=2
        h//=2
    check(p==len(data),'mip span')
    out[::2],out[1::2]=out[1::2],out[::2]
    return out


def encode_catalog(header,files):
    result=bytearray(header)+ci(len(files))
    def string(s):
        data=s.encode('utf-16le')+bytes(2)
        return ci(len(data)//2)+data
    for file,(stamp,rows) in files.items():
        result+=stamp+string(file)+ci(len(rows))
        for name,pkg,*fields in rows:
            result+=string(name)+string(pkg)+struct.pack('<5I',*fields)
    return result

def build(pc,xb,out):
    import shutil
    pc=pc/'Content/BulkContent'
    header,files=catalog(pc/'Catalog.bdc')
    check(encode_catalog(header,files)==(pc/'Catalog.bdc').read_bytes(),'native catalog round trip')
    _,x=catalog(xb/'BulkContent/Catalog.bdc')
    sources={}
    for file,(_,rr) in files.items():
        for r in rr:sources[key(r)]=(file,r)
    dyn='DynamicBulkFileTextures.blk'
    existing={key(r) for r in files[dyn][1]}
    out.mkdir(parents=True,exist_ok=True)
    report={}
    all_shapes={}
    def convert(file,rows,shapes,append=False):
        stats=Counter()
        records=[]
        if append:
            shutil.copyfile(pc/file,out/file)
        with (xb/'BulkContent'/file).open('rb') as f,(out/file).open('r+b' if append else 'wb') as g:
            g.seek(0,2)
            for r in rows:
                k=key(r)
                s=shapes[k]
                raw=inflate(f,r)
                ref=None
                if k in sources:
                    source,q=sources[k]
                    with (pc/source).open('rb') as original:
                        original.seek(q[3])
                        ref=original.read(q[5])
                if s[0]==5:
                    check(ref is not None and s==(5,32,32) and k[0]=='whitetexture','unknown format 5')
                    data=ref
                    stats['native_donor']+=1
                else:
                    data=linear(raw,s)
                    if ref is None:stats['no_pc_reference']+=1
                    elif ref==data:stats['identical']+=1
                    elif ref.endswith(data):stats['identical_lower_mips']+=1
                    else:stats['different_from_pc']+=1
                pos=max(32768,(g.tell()+32767)&~32767)
                g.seek(pos)
                g.write(data)
                records.append((*r[:3],pos,len(data),len(data),r[6]))
        if append:files[file][1].extend(records)
        else:files[file]=(x[file][0][::-1],records)
        report[file]=dict(records=len(records),checks=stats,bytes=(out/file).stat().st_size)
        print(file,report[file],flush=True)
    for level in ['Museum','ChallengeRoomCombat','ChallengeRoomDecoy','ChallengeRoomElectric']:
        shapes=dimensions(xb/'Maps'/(level+'.bsm'))
        for k,s in list(shapes.items()):
            if k[1]=='lightmaps_bsp':shapes[(k[0],level.lower(),k[2])]=s
        all_shapes.update(shapes)
        file=level+'Level.blk'
        convert(file,x[file][1],shapes)
    missing=[r for r in x[dyn][1] if key(r) not in existing and key(r) in all_shapes]
    convert(dyn,missing,all_shapes,True)
    target=out/'Catalog.bdc'
    target.write_bytes(encode_catalog(header,files))
    check(catalog(target)==(header,files),'catalog reconstruction')
    for file,(_,rr) in files.items():
        path=(out/file) if (out/file).exists() else (pc/file)
        size=path.stat().st_size
        end=0
        for r in rr:
            check(r[3]>=end and r[3]+r[5]<=size and r[4]==r[5],file+' invalid range')
            end=r[3]+r[5]
    Path('bulk_checks.json').write_text(json.dumps(report,indent=2))

if __name__=='__main__':
    build(Path(sys.argv[1]),Path('xbox_ure'),Path('staging/Content/BulkContent'))
