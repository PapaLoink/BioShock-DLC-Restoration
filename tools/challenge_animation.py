"""Endian conversion of DLC animation sections with local PC skeleton controls."""
from museum_animation import sections,fixups
from pc_packages import check
import struct
from collections import Counter

def section(d,j,o):
    s,l,g,t,e,*_=struct.unpack_from(o+'7I',d,84+48*j)
    cs=struct.unpack_from(o+'I',d,84)[0]
    def table(a,b,n):
        return [r for r in struct.iter_unpack(o+str(n)+'I',d[s+a:s+a+(b-a)//(4*n)*4*n]) if r[0]!=0xffffffff]
    types=[(a,d[cs+c:d.index(b'\0',cs+c)].decode()) for a,b,c in table(t,e,3)]
    return d[s:s+l],dict(table(l,g,2)),table(g,t,3),types

def convert(x,p):
    src=sections(x,'>')
    pc=sections(p,'<')
    check(src[0]==pc[0] and src[-1]==pc[-1],'Havok type layout')
    out=bytearray(x)
    def swap(pos,n,w=4):
        check(pos+n*w<=len(out),'animation range')
        for i in range(w):out[pos+i:pos+n*w:w]=x[pos+w-1-i:pos+n*w:w]
    swap(8,2);swap(20,5);out[17]=1
    for j,layout in enumerate(src):
        off=84+j*48
        swap(off,7)
        start=struct.unpack_from('>I',x,off)[0]
        swap(start+layout[1],(layout[-1]-layout[1])//4)
        if j in (0,len(src)-1):
            donor=struct.unpack_from('<I',p,84+(0 if j==0 else len(pc)-1)*48)[0]
            if not j:
                q=0
                while q<layout[-1] and x[start+q:start+q+4]!=b'\xff'*4:
                    swap(start+q,1)
                    q=x.index(b'\0',start+q+5)-start+1
                check(out[start:start+layout[-1]]==p[donor:donor+layout[-1]],'class signature mismatch')
            else:
                check(fixups(x,'>')[-1]==fixups(p,'<')[-1] or len(src)!=len(pc),'type fixups')
                out[start:start+layout[1]]=p[donor:donor+layout[1]]
            continue
        a,local,glob,types=section(x,j,'>')
        def value(q):return struct.unpack_from('>I',a,q)[0]
        if layout[0]=='__data__':
            if [n for _,n in types]==['ap4AnimationPackageRoot','hkSkeleton']+['hkBone']*40:
                skel=types[1][0]
                check(value(20)==12 and [value(skel+q) for q in (8,16,24)]==[40]*3,'wheel rig')
                swap(start+20,1)
                swap(start+skel,7)
                swap(start+local[skel+4],40,2)
                swap(start+local[skel+20],40*12)
                for offset,_ in types[2:]:swap(start+offset+4,1)
                continue
            b,pl,pg,pt=section(p,len(pc)-2,'<')
            split=types[1][0];other=pt[1][0]
            check(len(a)-split==len(b)-other and
                  [(i-split,n) for i,n in types[1:]]==[(i-other,n) for i,n in pt[1:]],'skeleton layout')
            check({k-split:v-split for k,v in local.items() if k>=split}==
                  {k-other:v-other for k,v in pl.items() if k>=other},'skeleton local fixups')
            check([(k-split,v-split) for k,s,v in glob if k>=split]==
                  [(k-other,v-other) for k,s,v in pg if k>=other],'skeleton global fixups')
            check(value(20)==sum(1 for k,s,v in glob if 32<=k<split),'binding count')
            swap(start+20,1)
            out[start+split:start+len(a)]=b[other:]
            continue
        for q,kind in types:
            pos=start+q
            if kind=='hkAnimationBinding':
                n=value(q+8); swap(pos+8,1)
                if n:swap(start+local[q+4],n,2)
            elif kind=='hkWaveletSkeletalAnimation':
                swap(pos,10);swap(pos+44,13)
                check(local[q+84]+value(q+88)<=len(a),'compressed wavelet stream')
            elif kind=='hkInterleavedSkeletalAnimation':
                swap(pos,10);swap(start+local[q+32],12*value(q+36))
            elif kind=='hkDefaultAnimatedReferenceFrame':
                swap(pos,16);swap(start+local[q+52],4*value(q+56))
            elif kind=='hkAnnotationTrack':
                check(value(q+8)==0,'annotation keys')
            else:raise ValueError(kind)
    check(sections(out,'<')==src and fixups(out,'<')==fixups(x,'>'),'animation reparse')
    return bytes(out)
