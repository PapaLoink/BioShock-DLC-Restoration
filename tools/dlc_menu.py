"""Patch original PC pausePC.swf with a native SlotHolder DLC menu.
Does not patch executable, replace controller UI, or install by default.
"""
import argparse, hashlib, json, struct
from pathlib import Path

def check(ok,msg):
    if not ok:raise ValueError(msg)
def u16(n):return struct.pack('<H',n)
def u32(n):return struct.pack('<I',n)
def c(s):return s.encode('ascii')+b'\0'
def sha(b):return hashlib.sha256(b).hexdigest()
def tag(k,d=b''):
    return u16((k<<6)|len(d))+d if len(d)<63 else u16((k<<6)|63)+u32(len(d))+d
def tags(b,p=0):
    while p<len(b):
        start=p;h=struct.unpack_from('<H',b,p)[0];p+=2;k=h>>6;n=h&63
        if n==63:n=struct.unpack_from('<I',b,p)[0];p+=4
        d=b[p:p+n];check(len(d)==n,'tag length');p+=n
        yield start,k,d
        if k==0:break
    check(p==len(b),'trailing SWF bytes')

def action(op,payload=b''):
    return bytes([op])+(u16(len(payload))+payload if op>=128 else b'')
def push(*args):
    return action(0x96,b''.join(b'\x00'+c(v) if isinstance(v,str) else b'\x05'+bytes([v]) if isinstance(v,bool) else b'\x07'+struct.pack('<i',v) for v in args))
def var(n):return push(n)+b'\x1c'
def member(obj,n):return obj+push(n)+b'\x4e'
root=var('_root')
def setroot(n,v):return root+push(n,v)+b'\x4f'
def rootcall(n,*args):return push(*reversed(args),len(args))+root+push(n)+b'\x52\x17'
def call(obj,n,*args):return push(*reversed(args),len(args))+obj+push(n)+b'\x52\x17'
def fs(cmd):return action(0x83,c('FSCommand:RunConsoleCommand')+c('Command='+cmd))
def iftrue(cond,body):return cond+b'\x12'+action(0x9d,struct.pack('<h',len(body)))+body
def ret():return push(0)+b'\x3e'
def eq(n,v):return var(n)+push(v)+b'\x49'
def func(n,body):return action(0x9b,c(n)+u16(0)+u16(len(body)))+body
def actions(d):
    p=0
    while p<len(d):
        start=p;o=d[p];p+=1;n=0
        if o>=128:n=struct.unpack_from('<H',d,p)[0];p+=2
        a=d[p:p+n];p+=n
        if o==0x9b:
            size=struct.unpack_from('<H',a,len(a)-2)[0]
            body=d[p:p+size];p+=size
        else:body=b''
        check(p<=len(d),'action bounds')
        yield start,o,a,body
        if o==0:break
    check(p==len(d),'action boundary')
def patch_functions(d,replacements):
    out=b'';seen=set()
    for _,op,a,body in actions(d):
        if op==0x9b:
            name=a.split(b'\0',1)[0].decode('ascii')
            if name in replacements:
                body=replacements[name](body);a=a[:-2]+u16(len(body));seen.add(name)
        out+=action(op,a)+body
    check(seen==set(replacements),'function patch mismatch')
    return out

def matrix(x,y,sx=1.0,sy=1.0):
    def signed(values):
        n=max(1,max(abs(v).bit_length()+1 for v in values))
        return f'{n:05b}'+''.join(f'{v&((1<<n)-1):0{n}b}' for v in values)
    bits=('0' if (sx,sy)==(1,1) else '1'+signed([round(sx*65536),round(sy*65536)]))+'0'+signed([x,y])
    bits+='0'*(-len(bits)%8)
    return int(bits,2).to_bytes(len(bits)//8,'big')
def place(depth,id,x,y,name):
    return tag(26,b'\x26'+u16(depth)+u16(id)+matrix(x,y)+c(name))
def replace16(b,offset,n):return b[:offset]+u16(n)+b[offset+2:]
def make_menu(src):
    check(sha(src)=='094ec86342ec0f4b58a2de3bbc61a3b146b37d928a786a4f054e207b6a5bd87b','unsupported original menu digest')
    check(src[:4]==b'FWS\x06' and len(src)==struct.unpack_from('<I',src,4)[0],'unsupported SWF')
    start=12+(5+4*(src[8]>>3)+7)//8
    entries=list(tags(src,start))
    defs={struct.unpack_from('<H',d)[0]:(k,d) for _,k,d in entries if k in (2,6,7,10,11,20,21,22,32,33,34,35,36,37,39,46,48,83,84)}
    check(len(defs)>500 and defs[490][0]==39,'expected PC menu')
    # Allocate high, unused IDs, leaving all original symbol numbers intact.
    nextid=max(defs)+1
    new=[]
    def alloc():
        nonlocal nextid
        x=nextid;nextid+=1;check(x<65536,'character ids');return x
    def slot(label,key):
        ids=[]
        for old in (466,467,468):
            k,d=defs[old];i=alloc()
            check(d.endswith(c('FrontEndNewGame')+c('NEW GAME')),'text template')
            d=replace16(d,0,i)[:-len(c('FrontEndNewGame')+c('NEW GAME'))]+c(key)+c(label)
            new.append(tag(k,d));ids.append(i)
        k,d=defs[469];i=alloc()
        d=replace16(d,0,i)
        for old,n in zip((466,467,468),ids):
            check(d.count(u16(old))==1,'slot reference')
            d=d.replace(u16(old),u16(n))
        new.append(tag(k,d))
        return i
    dlc=slot('DOWNLOADABLE CONTENT','FrontEndChallengeRoom')
    labels=[('MUSEUM OF ORPHANED CONCEPTS','FrontEndMuseum'),('THE I IN TEAM','FrontEndChallengeRoomOne'),
            ('A SHOCKING TURN OF EVENTS','FrontEndChallengeRoomTwo'),('WORLDS OF HURT','FrontEndChallengeRoomThree'),('BACK','DLCBack')]
    sub=[slot(label,key) for label,key in labels]
    holder=defs[490][1]
    check(holder[:4]==u16(490)+u16(1),'holder template')
    hs=list(tags(holder,4))
    check([k for _,k,_ in hs]==[12,26,26,26,26,26,26,1,0],'holder structure')
    # Stock six entries plus seventh, with separate five-choice DLC page.
    # Existing slot coordinates, 40-pixel vertical pitch; no other root frame altered.
    first=b''.join(tag(k,d) for _,k,d in hs[:-2])
    first+=place(19,dlc,12819,10959,'Slot6')+tag(1)
    newholder=u16(490)+u16(1)+first+tag(0)
    subholder=alloc()
    subpage=tag(12,var('this')+push('_visible',False)+b'\x4f\x07\0')
    for j,i in enumerate(sub):subpage+=place(1+j*3,i,12819,6159+j*800,'Slot'+str(j))
    new.append(tag(39,u16(subholder)+u16(1)+subpage+tag(1)+tag(0)))
    # The original labels are not buttons. Frame 17 has a separate set of
    # invisible DefineButton2 hit regions which call native SelectSlot and
    # AcceptOrSelect. Reuse those native hit regions on the stock page, add
    # a real seventh button, and switch all hit regions with the submenu.
    original_buttons=(492,104,106,108,105,109)
    placements={}
    for off,k,d in entries:
        if k==26 and len(d)>=5 and d[0]==0x1e:
            depth,ident=struct.unpack_from('<HH',d,1)
            if ident in original_buttons and 4131810<=off<=4131935:
                placements[ident]=d
    check(set(placements)==set(original_buttons),'native mouse placements')
    template=defs[104][1]
    offset=struct.unpack_from('<H',template,3)[0]
    hit_end=3+offset
    check(offset==18 and template[hit_end-1]==0,'native button hit record')
    def button(slotnum):
        ident=alloc()
        # Use the original hit-only shape and native transition conditions.
        # Select the clicked slot explicitly, even if mouse rollover was lost.
        conds=[(1,rootcall('SelectSlot',slotnum)),(2,rootcall('SelectSlot',-1)),
               (4,rootcall('DLCEnter' if slotnum==6 else 'DLCChoose'+str(slotnum)))]
        data=replace16(template[:hit_end],0,ident)
        for i,(flags,body) in enumerate(conds):
            data+=u16(4+len(body)+1 if i<len(conds)-1 else 0)+u16(flags)+body+b'\0'
        return ident,tag(34,data)
    def hit_place(depth,ident,y,wide=True):
        # Match the native hit-only button's internal transform; extend the
        # width to encompass the longer DLC labels.
        scale=.65 if wide else .3011627197265625
        return tag(26,b'\x06'+u16(depth)+u16(ident)+matrix(round(12863-253*scale),y,scale,.978759765625))
    hit_defs=[]
    b6,bd=button(6);hit_defs.append(bd)
    hit1=tag(12,b'\x07\0')+b''.join(tag(26,placements[i]) for i in original_buttons)
    hit1+=hit_place(33,b6,11569)+tag(1)
    hit2=tag(12,var('this')+push('_visible',False)+b'\x4f\x07\0')
    for j,y in enumerate((7956,8558,9160,9763,10365)):
        i,bd=button(j);hit_defs.append(bd)
        hit2+=hit_place(21+2*j,i,y)
    button_holder=alloc()
    sub_button_holder=alloc()
    hit_defs.append(tag(39,u16(button_holder)+u16(1)+hit1+tag(0)))
    hit_defs.append(tag(39,u16(sub_button_holder)+u16(1)+hit2+tag(1)+tag(0)))
    holderobj=member(root,'SlotHolder')
    button_holder_obj=member(root,'DLCButtons')
    subobj=member(root,'DLCSlots')
    subbuttons=member(root,'DLCSubButtons')
    def visible(obj,value):return obj+push('_visible',value)+b'\x4f'
    def highlight(obj,idx,frame):return call(member(obj,'Slot'+str(idx)),'gotoAndStop',frame)
    enter=setroot('DLCMenuActive',True)+setroot('maxSelections',len(labels))
    enter+=visible(holderobj,False)+visible(button_holder_obj,False)+visible(subobj,True)+visible(subbuttons,True)+setroot('selectorPos',-1)
    back=setroot('DLCMenuActive',False)+setroot('maxSelections',7)
    back+=visible(subobj,False)+visible(subbuttons,False)+visible(holderobj,True)+visible(button_holder_obj,True)+setroot('selectorPos',-1)
    for j in range(7):back+=highlight(holderobj,j,1)
    def root_eq(n,v):return member(root,n)+push(v)+b'\x49'
    def select_slot(body):
        # Submenu highlight uses separate movie clips, not native SlotHolder.
        subselect=b''.join(highlight(subobj,j,1) for j in range(5))
        subselect+=root+push('selectorPos')+var('SlotNum')+b'\x4f'
        for j in range(5):subselect+=iftrue(eq('SlotNum',j),highlight(subobj,j,2))
        return iftrue(member(root,'DLCMenuActive'),subselect+ret())+body
    select=iftrue(root_eq('selectorPos',4),back+ret())
    for j,mapname in enumerate(('museum','ChallengeRoomDecoy','ChallengeRoomElectric','ChallengeRoomCombat')):
        select+=iftrue(root_eq('selectorPos',j),fs('LeftMainMenu')+fs('SetMouseVisibility FALSE')+fs('open '+mapname)+ret())
    select+=ret()
    handlers=func('DLCEnter',enter)+func('DLCBack',back)
    for j,mapname in enumerate(('museum','ChallengeRoomDecoy','ChallengeRoomElectric','ChallengeRoomCombat')):
        handlers+=func('DLCChoose'+str(j),fs('LeftMainMenu')+fs('SetMouseVisibility FALSE')+fs('open '+mapname))
    handlers+=func('DLCChoose4',back)
    def main_accept(body):
        # Native confirmation/trap behavior is unchanged for ordinary selections.
        # Use explicit root members; the engine can invoke this in another scope.
        return iftrue(member(root,'DLCMenuActive'),select)+iftrue(root_eq('selectorPos',6),rootcall('DLCEnter')+ret())+body
    def cancel(body):return iftrue(member(root,'DLCMenuActive'),back+ret())+body
    def start_screen(body):
        # Original maxSelections assignments (PC 6, controller 4).
        for n in (6,):
            old=b'\x96\x09\x00\x04\x01\x08\x64\x07'+u32(n)+b'\x4f'
            check(body.count(old)==1,'maxSelections assignment')
            body=body.replace(old,old[:-5]+u32(7)+b'\x4f')
        return body
    out=bytearray(src[:start]);changes=[]
    for index,(off,k,d) in enumerate(entries):
        before=d
        if k==12 and b'SwitchToStartScreen\0' in d and b'CAN_CONTINUE' in d and b'InitializeMovie\0' in d:
            d=patch_functions(d,{'SwitchToStartScreen':start_screen,'SelectSlot':select_slot});changes.append('start selection range')
        elif k==12 and b'ConfirmExitToWindowsScreen\0' in d and b'Command=EnteredMainMenu\0' in d:
            d=patch_functions(d,{'AcceptOrSelect':main_accept,'CancelOrExit':cancel})
            d=d[:-1]+handlers+setroot('DLCMenuActive',False)+b'\0';changes.append('main menu dispatch')
        elif k==39 and d[:2]==u16(490):
            out+=b''.join(new);d=newholder;changes.append('separate native-styled DLC slot holder')
        elif k==26 and off==4131485:
            out+=tag(26,replace16(replace16(d,1,22),3,subholder)[:-len(c('SlotHolder'))]+c('DLCSlots'))
        elif k==26 and off==4131565:
            check(d[:5]==bytes.fromhex('161400eb01'),'version label placement')
            d=d[:5]+matrix(10840,12237,1.010101318359375,1.001708984375)+d[-2:]
        elif k==28 and off==4135152:
            out+=tag(28,u16(22))
        elif k==26 and d in placements.values():
            if d==placements[492]:
                out+=b''.join(hit_defs)+place(21,button_holder,0,0,'DLCButtons')+place(23,sub_button_holder,0,0,'DLCSubButtons')
                changes.append('native mouse hit regions and submenu buttons')
            continue
        end=entries[index+1][0] if index+1<len(entries) else len(src)
        out+=src[off:end] if d==before else tag(k,d)
    check(len(changes)==4,'patch targets')
    struct.pack_into('<I',out,4,len(out))
    list(tags(out,start))
    return bytes(out),changes

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('original',type=Path)
    ap.add_argument('--output',type=Path,default=Path('intermediate/menu/pausePC.swf'))
    a=ap.parse_args();src=a.original.read_bytes();out,changes=make_menu(src)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_bytes(out)
    report=dict(original_sha256=sha(src),patched_sha256=sha(out),bytes=len(out),changes=changes)
    a.output.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
