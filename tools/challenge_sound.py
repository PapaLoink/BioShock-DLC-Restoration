"""Transcode the supplied Xbox sound records without adding or replacing any clips."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from challenge_voice import transcode
from museum_sound import decode, encode, digest, sounds, relocate
from pc_packages import inspect,unpack,check
import json

def build(f,pool):
    info=inspect(f,True)
    raw,_=unpack(f.read_bytes())
    names=info['name_table']+['mp']
    check('mp' not in info['name_table'],'unexpected format name')
    rows=list(sounds(info).values())
    clips=[]
    for j,v in rows:
        fmt,clip=decode(raw,info,v,'>')
        check(fmt=='xma','unexpected media')
        clips.append(clip)
    unique=dict.fromkeys(clips)
    media=dict(zip(unique,pool.map(transcode,unique)))
    data=bytearray()
    records=[]
    for (j,v),clip in zip(rows,clips):
        payload,pointer=encode('mp',media[clip],names,v[-1])
        moved=relocate(payload,pointer,v[-1],0)
        check(decode(moved,dict(name_table=names),(*v[:5],len(moved),0),'<')==('mp',media[clip]),'reparse')
        records.append(dict(export=j,kind='Sound',offset=len(data),source_offset=v[-1],size=len(payload),
                            pointer=pointer,sha256=digest(payload),source_media_sha256=digest(clip)))
        data.extend(payload)
    dest=Path('intermediate')/f.stem
    (dest/'sound.bin').write_bytes(data)
    check(digest((dest/'sound.bin').read_bytes())==digest(data),'sound readback')
    (dest/'sound.json').write_text(json.dumps(dict(source_sha256=info['sha256'],records=records,
          fragment_sha256=digest(data),appended_names=[dict(name='mp',flags=0x70010)]),indent=1))
    print(f.name,len(records),len(data),flush=True)

if __name__=='__main__':
    Path('intermediate/voice_cache').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for room in ('Decoy','Combat','Electric'):
            build(Path('xbox_ure/Maps')/('ChallengeRoom'+room+'.bsm'),pool)
