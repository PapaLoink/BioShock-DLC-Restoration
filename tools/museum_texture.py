"""Read native PC and Xbox Texture records and inspect embedded mip layouts."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse, json, hashlib, struct
from museum_properties import Tagged
from museum_voice import ci
from museum_bulk import addresses, dimensions, inflate, linear
from bulk_catalog import catalog, key
from pc_packages import inspect, unpack, check

PITCH={3:8,7:16,8:16,12:16}
def packed_size(word):
    d=word.to_bytes(4,'little')
    a=Tagged(d,[],'<')
    n=a.ci()
    check(n>0 and bytes(ci(n))==d[:a.pos],'mip nominal size')
    return n

def scan(path):
    info=inspect(path,True)
    raw,_=unpack(path.read_bytes())
    ex,im=info['export_table'],info['import_table']
    order='>' if raw[0]==0x9e else '<'
    shapes=dimensions(path)
    rows={}
    for i,v in enumerate(ex,1):
        if v[2]>=0 or im[-v[2]-1][3]!='Texture':continue
        a=Tagged(raw[v[-1]:sum(v[-2:])],info['name_table'],order)
        a.preamble();a.props()
        check(all(-len(im)<=r<=len(ex) for r in a.refs),'texture property reference')
        prefix=bytes(a.buf[:a.pos])
        check([a.fixed(4),a.fixed(4)]==[4,1],'texture version')
        bulk=a.fixed(8)
        mips=[]
        for _ in range(a.count()):
            check([a.fixed(4),a.fixed(4)]==[4,2],'mip version')
            pointer=a.fixed(4)-v[-1]
            check(a.fixed(4)==0,'mip flags')
            word=a.fixed(4)
            size=a.count()
            check(pointer==a.pos+size,'mip pointer')
            data=bytes(a.take(size))
            w,h,u,vv=a.fixed(4),a.fixed(4),a.fixed(1),a.fixed(1)
            check(w==1<<u and h==1<<vv,'mip dimensions')
            nominal=packed_size(word)
            if order=='<':check(size in (0,nominal),'native mip length')
            mips.append(dict(word=word,nominal=nominal,w=w,h=h,u=u,v=vv,data=data))
        check(a.pos==len(a.buf),'texture end')
        for prev,cur in zip(mips,mips[1:]):
            check((cur['w'],cur['h'])==(max(1,prev['w']//2),max(1,prev['h']//2)),'mip chain')
        pkg=ex[v[4]-1]
        while pkg[4]>0:pkg=ex[pkg[4]-1]
        k=((v[0]+(str(v[1]-1) if v[1] else '')).casefold(),pkg[0].casefold(),0)
        check(k not in rows,'duplicate texture key')
        rows[k]=dict(export=i,name=v[0],source_offset=v[-1],size=v[-2],prefix=prefix,
                     bulk=bulk,mips=mips,format=shapes.get(k,(-1,0,0))[0])
    return info,rows,raw

def encode(row,offset,bulk,mips):
    out=bytearray(row['prefix'])
    out+=struct.pack('<IIQ',4,1,bulk)+ci(len(mips))
    pointers=[]
    for mip in mips:
        data=mip['data']
        out+=struct.pack('<II',4,2)
        pointer=len(out)
        pointers.append(pointer)
        out+=struct.pack('<III',0,0,mip['word'])+ci(len(data))+data
        struct.pack_into('<I',out,pointer,offset+len(out))
        out+=struct.pack('<IIBB',mip['w'],mip['h'],mip['u'],mip['v'])
    return out,pointers

def untile(data,w,h,pitch,ox=0,oy=0,tile_w=None,tile_h=None):
    w,h=max(1,w//4),max(1,h//4)
    tw=tile_w if tile_w is not None else w
    th=tile_h if tile_h is not None else h
    check(0<=ox and ox+w<=tw and 0<=oy and oy+h<=th,'tile bounds')
    pos=addresses(tw,th,pitch)
    out=bytearray()
    for y in range(oy,oy+h):
        for x in range(ox,ox+w):
            p=pos[y*tw+x]
            check(p+pitch<=len(data),'tile data bounds')
            out+=data[p:p+pitch]
    out[::2],out[1::2]=out[1::2],out[::2]
    return bytes(out)

def layout(row):
    fmt=row['format']
    if fmt==5 and row['name'].casefold()=='whitetexture':
        base=row['mips'][0]
        check(base['w']==base['h']==32 and base['data']==bytes([255])*4096,'nonwhite source')
        check(all(m['w']==m['h'] and m['nominal']==m['w']**2 for m in row['mips']),'white mip dimensions')
        return [dict(m,data=bytes([255])*m['nominal']) for m in row['mips']]
    if fmt==-1:
        # These five records are 1D uncompressed 32-bit gradients.
        result=[]
        for m in row['mips']:
            d=m['data']
            check(m['h']==1 and m['nominal']==m['w']*4==len(d),'unsupported non-DXT format')
            result.append(dict(m,data=b''.join(d[p:p+4][::-1] for p in range(0,len(d),4))))
        return result
    check(fmt in PITCH,'unknown texture format')
    pitch=PITCH[fmt]
    out=[]
    packed=None
    for j,mip in enumerate(row['mips']):
        w,h,data=mip['w'],mip['h'],mip['data']
        check(mip['nominal']==max(1,w//4)*max(1,h//4)*pitch,'block size')
        if data:
            if min(w,h)<=16:
                tw,th=((max(1,w//4)+31)&~31),((max(1,h//4)+31)&~31)
                check(len(data)==tw*th*pitch,'packed tile length')
                packed=(data,w,h,j,tw,th)
            else:
                packed=None
                lin=untile(data,w,h,pitch)
        if packed:
            tile,basew,baseh,basej,tw,th=packed
            check(min(w,h)<=16,'packed tail dimensions')
            delta=4>>(j-basej)
            check(delta>0,'unrecognized packed level')
            ox,oy=(0,delta) if basew>baseh else (delta,0)
            lin=untile(tile,w,h,pitch,ox,oy,tw,th)
        elif not data:
            lin=b''
        out.append(dict(mip,data=lin))
    return out

def relocate(data,pointers,oldpos,newpos):
    out=bytearray(data)
    for p in pointers:
        check(0<=p<=len(out)-4,'texture pointer bounds')
        end=struct.unpack_from('<I',out,p)[0]-oldpos
        check(p+12<=end<=len(out)-10,'texture lazy end')
        struct.pack_into('<I',out,p,newpos+end)
    return out

def verify(row,mips,bulk,payload,pointers,names,offset):
    a=Tagged(payload,names,'<')
    a.preamble();a.props()
    check(a.buf[:a.pos]==row['prefix'],'texture properties changed')
    check([a.fixed(4),a.fixed(4)]==[4,1] and a.fixed(8)==bulk,'texture header')
    check(a.count()==len(mips),'texture mip count')
    for m,p in zip(mips,pointers):
        check([a.fixed(4),a.fixed(4)]==[4,2] and a.pos==p,'mip header')
        end=a.fixed(4)-offset
        check(a.fixed(4)==0 and a.fixed(4)==m['word'],'mip fields')
        n=a.count()
        check(n==len(m['data']) and a.pos+n==end,'mip length/pointer')
        check(a.take(n)==m['data'],'mip bytes')
        check((a.fixed(4),a.fixed(4),a.fixed(1),a.fixed(1))==(m['w'],m['h'],m['u'],m['v']),'mip dimensions')
    check(a.pos==len(payload),'texture boundary')

def build_fragments(info,xb,map_name='Museum',dest=Path('intermediate/museum'),partial=False):
    xb_dir=Path('xbox_ure/BulkContent')
    pc_dir=Path('staging/Content/BulkContent')
    _,xc=catalog(xb_dir/'Catalog.bdc')
    _,pc=catalog(pc_dir/'Catalog.bdc')
    def rows(c,f):
        return {key(r):r for r in c[f][1]}
    level=map_name+'Level.blk'
    dyn='DynamicBulkFileTextures.blk'
    xl=rows(xc,level)
    xd=rows(xc,dyn)
    pl=rows(pc,level)
    pd=rows(pc,dyn)
    blob=bytearray();records=[];stats=Counter()
    rejected={}
    def convert_one(k,r):
        mips=layout(r)
        missing=[m for m in mips if not m['data']]
        n=sum(m['nominal'] for m in missing)
        bulk=0
        external=None
        if not n:
            check(r['bulk']==0 or (k==('whitetexture','uwindow_res',0) and r['bulk']==4096 and r['format']==5),'inline texture bulk flag')
            mode='embedded'
        else:
            kk=(k[0],map_name.lower(),k[2]) if k[1] in ('lightmaps_bsp','lightmaps_staticmesh') else k
            if kk in xl:
                f=level;xr=xl[kk];pr=pl[kk]
                check(xr[4]==r['bulk'],'Xbox level bulk size')
            else:
                check(kk in xd and r['bulk'] in (0,xd[kk][4]),'dynamic bulk linkage')
                f=dyn;xr=xd[kk];pr=pd.get(kk)
            first=r['mips'][0]
            with (xb_dir/f).open('rb') as src:
                decoded=linear(inflate(src,xr),(r['format'],first['w'],first['h']))
            check(len(decoded)==n,'external mip chain size')
            if pr is None:
                check(k[1]=='lightmaps_staticmesh' and partial,'missing staged bulk')
                native=b''
            else:
                with (pc_dir/f).open('rb') as dst:
                    dst.seek(pr[3]);native=dst.read(pr[5])
                check(len(native)==pr[5]==pr[4],'staged bulk read')
            check(mips[:len(missing)]==missing,'external mips must be prefix')
            if native==decoded:
                mode='level_bulk' if f==level else 'dynamic_bulk'
                bulk=n if f==level else 0
                external=dict(file=f,key=kk,offset=pr[3],size=n,sha256=hashlib.sha256(native).hexdigest())
            elif f==dyn and (native.endswith(decoded) or partial):
                # Keep the six lower-resolution Museum objects self-contained.
                # Do not change the shared higher-resolution native catalog entry.
                pos=0
                for m in missing:
                    m['data']=bytes(decoded[pos:pos+m['nominal']])
                    pos+=m['nominal']
                check(pos==n,'inline external span')
                mode='embedded_dynamic_suffix' if native.endswith(decoded) else 'embedded_dynamic_override'
            else:
                raise ValueError('unverified bulk mismatch '+str(k))
        payload,pointers=encode(r,r['source_offset'],bulk,mips)
        verify(r,mips,bulk,payload,pointers,info['name_table'],r['source_offset'])
        moved=relocate(payload,pointers,r['source_offset'],0)
        verify(r,mips,bulk,moved,pointers,info['name_table'],0)
        check(relocate(moved,pointers,0,r['source_offset'])==payload,'texture inverse relocation')
        records.append(dict(export=r['export'],name=r['name'],key=k,source_offset=r['source_offset'],
                            offset=len(blob),size=len(payload),pointers=pointers,mode=mode,
                            external=external,sha256=hashlib.sha256(payload).hexdigest()))
        blob.extend(payload)
        stats[mode]+=1
    for k,r in sorted(xb.items(),key=lambda item:item[1]['export']):
        try:convert_one(k,r)
        except (ValueError,KeyError,IndexError,struct.error) as err:
            if not partial:raise
            rejected[r['export']]=dict(key=k,error=str(err))
    report=dict(source_sha256=info['sha256'],converted=stats,rejected=rejected,fragment_bytes=len(blob),
                fragment_sha256=hashlib.sha256(blob).hexdigest())
    (dest/'textures.bin').write_bytes(blob)
    (dest/'textures.json').write_text(json.dumps(dict(**report,records=records),indent=2),encoding='utf-8')
    check((dest/'textures.bin').read_bytes()==blob,'texture output verification')
    print(json.dumps(report,indent=2))

def main(pc):
    path=Path('xbox_ure/Maps/museum.bsm')
    info,xb,_=scan(path)
    donors=[]
    for name in ('0-Lighthouse.bsm','4-Recreation.bsm'):
        p=pc/'Content/Maps'/name
        _,native,raw=scan(p)
        for k,r in native.items():
            data,_=encode(r,r['source_offset'],r['bulk'],r['mips'])
            check(data==raw[r['source_offset']:r['source_offset']+r['size']],'native texture roundtrip')
        donors.append(native)
        print(name,len(native),'native texture roundtrips',flush=True)
    counts=Counter();bad=[]
    for k,r in xb.items():
        try:mips=layout(r)
        except ValueError as err:
            counts['layout '+str(err)]+=1
            continue
        counts['layout pass']+=1
        for mip in mips:
            if not mip['data']:continue
            matches=[m for d in donors if k in d for m in d[k]['mips'] if
                     m['word']==mip['word'] and (m['w'],m['h'])==(mip['w'],mip['h']) and m['data']]
            if not matches:counts['no native mip']+=1
            elif any(m['data']==mip['data'] for m in matches):counts['exact native mip']+=1
            else:
                counts['different native mip']+=1
                if len(bad)<30:bad.append((k,mip['w'],mip['h'],r['format'],len(mip['data'])))
    print(counts)
    print('mismatch samples',bad)
    check(counts['layout pass']==len(xb),'unsupported Museum mip layout')
    build_fragments(info,xb)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pc',type=Path)
    main(ap.parse_args().pc)
