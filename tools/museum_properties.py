"""Strict tagged-property conversion for selected Museum classes."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, hashlib, json, struct
from geometry import Geometry
from pc_packages import inspect, unpack, check

CLASSES={'EventResponse_SoundEffectsSubsystem','EventResponse_VisualEffectsSubsystem',
         'EventResponse_ModEffectsSubsystem','SoundEffectSpecification',
         'VisualEffectSpecification','ModEffectSpecification','Package','TexturePanner',
         'SpriteEmitter','MeshEmitter','MultipleRibbonEmitter','RibbonEmitter','BeamEmitter',
         'Shader','FacingShader','ColorCycle','TextureScalar','MaterialColorFromLight',
         'AnimNotify_EffectEvent','AnimNotify_PoseMarker','AnimNotify_FootStep','AnimationCategoryEntry',
         'SharedSkeletonAnimationMetadata','SimpleDamageData','AnimNotify_SetOrUnsetInputContext',
         'AnimNotify_SetHandsVisible','LootSlot','LootItemSpecification','AnimNotify_UseAbility'}

class Tagged(Geometry):
    def __init__(self,*args):
        super().__init__(*args)
        self.refs=[]
    def obj(self):
        ref=self.ci()
        self.refs.append(ref)
        return ref
    def props(self):
        while True:
            name=self.name()
            if name=='None':return
            tag=self.fixed(1)
            typ=tag&15
            sub=self.name() if typ==10 else ''
            code=(tag>>4)&7
            check(code<=7,'property size code')
            size=(1,2,4,12,16)[code] if code<5 else self.fixed(1<<(code-5))
            if typ==3:continue
            if tag&128:
                idx=self.fixed(1)
                if idx>=128:self.take(3 if idx>=192 else 1)
            start=self.pos
            if typ in (1,2,4):
                check(size== (1 if typ==1 else 4),'scalar width '+name)
                self.fixed(size)
            elif typ==5:self.obj()
            elif typ==6:self.name()
            elif typ==13:
                n=self.count()
                check(n*2+ self.pos-start==size,'string size '+name)
                self.words(n,2)
                if n:check(self.buf[self.pos-2:self.pos]==bytes(2),'string terminator')
            elif typ==10:
                if sub in ('Vector','Rotator'):self.words(3)
                elif sub in ('Scale','Range','PolyLoopStruct','PointRegion','MaskMaterial','RangeVector','ProjectorGradient','PoseData','Matrix','Plane'):
                    self.props()
                elif sub in ('DamageEventInfo','DamageEventInfoSpecifier','LightTypeProperty','LightBrightnessProperty','LightColorProperty','LightPeriodProperty'):
                    self.props()
                elif sub=='QWord':
                    check(size in (5,8),'QWord size')
                    if size==5:check(self.name()=='None','nonempty tagged QWord')
                    else:self.fixed(8)
                elif sub=='Color':self.fixed(4)
                else:raise ValueError('struct '+sub)
            elif typ==9:
                n=self.count()
                if name in ('Chance',):self.words(n)
                elif name in ('GroupNames','EffectsContexts','LevelContext','Context','Keywords','HitFrontAnimations','HitBackAnimations','HitLeftAnimations','HitRightAnimations'):
                    for _ in range(n):self.name()
                elif name in ('RequiredAnimationGroups','AIArchetypeNames','DodgeAnimations','MeleeDodgeAnimations','SearchAnimations','ShockedAnimations','GestureFinishedFeedingAnimations',
                              'ExplosiveBackAttackReactionAnimations','ExplosiveFrontAttackReactionAnimations','ExplosiveLeftAttackReactionAnimations','ExplosiveRightAttackReactionAnimations',
                              'MeleeBackAttackReactionAnimations','MeleeFrontAttackReactionAnimations','MeleeLeftAttackReactionAnimations','MeleeRightAttackReactionAnimations',
                              'HitBackAdditiveAnimations','HitFrontAdditiveAnimations','HitLeftAdditiveAnimations','HitRightAdditiveAnimations',
                              'HitBackDeathAnimations','HitFrontDeathAnimations','HitLeftDeathAnimations','HitRightDeathAnimations',
                              'SpawnZones','TriggerOnlyByLabel','VoiceTypes','OverriddenAIArchetypeNames',
                              'RequiredAnimationGroupsEditable','LoopGatherAnimations','RangedFrontAttackReactionAnimations','ReloadAnimations',
                              'EndGatherAnimations','MimicPoseAnimations','RangedLeftAttackReactionAnimations','RangedRightAttackReactionAnimations','RangedBackAttackReactionAnimations'):
                    for _ in range(n):self.name()
                elif name in ('AISourceDamageEventInfoOverrides','PlayerSourceDamageEventInfoOverrides','WeaponSlot','DefaultDamageEventInfos','MaterialSlot','AttachmentSlot','VendingLootSpec','MapUIRegions','MapHUDRegions','OnFiredEffects','TracerEffects',
                              'FirstMovedReactions','DiedReactions','BumpedReactions','Attachments','PatrolEntries','DamagedReactions','DestroyedReactions','TelekinesisImpactReactions','resolveInfoList','PressureRegions','RequiredPackages','SequenceItems','Specification','SoundSpecs','ModDefinitions','ColorScale','SizeScale',
                              'SegmentColorScale','SegmentSizeScale','BeamEndPoints','AIAnimInfos',
                              'VelocityScale','RevolutionScale','SkeletalBoneList','RibbonGroups',
                              'RibbonPoints','LFScaleFactors','ScriptedSequence','Blooms','RequiredComponents','UsedReactions','ScriptedAnimations','Streaks','AnimatedMeshAttachments','PlayerSourceDamageEventInfoRanges'):
                    for _ in range(n):self.props()
                elif name in ('SheetScale','SubdivisionScale','ColorItems'):self.words(n)
                elif name=='mChildRibbonGroups':check(n==0,'nonempty child ribbon groups')
                elif name=='Entry':
                    for _ in range(n):
                        length=self.count()
                        self.words(length,2)
                        if length:check(self.buf[self.pos-2:self.pos]==bytes(2),'Entry terminator')
                elif name in ('MaterialType',):
                    self.words(n,1)
                elif name in ('DamageMessageSpecifiers','SecurityCameraSpawners','SecurityBotSpawners','GathererVents','TeleportPoints','HealthStations','InterestingObjectsForGatherers',
                              'TurretSpawners','ProtectorSpawners','DefaultAILoot','Patrols','Booty','MessageTriggers','SpawningZones','trueActions','elseActions','InitialAITypes','ThenAction','Conditions','Concepts','ShownActions','NotShownActions',
                              'AggressorSpawners','AlwaysInVolume','SpawnedClasses','testsAnd','testsOr','loopActions','AutoGeneratedFlyingPathNodes','TriggerOnlyByClass','Actions','LoadedAIArchetypes','AIClassesInLevel','NavigationPointList','AnimationCategoryEntries','EffectClass','UniformSize','Skins','Touching','Attached',
                              'Projectors','OwnerGroups','PathList','MaterialModifiers','Emitters','StaticMeshes','Materials','AvailableAmmoTypes'):
                    for _ in range(n):self.obj()
                else:raise ValueError('array '+name)
            else:raise ValueError(f'{name} type {typ}')
            # Native MaskMaterial tags omit the extended object-size byte
            # from the outer declared length (seen in both source platforms).
            if typ==10 and sub=='MaskMaterial' and self.pos==start+size+1:
                check(b'\x55\x03' in self.buf[start:self.pos],'mask extended object size')
            elif typ==9 and name in ('MaterialSlot','AttachmentSlot','SequenceItems','resolveInfoList','Attachments','UsedReactions','DamagedReactions','AnimatedMeshAttachments','RequiredPackages') and self.pos>start+size:
                check(self.pos-start-size==sum(self.buf[start:self.pos].count(t) for t in (b'\x55\x03',b'\x59\x03',b'\x56\x07')),
                      'sequence extended object sizes')
            else:
                check(self.pos==start+size,'size '+name)
    def record(self,kind=None):
        self.preamble()
        self.props()
        if kind in ('Shader','MaterialColorFromLight'):
            check([self.fixed(4),self.fixed(4)]==[4,2 if kind=='Shader' else 1],'material version')
        if kind in ('SpriteEmitter','MeshEmitter','MultipleRibbonEmitter','RibbonEmitter','BeamEmitter'):
            n=2 if kind=='SpriteEmitter' else 1
            for _ in range(n):
                check([self.fixed(4),self.fixed(4)]==[4,1],'emitter version')
        if kind=='SharedSkeletonAnimationMetadata':
            check([self.fixed(4),self.fixed(4)]==[4,9],'animation metadata version')
            for _ in range(self.count()):
                self.fixed(4)
                self.obj()
            self.fixed(4)
            for _ in range(self.count()):self.name()
            check([self.fixed(4),self.fixed(4)]==[4,4],'animation inner version')
            self.words(8)
            self.name()
            self.words(3)
            self.name()
            self.words(self.count()*12)
        check(self.pos==len(self.buf),'native tail')

def scan(path):
    info=inspect(path,True)
    raw,_=unpack(path.read_bytes())
    order='>' if raw[0]==0x9e else '<'
    ex,im=info['export_table'],info['import_table']
    rows=[];blob=bytearray();errors=defaultdict(Counter);counts=Counter();expected=Counter()
    for i,row in enumerate(ex,1):
        name,num,cls,base,outer,size,off=row
        if cls>=0:continue
        kind=im[-cls-1][3]
        if kind not in CLASSES:continue
        expected[kind]+=1
        original=raw[off:off+size]
        a=Tagged(original,info['name_table'],order)
        try:
            a.record(kind)
            check(all(-len(im)<=r<=len(ex) for r in a.refs),'object ref out of range')
            other=Tagged(a.buf,info['name_table'],'<');other.record(kind)
            check(other.buf==a.buf and other.refs==a.refs,'reparse mismatch')
            if order=='<':check(a.buf==original,'native changed')
        except (ValueError,IndexError,struct.error) as err:
            errors[kind][str(err)]+=1
            continue
        rows.append(dict(export=i,kind=kind,name=name,source_offset=off,offset=len(blob),
                         size=size,sha256=hashlib.sha256(a.buf).hexdigest(),refs=a.refs))
        blob+=a.buf;counts[kind]+=1
    report=dict(source=str(path),source_sha256=info['sha256'],expected=expected,converted=counts,errors=errors)
    return report,rows,blob

def build(pc):
    control,_,_=scan(pc/'Content/Maps/0-Lighthouse.bsm')
    museum,rows,blob=scan(Path('xbox_ure/Maps/museum.bsm'))
    dest=Path('intermediate/museum')
    report=dict(control=control,museum=museum,fragment_bytes=len(blob),fragment_sha256=hashlib.sha256(blob).hexdigest())
    print(json.dumps(report,indent=2))
    (dest/'properties.bin').write_bytes(blob)
    (dest/'properties.json').write_text(json.dumps(dict(**report,records=rows),indent=2),encoding='utf-8')
    check((dest/'properties.bin').read_bytes()==blob,'fragment write mismatch')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pc',type=Path)
    build(ap.parse_args().pc)
