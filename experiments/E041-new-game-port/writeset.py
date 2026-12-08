#!/usr/bin/env python3
"""E041 (T143a, #743): the bytes a new game writes, from the E039 date-call state to the first manager menu.

    python3 experiments/E041-new-game-port/writeset.py <date-call.sav> --date 1990-10-04 --out out/writeset-1990.json

The oracle is E039's `DateTrace` (experiments/E039-start-year/trace.py) with its 1990 record's keys and key poll: the
original under Unicorn from 235C:0071 (the DOS date call) through the title and the one-manager new game to the first
manager menu. Every linear byte of the guest's first 1 MiB + 64 KiB that differs between the start and the end is
listed as maximal ranges, each labelled by where it lies relative to the program's load segment: below the load
(the PSP and DOS), the load module (GOAL.EXE's code and DS:0000..7B6F), DS:7B70 up to the stack segment, the
stack (SS:0000..3FFF), the heap above it, the colour
text screen B8000..BFFFF, the BIOS data area 400..4FF, the IVT 0..3FF. `--check F040.json` (T143a Done-when 1)
reports the bytes outside a list of ranges: with no path, F040's `f040-ranges.json`, and with no --date, both
dates of T143's Done-when 1."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


E039 = _load("e039_trace", ROOT / "experiments" / "E039-start-year" / "trace.py")
KEYS = "6E,0D,0D,62,6F,62,0D,0D,0D"          # E039's 1990 record (out/trace-1990.json argv)
KEY_POLLS = "214B:0DB9"
SIZE = 0x110000


STACK = 0x4000      # [measured: E041, the date-call state] SS = load + 0x3052, SP 3DDA: Turbo Pascal's 16 KB stack


def region(addr, load, ss):
    """[measured: E041] DS:7B70 up to the stack segment is the program's uninitialised data; SS:0000..3FFF the
    stack; the heap from SS:4000 to A0000."""
    from runtime.original_match.port.tables import MODULE_SIZE
    module = load * 16
    if addr < 0x400: return "ivt"
    if addr < 0x500: return "bios"
    if addr < module: return "dos-psp"
    if addr < module + MODULE_SIZE: return "module"
    if addr < ss * 16: return "ds-bss"
    if addr < ss * 16 + STACK: return "stack"
    if addr < 0xA0000: return "heap"
    if 0xB8000 <= addr < 0xC0000: return "screen"
    return "upper"


def ranges(before, after, load, ss):
    out, start = [], None
    for i in range(SIZE + 1):
        diff = i < SIZE and before[i] != after[i]
        if diff and start is None: start = i
        if not diff and start is not None:
            out.append([start, i, region(start, load, ss)]); start = None
    return out


F040_RANGES = Path(__file__).resolve().parent / "f040-ranges.json"
CHECK_DATES = ("1990-10-04", "1992-10-04")        # T143 Done-when 1


def resolve(entries, mem, load, ss):
    """F040's symbolic ranges as linear [start, end, name]: the bases ds, ss, linear and ptr:DS:xxxx (the far pointer
    stored at that DS offset in `mem`, the menu state)."""
    from runtime.original_match.port.tables import DS_PARAGRAPH
    ds = (load + DS_PARAGRAPH) * 16
    out = []
    for r in entries:
        b = r["base"]
        if b == "ds": base = ds
        elif b == "ss": base = ss * 16
        elif b == "linear": base = 0
        elif b.startswith("ptr:DS:"):
            at = ds + int(b[7:], 16)
            base = int.from_bytes(mem[at + 2:at + 4], "little") * 16 + int.from_bytes(mem[at:at + 2], "little")
        else: raise ValueError(b)
        out.append((base + int(r["from"], 16), base + int(r["to"], 16), r["name"]))
    return out


def run(state, date, time, keys=KEYS, stop_at=None):
    """The original from the date-call state with `keys`; `stop_at` (an offset of the main program, segment 0000)
    stops it on reaching that instruction instead (T143c1: 0x3A, the call of the country selection)."""
    hms, _, hh = time.partition(".")
    t = E039.DateTrace(Path(state).read_bytes(), [int(k, 16) for k in keys.split(",") if k],
                       tuple(int(x) for x in hms.split(":")), tuple(int(x) for x in date.split("-")),
                       key_polls=[KEY_POLLS], hundredths=int(hh or 0))
    if stop_at is not None:
        from unicorn import UC_HOOK_CODE
        from runtime.original_match.image import find_load_segment
        at = find_load_segment(bytearray(t.mu.mem_read(0, SIZE))) * 16 + stop_at

        def hit(uc, address, size, _):
            t.stop = f"at 0000:{stop_at:04X}"
            uc.emu_stop()
        t.mu.hook_add(UC_HOOK_CODE, hit, begin=at, end=at)
    before, ss = bytes(t.mu.mem_read(0, SIZE)), t.r("SS")
    t.run()
    return t, before, bytes(t.mu.mem_read(0, SIZE)), ss


def main(argv=None):
    from runtime.original_match.image import find_load_segment
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("savestate")
    ap.add_argument("--date", help="one DOS date; --check without it replays both of CHECK_DATES")
    ap.add_argument("--time", default="10:00:59.89")
    ap.add_argument("--out")
    ap.add_argument("--check", nargs="?", const=str(F040_RANGES),
                    help="a range list (default F040's, f040-ranges.json): report the changed bytes outside it")
    a = ap.parse_args(argv)
    if a.date is None:
        if not a.check: ap.error("--date is required without --check")
        return max(main([a.savestate, "--date", d, "--time", a.time, "--check", a.check]
                        + (["--out", a.out.replace(".json", f"-{d[:4]}.json")] if a.out else [])) for d in CHECK_DATES)
    t, before, after, ss = run(a.savestate, a.date, a.time)
    load = find_load_segment(bytearray(after))
    found = ranges(before, after, load, ss)
    by = {}
    for s, e, r in found: by[r] = by.get(r, 0) + e - s
    result = {"argv": list(sys.argv[1:] if argv is None else argv), "stop": t.stop, "load": f"{load:04X}", "ss": f"{ss:04X}",
              "bytes_by_region": by, "ranges": [[f"{s:05X}", f"{e:05X}", r] for s, e, r in found]}
    print(json.dumps({k: v for k, v in result.items() if k != "ranges"}), len(found), "ranges")
    if a.check:
        listed = resolve(json.loads(Path(a.check).read_text())["ranges"], after, load, ss)
        inside = bytearray(SIZE)
        for s, e, _ in listed: inside[s:e] = b"\1" * (e - s)
        outside = [i for s, e, _ in found for i in range(s, e) if not inside[i]]
        result["check"] = a.check
        result["listed"] = [[f"{s:05X}", f"{e:05X}", n] for s, e, n in listed]
        result["outside_listed"] = len(outside)
        result["outside_first"] = [f"{i:05X}" for i in outside[:32]]
        print("bytes outside the listed ranges:", len(outside))
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
    return 1 if a.check and result["outside_listed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
