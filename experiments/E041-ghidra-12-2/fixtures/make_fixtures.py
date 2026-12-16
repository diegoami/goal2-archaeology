#!/usr/bin/env python3
"""Build two independently authored MZ regression fixtures and their expected addresses.

No GOAL.EXE bytes, tables, listings, or other proprietary material are inputs.  The
programs use only hand-authored 8086 instructions and a minimal DOS MZ header.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct

FIELDS = ["opcode", "mnemonic", "segment", "offset", "length", "displacement", "target", "ip_wrap"]


def u16(value: int) -> bytes:
    return struct.pack("<H", value)


class MZ:
    def __init__(self) -> None:
        self.module = bytearray()
        self.relocations: list[tuple[int, int]] = []

    def put(self, segment: int, offset: int, code: bytes) -> None:
        start = segment * 16 + offset
        end = start + len(code)
        if end > len(self.module):
            self.module.extend(b"\0" * (end - len(self.module)))
        self.module[start:end] = code

    def far_call(self, source_segment: int, source_offset: int,
                 target_segment: int, target_offset: int) -> None:
        self.put(source_segment, source_offset,
                 b"\x9A" + u16(target_offset) + u16(target_segment))
        # The relocation applies to the segment word, three bytes into the instruction.
        self.relocations.append((source_segment, source_offset + 3))

    def finish(self) -> bytes:
        header_size = (32 + 4 * len(self.relocations) + 15) // 16 * 16
        total = header_size + len(self.module)
        pages = (total + 511) // 512
        last_page = total % 512
        header = bytearray(header_size)
        struct.pack_into("<14H", header, 0,
                         0x5A4D, last_page, pages, len(self.relocations), header_size // 16,
                         0, 0xFFFF, 0, 0, 0, 0, 0, 0x1C, 0)
        for index, (segment, offset) in enumerate(self.relocations):
            struct.pack_into("<HH", header, 0x1C + 4 * index, offset, segment)
        return bytes(header + self.module)


def branch(segment: int, offset: int, target: int, opcode: int = 0xE8) -> tuple[bytes, dict[str, object]]:
    length = 3
    displacement = (target - (offset + length)) & 0xFFFF
    signed = displacement - 0x10000 if displacement & 0x8000 else displacement
    code = bytes([opcode]) + u16(displacement)
    row = {"opcode": code.hex().upper(), "mnemonic": "call" if opcode == 0xE8 else "jmp",
           "segment": f"{segment:04X}", "offset": f"{offset:04X}", "length": length,
           "displacement": signed, "target": f"{target:04X}",
           "ip_wrap": int(offset + length + signed > 0xFFFF or offset + length + signed < 0)}
    return code, row


def write_table(path: Path, fieldnames: list[str], items: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)


def routine(segment: int, offset: int, name: str) -> dict[str, object]:
    return {"segment:offset": f"{segment:04X}:{offset:04X}", "segment": f"{segment:04X}",
            "offset": f"{offset:04X}", "name": name}


def probe(case: str, segment: int, offset: int, length: int) -> dict[str, object]:
    return {"case": case, "segment": f"{segment:04X}", "offset": f"{offset:04X}", "length": length}


def write_fixture(root: Path, name: str, image: bytes, branches: list[dict[str, object]],
                  routines: list[dict[str, object]], probes: list[dict[str, object]],
                  description: str) -> dict:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fixture.exe").write_bytes(image)
    write_table(directory / "branch-census.tsv", FIELDS, branches)
    # GoalSetup-compatible first column, followed by a descriptive synthetic name.
    write_table(directory / "routines.tsv", ["segment:offset", "segment", "offset", "name"], routines)
    write_table(directory / "probes.tsv", ["case", "segment", "offset", "length"], probes)
    manifest = {
        "name": name,
        "description": description,
        "authorship": "hand-authored for E041; no original-game input",
        "sha256": hashlib.sha256(image).hexdigest(),
        "bytes": len(image),
        "required_branches": [f"{row['segment']}:{row['offset']}" for row in branches],
        "required_routines": [row["segment:offset"] for row in routines],
        "branches": branches,
        "routines": routines,
        "probes": probes,
    }
    # Parse the actual header rather than inferring its size from the number of relocations.
    manifest["header_bytes"] = struct.unpack_from("<H", image, 8)[0] * 16
    manifest["header"] = {
        "pages": struct.unpack_from("<H", image, 4)[0],
        "bytes_in_last_page": struct.unpack_from("<H", image, 2)[0],
        "relocations": struct.unpack_from("<H", image, 6)[0],
        "entry": "0000:0000",
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def relative_branches(root: Path) -> dict:
    mz = MZ()
    # Entry far-calls make all three source routines reachable in a stock import.
    mz.far_call(0, 0, 0x0800, 0x0100)
    mz.far_call(0, 5, 0x0800, 0x1000)
    mz.far_call(0, 10, 0x0800, 0xFFF0)
    mz.far_call(0, 15, 0x1800, 0)
    mz.put(0, 20, b"\xCB")

    code, ordinary = branch(0x0800, 0x0100, 0x0200)
    mz.put(0x0800, 0x0100, code + b"\xC3")
    mz.put(0x0800, 0x0200, b"\xC3")
    code, crossing = branch(0x0800, 0x1000, 0x8F03)
    mz.put(0x0800, 0x1000, code + b"\xC3")
    mz.put(0x0800, 0x8F03, b"\xC3")
    code, wrapping = branch(0x0800, 0xFFF0, 0x0013)
    mz.put(0x0800, 0xFFF0, code + b"\xC3")
    mz.put(0x0800, 0x0013, b"\xC3")
    # An unaffected following segment has no FAR RETURN in its first 16 bytes.
    mz.put(0x1800, 0, b"\x55\x8B\xEC\x89\xEC\x5D\xC3" + b"\0" * 9)
    mz.put(0x1800, 0x20, b"")  # force a small, initialized following block

    routines = [routine(0x0800, 0x0100, "ordinary_source"),
                routine(0x0800, 0x0200, "ordinary_target"),
                routine(0x0800, 0x1000, "crossing_source"),
                routine(0x0800, 0x8F03, "crossing_target"),
                routine(0x0800, 0xFFF0, "wrap_source"),
                routine(0x0800, 0x0013, "wrap_target"),
                routine(0x1800, 0, "unaffected_neighbor")]
    probes = [probe("ordinary", 0x0800, 0x0100, 3),
              probe("crossing", 0x0800, 0x1000, 3),
              probe("wrap", 0x0800, 0xFFF0, 3),
              probe("unaffected-neighbor", 0x1800, 0, 16)]
    description = (
        "Stock load segment is 1800 (linear base 18000). Ordinary 0800:0100->0200 is correct. "
        "0800:1000->8F03 crosses a linear 64 KiB boundary in Ghidra's rel16 calculation; the "
        "wrong stock destination is linear 10F03 instead of 20F03. 0800:FFF0->0013 wraps IP; "
        "the wrong stock destination is linear 28013 instead of 18013. Aligning block bases to "
        "64 KiB makes all three destinations agree with CS:((IP+3+signed_disp) mod 65536).")
    return write_fixture(root, "relative-branches", mz.finish(), [ordinary, crossing, wrapping],
                         routines, probes, description)


def segment_start(root: Path) -> dict:
    mz = MZ()
    mz.far_call(0, 0, 0x0010, 0)
    mz.far_call(0, 5, 0x0020, 0)
    mz.put(0, 10, b"\xCB")
    # Seven bytes ending in FAR RETURN; nine zero bytes complete a 16-byte probe window.
    mz.put(0x0010, 0, b"\x55\x8B\xEC\x89\xEC\x5D\xCB" + b"\0" * 9)
    # The control has no FAR RETURN in its first 16 bytes and jumps to an ordinary near call.
    mz.put(0x0020, 0, b"\x55\x8B\xEC\x89\xEC\x5D\xEB\x08" + b"\0" * 8)
    code, ordinary = branch(0x0020, 0x0010, 0x0016)
    mz.put(0x0020, 0x0010, code + b"\xC3")
    mz.put(0x0020, 0x0016, b"\xC3")
    mz.put(0x0020, 0x30, b"")
    routines = [routine(0x0010, 0, "seven_byte_far_routine"),
                routine(0x0020, 0, "unaffected_neighbor"),
                routine(0x0020, 0x0010, "ordinary_source"),
                routine(0x0020, 0x0016, "ordinary_target")]
    probes = [probe("segment-repair", 0x0010, 0, 16),
              probe("unaffected-neighbor", 0x0020, 0, 16),
              probe("ordinary", 0x0020, 0x0010, 3)]
    description = (
        "The 0010 segment starts with a seven-byte routine ending in CB at offset 0006, followed "
        "by a 16-byte probe window. Stock MZ loading "
        "keeps every byte at its original linear address but joins those seven bytes to the 0000 "
        "block and starts the 0010 block at 0007. The 0020 neighbor has no CB in its first 16 "
        "bytes and remains an unaffected control. Its near call is an independent decoder control.")
    return write_fixture(root, "segment-start", mz.finish(), [ordinary], routines, probes, description)


def build(root: Path) -> list[dict]:
    root.mkdir(parents=True, exist_ok=True)
    manifests = [relative_branches(root), segment_start(root)]
    index = {"fixtures": [{"name": item["name"], "sha256": item["sha256"], "bytes": item["bytes"]}
                          for item in manifests]}
    (root / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    return manifests


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "mz")
    args = parser.parse_args()
    for manifest in build(args.output):
        print(f"{manifest['name']}: {manifest['bytes']} bytes sha256={manifest['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
