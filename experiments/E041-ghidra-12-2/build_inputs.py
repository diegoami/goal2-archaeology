#!/usr/bin/env python3
"""Build an independent relative-branch census from the tracked Capstone listing.

The expected destination is calculated from each instruction's bytes, never from
Ghidra or from the listing's rendered operand.  Only addresses and instruction
metadata are written; the original executable is not read by this tool.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
from pathlib import Path

LINE = re.compile(
    r"^([0-9A-F]{4})  ([0-9A-F ]+?)\s{2,}(\S+)(?:\s+(.*?))?\s*$"
)
EXPECTED_CASES = {
    ("000E", 0x054B): 0x045D,
    ("0791", 0x2581): 0xA260,
    ("1771", 0x9810): 0x10E7,
}


def signed(data: bytes) -> int:
    return int.from_bytes(data, "little", signed=True)


def relative_instruction(offset: int, code: bytes) -> tuple[int, int] | None:
    """Return (instruction length, signed displacement) for a relative branch."""
    if not code:
        return None
    first = code[0]
    if first in (0xE8, 0xE9) and len(code) == 3:
        return 3, signed(code[1:3])
    if first in (0xEB, 0xE0, 0xE1, 0xE2, 0xE3) and len(code) == 2:
        return 2, signed(code[1:2])
    if 0x70 <= first <= 0x7F and len(code) == 2:
        return 2, signed(code[1:2])
    if first == 0x0F and len(code) == 4 and 0x80 <= code[1] <= 0x8F:
        return 4, signed(code[2:4])
    return None


def build(listing: Path, output: Path) -> dict:
    rows: list[dict[str, object]] = []
    for asm in sorted(listing.glob("seg_*.asm")):
        segment = asm.name.split("_")[1]
        for line in asm.read_text().splitlines():
            match = LINE.match(line)
            if not match:
                continue
            offset = int(match.group(1), 16)
            code = bytes.fromhex(match.group(2))
            decoded = relative_instruction(offset, code)
            if decoded is None:
                continue
            length, displacement = decoded
            target = (offset + length + displacement) & 0xFFFF
            operand = (match.group(4) or "").split(";", 1)[0].strip()
            rendered = re.fullmatch(r"(?:call|jmp|\w+)\s+0x([0-9a-f]+)", operand)
            if rendered and int(rendered.group(1), 16) & 0xFFFF != target:
                raise ValueError(f"rendered target disagrees at {segment}:{offset:04X}: {line}")
            rows.append({
                "opcode": code.hex().upper(),
                "mnemonic": match.group(3),
                "segment": segment,
                "offset": f"{offset:04X}",
                "length": length,
                "displacement": displacement,
                "target": f"{target:04X}",
                "ip_wrap": int(offset + length + displacement > 0xFFFF or
                               offset + length + displacement < 0),
            })

    output.mkdir(parents=True, exist_ok=True)
    census_path = output / "branch-census.tsv"
    with census_path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    by_opcode = collections.Counter(str(row["opcode"])[:2] for row in rows)
    by_segment = collections.Counter(str(row["segment"]) for row in rows)
    by_mnemonic = collections.Counter(str(row["mnemonic"]) for row in rows)
    actual_cases = {(row["segment"], int(str(row["offset"]), 16)): int(str(row["target"]), 16)
                    for row in rows if row["opcode"].startswith("E8")}
    for key, expected in EXPECTED_CASES.items():
        if actual_cases.get(key) != expected:
            raise AssertionError(f"required case {key}: {actual_cases.get(key)} != {expected}")
    manifest = {
        "source": str(listing),
        "method": "(IP + instruction_length + signed_displacement) mod 65536; CS unchanged",
        "branches": len(rows),
        "near_calls": sum(str(row["opcode"]).startswith("E8") for row in rows),
        "ip_wraps": sum(int(row["ip_wrap"]) for row in rows),
        "by_opcode": dict(sorted(by_opcode.items())),
        "by_mnemonic": dict(sorted(by_mnemonic.items())),
        "by_segment": dict(sorted(by_segment.items())),
        "required_cases": {f"{segment}:{offset:04X}": f"{target:04X}"
                           for (segment, offset), target in sorted(EXPECTED_CASES.items())},
    }
    (output / "input-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listing", type=Path, default=Path("static/goal-exe/code"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build(args.listing, args.output)
    print(json.dumps({key: manifest[key] for key in
                      ("branches", "near_calls", "ip_wraps", "by_opcode", "by_segment")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
