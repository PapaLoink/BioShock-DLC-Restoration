"""Convert the Museum's two observed Havok 4.1 convex collision layouts."""
import hashlib,json,struct,sys
from pathlib import Path
from museum_animation import sections,fixups
from museum_extras import Extra
from pc_packages import check,inspect,unpack

DEST=Path('intermediate/museum')

def level(path,report):
    info=inspect(path,True)
    check(info['sha256']==report['source_sha256'],'map hash')
    b,_=unpack(path.read_bytes())
    v=info['export_table'][report['export']-1]
    raw=b[v[-1]:sum(v[-2:])]
    return raw[report['prefix_bytes']:],info

def names(data,order):
    end=struct.unpack_from(order+'I',data,132)[0]
    p=208
    out=[]
    while p+5<end and data[p:p+4]!=b'\xff'*4:
        tag=struct.unpack_from(order+'I',data,p)[0]
        check(data[p+4]==9,'class marker')
        stop=data.index(0,p+5,end)
        out.append((tag,bytes(data[p+5:stop])))
        p=stop+1
    check(all(c==255 for c in data[p:end]),'class table padding')
    return tuple(out)

def translate(data,order,templates):
    layout=sections(data,order)
    check([s[0] for s in layout]==['__classnames__','__data__','__types__'],'physics layout')
    key=(names(data,order),layout[0],layout[2],struct.unpack_from(order+'5I',data,20))
    start=struct.unpack_from(order+'I',data,132)[0]
    stop=struct.unpack_from(order+'I',data,180)[0]
    if order=='<':
        template=(bytes(data[:132]),bytes(data[160:180]),bytes(data[208:start]),bytes(data[stop:]))
        check(templates.setdefault(key,template)==template,'inconsistent PC type data')
    h,tag,classes,types=templates[key]
    out=bytearray(data)
    out[:132]=h
    out[160:180]=tag
    for p in (132,180):
        struct.pack_into('<7I',out,p,*struct.unpack_from(order+'7I',data,p))
    out[208:start]=classes
    out[stop:]=types
    # Convex/list instances contain aligned float/int32 fields and fixup words.
    if order=='>':
        check(layout[0][1] in (192,240,304,400),'unhandled shape type')
        for j in range(4):out[start+j:stop:4]=data[start+3-j:stop:4]
    check(sections(out,'<')==layout and names(out,'<')==key[0],'packfile reparse')
    check(fixups(data,order)==fixups(out,'<'),'relocation mismatch')
    if order=='<':check(data==out,'PC packfile changed')
    return out

def convert(tail,info,count,order,templates):
    a=Extra(tail,info['name_table'],order)
    rows=[]
    for _ in range(count):
        a.version(1)
        ref=a.obj()
        im=info['import_table']
        check(-len(im)<=ref<=len(info['export_table']) and ref!=0,'mesh reference')
        if ref<0:kind=im[-ref-1][1]
        else:
            cls=info['export_table'][ref-1][2]
            kind=im[-cls-1][3] if cls<0 else None
        check(kind=='StaticMesh','unexpected shape owner')
        size=a.count()
        start=a.pos
        source=a.take(size)
        data=translate(source,order,templates)
        a.buf[start:a.pos]=data
        instances=a.fixed(4)
        check(instances in (0,1),'unknown transform count')
        a.words(20 if instances else 3)
        rows.append(dict(mesh=ref,offset=start,size=size,instances=instances,
                         sha256=hashlib.sha256(data).hexdigest()))
    check(a.fixed(4)==40100,'post-physics version')
    return bytes(a.buf[:a.pos]),rows

def build(game):
    reports=json.loads((DEST/'level_extended_prefix.json').read_text())
    templates={}
    for key,path,order in [('control',game/'Content/Maps/0-Lighthouse.bsm','<'),('museum',Path('xbox_ure/Maps/museum.bsm'),'>')]:
        report=reports[key]
        tail,info=level(path,report)
        data,rows=convert(tail,info,report['physics_container_count'],order,templates)
        check(convert(data,info,len(rows),'<',{})==(data,rows),'PC roundtrip')
        if key=='control':check(data==tail[:len(data)],'PC changed')
        print(key,len(rows),len(data),len(tail)-len(data))
    prefix=(DEST/'level_extended_prefix.bin').read_bytes()
    check(hashlib.sha256(prefix).hexdigest()==report['fragment_sha256'],'prefix hash')
    merged=prefix+data
    summary=dict(source_sha256=info['sha256'],export=report['export'],prefix_bytes=len(merged),
                 remaining_bytes=len(tail)-len(data),fragment_sha256=hashlib.sha256(merged).hexdigest(),
                 physics_offset=len(prefix),containers=rows)
    (DEST/'level_physics_prefix.bin').write_bytes(merged)
    (DEST/'level_physics_prefix.json').write_text(json.dumps(summary,indent=2))

if __name__=='__main__':build(Path(sys.argv[1]))
