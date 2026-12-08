#!/usr/bin/env python3
"""E041 (T143a): the heap objects at the first manager menu and the changed bytes inside each.

    python3 experiments/E041-new-game-port/objects.py <date-call.sav> --date 1990-10-04 --out out/objects-1990.json

Runs writeset.py's oracle, then reads the far pointers u2139_alloc_arrays (2139:0000) fills, each with the size it
asks 214B:0A62 for [confirmed: static/goal-exe/code/seg_2139_01.asm 0000..00E1], and counts the changed heap bytes
inside each block and outside every block. (The first version scanned DS for anything that looked like a heap
pointer: ordinary data matched too.)"""
ALLOCS = ((0x9B68, 0x810), (0x9B6C, 0x8387), (0x9B70, 0xBF5), (0x9B74, 0x6DB), (0x9B78, 0x87), (0xA917, 0x603F),
          (0xA91B, 0xEF24), (0xA91F, 0x195), (0xA923, 0x10E), (0xA927, 0x3C2), (0xA92B, 0x4B48), (0xA92F, 0x2448),
          (0xA933, 0x1C00), (0xA937, 0x348), (0xA93B, 0x348), (0xA93F, 0x1E0))
import argparse
import bisect
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("e041_writeset", HERE / "writeset.py")
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)


def main(argv=None):
    from runtime.original_match.image import find_load_segment
    from runtime.original_match.port.tables import DS_PARAGRAPH, MODULE_SIZE
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("savestate")
    ap.add_argument("--date", required=True)
    ap.add_argument("--time", default="10:00:59.89")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    t, before, after, ss = W.run(a.savestate, a.date, a.time)
    load = find_load_segment(bytearray(after))
    ds = (load + DS_PARAGRAPH) * 16
    lo, hi = ss * 16 + W.STACK, 0xA0000
    blocks = []
    for off, size in ALLOCS:
        o = int.from_bytes(after[ds + off:ds + off + 2], "little")
        s = int.from_bytes(after[ds + off + 2:ds + off + 4], "little")
        blocks.append([off, s, o, s * 16 + o, size])
    found = W.ranges(before, after, load, ss)
    changed = {off: 0 for off, *_ in blocks}
    outside = []
    for s, e, r in found:
        if r != "heap":
            continue
        for i in range(s, e):
            hit = next((off for off, _, _, lin, size in blocks if lin <= i < lin + size), None)
            if hit is None:
                outside.append(i)
            else:
                changed[hit] += 1
    objects = [{"pointer": f"DS:{off:04X}", "at": f"{seg:04X}:{o:04X}", "linear": f"{lin:05X}", "size": size,
                "changed": changed[off]} for off, seg, o, lin, size in blocks]
    before_first = len(outside)
    result = {"argv": list(sys.argv[1:] if argv is None else argv), "stop": t.stop, "load": f"{load:04X}",
              "ss": f"{ss:04X}", "heap_from": f"{lo:05X}", "changed_outside_blocks": before_first, "objects": objects}
    for o in objects:
        print(o["pointer"], o["at"], o["linear"], hex(o["size"]), "changed", o["changed"])
    print("changed heap bytes outside every block:", before_first,
          "" if not outside else f"{outside[0]:05X}..{outside[-1]:05X}")
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[1]))
    raise SystemExit(main())
