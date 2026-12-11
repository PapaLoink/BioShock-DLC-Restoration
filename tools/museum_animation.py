from pathlib import Path
import struct, json
from pc_packages import inspect,unpack,check
from museum_extras import Extra

def sections(body,order):
    check(body[:8]==bytes.fromhex('57e0e05710c0c010'),'Havok signature')
    check(body[16:20]==bytes([4,int(order=='<'),0,1]),'platform')
    check(body[40:54].startswith(b'Havok-4.1.0-r1'),'Havok version')
    n=struct.unpack_from(order+'I',body,20)[0]
    cursor=64+n*48
    layout=[]
    for i in range(n):
        p=64+i*48
        label=body[p:p+19].split(b'\0')[0].decode('ascii')
        start,*bounds=struct.unpack_from(order+'7I',body,p+20)
        check(start==cursor and sorted(bounds)==bounds,'section bounds')
        cursor=start+bounds[-1]
        layout.append((label,*bounds))
    check(cursor==len(body),'packfile length')
    return layout

def wrappers(f):
    info=inspect(f,True)
    raw,_=unpack(f.read_bytes())
    order='>' if raw[0]==158 else '<'
    ex,im=info['export_table'],info['import_table']
    out={}
    for i,(name,num,cls,base,outer,size,off) in enumerate(ex,1):
        if cls>=0 or im[-cls-1][3]!='AnimationPackageWrapper':continue
        a=Extra(raw[off:off+size],info['name_table'],order)
        a.preamble()
        check(a.name()=='None','unexpected wrapper properties')
        a.version(1)
        size2=a.count()
        check(size2+a.pos==size,'payload size')
        body=bytes(a.buf[a.pos:])
        key=(ex[outer-1][0].casefold(),name.casefold(),num)
        check(key not in out,'duplicate wrapper')
        out[key]=(i,off,sections(body,order),bytes(a.buf),body)
    return out

def fixups(body,order):
    tables=[]
    for j,_ in enumerate(sections(body,order)):
        start,local,*rest=struct.unpack_from(order+'7I',body,84+48*j)
        check((rest[-1]-local)%4==0,'unaligned fixups')
        tables.append(struct.unpack_from(order+str((rest[-1]-local)//4)+'I',body,start+local))
    return tables

def build(game):
    from hashlib import sha256
    src=Path('xbox_ure/Maps/museum.bsm')
    originals=wrappers(src)
    donors={f:wrappers(game/'Content/Maps'/f) for f in ('0-Lighthouse.bsm','2-SubBay.bsm')}
    output=bytearray()
    rows=[]
    for key,(i,off,layout,original,body) in originals.items():
        matches=[(f,p[key]) for f,p in donors.items() if key in p and p[key][2]==layout
                 and fixups(body,'>')==fixups(p[key][-1],'<')]
        check(matches,'no verified native wrapper '+str(key))
        f,(donor_id,_,_,record,native)=matches[0]
        check(len(record)==len(original) and original[:-len(body)]==record[:-len(native)],'wrapper envelope')
        check(struct.unpack_from('>3I',body,28)==struct.unpack_from('<3I',native,28),'root class')
        rows.append(dict(export=i,kind='AnimationPackageWrapper',source_offset=off,name=key[1],
                         offset=len(output),size=len(record),sha256=sha256(record).hexdigest(),
                         donor=f,donor_export=donor_id,section_count=len(layout),
                         source_payload_sha256=sha256(body).hexdigest()))
        output+=record
    check(len(rows)==21,'wrapper count')
    dest=Path('intermediate/museum')
    report=dict(source_sha256=sha256(src.read_bytes()).hexdigest(),records=rows,
                fragment_sha256=sha256(output).hexdigest())
    (dest/'animations.bin').write_bytes(output)
    (dest/'animations.json').write_text(json.dumps(report,indent=2))
    print(len(rows),len(output),report['fragment_sha256'])

if __name__=='__main__':
    import sys
    build(Path(sys.argv[1]))
