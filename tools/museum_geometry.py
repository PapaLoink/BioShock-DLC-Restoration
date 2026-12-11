"""Build validated Museum geometry fragments, never a loadable map.

Usage: python museum_geometry.py "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Bioshock"
The mesh lazy pointer retains its source logical offset until package assembly.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
from geometry import Geometry, records
from pc_packages import check, inspect

METHODS = {'StaticMesh':'mesh', 'HkMeshProxy':'proxy',
           'StaticMeshInstance':'instance', 'Polys':'polys', 'Model':'model'}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def scan(path, strict=False):
    info=inspect(path,True)
    ex,im=info['export_table'],info['import_table']
    def kind(ref):
        if ref==0:
            return 'null'
        check(-len(im)<=ref<=len(ex),'object index outside table')
        if ref<0:
            return im[-ref-1][1]
        cls=ex[ref-1][2]
        return im[-cls-1][3] if cls<0 else ex[cls-1][0] if cls else 'Class'

    counts=Counter()
    unsupported=[]
    converted=[]
    blob=bytearray()
    for i,k,name,parent,a in records(path):
        if k not in METHODS:
            continue
        original=bytes(a.buf)
        method=METHODS[k]
        try:
            getattr(a,method)()
            b=Geometry(a.buf,a.names,'<')
            b.offset=a.offset
            getattr(b,method)()
            check(b.buf==a.buf and b.values==a.values,'little-endian reparse mismatch')
            if a.order=='<':
                check(a.buf==original,'native payload changed')
            if k=='StaticMesh':
                check(kind(a.values['proxy']) in ('HkMeshProxy','null'),'proxy reference')
                # Rebase the verified lazy pointer and reparse at a different offset.
                from package_writer import relocate_mesh
                pointer=a.values['bulk_pointer']
                moved=relocate_mesh(a.buf,pointer,a.offset,a.offset+4096)
                relocated=Geometry(moved,a.names,'<')
                relocated.offset=a.offset+4096
                relocated.mesh()
                check(relocated.values==a.values,'relocated mesh metadata')
                check(relocate_mesh(moved,pointer,a.offset+4096,a.offset)==a.buf,
                      'mesh relocation inverse')
            elif k=='StaticMeshInstance':
                check(kind(a.values['mesh'])=='StaticMesh','mesh reference')
                for lightmap in a.values['lightmaps']:
                    check(all(kind(ref)=='Light' for ref in lightmap['refs']),'light reference')
            elif k=='Model':
                check(kind(a.values['poly'])=='Polys','BSP polygon reference')
                allowed={'material_refs':{'null','Shader','Texture','FluidShader'},
                         'actor_refs':{'null','Brush'},
                         'zone_refs':{'null','ZoneInfo','SkyZoneInfo'},
                         'light_refs':{'null','CubemapProbe'},
                         'other_refs':{'null','Light'},
                         'layer_refs':{'null','Light'},
                         'atlas_refs':{'Texture'}}
                for field,kinds in allowed.items():
                    check(all(kind(ref) in kinds for ref in a.values[field]),'BSP '+field)
        except (ValueError,IndexError,struct.error) as err:
            unsupported.append(dict(export=i,kind=k,name=name,error=str(err),position=a.pos))
            continue
        row=dict(export=i,kind=k,name=name,parent=parent,source_offset=a.offset,
                 offset=len(blob),size=len(a.buf),sha256=sha(a.buf),values=a.values)
        converted.append(row)
        blob+=a.buf
        counts[k]+=1

    meshes={r['export']:r['values']['vertices'] for r in converted if r['kind']=='StaticMesh'}
    linked=0
    for r in converted:
        if r['kind']=='StaticMeshInstance' and r['values']['mesh'] in meshes:
            check(r['values']['vertices']==meshes[r['values']['mesh']],
                  'instance vertex count mismatch: '+str(r['export']))
            linked+=1
    expected=Counter(kind(i) for i in range(1,len(ex)+1) if kind(i) in METHODS)
    check(sum(expected.values())==len(converted)+len(unsupported),'coverage mismatch')
    if strict:
        check(not unsupported,'unsupported Museum records: '+str(unsupported[:5]))
        check(linked==counts['StaticMeshInstance'],'Museum instance missing converted mesh')
    report=dict(source=str(path),source_sha256=info['sha256'],expected=expected,
                converted=counts,unsupported=unsupported,linked_instances=linked)
    return report,converted,blob

def build(pc):
    source=Path('xbox_ure/Maps/museum.bsm')
    control,_,_=scan(pc/'Content/Maps/0-Lighthouse.bsm')
    museum,rows,blob=scan(source,strict=True)
    dest=Path('intermediate/museum')
    dest.mkdir(parents=True,exist_ok=True)
    (dest/'geometry.bin').write_bytes(blob)
    manifest=dict(control=control,museum=museum,fragment_sha256=sha(blob),
                  fragment_bytes=len(blob),records=rows,
                  relocation_note='StaticMesh bulk_pointer must be rebased to final export logical offset.')
    (dest/'geometry.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    check(sha((dest/'geometry.bin').read_bytes())==manifest['fragment_sha256'],'fragment write mismatch')
    for r in rows:
        check(sha(blob[r['offset']:r['offset']+r['size']])==r['sha256'],'record hash mismatch')
    print(json.dumps(dict(control=control,museum=museum,bytes=len(blob),sha256=sha(blob)),indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pc',type=Path)
    build(parser.parse_args().pc)
