"""Convert the supplied English voice banks, preserving their package-local identities."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib, subprocess, sys
from museum_voice import build, key
from museum_sound import decode
from pc_packages import check, inspect, unpack

def transcode(data):
    digest=hashlib.sha256(data).hexdigest()
    cache=Path('intermediate/voice_cache')/(digest+'.mp3')
    if cache.exists() and cache.with_suffix('.sha256').exists():
        payload=cache.read_bytes()
        if hashlib.sha256(payload).hexdigest()==cache.with_suffix('.sha256').read_text():
            return payload
    result=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-f','wav','-i','pipe:0',
                           '-map','0:a:0','-c:a','libmp3lame','-q:a','2','-write_xing','0',
                           '-id3v2_version','0','-f','mp3','pipe:1'],input=data,capture_output=True,
                           timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    check(result.returncode==0 and not result.stderr and result.stdout[:2] in (b'\xff\xfb',b'\xff\xf3',b'\xff\xe3'),
          digest+' '+str(result.stderr[:250]))
    cache.write_bytes(result.stdout)
    cache.with_suffix('.sha256').write_text(hashlib.sha256(result.stdout).hexdigest())
    return result.stdout

def convert(f,control,pool):
    info=inspect(f,True)
    raw,_=unpack(f.read_bytes())
    rows=info['export_table']
    clips={}
    for v in rows:
        if v[2]!=-2:continue
        k=key(v,rows)
        check(k[0].startswith('vo_') and k not in clips,'unexpected voice key')
        fmt,data=decode(raw,info,v,'>')
        check(fmt=='xma','expected Xbox voice')
        clips[k]=data
    unique=dict.fromkeys(clips.values())
    encoded=dict(zip(unique,pool.map(transcode,unique)))
    media={k:encoded[data] for k,data in clips.items()}
    out=Path('staging/Content/Maps')/f.name
    candidate=out.with_suffix('.candidate')
    build(f,control,candidate,media)
    pc=inspect(candidate,True)
    b,_=unpack(candidate.read_bytes())
    for v in pc['export_table']:
        if v[2]==-2:check(decode(b,pc,v,'<')==('mp',media[key(v,rows)]),'voice reparse')
    candidate.replace(out)
    print(out,len(media),'verified',flush=True)

if __name__=='__main__':
    control=Path(sys.argv[1])/'Content/Maps/0-Lighthouse_int.bsm'
    Path('intermediate/voice_cache').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for f in sorted(Path('xbox_ure/Maps').glob('ChallengeRoom*_int.bsm'),key=lambda p:p.stat().st_size):
            convert(f,control,pool)
