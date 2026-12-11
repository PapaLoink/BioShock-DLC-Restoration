"""Use checked native LOD streams with Museum-owned references and relocated lazy arrays."""
from pathlib import Path
import hashlib,json,struct,sys
from museum_extras import Extra
from pc_packages import inspect,unpack,check

def split(d,off,names,order):
    a=Extra(d,names,order)
    a.preamble();a.props()
    a.words(6);a.fixed(1);a.words(4);a.version(5)
    for _ in range(a.count()):a.obj()
    a.words(13)
    bones=[]
    for _ in range(a.count()):
        bones.append(a.name().casefold())
        a.words(14)
    a.fixed(4);a.fixed(1)
    for _ in range(2):
        for _ in range(a.count()):bones.append(a.name().casefold())
    a.words(a.count()*12)
    lods=a.count()
    check(lods in (1,4),'LOD count')
    start=a.pos
    check(a.fixed(4)==4 and a.fixed(4)==3,'LOD version')
    word=struct.Struct(order+'I')
    ptrs=[j for j in range(start,len(d)-12) if word.unpack_from(d,j)[0]==off+j+13]
    check(len(ptrs)==(15 if lods==1 else 30) and all(d[j+12]==0 for j in ptrs),'lazy array layout')
    if lods==1:
        check(a.count()==1,'rigid section count')
        a.words(9,2)
        a.words(a.count(),2)
        indices=a.count()
        index_start=a.pos
        a.words(indices,2)
        a.fixed(4)
        check(a.count()==0,'soft vertex stream')
        vertices=a.count()
        check(indices%3==0 and all(t[0]<vertices for t in struct.iter_unpack('<H',a.buf[index_start:index_start+indices*2])),'rigid index')
        for _ in range(vertices):
            a.words(8)
            a.fixed(1)
        a.words(4)
        check(a.take(13)==bytes(13),'rigid trailer')
        for j,p in enumerate(ptrs):
            if j==5:check(a.fixed(1)==0,'LOD separator')
            check(a.pos==p and a.fixed(4)==off+p+13,'rigid lazy offset')
            check(a.fixed(4)==0,'rigid lazy flags')
            a.fixed(4)
            check(a.count()==0,'rigid lazy size')
    end=ptrs[-1]+13
    a.pos=end
    check(a.take(5)==bytes(5),'collision prefix')
    for _ in range(a.count()):
        a.name();a.words(6);a.version(1);a.fixed(1);a.obj()
    for _ in range(a.count()):a.obj()
    check(a.count()==0,'auxiliary array')
    a.obj()
    check(a.count()==0,'auxiliary data')
    for _ in range(a.count()):a.obj()
    a.words(a.count()*3)
    check(a.pos==len(d),'skeletal boundary')
    return a,start,end,ptrs,bones

def read(path,keys=None):
    info=inspect(path,True)
    b,_=unpack(path.read_bytes())
    ex,im=info['export_table'],info['import_table']
    order='>' if b[0]==158 else '<'
    out={}
    for i,(name,num,cls,base,outer,size,off) in enumerate(ex,1):
        if cls>=0 or im[-cls-1][3]!='SkeletalMesh':continue
        key=(ex[outer-1][0].casefold(),name.casefold(),num)
        if keys is not None and key not in keys:continue
        check(key not in out,'duplicate skeletal key')
        d=b[off:off+size]
        a,start,end,ptrs,bones=split(d,off,info['name_table'],order)
        check(all(-len(im)<=ref<=len(ex) for ref in a.refs),'skeletal reference')
        if order=='<':check(a.buf==d,'donor changed')
        out[key]=(i,off,a,start,end,ptrs,bones)
    return out

def normalized(record):
    _,_,a,start,end,ptrs,_=record
    data=a.buf[start:end]
    for p in ptrs:data[p-start:p-start+4]=bytes(4)
    return data

def equivalence(x,y):
    # Determine whether the native stream can be reached by endian swaps alone.
    if len(x)!=len(y):return -1
    reach=bytearray(len(x)+1)
    reach[0]=1
    last=0
    for i in range(len(x)):
        if not reach[i]:continue
        last=i
        for w in (1,2,4):
            if i+w<=len(x) and x[i:i+w][::-1]==y[i:i+w]:reach[i+w]=1
    return len(x) if reach[-1] else last

def donors(game):
    x=read(Path('xbox_ure/Maps/museum.bsm'))
    p=read(game/'Content/Maps/0-Lighthouse.bsm',x)
    second={k for k in x if k[1] in ('playercameraanim','newplayerhands')}
    p.update(read(game/'Content/Maps/2-SubBay.bsm',second))
    return x,p,second

def relocate(data,pointers,old,new):
    out=bytearray(data)
    for j in pointers:
        check(struct.unpack_from('<I',out,j)[0]==old+j+13,'skeletal pointer')
        struct.pack_into('<I',out,j,new+j+13)
    return out

def build(game):
    x,p,second=donors(game)
    path=Path('xbox_ure/Maps/museum.bsm')
    names=inspect(path,True)['name_table']
    rows=[]
    blob=bytearray()
    for key,record in x.items():
        i,off,a,start,end,ptrs,bones=record
        donor_id,_,native,s,t,dp,dbones=p[key]
        check(bones==dbones and [j-start for j in ptrs]==[j-s for j in dp],'LOD topology')
        left,right=normalized(record),normalized(p[key])
        check(equivalence(left,right)==len(left),'LOD differences '+str(key))
        data=a.buf[:start]+native.buf[s:t]+a.buf[end:]
        for j in ptrs:struct.pack_into('<I',data,j,off+j+13)
        moved=relocate(data,ptrs,off,64)
        other,ss,tt,pp,bb=split(moved,64,names,'<')
        check((ss,tt,pp,bb,other.refs)==(start,end,ptrs,bones,a.refs),'skeletal reparse')
        check(relocate(moved,ptrs,64,off)==data,'skeletal inverse')
        rows.append(dict(export=i,kind='SkeletalMesh',name=key[1],offset=len(blob),size=len(data),
                         source_offset=off,refs=a.refs,pointers=ptrs,donor_export=donor_id,
                         donor='2-SubBay.bsm' if key in second else '0-Lighthouse.bsm',
                         sha256=hashlib.sha256(data).hexdigest()))
        blob+=data
    check(len(rows)==21,'skeletal count')
    out=Path('intermediate/museum')
    report=dict(records=rows,source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                fragment_sha256=hashlib.sha256(blob).hexdigest())
    (out/'skeletal.bin').write_bytes(blob)
    (out/'skeletal.json').write_text(json.dumps(report,indent=2))
    print(len(rows),len(blob),report['fragment_sha256'])

if __name__=='__main__':build(Path(sys.argv[1]))
