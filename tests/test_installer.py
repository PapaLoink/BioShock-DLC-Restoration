"""Synthetic filesystem tests: never read or modify an installed game."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import setup_mod as mod

def sha(data):return hashlib.sha256(data).hexdigest()

class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.game=root/'game'
        self.stage=root/'stage'
        self.original={rel:b'original '+rel.encode() for rel in mod.STOCK}
        self.new={rel:b'generated '+rel.encode() for rel in mod.FILES}
        self.stock={rel:sha(data) for rel,data in self.original.items()}
        self.manifest={rel:sha(data) for rel,data in self.new.items()}
        for rel,data in self.original.items():self.write(self.game/rel,data)
        for rel,data in self.new.items():self.write(self.stage/rel,data)
        self.stack=patch.multiple(mod,STOCK=self.stock,require_stopped=lambda:None)
        self.stack.start()
        self.addCleanup(self.stack.stop)
    @staticmethod
    def write(p,data):
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
    def assert_stock(self):
        for rel,data in self.original.items():self.assertEqual((self.game/rel).read_bytes(),data)
        for rel in mod.NEW:self.assertFalse((self.game/rel).exists())
    def test_install_and_restore(self):
        mod.install(self.game,self.stage,self.manifest)
        for rel,data in self.new.items():self.assertEqual((self.game/rel).read_bytes(),data)
        self.assertEqual((self.game/'Builds/Release/Bioshock.exe').read_bytes(),self.original['Builds/Release/Bioshock.exe'])
        mod.restore(self.game)
        self.assert_stock()
        self.assertFalse((self.game/mod.STATE).exists())
    def test_reject_modified_stock(self):
        rel=mod.CHANGED[0]
        self.write(self.game/rel,b'other mod')
        with self.assertRaises(RuntimeError):mod.install(self.game,self.stage,self.manifest)
        self.assertEqual((self.game/rel).read_bytes(),b'other mod')
        self.assertFalse((self.game/mod.STATE).exists())
    def test_reject_existing_map(self):
        self.write(self.game/mod.NEW[0],b'existing')
        with self.assertRaises(RuntimeError):mod.install(self.game,self.stage,self.manifest)
        self.assertEqual((self.game/mod.NEW[0]).read_bytes(),b'existing')
    def test_reject_bad_build(self):
        self.write(self.stage/mod.NEW[0],b'corrupt')
        with self.assertRaises(RuntimeError):mod.install(self.game,self.stage,self.manifest)
        self.assert_stock()
    def test_interrupted_install_rolls_back(self):
        real=mod.atomic_copy
        failed=False
        def fail_once(src,dst,h):
            nonlocal failed
            if not failed and src==self.stage/mod.NEW[0]:
                failed=True
                raise OSError('simulated interrupted write')
            return real(src,dst,h)
        with patch.object(mod,'atomic_copy',fail_once):
            with self.assertRaises(OSError):mod.install(self.game,self.stage,self.manifest)
        self.assertTrue(failed)
        self.assert_stock()
        self.assertFalse((self.game/mod.STATE).exists())
    def test_restore_refuses_changed_files(self):
        mod.install(self.game,self.stage,self.manifest)
        self.write(self.game/mod.NEW[0],b'changed')
        with self.assertRaises(RuntimeError):mod.restore(self.game)
        self.assertEqual((self.game/mod.NEW[0]).read_bytes(),b'changed')
        self.assertTrue((self.game/mod.STATE/'manifest.json').exists())
    def test_backup_failure_leaves_no_active_transaction(self):
        with patch.object(mod,'atomic_copy',side_effect=OSError('backup failed')):
            with self.assertRaisesRegex(OSError,'backup failed'):
                mod.install(self.game,self.stage,self.manifest)
        self.assert_stock()
        self.assertFalse(list(self.game.glob(mod.STATE+'*')))
        mod.install(self.game,self.stage,self.manifest)
        mod.restore(self.game)
    def test_no_menu_install(self):
        manifest={k:v for k,v in self.manifest.items() if k!=mod.MENU}
        self.write(self.game/mod.MENU,b'separate menu mod')
        mod.install(self.game,self.stage,manifest)
        self.assertEqual((self.game/mod.MENU).read_bytes(),b'separate menu mod')
        self.write(self.game/mod.MENU,b'updated separate menu mod')
        mod.restore(self.game)
        self.assertEqual((self.game/mod.MENU).read_bytes(),b'updated separate menu mod')
        self.assertFalse((self.game/mod.STATE).exists())
        for rel,data in self.original.items():
            if rel!=mod.MENU:self.assertEqual((self.game/rel).read_bytes(),data)
        for rel in mod.NEW:self.assertFalse((self.game/rel).exists())

if __name__=='__main__':unittest.main()
