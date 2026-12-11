"""Typed readers for BioShock native geometry. Preserve package-relative references."""
from actor_records import Actor
from pc_packages import check,inspect,unpack
from pathlib import Path
from collections import defaultdict,Counter
import struct,sys,json

class Geometry(Actor):
    structured_materials=True
    def words(self,count,width=4):
        check(0<=count<=len(self.buf)//width,'bad array count')
        start=self.pos
        raw=self.take(count*width)
        if self.order=='>':
            for j in range(width):
                self.buf[start+j:self.pos:width]=raw[width-1-j::width]

    def count(self):
        n=self.ci()
        check(0<=n<=len(self.buf),'invalid count')
        return n

    def preamble(self):
        check([self.fixed(4),self.fixed(4)]==[4,3],'object version')

    def proxy(self):
        self.preamble()
        check(self.name()=='None','proxy properties')
        self.words(7)
        self.shapes()
        self.fixed(4)
        check(self.pos==len(self.buf),'proxy end')

    def shapes(self,embedded=False):
        spheres=self.count()
        self.words(spheres*17)
        boxes=self.count()
        self.words(boxes*19)
        check(self.count()==0,'cylinder')
        hulls=self.count()
        for _ in range(hulls):
            self.words(self.count()*3)
            self.words(self.count()*4)
            if embedded:
                self.words(self.count())
                self.words(self.count()*3)
                self.words(self.count()*3)
                self.words(self.count()*4)
                self.words(6)
                self.fixed(1)
        for _ in range(self.count()):
            self.tree()
            self.words(3*self.count())
        self.values.update(boxes=boxes,hulls=hulls,spheres=spheres)

    def instance(self):
        self.preamble()
        self.props()
        check([self.fixed(4),self.fixed(4)]==[4,5],'instance version')
        self.values['mesh']=self.ci()
        lightmaps=[]
        for _ in range(self.count()):
            check([self.fixed(4),self.fixed(4)]==[4,2],'lightmap version')
            refs=[self.ci() for _ in range(self.count())]
            metadata=[self.fixed(4) for _ in range(3)]
            lightmaps.append(dict(refs=refs,metadata=metadata))
        if len(lightmaps)==1 and len(self.buf)-self.pos==34:
            lightmaps[0]['metadata'].extend(self.fixed(4) for _ in range(3))
            v=self.fixed(4)
            check([self.fixed(4),self.fixed(4)]==[4,2],'atlas instance version')
            dims=[self.fixed(4),self.fixed(4)]
            check(dims==[252,252] and self.take(2)==bytes(2),'atlas instance size')
            self.values.update(vertices=v,lightmaps=lightmaps,atlas_size=dims)
            return
        v=self.fixed(4)
        check([self.fixed(4),self.fixed(4)]==[4,2],'color version')
        check(self.fixed(4)==v,'vertex count')
        check(self.fixed(4)==1,'color stride')
        check(self.take(2)==bytes(2),'instance trailer')
        check(self.pos==len(self.buf),'instance end')
        self.values.update(vertices=v,lightmaps=lightmaps)

    def polys(self):
        self.preamble()
        self.props()
        n=self.fixed(4)
        check(n==self.fixed(4) and n<=len(self.buf)//8,'poly count')
        for _ in range(n):
            v=self.count()
            check(3<=v<=64,'poly vertices')
            self.words(12+3*v)
            self.fixed(4)
            self.ci()
            self.ci()
            self.name()
            self.ci()
            self.ci()
            self.fixed(4)
        check(self.pos==len(self.buf),'poly end')
        self.values['polygons']=n

    def model(self):
        self.preamble()
        self.props()
        self.words(6)
        self.fixed(1)
        self.words(4)
        check([self.fixed(4),self.fixed(4)]==[4,7],'model version')
        vectors=self.count()
        self.words(vectors*3)
        points=self.count()
        self.words(points*3)
        nodes=self.count()
        zone_mask=0
        for _ in range(nodes):
            self.words(4)  # splitting plane
            # A single 64-bit zone mask. Swapping two 32-bit halves separately
            # moves visibility for zones 1 and 2 into zones 33 and 34.
            zone_mask |= self.fixed(8)
            self.words(13)
            self.take(4)  # zone indices, vertex count, node flags
            self.words(5)
        surfaces=self.count()
        material_refs=[]
        actor_refs=[]
        for _ in range(surfaces):
            check([self.fixed(4),self.fixed(4)]==[4,1],'surface version')
            material_refs.append(self.ci())
            self.words(6)
            actor_refs.append(self.ci())
            self.words(5)
        vertices=self.count()
        # Main level models contain indices beyond the initial point array
        # on both platforms; do not impose an unproven point-index invariant.
        self.words(vertices*2)
        self.fixed(4)  # shared sides
        zones=self.fixed(4)
        if zones:
            check(zone_mask.bit_length()<=zones,'BSP node mask references nonexistent zone')
        self.values['node_zone_mask']=zone_mask
        check(zones<=len(self.buf)//37,'zone count')
        zone_refs=[]
        for _ in range(zones):
            zone_refs.append(self.ci())
            self.words(3,8)
            self.words(3)
        poly=self.ci()
        bounds=self.count()
        for _ in range(bounds):
            self.words(6)
            self.fixed(1)
        hulls=self.count()
        self.words(hulls)
        leaves=self.count()
        self.words(leaves*3)
        light_refs=[self.ci() for _ in range(self.count())]
        other_refs=[self.ci() for _ in range(self.count())]
        self.words(2)
        lightmaps=self.count()
        layer_refs=[]
        for _ in range(lightmaps):
            check([self.fixed(4),self.fixed(4)]==[4,2],'BSP lightmap version')
            self.words(22)
            for _ in range(self.count()):
                check([self.fixed(4),self.fixed(4)]==[4,1],'BSP lightmap layer')
                layer_refs.extend(self.ci() for _ in range(3))
                self.words(3)
        atlas_refs=[]
        for _ in range(self.count()):
            check([self.fixed(4),self.fixed(4)]==[4,1],'BSP atlas version')
            atlas_refs.append(self.ci())
        check(self.fixed(4)==zones,'BSP zone repeat')
        leaf_bounds=self.count()
        check(leaf_bounds==leaves,'BSP leaf bounds count')
        for _ in range(leaf_bounds):
            self.words(6)
            self.fixed(1)
        check(self.fixed(1)==0 and self.pos==len(self.buf),'model end')
        self.values.update(vectors=vectors,points=points,nodes=nodes,surfaces=surfaces,
                           vertices=vertices,zones=zones,poly=poly,bounds=bounds,
                           hull_words=hulls,leaves=leaves,lightmaps=lightmaps,
                           material_refs=material_refs,actor_refs=actor_refs,
                           zone_refs=zone_refs,light_refs=light_refs,other_refs=other_refs,
                           layer_refs=layer_refs,atlas_refs=atlas_refs)

    def tree(self):
        nodes=self.count()
        for _ in range(nodes):
            self.words(6)
            self.fixed(4)
            self.words(2,2)
        triangles=self.count()
        self.words(4*triangles,2)
        return nodes,triangles

    def mesh(self):
        self.preamble()
        self.props()
        self.values['geometry_start']=self.pos
        self.words(6)
        self.fixed(1)
        self.words(4)
        check([self.fixed(4),self.fixed(4)]==[4,8],'mesh version')
        sections=self.count()
        for _ in range(sections):
            self.fixed(4)
            self.words(5,2)
        self.words(6)
        self.fixed(1)
        vertices=self.count()
        self.values.update(sections=sections,vertices=vertices,vertex_start=self.pos)
        self.words(vertices*6)
        channels=self.count()
        check(channels<=8,'UV count')
        for _ in range(channels):
            check(self.count()==vertices,'UV length')
            self.words(vertices*2)
            self.fixed(4)
        indices=self.count()
        self.values.update(channels=channels,indices=indices,index_start=self.pos)
        self.words(indices,2)
        check(indices%3==0 and all(t[0]<vertices for t in struct.iter_unpack('<H',self.buf[self.values['index_start']:self.pos])),'bad triangle')
        self.fixed(4)
        check(self.count()==0,'secondary indices')
        nodes,triangles=self.tree()
        self.values.update(nodes=nodes,collision_triangles=triangles,bulk_pointer=self.pos)
        pointer=self.fixed(4)
        check(pointer==self.offset+self.pos+9,'lazy end')
        self.words(2)
        check(self.count()==0,'lazy data')
        self.fixed(4)
        self.values['proxy']=self.ci()
        self.shapes(True)
        self.values['tail']=self.pos
        self.fixed(4)
        for _ in range(self.count()):
            self.ci()
            self.fixed(4)
        self.words(2)
        self.ci()
        self.fixed(4)
        for _ in range(self.count()):
            n=self.count()
            self.words(n,2)
            check(n and self.buf[self.pos-2:self.pos]==bytes(2),'socket name')
            self.words(22)
        self.words(self.count(),2)
        for _ in range(self.count()):
            self.words(self.count())
            self.fixed(4)
        self.words(3)
        mopp=self.fixed(4)
        check(mopp in (0,1),'mesh MOPP count')
        if mopp:
            size=self.fixed(4)
            payload=self.take(size)
            check(size>=20 and struct.unpack_from('<I',payload,16)[0]==size-20,'mesh MOPP length')
            # A 16-byte opaque trailer follows the complete MOPP code.
            self.values['mopp_trailer']=self.take(16).hex()
        check(self.pos==len(self.buf),'mesh end')

def records(path):
    b,_=unpack(path.read_bytes())
    info=inspect(path,True)
    ex=info['export_table']
    order='>' if b[0]==0x9e else '<'
    for i,(name,num,cls,_,outer,size,off) in enumerate(ex,1):
        if cls>=0:continue
        kind=info['import_table'][-cls-1][3]
        if kind not in ('StaticMesh','HkMeshProxy','StaticMeshInstance','Polys','Model'):continue
        parent=ex[outer-1][0] if outer>0 else ''
        record=Geometry(b[off:off+size],info['name_table'],order)
        record.offset=off
        yield i,kind,name,parent,record
