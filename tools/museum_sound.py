"""Construct native PC Sound fragments from matching local PC asset paths.

Donors are matched by full outer chain, name and instance, not by export ID.
Audio content equivalence with the Xbox recording has not been established.
The native format names must be appended during final package assembly.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
from museum_properties import Tagged
from museum_voice import ci
from pc_packages import inspect, unpack, check

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sounds(info):
    ex,im=info['export_table'],info['import_table']
    result={}
    for i,v in enumerate(ex,1):
        if v[2]>=0 or im[-v[2]-1][3]!='Sound':continue
        path=[(v[0].casefold(),v[1])]
        outer=v[4]
        seen={i}
        while outer>0:
            check(outer not in seen and outer<=len(ex),'invalid outer chain')
            seen.add(outer)
            t=ex[outer-1]
            path.append((t[0].casefold(),t[1]))
            outer=t[4]
        check(outer==0,'nonlocal sound outer')
        key=tuple(reversed(path))
        check(key not in result,'ambiguous sound path')
        result[key]=(i,v)
    return result

def decode(raw,info,row,order):
    size,off=row[-2:]
    a=Tagged(raw[off:off+size],info['name_table'],order)
    a.preamble();a.props()
    check(a.pos==13 and a.buf[8:13]==bytes(5),'sound property header')
    fmt=a.name()
    check(struct.unpack_from('<I',a.buf,a.pos-4)[0]==(4 if fmt=='mp' else 0),'sound format instance')
    pointer=a.pos
    check(a.fixed(4)==off+size and a.fixed(4)==0,'sound lazy end/flags')
    count=a.fixed(4)
    check(a.count()==count==len(a.buf)-a.pos,'sound byte array boundary')
    media=bytes(a.buf[a.pos:])
    if fmt=='wav' or fmt=='xma':
        check(media[:4]==b'RIFF' and media[8:12]==b'WAVE','RIFF header')
        check(struct.unpack_from('<I',media,4)[0]+8==len(media),'RIFF size')
    elif fmt=='mp':
        check(media[:2] in (b'\xff\xfb',b'\xff\xf3',b'\xff\xe3') or media[:3]==b'ID3','MPEG header')
    else:raise ValueError('unsupported sound format '+fmt)
    return fmt,media

def encode(fmt,media,names,offset):
    result=bytearray(struct.pack('<II',4,3)+bytes(5))
    result+=ci(names.index(fmt))+struct.pack('<I',4 if fmt=='mp' else 0)
    pointer=len(result)
    result+=struct.pack('<III',0,0,len(media))+ci(len(media))+media
    struct.pack_into('<I',result,pointer,offset+len(result))
    return result,pointer

def relocate(data,pointer,oldpos,newpos):
    data=bytearray(data)
    check(0<=pointer<=len(data)-4,'sound pointer bounds')
    check(struct.unpack_from('<I',data,pointer)[0]==oldpos+len(data),'sound pointer mismatch')
    struct.pack_into('<I',data,pointer,newpos+len(data))
    return data

def build(pc):
    source=Path('xbox_ure/Maps/museum.bsm')
    info=inspect(source,True)
    raw,_=unpack(source.read_bytes())
    wanted=sounds(info)
    names=info['name_table'][:]
    extra=[n for n in ('mp','wav') if n not in names]
    names+=extra
    matches={};donors={};controls=Counter()
    for f in ('0-Lighthouse.bsm','4-Recreation.bsm'):
        path=pc/'Content/Maps'/f
        native=inspect(path,True)
        db,_=unpack(path.read_bytes())
        donors[f]=native['sha256']
        for key,(i,row) in sounds(native).items():
            fmt,media=decode(db,native,row,'<')
            record,_=encode(fmt,media,native['name_table'],row[-1])
            check(record==db[row[-1]:sum(row[-2:])],'native sound roundtrip')
            controls[f]+=1
            if key in wanted and key not in matches:
                matches[key]=(f,i,fmt,media)
    check(len(matches)==len(wanted),'missing donor paths')
    records=[];blob=bytearray();stats=Counter()
    for key,(i,row) in sorted(wanted.items(),key=lambda item:item[1][0]):
        fmt,src_media=decode(raw,info,row,'>')
        check(fmt=='xma','unexpected Xbox media format')
        f,donor_id,fmt,media=matches[key]
        data,pointer=encode(fmt,media,names,row[-1])
        check(relocate(relocate(data,pointer,row[-1],row[-1]+4096),pointer,row[-1]+4096,row[-1])==data,
              'sound relocation inverse')
        # Reparse the assembled record at logical offset zero.
        moved=relocate(data,pointer,row[-1],0)
        check(decode(moved,dict(name_table=names),(*row[:5],len(moved),0),'<')==(fmt,media),'sound reparse')
        records.append(dict(export=i,name=row[0],source_offset=row[-1],offset=len(blob),size=len(data),
                            pointer=pointer,format=fmt,donor=f,donor_export=donor_id,
                            sha256=digest(data),source_media_sha256=digest(src_media),pc_media_sha256=digest(media)))
        blob+=data;stats[fmt]+=1
    report=dict(source_sha256=info['sha256'],donors=donors,native_controls=controls,
                appended_names=[dict(name=n,flags=0x70010) for n in extra],
                original_name_count=len(info['name_table']),converted=stats,
                fragment_bytes=len(blob),fragment_sha256=digest(blob))
    dest=Path('intermediate/museum')
    (dest/'sound.bin').write_bytes(blob)
    (dest/'sound.json').write_text(json.dumps(dict(**report,records=records),indent=2),encoding='utf-8')
    check((dest/'sound.bin').read_bytes()==blob,'sound output verification')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pc',type=Path)
    build(ap.parse_args().pc)
