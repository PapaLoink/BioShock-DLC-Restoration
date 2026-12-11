"""Use local native models only after checking the Xbox LOD, skeleton and Havok fixups."""
import json,struct,sys
from pathlib import Path
from hashlib import sha256
from pc_packages import inspect,unpack,check
import museum_animation as anim
import museum_skeletal as sk
from challenge_animation import convert as convert_animation

def digest(data):return sha256(data).hexdigest()

def models(f,needed=None):
    info=inspect(f,True)
    raw,_=unpack(f.read_bytes())
    order='>' if raw[0]==158 else '<'
    ex=info['export_table']
    for j,v in enumerate(ex,1):
        if v[2]>=0:continue
        kind=info['import_table'][-v[2]-1][3]
        if kind not in ('SkeletalMesh','AnimationPackageWrapper'):continue
        key=(kind,ex[v[4]-1][0].casefold(),v[0].casefold(),v[1])
        if needed is not None and key not in needed:continue
        d=raw[v[-1]:sum(v[-2:])]
        try:
            if kind=='SkeletalMesh':
                rec=(j,v[-1],*sk.split(d,v[-1],info['name_table'],order))
            else:
                a=sk.Extra(d,info['name_table'],order)
                a.preamble()
                check(a.name()=='None','wrapper properties')
                a.version(1)
                check(a.count()==len(d)-a.pos,'wrapper boundary')
                body=bytes(a.buf[a.pos:])
                rec=(j,v[-1],bytes(a.buf[:a.pos]),body,anim.sections(body,order),
                     anim.fixups(body,order),struct.unpack_from(order+'3I',body,28))
        except (ValueError,IndexError,struct.error) as exc:
            if order=='>':print(f.name,key,str(exc),flush=True)
            continue
        yield key,rec,info['name_table'],info['sha256']

def match(key,x,p,names):
    if key[0]=='AnimationPackageWrapper':
        if x[2]!=p[2] or x[4:]!=p[4:]:return
        return p[2]+p[3],[]
    j,off,a,start,end,ptrs,bones=x
    _,_,native,s,t,dp,dbones=p
    if bones!=dbones or [v-start for v in ptrs]!=[v-s for v in dp]:return
    left,right=sk.normalized(x),sk.normalized(p)
    if sk.equivalence(left,right)!=len(left):return
    data=a.buf[:start]+native.buf[s:t]+a.buf[end:]
    for pos in ptrs:struct.pack_into('<I',data,pos,off+pos+13)
    moved=sk.relocate(data,ptrs,off,off+4096)
    other,ss,tt,pp,bb=sk.split(moved,off+4096,names,'<')
    check((ss,tt,pp,bb,other.refs)==(start,end,ptrs,bones,a.refs),'LOD reparse')
    return data,ptrs

def build(game):
    pending={};outputs={}
    for room in ('Decoy','Combat','Electric'):
        path=Path('xbox_ure/Maps')/('ChallengeRoom'+room+'.bsm')
        for key,row,names,source in models(path):
            pending.setdefault(key,[]).append((path.stem,row,names))
            outputs.setdefault(path.stem,(source,[],bytearray()))
    for f in sorted((game/'Content/Maps').glob('*.bsm')):
        if '_' in f.name or f.stem.lower() in ('entry','museum'):continue
        if f.name=='0-Lighthouse.bsm':
            for key in list(pending):
                if key[1]!='dlc_elec_ferriswheel_cars':continue
                for room,x,names in pending[key]:
                    _,rows,blob=outputs[room]
                    if key[0]=='AnimationPackageWrapper':
                        ctrl=next(v for k,v in anim.wrappers(f).items() if k[0]=='enginesink')
                        payload=x[2]+convert_animation(x[3],ctrl[-1])
                        pointers=[]
                    else:
                        payload=x[2].buf
                        pointers=x[5]
                        check(sk.split(payload,x[1],names,'<')[3:]==(pointers,x[6]),'wheel reparse')
                    rows.append(dict(export=x[0],kind=key[0],source_offset=x[1],offset=len(blob),
                                     size=len(payload),sha256=digest(payload),pointers=pointers))
                    blob.extend(payload)
                del pending[key]
        for key,donor,_,source in models(f,pending):
            for item in pending[key][:]:
                room,x,names=item
                if key[0]=='AnimationPackageWrapper' and key[1] in ('aggressorbabyjane','gatherergirl'):
                    if f.name!='1-Medical.bsm':continue
                    result=x[2]+convert_animation(x[3],donor[3]),[]
                else:
                    result=match(key,x,donor,names)
                if result is None:continue
                payload,pointers=result
                _,rows,blob=outputs[room]
                rows.append(dict(export=x[0],kind=key[0],source_offset=x[1],offset=len(blob),
                      size=len(payload),sha256=digest(payload),donor=f.name,donor_sha256=source,
                      donor_export=donor[0],pointers=pointers))
                blob.extend(payload)
                pending[key].remove(item)
            if not pending[key]:del pending[key]
        print(f.name,len(pending),'unmatched keys',flush=True)
        if not pending:break
    for room,(source,rows,blob) in outputs.items():
        dest=Path('intermediate')/room
        (dest/'models.bin').write_bytes(blob)
        report=dict(source_sha256=source,fragment_sha256=digest(blob),records=rows,
                    unmatched=[key for key,items in pending.items() if any(it[0]==room for it in items)])
        (dest/'models.json').write_text(json.dumps(report,indent=1))
        print(room,len(rows),report['unmatched'],flush=True)

if __name__=='__main__':build(Path(sys.argv[1]))
