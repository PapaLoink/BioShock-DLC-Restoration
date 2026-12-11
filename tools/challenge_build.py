"""Build complete Challenge Room packages. Do not install untested candidates."""
import json,sys
from pathlib import Path
from challenge_rooms import ROOMS,sha
from package_writer import assemble,compress,relocate_mesh
from pc_packages import inspect,unpack,check
from bulk_catalog import catalog
from museum_bulk import encode_catalog
import museum_texture,museum_sound,museum_skeletal

def build(room):
    check(room in ROOMS,'room')
    name='ChallengeRoom'+room
    dest=Path('intermediate')/name
    source=Path('xbox_ure/Maps')/(name+'.bsm')
    report=json.loads((dest/'coverage.json').read_text())
    check(not report['remaining'] and report['source_sha256']==sha(source.read_bytes()),'source or records incomplete')
    buf=(dest/'records.bin').read_bytes()
    check(sha(buf)==report['fragment_sha256'],'fragment hash')
    rows=report['records']
    check(len(rows)==report['total'],'fragment count')
    def relocate(r,payload,old,new):
        if r['kind']=='Texture':return museum_texture.relocate(payload,r['pointers'],old,new)
        if r['kind']=='StaticMesh':return relocate_mesh(payload,r['bulk_pointer'],old,new)
        if r['kind']=='Sound':return museum_sound.relocate(payload,r['pointer'],old,new)
        if r['kind']=='SkeletalMesh':return museum_skeletal.relocate(payload,r['pointers'],old,new)
        return payload
    def emit(j,row,original,off,order):
        r=rows[j-1]
        check(order=='>' and j==r['export'] and row[-1]==r['source_offset'],'source identity')
        payload=buf[r['offset']:r['offset']+r['size']]
        check(sha(payload)==r['sha256'],'record hash')
        return relocate(r,payload,row[-1],off)
    raw,src=assemble(source,emit,report['appended_names'])
    candidate=dest/(name+'.candidate')
    candidate.write_bytes(compress(raw))
    check(unpack(candidate.read_bytes())[0]==raw,'compressed bytes')
    info=inspect(candidate,True)
    check(info['import_table']==src['import_table'] and len(info['export_table'])==len(rows),'object tables')
    bulk=Path('staging/Content/BulkContent')
    for v,orig,r in zip(info['export_table'],src['export_table'],rows):
        check(v[:5]==orig[:5],'object identity')
        payload=raw[v[-1]:sum(v[-2:])]
        check(sha(relocate(r,payload,v[-1],orig[-1]))==r['sha256'],'inverse relocation')
        if r['kind']=='Sound':museum_sound.decode(raw,info,v,'<')
        if r.get('external'):
            e=r['external']
            with (bulk/e['file']).open('rb') as fp:
                fp.seek(e['offset'])
                check(sha(fp.read(e['size']))==e['sha256'],'external texture hash')
    h,files=catalog(bulk/'Catalog.bdc')
    selected={k:v for k,v in files.items() if not k.startswith('ChallengeRoom') or k==name+'Level.blk'}
    c=dest/'Catalog.bdc'
    c.write_bytes(encode_catalog(h,selected))
    check(catalog(c)==(h,selected) and len(selected)==18,'room catalog')
    candidate.replace(dest/source.name)
    print(name,len(rows),info['sha256'],len(report['missing_classes']),'unresolved class imports')

if __name__=='__main__':build(sys.argv[1])
