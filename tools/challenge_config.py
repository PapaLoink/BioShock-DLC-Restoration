"""Merge quest records from a local Xbox DLC bundle into the original PC config."""
import argparse
import re
import struct
from pathlib import Path


QUEST_ROOMS = {
    b"CRCSister": b"ChallengeRoomCombat",
    b"CRCSister2": b"ChallengeRoomCombat",
    b"CRCRoses": b"ChallengeRoomCombat",
    b"CRDSister": b"ChallengeRoomDecoy",
    b"CRDRoses": b"ChallengeRoomDecoy",
    b"CREShocks": b"ChallengeRoomElectric",
    b"CRERoses": b"ChallengeRoomElectric",
    b"CRESister": b"ChallengeRoomElectric",
    b"CRESisterUpdate": b"ChallengeRoomElectric",
    b"CREEntry": b"ChallengeRoomElectric",
}
SECTION = re.compile(rb"(?m)^\[([^\r\n\]]+)\][ \t]*\r?\n")
REGISTRATION = re.compile(rb"(?mi)^QuestNames[ \t]*=[ \t]*([^\s;]+)[^\r\n]*\r?\n")
MANAGER = b"ShockGame.QuestManager"


def read_bundle(data, order):
    encoding = "utf-16le" if order == "<" else "utf-16be"
    position = 0
    seen = set()
    while position < len(data):
        start = position
        length = data[position]
        position += 1
        end = position + 2 * length
        if not 1 < length < 64 or end + 4 > len(data) or data[end - 2:end] != bytes(2):
            raise ValueError("Invalid configuration filename")
        name = data[position:end - 2].decode(encoding)
        if name.casefold() in seen:
            raise ValueError(f"Duplicate configuration member {name}")
        seen.add(name.casefold())
        size, = struct.unpack_from(order + "I", data, end)
        position = end + 4 + size
        if position > len(data):
            raise ValueError(f"Truncated configuration member {name}")
        yield name, data[start:end], data[end + 4:position]


def sections(data):
    headers = list(SECTION.finditer(data))
    return {
        header[1]: (header.start(), headers[i + 1].start() if i + 1 < len(headers) else len(data))
        for i, header in enumerate(headers)
    }


def merge_quests(pc_quests, xbox_quests):
    pc_sections, xbox_sections = sections(pc_quests), sections(xbox_quests)
    pc_start, pc_end = pc_sections[MANAGER]
    xbox_start, xbox_end = xbox_sections[MANAGER]
    pc_regs = list(REGISTRATION.finditer(pc_quests, pc_start, pc_end))
    if not pc_regs:
        raise ValueError("The PC quest manager has no registrations")
    dlc_regs = [match for match in REGISTRATION.finditer(xbox_quests, xbox_start, xbox_end)
                if match[1] in QUEST_ROOMS]
    if sorted(match[1] for match in dlc_regs) != sorted(QUEST_ROOMS):
        raise ValueError("Missing or duplicate Xbox DLC quest registrations")
    if set(QUEST_ROOMS) & (set(pc_sections) | {match[1] for match in pc_regs}):
        raise ValueError("PC quest configuration already contains DLC entries")

    definitions = []
    for match in dlc_regs:
        name = match[1]
        start, end = xbox_sections[name]
        definition = xbox_quests[start:end].rstrip(b"\r\n")
        level = rb"(?mi)^ReleventLevelLabel[ \t]*=[ \t]*" + QUEST_ROOMS[name] + rb"[ \t]*\r?$"
        if not re.search(level, definition) or not re.search(rb"(?mi)^Description[ \t]*=\S", definition):
            raise ValueError(f"Incomplete Xbox DLC quest {name.decode('ascii')}")
        definitions.append(definition)

    insert = pc_regs[-1].end()
    registrations = b"".join(match[0] for match in dlc_regs)
    merged = pc_quests[:insert] + registrations + pc_quests[insert:]
    ending = b"\r\n"
    if not merged.endswith(ending):
        merged += ending
    return merged + ending + (ending * 2).join(definitions) + ending


def patch_config(pc_config, xbox_config):
    xbox = {name.casefold(): data for name, _, data in read_bundle(xbox_config, ">")}
    rows = []
    patched = False
    for name, prefix, data in read_bundle(pc_config, "<"):
        if name.casefold() == "quests.ini":
            data = merge_quests(data, xbox["quests.ini"])
            patched = True
        rows.append(prefix + struct.pack("<I", len(data)) + data)
    if not patched:
        raise ValueError("Quests.ini missing from PC configuration")
    result = b"".join(rows)
    list(read_bundle(result, "<"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pc_config", type=Path)
    parser.add_argument("xbox_config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = patch_config(args.pc_config.read_bytes(), args.xbox_config.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(result)
    print(f"Merged {len(QUEST_ROOMS)} DLC quests into the PC configuration")


if __name__ == "__main__":
    main()
