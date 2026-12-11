"""Translate validated actor record layouts without changing package-local indices."""
from collections import Counter
from pathlib import Path
import sys,json,struct
from pc_packages import unpack,inspect,check

class Actor:
    structured_materials=False
    def __init__(self,data,names,order):
        self.buf=bytearray(data)
        self.names=names
        self.order=order
        self.pos=0
        self.values={}
    def take(self,n):
        start=self.pos
        self.pos+=n
        check(self.pos<=len(self.buf),'record overflow')
        return self.buf[start:self.pos]
    def fixed(self,n):
        start=self.pos
        value=self.take(n)
        if self.order=='>':self.buf[start:self.pos]=value[::-1]
        return int.from_bytes(value,'big' if self.order=='>' else 'little')
    def ci(self):
        c=self.fixed(1)
        value=c&63
        more=c&64
        shift=6
        while more:
            v=self.fixed(1)
            value|=(v&127)<<shift
            shift+=7
            more=v&128
        return -value if c&128 else value
    def name(self):
        i=self.ci()
        check(0<=i<len(self.names),'invalid name')
        self.fixed(4)
        return self.names[i]
    def props(self):
        while True:
            name=self.name()
            if name=='None':return
            tag=self.fixed(1)
            typ=tag&15
            sub=self.name() if typ==10 else ''
            code=(tag>>4)&7
            size=(1,2,4,12,16)[code] if code<5 else self.fixed(1<<(code-5))
            if typ==3:continue
            if tag&128:
                idx=self.fixed(1)
                if idx>=128:self.take(3 if idx>=192 else 1)
            start=self.pos
            if typ==10:
                if sub in ('Vector','Rotator'):
                    for _ in range(3):self.fixed(4)
                    self.values[name]=struct.unpack_from('<3i' if sub=='Rotator' else '<3f',self.buf,start)
                elif sub=='PointRegion':self.props()
                elif sub=='Color':self.fixed(4)
                else:raise ValueError('struct '+sub)
            elif typ==6:self.name()
            elif typ==5:self.values[name]=self.ci()
            elif typ in (1,2,4):
                self.fixed(size)
                if name=='DrawScale':self.values[name]=struct.unpack_from('<f',self.buf,start)[0]
            elif typ==9 and name=='Materials' and self.structured_materials:
                count=self.ci()
                for _ in range(count):self.props()
                # Some exporters omit the extended ObjectProperty size byte.
                extra=self.pos-start-size
                if 0<extra<=count and self.buf[start:self.pos].count(b'\x55\x03')==extra:
                    size+=extra
            elif typ==9 and name in ('UniformSize','Skins','Materials','Touching','Attached','Projectors','OwnerGroups','PathList','MaterialModifiers'):
                for _ in range(self.ci()):self.ci()
            else:raise ValueError(f'{name} type {typ}')
            check(self.pos==start+size,'size '+name)
    def translate(self):
        check([self.fixed(4) for _ in range(4)]==[4,3,4,1],'actor preamble')
        for _ in range(6):self.fixed(4)
        check(self.ci()==0,'state frame')
        self.ci();self.ci();self.name();self.take(2)
        self.fixed(4)
        self.props()
        check([self.fixed(4) for _ in range(3)]==[4,5,0] and self.pos==len(self.buf),'actor tail')
        return self.buf

def convert(path,order):
    r=inspect(path,True)
    b,_=unpack(path.read_bytes())
    im=r['import_table']
    ex=r['export_table']
    errors=Counter()
    rows=[]
    data=bytearray()
    for i,(name,num,cls,_,_,size,off) in enumerate(ex,1):
        if cls>=0 or im[-cls-1][3] not in ('StaticMeshActor','PlayerStart'):continue
        a=Actor(b[off:off+size],r['name_table'],order)
        try:
            record=a.translate()
            ref=Actor(record,r['name_table'],'<')
            check(ref.translate()==record and ref.values==a.values,'PC decode mismatch')
        except ValueError as err:
            errors[str(err)]+=1
            continue
        rows.append(dict(export=i,kind=im[-cls-1][3],offset=len(data),size=size,values=a.values))
        data+=record
    level_id,level=next((i,v) for i,v in enumerate(ex,1) if v[2]<0 and im[-v[2]-1][3]=='Level' and v[0]=='MyLevel')
    level_data=Actor(b[level[-1]:sum(level[-2:])],r['name_table'],order)
    check([level_data.fixed(4),level_data.fixed(4)]==[4,3],'level prefix')
    level_data.props()
    count=level_data.fixed(4)
    check(count==level_data.fixed(4) and count<=len(ex),'level actor count')
    actor_ids=[level_data.ci() for _ in range(count)]
    check(all(0<=x<=len(ex) for x in actor_ids),'invalid actor reference')
    roster=set(actor_ids)
    for row in rows:
        fields=row['values']
        check(row['export'] in roster and fields['Level']==actor_ids[0] and ex[actor_ids[0]-1][0]=='LevelInfo','level linkage')
        for field in ('StaticMesh','StaticMeshInstance'):
            if field not in fields:continue
            ref=fields[field]
            check((-len(im)<=ref<0 and im[-ref-1][1]==field) or 0<ref<=len(ex) and ex[ref-1][2]<0 and im[-ex[ref-1][2]-1][3]==field,'mesh linkage')
    print(path.name,len(rows),errors,count,[v['values'].get('Location') for v in rows if v['kind']=='PlayerStart'])
    if order=='>':
        dest=Path('intermediate')/path.stem
        dest.mkdir(exist_ok=True,parents=True)
        (dest/'level_prefix.bin').write_bytes(level_data.buf[:level_data.pos])
        (dest/'actors.bin').write_bytes(data)
        (dest/'actors.json').write_text(json.dumps(dict(errors=errors,records=rows),indent=2))
if __name__=='__main__':
    convert(Path(sys.argv[1])/'Content/Maps/0-Lighthouse.bsm','<')
    for f in sorted(Path('xbox_ure/Maps').glob('*.bsm')):
        if '_' not in f.name:convert(f,'>')
