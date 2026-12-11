"""Embedded Class converter with strict header, metadata and tagged-default checks."""
from pathlib import Path
from collections import Counter
import argparse, hashlib, json, struct
from museum_properties import Tagged
from pc_packages import inspect, unpack, check

class ClassRecord(Tagged):
    def convert(self,row,imports):
        self.preamble()
        check(self.obj()==row[3],'class superclass')
        check(self.take(3)==bytes(3),'class header compact fields')
        self.name()  # native class name may differ from export name
        check(tuple(self.fixed(8) for _ in range(4))==(0x100000,0,0,0),'class state words')
        check(self.take(3)==bytes(3),'class state bytes')
        check(self.fixed(2) in (0,65535),'class state marker')
        check(self.fixed(4)==0,'class state end')
        check([self.fixed(4),self.fixed(4)]==[4,2],'class version')
        self.fixed(4)  # class flags
        check(self.take(18)==bytes(18),'class metadata fields')
        ref=self.obj()
        check(ref<0 and imports[-ref-1][:2]==('Core','Class') and imports[-ref-1][3]=='Object','class within')
        check(self.name()=='None','class config')
        for _ in range(self.count()):self.name()  # hidden categories
        check(self.take(22)==bytes(22),'class post-category fields')
        for _ in range(self.count()):self.name()  # searchable keywords
        self.words(2)  # two 32-bit timestamp-like fields, high then low
        self.name()  # metadata author/name (None on empty variants)
        self.props()
        check(self.pos==len(self.buf),'class boundary')

def scan(path):
    info=inspect(path,True)
    raw,_=unpack(path.read_bytes())
    ex,im=info['export_table'],info['import_table']
    order='>' if raw[0]==0x9e else '<'
    errors=Counter(); rejected=[]; records=[]; blob=bytearray()
    for i,row in enumerate(ex,1):
        if row[2]!=0:continue
        size,off=row[-2:]
        data=raw[off:off+size]
        a=ClassRecord(data,info['name_table'],order)
        try:
            a.convert(row,im)
            check(all(-len(im)<=r<=len(ex) for r in a.refs),'class object index')
            b=ClassRecord(a.buf,info['name_table'],'<');b.convert(row,im)
            check(b.buf==a.buf and b.refs==a.refs,'class reparse')
            if order=='<':check(a.buf==data,'native class changed')
        except (ValueError,IndexError,struct.error) as err:
            errors[str(err)]+=1
            rejected.append(dict(export=i,name=row[0],error=str(err),position=a.pos))
            continue
        records.append(dict(export=i,name=row[0],source_offset=off,offset=len(blob),
                            size=size,sha256=hashlib.sha256(a.buf).hexdigest(),refs=a.refs))
        blob+=a.buf
    report=dict(source=str(path),source_sha256=info['sha256'],converted=len(records),
                expected=len(records)+len(rejected),errors=errors,rejected=rejected)
    return report,records,blob

def build(pc):
    control,_,_=scan(pc/'Content/Maps/0-Lighthouse.bsm')
    museum,records,blob=scan(Path('xbox_ure/Maps/museum.bsm'))
    report=dict(control=control,museum=museum,fragment_bytes=len(blob),
                fragment_sha256=hashlib.sha256(blob).hexdigest())
    dest=Path('intermediate/museum')
    (dest/'classes.bin').write_bytes(blob)
    (dest/'classes.json').write_text(json.dumps(dict(**report,records=records),indent=2),encoding='utf-8')
    check((dest/'classes.bin').read_bytes()==blob,'class fragment write')
    print(json.dumps(dict(control={k:v for k,v in control.items() if k!='rejected'},
                          museum={k:v for k,v in museum.items() if k!='rejected'},
                          fragment_bytes=len(blob),fragment_sha256=report['fragment_sha256']),indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pc',type=Path)
    build(ap.parse_args().pc)
