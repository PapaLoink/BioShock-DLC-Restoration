"""Decode the validated structural prefix of MyLevel, leaving its tail unconverted.

The versioned word arrays are inferred from matching record boundaries in both
PC and Xbox maps. Their runtime semantics are not yet established.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from geometry import Geometry
from pc_packages import inspect, unpack, check

def parse(path):
    info=inspect(path,True)
    raw,_=unpack(path.read_bytes())
    ex,im=info['export_table'],info['import_table']
    def kind(ref):
        check(0<ref<=len(ex),'invalid local reference')
        cls=ex[ref-1][2]
        return im[-cls-1][3] if cls<0 else 'local class'
    i,row=next((i,v) for i,v in enumerate(ex,1) if v[0]=='MyLevel' and kind(i)=='Level')
    order='>' if raw[0]==0x9e else '<'
    original=raw[row[-1]:sum(row[-2:])]
    a=Geometry(original,info['name_table'],order)
    def decode(a):
        a.preamble()
        a.props()
        n=a.fixed(4)
        check(n==a.fixed(4) and n<=len(ex),'actor count')
        roster=[a.ci() for _ in range(n)]
        check(all(0<=r<=len(ex) for r in roster),'actor reference')
        check(roster and kind(roster[0])=='LevelInfo','level info reference')
        roster_end=a.pos
        def string():
            n=a.count()
            start=a.pos
            a.words(n,2)
            if not n:return ''
            check(a.buf[a.pos-2:a.pos]==bytes(2),'URL terminator')
            return a.buf[start:a.pos-2].decode('utf-16le')
        url=[string() for _ in range(4)]
        options=[string() for _ in range(a.count())]
        port,valid,major,minor=[a.fixed(4) for _ in range(4)]
        check((port,valid,major,minor)==(8888,1,4,19),'level header')
        model=a.ci()
        check(kind(model)=='Model','level BSP model')
        check(a.take(22)==bytes(22),'unrecognized level fields')
        group=a.ci()
        check(kind(group)=='ActorGroup' and ex[group-1][4]==i,'actor group linkage')
        embedded=[]
        for _ in range(a.count()):
            check([a.fixed(4),a.fixed(4)]==[4,1],'level texture version')
            ref=a.ci()
            check(kind(ref)=='Texture','level texture reference')
            embedded.append(ref)
        arrays=[]
        for _ in range(a.count()):
            check([a.fixed(4),a.fixed(4)]==[4,2],'level array version')
            count=a.count()
            check(count<=65535,'array count exceeds observed chunk limit')
            arrays.append(dict(offset=a.pos,count=count))
            a.words(count)
        for _ in range(2):
            a.words(6)
            check(a.fixed(1) in (0,1),'level bounds validity')
        ref_count=a.count()
        refs=[a.ci() for _ in range(ref_count)]
        check(all(-len(im)<=ref<=len(ex) for ref in refs),'level reference table bounds')
        pack_count=a.count()
        check(pack_count>0 and a.buf[a.pos:a.pos+8]==struct.pack(order+'II',4,1),
              'physics packfile container boundary')
        return dict(reference_count=ref_count,physics_container_count=pack_count,
                    export=i,roster_count=n,roster_end=roster_end,url=url,options=options,
                    port=port,model=model,actor_group=group,arrays=arrays,level_textures=embedded,
                    prefix_bytes=a.pos,remaining_bytes=len(a.buf)-a.pos)
    report=decode(a)
    fragment=bytes(a.buf[:a.pos])
    native=Geometry(fragment,info['name_table'],'<')
    # Decode with the original-length tail still present, but never translate it.
    native.buf.extend(original[a.pos:])
    check(decode(native)==report and native.buf[:native.pos]==fragment,'prefix reparse')
    if order=='<':
        check(fragment==original[:a.pos],'native prefix changed')
    report.update(source=str(path),source_sha256=info['sha256'],
                  fragment_sha256=hashlib.sha256(fragment).hexdigest())
    return report,fragment

def build(pc):
    control,_=parse(pc/'Content/Maps/0-Lighthouse.bsm')
    museum,fragment=parse(Path('xbox_ure/Maps/museum.bsm'))
    dest=Path('intermediate/museum')
    old=(dest/'level_prefix.bin').read_bytes()
    check(fragment[:museum['roster_end']]==old,'previous roster prefix differs')
    (dest/'level_extended_prefix.bin').write_bytes(fragment)
    (dest/'level_extended_prefix.json').write_text(json.dumps(dict(control=control,museum=museum),indent=2),encoding='utf-8')
    print(json.dumps(dict(control=control,museum=museum),indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pc',type=Path)
    build(ap.parse_args().pc)
