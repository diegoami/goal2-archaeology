#!/usr/bin/env python3
"""E041 (T143a): the nonzero bytes of DS:7B70..8655 at the date call, against the packed GOAL.EXE.

    python3 experiments/E041-new-game-port/leftovers.py <date-call.sav> [--out out/leftovers.json]

GOAL.EXE's load module ends at DS:7B70 (the unpacked MZ image is 0x2D380 bytes = MODULE_SIZE), so nothing of the
file's image lies above it. Each nonzero 16-byte chunk of DS:7B70..865F is searched for in the packed file."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    sys.path.insert(0, str(ROOT))
    from runtime.original_match.image import Image
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("savestate")
    ap.add_argument("--packed", default=str(ROOT / ".cache" / "goal2" / "GOAL.EXE"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    im = Image.from_savestate(Path(a.savestate).read_bytes())
    ds, m, packed = im.DS * 16, bytes(im.memory), Path(a.packed).read_bytes()
    chunks = []
    for off in range(0x7B70, 0x8660, 16):
        c = m[ds + off:ds + off + 16]
        if any(c):
            j = packed.find(c)
            chunks.append([f"DS:{off:04X}", None if j < 0 else f"{j:05X}"])
    found = [c for c in chunks if c[1] is not None]
    contiguous = all(int(b[1], 16) - int(a[1], 16) == int(b[0][3:], 16) - int(a[0][3:], 16)
                     for a, b in zip(found, found[1:]))
    result = {"argv": list(sys.argv[1:] if argv is None else argv), "packed_size": len(packed),
              "nonzero_chunks": len(chunks), "found_in_packed": len(found), "one_contiguous_run": contiguous,
              "first": found[0] if found else None, "last": found[-1] if found else None,
              "not_found": [c[0] for c in chunks if c[1] is None]}
    print(json.dumps(result))
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
