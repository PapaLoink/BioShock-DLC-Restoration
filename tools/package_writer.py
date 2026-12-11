"""Strict BSM logical package writer. No fallback copying Xbox object payloads.

The caller must provide little-endian payloads for every export and handle
all absolute pointers using the new logical offset. This module only rebuilds
the package envelope; passing the native control does not prove Xbox runtime
compatibility.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
from museum_voice import ci, compress
from pc_packages import check, inspect, unpack

def assemble(source, convert, extra_names=()):
    info=inspect(source,True)
    raw,_=unpack(source.read_bytes())
    order='>' if raw[0]==0x9e else '<'
    header=list(struct.unpack_from(order+'16I',raw))
    names=info['name_table']
    indices={n:i for i,n in enumerate(names)}
    check(len(indices)==len(names),'duplicate names')
    rows=info['export_table']
    out=bytearray(64)
    spans=[]
    oldpos=64
    def word(data):
        return data[::-1] if order=='>' else data
    for i,row in enumerate(rows,1):
        size,offset=row[-2:]
        check(size>0 and offset==oldpos,'unsupported export layout')
        oldpos+=size
        newpos=len(out)
        payload=convert(i,row,raw[offset:offset+size],newpos,order)
        check(isinstance(payload,(bytes,bytearray)) and len(payload)>0,
              f'missing converted export {i}: {row[0]}')
        spans.append((len(payload),newpos))
        out+=payload
    check(oldpos==header[4],'payload boundary')
    p=header[4]
    header[4]=len(out)
    encoding='utf-16be' if order=='>' else 'utf-16le'
    for name in names:
        data=name.encode(encoding)+bytes(2)
        n=ci(len(data)//2)
        check(raw[p:p+len(n)+len(data)]==n+data,'name encoding')
        p+=len(n)+len(data)
        out+=n+name.encode('utf-16le')+bytes(2)+word(raw[p:p+8])
        p+=8
    check(p==header[8],'name table boundary')
    # Append only; never renumber a source FName index.
    check(header[13]==1 and header[15]==len(names),'name generation count')
    added=set()
    for entry in extra_names:
        name,flags=entry['name'],entry['flags']
        check(name and name not in indices and name not in added,'duplicate appended name')
        check(0<=flags<2**64,'appended name flags')
        data=name.encode('utf-16le')+bytes(2)
        out+=ci(len(data)//2)+data+struct.pack('<Q',flags)
        added.add(name)
    header[3]+=len(added)
    header[15]+=len(added)
    header[8]=len(out)
    def copy_compact(value):
        nonlocal p
        c=ci(value)
        check(raw[p:p+len(c)]==c,'compact field mismatch')
        out.extend(c)
        p+=len(c)
    def copy_word(width=4):
        nonlocal p
        out.extend(word(raw[p:p+width]))
        p+=width
    for pkg,cls,outer,obj,num in info['import_table']:
        copy_compact(indices[pkg]);copy_word()
        copy_compact(indices[cls]);copy_word()
        copy_word()
        copy_compact(indices[obj]);copy_word()
    check(p==header[6],'import table boundary')
    header[6]=len(out)
    for row,(size,offset) in zip(rows,spans):
        name,num,cls,base,outer,oldsize,oldoffset=row
        copy_compact(cls);copy_compact(base)
        copy_word();copy_word()
        copy_compact(indices[name]);copy_word()
        copy_word(8)
        old=ci(oldsize)+ci(oldoffset)
        check(raw[p:p+len(old)]==old,'export span encoding')
        p+=len(old)
        out+=ci(size)+ci(offset)
        copy_word()
    check(p==len(raw),'export table boundary')
    struct.pack_into('<16I',out,0,*header)
    return out,info

def native_identity(i,row,data,newpos,order):
    check(order=='<' and newpos==row[-1],'identity requires unrelocated PC source')
    return data

def relocate_mesh(data, pointer_pos, oldpos, newpos):
    """The verified StaticMesh lazy end is 13 bytes after its pointer field."""
    data=bytearray(data)
    check(0<=pointer_pos<=len(data)-13,'mesh pointer bounds')
    old=struct.unpack_from('<I',data,pointer_pos)[0]
    check(old==oldpos+pointer_pos+13,'mesh pointer source mismatch')
    struct.pack_into('<I',data,pointer_pos,newpos+pointer_pos+13)
    return data

def control(source):
    out,info=assemble(source,native_identity)
    original,_=unpack(source.read_bytes())
    check(out==original,'native logical roundtrip differs')
    packed=compress(out)
    check(unpack(packed)[0]==out,'compressed roundtrip differs')
    with TemporaryDirectory(dir='.') as tmp:
        p=Path(tmp)/source.name
        p.write_bytes(packed)
        result=inspect(p,True)
        for field in ('name_table','import_table','export_table'):
            check(result[field]==info[field],'table mismatch '+field)
    print(source.name, len(info['export_table']), 'exports,',len(out),
          'logical bytes, byte-for-byte native roundtrip PASS')
    # A missing payload must fail rather than fall back to source bytes.
    try:
        assemble(source,lambda *args:None)
    except ValueError as err:
        check('missing converted export 1' in str(err),'unexpected failure')
    else:
        raise ValueError('missing export accepted')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source',type=Path)
    control(ap.parse_args().source)
