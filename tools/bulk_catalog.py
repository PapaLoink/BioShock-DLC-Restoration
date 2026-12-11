"""Read BioShock bulk texture catalogs on both platforms."""
from pathlib import Path
from collections import defaultdict,Counter
import struct,sys,json
from pc_packages import check
from museum_voice import ci

def catalog(path):
    b=path.read_bytes()
    check(b[0] in (0,1),'platform')
    order='>' if b[0] else '<'
    enc='utf-16be' if b[0] else 'utf-16le'
    p=13
    def index():
        nonlocal p
        x=b[p]&63
        more=b[p]&64
        p+=1
        shift=6
        while more:
            x|=(b[p]&127)<<shift
            more=b[p]&128
            shift+=7
            p+=1
        return x
    def string():
        nonlocal p
        n=index()
        p+=2*n
        check(n and b[p-2:p]==bytes(2),'unterminated string')
        return b[p-2*n:p-2].decode(enc)
    files={}
    for _ in range(index()):
        stamp=b[p:p+8]
        p+=8
        file=string()
        rows=[]
        for _ in range(index()):
            obj,pkg=string(),string()
            fields=struct.unpack_from(order+'5I',b,p)
            p+=20
            rows.append((obj,pkg,*fields))
        files[file]=(stamp,rows)
    check(p==len(b),'catalog boundary')
    return b[:13],files

def key(row):
    return row[0].casefold(),row[1].casefold(),row[2]

if __name__=='__main__':
    pc=Path(sys.argv[1])/'Content/BulkContent'
    xb=Path('xbox_ure/BulkContent')
    _,native=catalog(pc/'Catalog.bdc')
    _,x=catalog(xb/'Catalog.bdc')
    avail=defaultdict(list)
    for file,(_,rows) in native.items():
        for row in rows:
            avail[key(row)].append((file,row))
    for file,(_,rows) in x.items():
        if not (xb/file).exists(): continue
        missing=[r for r in rows if key(r) not in avail]
        print(file,len(rows),len(missing),len(set(map(key,rows))),Counter(r[2] for r in rows).most_common(3))
        if file.startswith('Museum'):
            print(rows[:3],missing[:3])
            print(Counter(len({(s[4],s[5],s[6]) for f,s in avail[key(r)]}) for r in rows))
