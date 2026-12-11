"""Additional Museum actors, material records and shared skeleton metadata."""
from collections import Counter
from pathlib import Path
import json,sys,struct,hashlib
from museum_properties import Tagged
from pc_packages import inspect,unpack,check

ACTORS=set('LevelInfo DefaultPhysicsVolume ZoneInfo Light CubemapProbe Brush SkyZoneInfo BlockingVolume local:BubblesA local:BrineOmni'.split())
PLAIN=set('TextureRotator AnimNotify_PhotoScore SpawningManager LightBeamShader WindowShader AnimNotify_SpeechEvent LevelSummary MaterialSequence LevelAnimInfo AnimNotify_FootIK AnimNotify_RiseFromRagdollPose TargetedShader AnimNotify_PauseIfDead AnimNotify_StopScriptedHandSequence AnimNotify_StartScriptedHandSequence AnimNotify_InitiateDamage AnimNotify_StartedInteractingWithGatherer AnimNotify_FinishedInteractingWithGatherer'.split())
SPECIAL=set('FluidShader MaterialAnimatedFloatFromStreamingState ZoneSoundPropagation ActorGroup Cubemap SharedSkeletonDataMetadata'.split())

class Extra(Tagged):
    def version(self,v):
        check((self.fixed(4),self.fixed(4))==(4,v),f'version {v}')
    def skeleton(self):
        check(self.count()==0,'skeleton prefix')
        self.version(12)
        self.words(9)
        for _ in range(self.count()):
            self.version(2)
            for _ in range(3):self.name()
            self.words(20)
            self.name()
        self.words(4)
        for _ in range(self.count()):
            self.name()
            self.version(2)
            self.name()
            self.words(5)
            self.version(3)
            self.version(1)
            for _ in range(self.count()):
                self.version(1)
                self.name();self.name()
                self.words(3)
            self.name();self.name()
        self.words(10)
        for _ in range(self.count()):
            self.name()
            for _ in range(self.count()):
                self.name();self.name()
            for _ in range(self.count()):self.words(self.count())
        self.name()
        for _ in range(self.count()):self.name()
        self.words(9)
        self.name()
        self.fixed(4)
    def convert(self,k):
        self.preamble()
        if k in ACTORS:
            self.version(1)
            self.words(6)
            check(self.ci()==0,'state frame')
            self.obj();self.obj();self.obj()
            self.fixed(4)
            self.take(2)
            self.fixed(4)
        self.props()
        if k in ACTORS:
            self.version(5)
            check(self.fixed(4)==0,'actor extra data')
            if k=='LevelInfo':
                self.version(3)
                check(self.fixed(4)==0,'level info data')
            elif len(self.buf)-self.pos==8:
                check(self.fixed(4)==4 and self.fixed(4) in (1,2),'actor extension version')
        elif k=='SharedSkeletonDataMetadata':self.skeleton()
        elif k=='FluidShader':self.version(4)
        elif k=='MaterialAnimatedFloatFromStreamingState':self.version(1)
        elif k=='Cubemap':
            self.version(1)
            check(self.take(9)==bytes(9),'cube tail')
        elif k=='ActorGroup':
            self.version(3)
            self.words(self.count(),2)
            count=self.fixed(4)
            check(count==self.fixed(4) and count<=len(self.buf),'group count')
            for _ in range(count):self.obj()
            self.obj()
            children=self.fixed(4)
            check(children==self.fixed(4) and children<=len(self.buf),'child count')
            for _ in range(children):self.obj()
            flag=self.fixed(4)
            check(flag in (0,1) and self.take(8)==bytes(8),'group data')
            check(bool(self.obj())==bool(flag),'group linkage')
        elif k=='ZoneSoundPropagation':
            self.version(2)
            n=self.fixed(4)
            for _ in range(n*n):
                self.words(4)
                for _ in range(self.count()):self.obj()
            check(self.count()==n,'zone rows')
            for _ in range(n):
                check(self.count()==n,'zone columns')
                self.words(n*4)
        else:check(k in PLAIN,'unsupported record')
        check(self.pos==len(self.buf),f'tail {len(self.buf)-self.pos}')

def scan(path):
    info=inspect(path,True)
    raw,_=unpack(path.read_bytes())
    order='>' if raw[0]==158 else '<'
    ex,im=info['export_table'],info['import_table']
    blob=bytearray()
    rows=[]
    errors=Counter()
    for i,(name,num,cls,base,outer,size,off) in enumerate(ex,1):
        k=im[-cls-1][3] if cls<0 else 'local:'+ex[cls-1][0] if cls else 'Class'
        if k not in ACTORS|PLAIN|SPECIAL:continue
        original=raw[off:off+size]
        a=Extra(original,info['name_table'],order)
        try:
            a.convert(k)
            check(all(-len(im)<=ref<=len(ex) for ref in a.refs),'bad reference')
            other=Extra(a.buf,info['name_table'],'<')
            other.convert(k)
            check(other.refs==a.refs and other.buf==a.buf,'reparse')
            if order=='<':check(original==a.buf,'native changed')
        except (IndexError,ValueError,struct.error) as err:
            errors[k+' '+str(err)]+=1
            continue
        rows.append(dict(export=i,kind=k,name=name,offset=len(blob),size=size,source_offset=off,
                         sha256=hashlib.sha256(a.buf).hexdigest(),refs=a.refs))
        blob+=a.buf
    print(path.name,len(rows),errors)
    return dict(source_sha256=info['sha256'],fragment_sha256=hashlib.sha256(blob).hexdigest(),
                errors=errors,records=rows),blob

if __name__=='__main__':
    control,_=scan(Path(sys.argv[1])/'Content/Maps/0-Lighthouse.bsm')
    report,data=scan(Path('xbox_ure/Maps/museum.bsm'))
    report['control_errors']=control['errors']
    report['control_count']=len(control['records'])
    out=Path('intermediate/museum')
    (out/'extras.bin').write_bytes(data)
    (out/'extras.json').write_text(json.dumps(report,indent=2))
