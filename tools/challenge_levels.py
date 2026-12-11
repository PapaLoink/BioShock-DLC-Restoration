"""Build level fragments with PC type tables and validate all embedded Havok sections."""
from pathlib import Path
import json,sys,struct,hashlib
from museum_level import parse
from museum_physics import convert,translate
from museum_level_finish import suffix
from pc_packages import inspect,unpack,check

def native_templates(game):
    templates={}
    magic=bytes.fromhex('57e0e05710c0c010')
    for f in sorted((game/'Content/Maps').glob('*.bsm')):
        if '_' in f.name or f.stem.lower() in ('museum','entry'):continue
        raw,_=unpack(f.read_bytes())
        start=0
        while True:
            pos=raw.find(magic,start)
            if pos<0:break
            start=pos+8
            if raw[pos+16:pos+20]!=bytes([4,1,0,1]) or raw[pos+20:pos+24]!=bytes([3,0,0,0]):continue
            end=pos+struct.unpack_from('<I',raw,pos+180)[0]+struct.unpack_from('<I',raw,pos+204)[0]
            if end>len(raw) or end<pos+208:continue
            pack=raw[pos:end]
            if b'hkConvexShape' not in pack[208:608]:continue
            try:translate(pack,'<',templates)
            except (ValueError,struct.error,IndexError) as exc:
                if 'inconsistent' in str(exc):raise
        print(f.name,len(templates),flush=True)
        if any(key[1][1]==400 and any(c[1]==b'hkSphereShape' for c in key[0]) for key in templates):break
    return templates

def build(f,templates):
    r,prefix=parse(f)
    info=inspect(f,True)
    raw,_=unpack(f.read_bytes())
    v=info['export_table'][r['export']-1]
    t=raw[v[-1]+len(prefix):sum(v[-2:])]
    d,rows=convert(t,info,r['physics_container_count'],'>',templates)
    check(convert(d,info,len(rows),'<',{})==(d,rows),'native physics reparse')
    end,summary=suffix(t[len(d):],info,'>')
    check(suffix(end,info,'<')==(end,summary),'level tail reparse')
    payload=prefix+d+end
    check(len(payload)==v[-2],'level boundary')
    dest=Path('intermediate')/f.stem
    dest.mkdir(exist_ok=True)
    (dest/'level.bin').write_bytes(payload)
    report=dict(source_sha256=info['sha256'],export=r['export'],summary=summary,
                sha256=hashlib.sha256(payload).hexdigest(),level_textures=r['level_textures'],containers=rows)
    (dest/'level.json').write_text(json.dumps(report,indent=1))
    print(f.name,len(rows),summary,flush=True)

if __name__=='__main__':
    templates=native_templates(Path(sys.argv[1]))
    for room in ('Decoy','Combat','Electric'):
        build(Path('xbox_ure/Maps')/('ChallengeRoom'+room+'.bsm'),templates)
