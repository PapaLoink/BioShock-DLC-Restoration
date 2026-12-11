"""Verify fragment manifests and regenerate the list of unconverted Museum exports."""
from collections import Counter
from pathlib import Path
import hashlib
import json
from pc_packages import inspect, check

def digest(data):
    return hashlib.sha256(data).hexdigest()

def build():
    dest=Path('intermediate/museum')
    info=inspect(Path('xbox_ure/Maps/museum.bsm'),True)
    ex,im=info['export_table'],info['import_table']
    ids=set()
    stats={}
    for stem in ('actors','geometry','properties','sound','textures','classes','extras','animations','level','skeletal'):
        manifest=json.loads((dest/(stem+'.json')).read_text())
        blob=(dest/(stem+'.bin')).read_bytes()
        rows=manifest['records']
        current={r['export'] for r in rows}
        check(len(current)==len(rows) and not ids&current,'duplicate export '+stem)
        check(all(1<=i<=len(ex) for i in current),'export index '+stem)
        if 'source_sha256' in manifest:
            check(manifest['source_sha256']==info['sha256'],'source hash '+stem)
        if 'fragment_sha256' in manifest:
            check(digest(blob)==manifest['fragment_sha256'],'fragment hash '+stem)
        for row in rows:
            start,size=row['offset'],row['size']
            check(0<=start<=start+size<=len(blob),'fragment bounds '+stem)
            if 'sha256' in row:
                check(digest(blob[start:start+size])==row['sha256'],'record hash '+stem)
        ids|=current
        stats[stem]=dict(records=len(current),bytes=len(blob))
    remaining=Counter()
    sizes=Counter()
    outstanding=[]
    for i,v in enumerate(ex,1):
        if i in ids:continue
        kind=im[-v[2]-1][3] if v[2]<0 else 'Class' if v[2]==0 else 'local:'+ex[v[2]-1][0]
        remaining[kind]+=1
        sizes[kind]+=v[-2]
        outstanding.append(dict(export=i,name=v[0],kind=kind,size=v[-2],source_offset=v[-1]))
    report=dict(source_sha256=info['sha256'],fragments=stats,converted=len(ids),total=len(ex),
                remaining=len(outstanding),remaining_classes=remaining,remaining_bytes_by_class=sizes,
                outstanding=outstanding)
    (dest/'coverage.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='outstanding'},indent=2))

if __name__=='__main__':build()
