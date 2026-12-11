"""Extract the known contiguous, single-table-copy BioShock URE PIRS layout only."""
from pathlib import Path
import hashlib, re, json

def block(i):
    return 0xc000+(i+i//170+(i>=170)+i//28900+(i>=28900))*4096

def extract(src):
    src=Path(src)
    root=Path('xbox_ure')
    root.mkdir()
    directories={65535:root}
    report={}
    with src.open('rb') as f:
        if f.read(4)!=b'PIRS' or src.stat().st_size!=2017894400:
            raise ValueError('Unexpected package')
        def read_blocks(i,count):
            while count:
                n=min(count,170-i%170)
                f.seek(block(i-i%170)-4096)
                table=f.read(4096)
                f.seek(block(i))
                chunk=f.read(n*4096)
                for k in range(n):
                    pos=(i%170+k)*24
                    if hashlib.sha1(chunk[k*4096:(k+1)*4096]).digest()!=table[pos:pos+20]:
                        raise ValueError(f'Block {i+k} hash mismatch')
                yield chunk
                i+=n
                count-=n
        data=b''.join(read_blocks(0,2))
        for j in range(128):
            e=data[j*64:j*64+64]
            name=e[:e[40]&63].decode('ascii')
            if not name:
                continue
            if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,39}',name) or not e[40]&64:
                raise ValueError('Unexpected entry')
            path=directories[int.from_bytes(e[50:52],'big')]/name
            if e[40]&128:
                path.mkdir()
                directories[j]=path
                continue
            i=int.from_bytes(e[47:50],'little')
            size=int.from_bytes(e[52:56],'big')
            remain=size
            digest=hashlib.sha256()
            with path.open('xb') as out:
                for chunk in read_blocks(i,(size+4095)//4096):
                    payload=chunk[:remain]
                    digest.update(payload)
                    out.write(payload)
                    remain-=len(payload)
            if remain:
                raise ValueError('Truncated file')
            report[path.as_posix()]={'bytes':size,'sha256':digest.hexdigest()}
    Path('xbox_inventory.json').write_text(json.dumps(report,indent=2))
    print(len(report),sum(x['bytes'] for x in report.values()))
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package",type=Path)
    extract(ap.parse_args().package)
