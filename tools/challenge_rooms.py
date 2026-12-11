"""Translate verified Challenge Room records. Never publish partial maps to Steam."""
import hashlib, json, struct, sys
from pathlib import Path
from collections import Counter
from pc_packages import inspect, unpack, check
from museum_extras import Extra, SPECIAL, ACTORS
from museum_classes import ClassRecord
from museum_geometry import METHODS
from geometry import Geometry
import museum_texture

ROOMS = ('Decoy','Electric','Combat')
def sha(b):
    return hashlib.sha256(b).hexdigest()

def convert(room):
    name='ChallengeRoom'+room
    path=Path('xbox_ure/Maps')/(name+'.bsm')
    dest=Path('intermediate')/name
    dest.mkdir(exist_ok=True)
    info=inspect(path,True)
    ex,im=info['export_table'],info['import_table']
    raw,_=unpack(path.read_bytes())
    gaps=set(json.loads(Path('class_gaps.json').read_text())[path.name]['xbox_only'])
    missing={}
    for j,(_,typ,parent,label,_) in enumerate(im,1):
        if typ=='Class' and parent<0:
            key=im[-parent-1][3]+'.'+label
            if key in gaps:missing[-j]=key
    check(set(missing.values())==gaps,'class gap list changed')
    rows=[]; errors=[]; blob=bytearray(); parts={}
    if not (dest/'textures.json').exists() or '--textures' in sys.argv:
        tinfo,tx,_=museum_texture.scan(path)
        museum_texture.build_fragments(tinfo,tx,name,dest,partial=True)
    appended=[]
    for stem in ('textures','sound','level','models'):
        manifest=dest/(stem+'.json')
        if not manifest.exists():continue
        meta=json.loads(manifest.read_text())
        buf=(dest/(stem+'.bin')).read_bytes()
        check(meta['source_sha256']==info['sha256'],'source mismatch '+stem)
        if stem=='level':
            check(sha(buf)==meta['sha256'],'level digest')
            items=[dict(export=meta['export'],offset=0,size=len(buf),sha256=meta['sha256'],kind='Level')]
        else:
            check(sha(buf)==meta['fragment_sha256'],'fragment digest '+stem)
            items=meta['records']
        if stem=='sound':appended=meta['appended_names']
        for item in items:
            idx=item['export']
            check(idx not in parts and 1<=idx<=len(ex),'duplicate or invalid specialized record')
            payload=buf[item['offset']:item['offset']+item['size']]
            check(len(payload)==item['size'] and sha(payload)==item['sha256'],'record digest')
            parts[idx]=(item,payload)
    for j,v in enumerate(ex,1):
        label,num,cls,base,parent,size,off=v
        kind=im[-cls-1][3] if cls<0 else 'Class' if not cls else 'local:'+ex[cls-1][0]
        src=raw[off:off+size]
        def parse(buf,order):
            reader=ClassRecord if not cls else Geometry if kind in METHODS else Extra
            a=reader(buf,info['name_table'],order)
            a.offset=off
            if not cls:a.convert(v,im)
            elif kind in METHODS:getattr(a,METHODS[kind])()
            elif kind in SPECIAL|ACTORS:a.convert(kind)
            elif buf[:16]==struct.pack(order+'4I',4,3,4,1):
                a.convert('Light')  # shared actor frame and 4.5 trailer
                check(a.refs[:3]==[cls,cls,j],'actor state frame references')
            else:a.record(kind)
            check(a.pos==len(buf),'record boundary')
            if isinstance(a,Geometry) and not isinstance(a,Extra) and cls:a.refs=[]
            check(all(-len(im)<=ref<=len(ex) for ref in a.refs),'reference bounds')
            return a
        try:
            meta={}
            if j in parts:
                t,payload=parts[j]
                check(t.get('kind','Texture')==kind and t.get('source_offset',off)==off,'fragment identity')
                meta={k:t[k] for k in ('pointer','pointers','external') if k in t}
            elif kind in ('Sound','Texture','Level','SkeletalMesh','AnimationPackageWrapper'):
                raise ValueError('requires specialized conversion')
            else:
                a=parse(src,'>')
                b=parse(a.buf,'<')
                check(a.buf==b.buf and a.refs==b.refs and a.values==b.values,'native reparse')
                payload=a.buf
                if kind=='StaticMesh':meta['bulk_pointer']=a.values['bulk_pointer']
            rows.append(dict(export=j,kind=kind,offset=len(blob),source_offset=off,size=len(payload),sha256=sha(payload),**meta))
            blob+=payload
        except (ValueError,IndexError,KeyError,struct.error) as exc:
            errors.append(dict(export=j,kind=kind,name=label,size=size,error=str(exc)))
    check(len(rows)+len(errors)==len(ex),'partition')
    (dest/'records.bin').write_bytes(blob)
    check(sha((dest/'records.bin').read_bytes())==sha(blob),'fragment readback')
    report=dict(source_sha256=info['sha256'],fragment_sha256=sha(blob),total=len(ex),converted=len(rows),appended_names=appended,
                remaining=len(errors),missing_classes={key:[j for j,r in enumerate(ex,1) if r[2]==idx] for idx,key in missing.items()},
                errors=Counter(r['error'] for r in errors),remaining_classes=Counter(r['kind'] for r in errors),
                outstanding=errors,records=rows)
    (dest/'coverage.json').write_text(json.dumps(report,indent=1))
    print(name,len(rows),len(ex),report['errors'].most_common(12),flush=True)

if __name__=='__main__':
    for room in [a for a in sys.argv[1:] if a!='--textures'] or ROOMS:
        check(room in ROOMS,'unknown room')
        convert(room)
