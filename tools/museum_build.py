"""Assemble only fully accounted-for Museum fragments, then validate the saved BSM."""
from pathlib import Path
from collections import Counter
import json,hashlib,struct
import museum_coverage,museum_sound,museum_texture,museum_skeletal
from pc_packages import check,unpack,inspect
from package_writer import assemble,relocate_mesh,compress
from geometry import Geometry

def build():
    root=Path('intermediate/museum')
    source=Path('xbox_ure/Maps/museum.bsm')
    museum_coverage.build()
    report=json.loads((root/'coverage.json').read_text())
    check(report['remaining']==0,'missing exports')
    lookup={}
    counters=Counter()
    for stem in report['fragments']:
        manifest=json.loads((root/(stem+'.json')).read_text())
        data=(root/(stem+'.bin')).read_bytes()
        if stem=='sound':extra=manifest['appended_names']
        cursor=0
        for r in sorted(manifest['records'],key=lambda r:r['offset']):
            check(cursor==r['offset'],'fragment gap/overlap')
            end=cursor+r['size']
            lookup[r['export']]=(stem,r,data[cursor:end])
            cursor=end
        check(cursor==len(data),'unused fragment bytes')
    def move(stem,r,payload,old,new):
        if stem=='textures':return museum_texture.relocate(payload,r['pointers'],old,new)
        if stem=='sound':return museum_sound.relocate(payload,r['pointer'],old,new)
        if stem=='skeletal':return museum_skeletal.relocate(payload,r['pointers'],old,new)
        if r.get('kind')=='StaticMesh':return relocate_mesh(payload,r['values']['bulk_pointer'],old,new)
        return payload
    def emit(i,row,original,new,order):
        stem,r,data=lookup[i]
        old=row[-1]
        check(old==r.get('source_offset',old),'source offset mismatch')
        result=move(stem,r,data,old,new)
        check(move(stem,r,result,new,old)==data,'inverse relocation')
        counters[stem]+=1
        return result
    logical,src=assemble(source,emit,extra)
    out=Path('staging/Content/Maps/museum.bsm')
    candidate=out.with_suffix('.candidate')
    candidate.write_bytes(compress(logical))
    check(unpack(candidate.read_bytes())[0]==logical,'saved logical bytes')
    info,textures,raw=museum_texture.scan(candidate)
    check(info['name_table']==src['name_table']+[e['name'] for e in extra],'name indices')
    check(info['import_table']==src['import_table'],'import graph')
    check(len(info['export_table'])==len(lookup),'export count')
    external=0
    for i,row in enumerate(info['export_table'],1):
        check(row[:5]==src['export_table'][i-1][:5],'export identity')
        stem,r,data=lookup[i]
        size,off=row[-2:]
        actual=raw[off:off+size]
        check(move(stem,r,actual,off,src['export_table'][i-1][-1])==data,'payload mismatch')
        if stem=='sound':
            fmt,media=museum_sound.decode(raw,info,row,'<')
            check(fmt==r['format'] and hashlib.sha256(media).hexdigest()==r['pc_media_sha256'],'sound mismatch')
        elif stem=='textures' and r['external']:
            ext=r['external']
            with (out.parent.parent/'BulkContent'/ext['file']).open('rb') as handle:
                handle.seek(ext['offset'])
                check(hashlib.sha256(handle.read(ext['size'])).hexdigest()==ext['sha256'],'bulk mismatch')
            external+=1
        elif r.get('kind')=='Model':
            a=Geometry(actual,info['name_table'],'<')
            a.model()
            if a.values['zones']:
                check((a.values['zones'],a.values['node_zone_mask'])==(3,6),
                      'Museum visibility zones do not match the Xbox map')
        elif r.get('kind')=='StaticMesh':
            a=Geometry(actual,info['name_table'],'<');a.offset=off;a.mesh()
            check(a.pos==size,'static mesh end')
    skeletal=museum_skeletal.read(candidate)
    summary=dict(sha256=info['sha256'],bytes=candidate.stat().st_size,logical_bytes=len(raw),
                 exports=info['exports'],imports=info['imports'],names=info['names'],
                 external_verified=external,texture_count=len(textures),skeletal_count=len(skeletal),fragments=counters)
    candidate.replace(out)
    (root/'assembly.json').write_text(json.dumps(summary,indent=2))
    print(summary)
if __name__=='__main__':build()
