"""Test quest integration with synthetic configuration bundles."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from challenge_config import QUEST_ROOMS, patch_config, read_bundle, sections


def bundle(rows, order):
    encoding = "utf-16le" if order == "<" else "utf-16be"
    result = bytearray()
    for name, data in rows:
        encoded = name.encode(encoding) + bytes(2)
        result += bytes([len(encoded) // 2]) + encoded + struct.pack(order + "I", len(data)) + data
    return bytes(result)


class QuestConfigTests(unittest.TestCase):
    def setUp(self):
        self.other = b"an unrelated configuration member\x00\xff"
        self.campaign = (
            b"[ShockGame.QuestManager]\r\nQuestNames=Campaign\r\n\r\n"
            b"[Campaign]\r\nDescription=Campaign objective\r\n"
        )
        self.definitions = {
            name: b"[%s]\r\nReleventLevelLabel=%s\r\nDescription=Synthetic objective\r\n" % (name, room)
            for name, room in QUEST_ROOMS.items()
        }
        self.xbox_quests = b"[ShockGame.QuestManager]\r\n" + b"".join(
            b"QuestNames=%s\r\n" % name for name in QUEST_ROOMS
        ) + b"\r\n" + b"\r\n".join(self.definitions.values())
        self.pc = bundle([("Quests.ini", self.campaign), ("Other.ini", self.other)], "<")

    def test_preserves_campaign_and_merges_registered_quests(self):
        xbox = bundle([("Quests.ini", self.xbox_quests), ("Other.ini", b"different")], ">")
        merged = {name: data for name, _, data in read_bundle(patch_config(self.pc, xbox), "<")}
        self.assertEqual(merged["Other.ini"], self.other)
        quests = merged["Quests.ini"]
        self.assertIn(b"QuestNames=Campaign\r\n", quests)
        self.assertIn(b"[Campaign]\r\nDescription=Campaign objective\r\n", quests)
        self.assertEqual(set(sections(quests)) - set(sections(self.campaign)), set(QUEST_ROOMS))
        for name, definition in self.definitions.items():
            self.assertIn(definition, quests)
            self.assertEqual(quests.count(b"QuestNames=%s\r\n" % name), 1)

    def test_rejects_truncated_source_and_unregistered_quests(self):
        xbox = bundle([("Quests.ini", self.xbox_quests)], ">")
        with self.assertRaisesRegex(ValueError, "Truncated"):
            patch_config(self.pc, xbox[:-1])
        incomplete = self.xbox_quests.replace(b"QuestNames=CRDSister\r\n", b"")
        with self.assertRaisesRegex(ValueError, "registrations"):
            patch_config(self.pc, bundle([("Quests.ini", incomplete)], ">"))

    def test_rejects_already_patched_configuration(self):
        xbox = bundle([("Quests.ini", self.xbox_quests)], ">")
        with self.assertRaisesRegex(ValueError, "already contains"):
            patch_config(patch_config(self.pc, xbox), xbox)
