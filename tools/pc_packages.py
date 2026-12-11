"""Inventory BioShock PC and Xbox URE packages. Reads only, writes JSON to stdout."""
from pathlib import Path
import argparse, hashlib, json, re, struct, zlib

def check(ok, message):
    if not ok:
        raise ValueError(message)

def unpack(b):
    order = ">" if b[:4]==bytes.fromhex("9e2a83c1") else "<"
    magic, version, flags = struct.unpack_from(order+"3I", b)
    ver,lic=version&65535,version>>16
    check((magic, ver, lic) == (0x9e2a83c1,141,56), "unsupported package signature/version")
    check(struct.unpack_from(order+"I",b,52)[0] == 1, "unexpected generation count")
    if not flags & 0x20000:
        return b, 0
    n = struct.unpack_from(order+"I",b,64)[0]
    check(0 < n <= (len(b)-68)//4, "bad block count")
    offsets = struct.unpack_from(order+f"{n}I",b,68)
    check(offsets[0] == 68+4*n, "bad block table")
    out = bytearray(b[:64])
    for i,(p,q) in enumerate(zip(offsets, offsets[1:]+(len(b),))):
        check(q-p == 4+struct.unpack_from(order+"I",b,p)[0], f"bad block length {i}")
        decoder = zlib.decompressobj()
        block = decoder.decompress(b[p+4:q],32769)
        check(decoder.eof and not decoder.unused_data and 0<len(block)<=32768 and
              (i==n-1 or len(block)==32768), f"bad stream {i}")
        out.extend(block)
    return out,n

def inspect(path, details=False):
    raw=path.read_bytes()
    b,blocks=unpack(raw)
    order=">" if raw[:4]==bytes.fromhex("9e2a83c1") else "<"
    encoding="utf-16be" if order==">" else "utf-16le"
    nc,p,ec,ep,ic,ip=struct.unpack_from(order+"6I",b,12)
    check(64<=p<=ip<=ep<=len(b),"bad table offsets")
    def compact():
        nonlocal p
        v=b[p]; p+=1
        x=v&63
        more=v&64
        shift=6
        while more:
            check(shift<=27,"invalid compact index")
            c=b[p]; p+=1
            x|=(c&127)<<shift
            more=c&128
            shift+=7
        return -x if v&128 else x
    names=[]
    for _ in range(nc):
        size=compact()*2
        check(size>=2 and b[p+size-2:p+size]==bytes(2),"bad name")
        names.append(b[p:p+size-2].decode(encoding))
        p+=size+8
    check(p==ip,"name table boundary")
    def fname():
        nonlocal p
        idx=compact()
        check(0<=idx<nc,"bad name index")
        number=struct.unpack_from(order+"I",b,p)[0]; p+=4
        return names[idx],number
    imports=[]
    for _ in range(ic):
        pkg,_=fname()
        cls,_=fname()
        outer=struct.unpack_from(order+"i",b,p)[0]; p+=4
        obj,num=fname()
        imports.append((pkg,cls,outer,obj,num))
    check(p==ep,"import table boundary")
    exports=[]
    for i in range(ec):
        cls,base=compact(),compact()
        outer=struct.unpack_from(order+"i",b,p)[0]
        p+=8
        obj,num=fname()
        p+=8
        size=compact()
        offset=compact() if size else 0
        p+=4
        check(0<=size and (not size or 64<=offset<=offset+size<=struct.unpack_from(order+"I",b,16)[0]),f"bad export {i} {obj} {size} {offset}")
        exports.append((obj,num,cls,base,outer,size,offset))
    check(p==len(b),f"export boundary {p} vs {len(b)}")
    references={}
    for obj,_,cls,_,outer,size,offset in exports:
        if obj!="ProcessedText" or outer<=0 or cls>=0 or imports[-cls-1][3]!="TextBuffer":
            continue
        p=offset+21
        length=compact()
        if length<=0 or p+length*2!=offset+size:
            continue
        source=b[p:p+length*2].decode(encoding,errors="replace")
        hits=re.findall(r"\b(?:\w*DownloadableContent\w*|DLContent\w*|DLCManager|DownloadedContent\w*|ContentPackages|ContentINIFiles|ChallengeRoom\w*)\b",source,re.I)
        if hits:
            references[exports[outer-1][0]]=sorted(set(hits))
    result=dict(sha256=hashlib.sha256(raw).hexdigest(),blocks=blocks,logical_bytes=len(b),
                names=nc,imports=ic,exports=ec,dlc_script_references=references,
                packages=sorted({obj for _,cls,outer,obj,_ in imports if cls=='Package' and not outer}),
                signals=[s for s in names if re.search('Downloadable|ChallengeRoom|BonusContent|^DLC|AssetCatalog|MountContent',s,re.I)])
    if details:
        result.update(name_table=names,import_table=imports,export_table=exports)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path,help="Steam BioShock directory, extracted URE directory or one package")
    parser.add_argument("--details",action="store_true",help="include name and import tables")
    args=parser.parse_args()
    root=args.source
    files=sorted([*root.glob("Content/Maps/*.bsm"),*root.glob("Builds/Release/*.U"),*root.glob("Content/System/*.u")]) if root.is_dir() else [root]
    if root.is_dir() and (root/"URE_DLC.ini").exists():
        files=sorted([*root.glob("Maps/*.bsm"),*root.glob("*.U")])
    if not files:
        parser.error("no packages found")
    report={}
    for f in files:
        try:
            report[f.relative_to(root.parent if root.is_file() else root).as_posix()]=inspect(f,args.details)
        except Exception as exc:
            raise ValueError(f"{f}: {exc}") from exc
    print(json.dumps(report,indent=2))
