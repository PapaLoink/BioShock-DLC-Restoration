"""Finish MyLevel after the converted Havok containers. The MOPP stream is LE on both platforms."""
import math
from museum_physics import *

def suffix(data,info,order):
    a=Extra(data,info['name_table'],order)
    ex,im=info['export_table'],info['import_table']
    def reference(expected):
        ref=a.obj()
        check(-len(im)<=ref<=len(ex) and ref!=0,'invalid reference')
        if ref<0:kind=im[-ref-1][1]
        else:
            cls=ex[ref-1][2]
            seen=set()
            while cls>0:
                check(cls not in seen,'class cycle')
                seen.add(cls)
                cls=ex[cls-1][3]
            kind=im[-cls-1][3] if cls<0 else 'local'
        check(kind==expected or (expected=='StaticMeshActor' and kind in ('Projector','TelekinesisActorSpawner') and ref>0),'expected '+expected+' got '+kind)
        return ref
    check(a.fixed(1)==0,'collision flag')
    a.version(0)
    check(a.fixed(4)==1,'collision count')
    size=a.fixed(4)
    payload=a.take(size)
    x,y,z,scale,bytecount=struct.unpack_from('<4fI',payload)
    check(bytecount==size-20 and all(math.isfinite(v) for v in (x,y,z,scale)) and scale>0,'MOPP envelope')
    a.words(4)
    names=[]
    for _ in range(a.count()):
        length=a.count()
        start=a.pos
        a.words(length,2)
        check(length>1 and a.buf[a.pos-2:a.pos]==bytes(2),'texture path')
        names.append(a.buf[start:a.pos-2].decode('utf-16le'))
    a.fixed(4)
    reference('ZoneSoundPropagation')
    textures=a.count()
    for _ in range(textures):
        a.fixed(4)
        reference('Texture')
        a.words(10)
    actors=a.count()
    for _ in range(actors):
        a.fixed(4)
        reference('StaticMeshActor')
    secondary=a.count()
    for _ in range(secondary):
        a.fixed(4)
        reference('Texture')
        a.words(10)
    check(a.fixed(1)==0 and a.fixed(4)==1 and a.pos==len(data),'level end')
    return bytes(a.buf),dict(mopp_code_bytes=bytecount,origin=[x,y,z],scale=scale,
                             paths=len(names),texture_refs=textures,actor_refs=actors,secondary_textures=secondary)

def build_level(game):
    reports=json.loads((DEST/'level_extended_prefix.json').read_text())
    templates={}
    for mode,path,order in [('control',game/'Content/Maps/0-Lighthouse.bsm','<'),('museum',Path('xbox_ure/Maps/museum.bsm'),'>')]:
        r=reports[mode]
        tail,info=level(path,r)
        physics,rows=convert(tail,info,r['physics_container_count'],order,templates)
        data,summary=suffix(tail[len(physics):],info,order)
        check(suffix(data,info,'<')==(data,summary),'level suffix reparse')
        if mode=='control':check(physics+data==tail,'changed PC tail')
        print(mode,summary)
    prefix=(DEST/'level_physics_prefix.bin').read_bytes()
    metadata=json.loads((DEST/'level_physics_prefix.json').read_text())
    check(hashlib.sha256(prefix).hexdigest()==metadata['fragment_sha256'] and
          prefix[r['prefix_bytes']:]==physics and metadata['containers']==rows,'physics provenance')
    check(hashlib.sha256(prefix[:r['prefix_bytes']]).hexdigest()==r['fragment_sha256'],'level prefix hash')
    full=prefix+data
    idx=r['export']
    row=info['export_table'][idx-1]
    check(len(full)==row[-2],'source level length')
    digest=hashlib.sha256(full).hexdigest()
    report=dict(source_sha256=info['sha256'],fragment_sha256=digest,summary=summary,
                records=[dict(export=idx,kind='Level',name=row[0],offset=0,source_offset=row[-1],size=len(full),sha256=digest)])
    (DEST/'level.bin').write_bytes(full)
    (DEST/'level.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':build_level(Path(sys.argv[1]))
