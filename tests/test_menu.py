"""Check the DLC page and button dispatch against a locally supplied stock SWF."""
import os, sys, struct, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from dlc_menu import make_menu, tags, actions, rootcall, fs, setroot

class MenuTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('BIOSHOCK_ORIGINAL_MENU'),'Original menu not supplied')
    def test_native_mouse_buttons(self):
        out,_=make_menu(Path(os.environ['BIOSHOCK_ORIGINAL_MENU']).read_bytes())
        start=12+(5+4*(out[8]>>3)+7)//8
        frame=1;holders={};defs={};handlers={}
        for _,k,d in tags(out,start):
            if k in (34,39):defs[int.from_bytes(d[:2],'little')]=(k,d)
            if frame==17 and k==26:
                for name in ('DLCButtons','DLCSlots','DLCSubButtons'):
                    if d.endswith(name.encode()+b'\0'):
                        holders[name]=int.from_bytes(d[3:5],'little')
            if frame==17 and k==12:
                for _,op,a,body in actions(d):
                    if op==0x9b:handlers[a.split(b'\0')[0].decode()]=body
            if k==1:frame+=1
        self.assertEqual(set(holders),{'DLCButtons','DLCSlots','DLCSubButtons'})
        def children(name,count):
            k,d=defs[holders[name]]
            self.assertEqual((k,int.from_bytes(d[2:4],'little')),(39,1))
            ids=[int.from_bytes(v[3:5],'little') for _,k,v in tags(d,4) if k==26]
            self.assertEqual(len(ids),count)
            return ids
        main=children('DLCButtons',7)
        sub=children('DLCSubButtons',5)
        children('DLCSlots',5)
        for slot,ident in [(6,main[-1])]+list(enumerate(sub)):
            k,d=defs[ident];self.assertEqual(k,34)
            pos=3+struct.unpack_from('<H',d,3)[0];conds=[]
            while True:
                length,flag=struct.unpack_from('<HH',d,pos)
                end=pos+length if length else len(d)
                body=d[pos+4:end];list(actions(body));conds.append((flag,body))
                if not length:break
                pos=end
            handler='DLCEnter' if slot==6 else 'DLCChoose'+str(slot)
            self.assertEqual(conds,[(1,rootcall('SelectSlot',slot)+b'\0'),
                (2,rootcall('SelectSlot',-1)+b'\0'),(4,rootcall(handler)+b'\0')])
            self.assertIn(handler,handlers)
        self.assertNotIn(b'EnteredMainMenu',handlers['DLCEnter'])
        self.assertNotIn(b'ResetList',handlers['DLCEnter'])
        self.assertIn(setroot('maxSelections',5),handlers['DLCEnter'])
        self.assertIn(setroot('maxSelections',7),handlers['DLCBack'])
        for j,name in enumerate(('museum','ChallengeRoomDecoy','ChallengeRoomElectric','ChallengeRoomCombat')):
            self.assertIn(fs('open '+name),handlers['DLCChoose'+str(j)])
        self.assertEqual(handlers['DLCChoose4'],handlers['DLCBack'])

if __name__=='__main__':unittest.main()
