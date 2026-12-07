#!/usr/bin/env python3
"""E041 (T143a): GOAL.DAT's 44,040 bytes against the oracle's memory at the first manager menu.

    python3 experiments/E041-new-game-port/goaldat_map.py <date-call.sav> --date 1990-10-04 --out out/goaldat-1990.json

[confirmed: static/goal-exe/named/seg_1771_01.c, f_1771_018A, called by the title 1771:080C] The file is read in ten
pieces, in order: five into heap blocks u2139_alloc_arrays made (DS:9B68 0x810, 9B6C 0x8387, 9B70 0xBF5, 9B74 0x6DB,
9B78 0x87), then five into DS (9D80 0x183, 9B7C 0x81, 9BFD 0x81, 9C7E 0x81, 9F03 0xA14). This counts, per piece, the
bytes that still equal the file at the menu (a piece the new game rewrites, as load_countries does the squads'
positions, shows it)."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("e041_writeset", HERE / "writeset.py")
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)
PIECES = (("heap", 0x9B68, 0x810), ("heap", 0x9B6C, 0x8387), ("heap", 0x9B70, 0xBF5), ("heap", 0x9B74, 0x6DB),
          ("heap", 0x9B78, 0x87), ("ds", 0x9D80, 0x183), ("ds", 0x9B7C, 0x81), ("ds", 0x9BFD, 0x81),
          ("ds", 0x9C7E, 0x81), ("ds", 0x9F03, 0xA14))


def main(argv=None):
    from runtime.original_match.image import find_load_segment
    from runtime.original_match.port.tables import DS_PARAGRAPH
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("savestate")
    ap.add_argument("--date", required=True)
    ap.add_argument("--time", default="10:00:59.89")
    ap.add_argument("--goal-dat", default=str(HERE.parents[1] / ".cache" / "goal2" / "GOAL.DAT"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    data = Path(a.goal_dat).read_bytes()
    t, before, after, ss = W.run(a.savestate, a.date, a.time)
    load = find_load_segment(bytearray(after))
    ds = (load + DS_PARAGRAPH) * 16
    pos, rows = 0, []
    for where, off, size in PIECES:
        if where == "heap":
            lin = int.from_bytes(after[ds + off + 2:ds + off + 4], "little") * 16 + int.from_bytes(after[ds + off:ds + off + 2], "little")
        else:
            lin = ds + off
        same = sum(1 for i in range(size) if after[lin + i] == data[pos + i])
        rows.append({"piece": f"{where} DS:{off:04X}", "file_offset": pos, "size": size, "linear": f"{lin:05X}",
                     "equal_at_menu": same})
        print(rows[-1])
        pos += size
    result = {"argv": list(sys.argv[1:] if argv is None else argv), "stop": t.stop, "file_size": len(data),
              "pieces_total": pos, "pieces": rows}
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[1]))
    raise SystemExit(main())
