#!/usr/bin/env python3
"""E041 (T143a): does the sealed port read a byte the new game cannot give it before writing it?

    python3 experiments/E041-new-game-port/rbw.py menu <date-call.sav> --date 1990-10-04 --state .cache/e041/menu-1990.json
    pypy3 experiments/E041-new-game-port/rbw.py presses .cache/e041/menu-1990.json --presses 3 --out out/rbw-1990.json

`menu` (CPython, Unicorn): E039's oracle to the first manager menu (writeset.py's run), its memory as goal2's state
(image.state_of, against static/goal-exe/tables); the state is written under .cache/ only: it holds GOAL.DAT and the
LZEXE leftovers, never committed.

`presses` (no Unicorn): the sealed Play action (route.play_action, route.resume_round) pressed N times from that
state with route.DEFAULT_KEYS, each pending match consumed to its end with its default answers. PortMachine's memory
is wrapped so that the first access to each watched byte is recorded, read or write. Watched: the IVT, the BIOS data
area, DOS and the PSP, the LZEXE leftovers DS:7B70..8655, the stack segment SS:0000..3FFF, the VGA planes, the colour
text screen and the ROMs. A read of more than 4096 bytes at once is the kit's bookkeeping (state capture, write
diffs), not a routine's read: it is counted apart and does not mark bytes."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOKKEEPING = 4096


def menu(a):
    import importlib.util
    spec = importlib.util.spec_from_file_location("e041_writeset", Path(__file__).with_name("writeset.py"))
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    from runtime.original_match.image import Image, MEM_BASE, state_of
    from runtime.original_match.port.tables import load
    tables = load(ROOT / "static" / "goal-exe" / "tables")
    t, before, after, ss = W.run(a.savestate, a.date, a.time)
    start = Image.from_savestate(Path(a.savestate).read_bytes())
    full = bytearray(start.memory)
    full[:len(after)] = after
    image = Image(start.header + bytes(full))
    state = state_of(image, tables)
    state["e041"] = {"ss": ss, "sp": t.r("SP"), "stop": t.stop, "date": a.date, "time": a.time}
    Path(a.state).parent.mkdir(parents=True, exist_ok=True)
    Path(a.state).write_text(json.dumps(state))
    print("menu state:", a.state, "load", f"{image.load:04X}", "ss", f"{ss:04X}", "sp", f"{t.r('SP'):04X}", t.stop)


def presses(a):
    from runtime.original_match import route
    from runtime.original_match.port import engine
    from runtime.original_match.port.tables import load, DS_PARAGRAPH
    tables = load(ROOT / "static" / "goal-exe" / "tables")
    state = json.loads(Path(a.state).read_text())
    meta = state.pop("e041")
    load_seg, ss = state["load"], meta["ss"]
    module, ds = load_seg * 16, (load_seg + DS_PARAGRAPH) * 16
    watch = {"ivt": (0, 0x400), "bios": (0x400, 0x500), "dos-psp": (0x500, module),
             "leftovers": (ds + 0x7B70, ds + 0x8656), "stack": (ss * 16, ss * 16 + 0x4000),
             "vga": (0xA0000, 0xB8000), "screen": (0xB8000, 0xC0000), "upper": (0xC0000, 0x110000)}
    # [Amendment 3] the start-up's own DS values outside DS:7B70..8655, by group (F040)
    for name, lo, hi in (("startup-86CC", 0x86CC, 0x86E0), ("startup-A96C", 0xA96C, 0xA97C),
                         ("startup-A9FF", 0xA9FF, 0xAA01), ("startup-crt-AAAC", 0xAAAC, 0xAAC0),
                         ("startup-input-AAC0", 0xAAC0, 0xABC0), ("startup-output-ABC0", 0xABC0, 0xACC0),
                         ("startup-saveint-ACC0", 0xACC0, 0xAD10),
                         ("system-7B30", 0x7B30, 0x7B70)):   # [Amendment 4] System's variables in the initialised data
        watch[name] = (ds + lo, ds + hi)
    size = 0x110000
    mask = bytearray(size)
    for k, (s, e) in enumerate(watch.values(), 1):
        mask[s:e] = bytes([k]) * (e - s)
    first = bytearray(size)          # 0 untouched, 1 written first, 2 read first
    book = [0]

    def mark(start, stop, how):
        if stop - start > BOOKKEEPING and how == 2:
            book[0] += 1
            return
        if not any(mask[start:stop]):
            return
        for i in range(start, stop):
            if mask[i] and not first[i]:
                first[i] = how

    class Watched(bytearray):
        def __getitem__(self, key):
            if key.__class__ is slice:
                s, e, _ = key.indices(len(self))
                mark(s, e, 2)
            else:
                i = key if key >= 0 else len(self) + key
                mark(i, i + 1, 2)
            return bytearray.__getitem__(self, key)

        def __setitem__(self, key, value):
            if key.__class__ is slice:
                s, e, _ = key.indices(len(self))
                mark(s, e, 1)
            else:
                i = key if key >= 0 else len(self) + key
                mark(i, i + 1, 1)
            bytearray.__setitem__(self, key, value)

    init = engine.PortMachine.__init__

    def patched(self, memory, load):
        init(self, memory, load)
        self._memory = Watched(self._memory)
    engine.PortMachine.__init__ = patched

    keys = route.Keys(dict(route.DEFAULT_KEYS))
    steps = []
    for n in range(a.presses):
        step = route.play_action(state, tables, keys)
        matches = 0
        while step.status == "match":
            for _ in step.match.events():
                pass
            matches += 1
            step = route.resume_round(step.continuation, step.match)
        steps.append({"press": n + 1, "status": step.status, "matches": matches})
        print(steps[-1], flush=True)
        state = step.state
    by = {}
    for name, (s, e) in watch.items():
        reads = [i for i in range(s, e) if first[i] == 2]
        by[name] = {"bytes": e - s, "read_first": len(reads), "written_first": sum(1 for i in range(s, e) if first[i] == 1),
                    "read_first_ranges": _ranges(reads)[:200]}
    result = {"argv": list(sys.argv[1:]), "menu": meta, "steps": steps, "bookkeeping_reads": book[0], "watched": by}
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "read_first_ranges"} for k, v in by.items()}))
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")


def zeroed(state, ss, sp):
    """The state with what a port cannot produce set to zero: DS:7B70..8655 except what the new game writes there
    (DS:7C16..7C29, 8336..8337: F040), the stack below the menu's SP, the colour text screen."""
    import base64, zlib
    from runtime.original_match.port.tables import DS_PARAGRAPH
    out = dict(state)
    memory = bytearray(zlib.decompress(base64.b64decode(state["memory"])))
    ds = (state["load"] + DS_PARAGRAPH) * 16
    keep = set(range(ds + 0x7C16, ds + 0x7C2A)) | {ds + 0x8336, ds + 0x8337}
    for i in range(ds + 0x7B70, ds + 0x8656):
        if i not in keep:
            memory[i] = 0
    memory[ss * 16:ss * 16 + sp] = bytes(sp)
    memory[0xB8000:0xC0000] = bytes(0x8000)
    out["memory"] = base64.b64encode(zlib.compress(bytes(memory), 9)).decode("ascii")
    return out


def diff(a):
    """`diff`: the same presses from the menu state and from zeroed(state); after each press the two states are
    compared byte by byte (memory, initialised, code_data), the differing bytes listed by region."""
    import base64, zlib
    from runtime.original_match import route
    from runtime.original_match.port.tables import load, DS_PARAGRAPH
    tables = load(ROOT / "static" / "goal-exe" / "tables")
    state = json.loads(Path(a.state).read_text())
    meta = state.pop("e041")
    ss, sp, ds = meta["ss"], meta["sp"], (state["load"] + DS_PARAGRAPH) * 16
    sides = [state, zeroed(state, ss, sp)]
    keys = [route.Keys(dict(route.DEFAULT_KEYS)) for _ in sides]
    from runtime.original_match.match import MatchError
    log = []

    def save():
        if a.out:
            Path(a.out).write_text(json.dumps({"argv": list(sys.argv[1:]), "menu": meta, "presses": log}, indent=1) + "\n")
    for n in range(a.presses):
        statuses = []
        try:
            for k in range(2):
                step = route.play_action(sides[k], tables, keys[k])
                while step.status == "match":
                    for _ in step.match.events():
                        pass
                    step = route.resume_round(step.continuation, step.match)
                sides[k] = step.state
                statuses.append(step.status)
        except MatchError as e:       # the original refuses the eleven: the season proofs repair it, this probe stops
            log.append({"press": n + 1, "stopped": str(e), "side": len(statuses)})
            print(log[-1], flush=True)
            break
        ma, mb = (zlib.decompress(base64.b64decode(x["memory"])) for x in sides)
        differ = [i for i in range(min(len(ma), len(mb))) if ma[i] != mb[i]]
        regions, leftover = {}, []
        for i in differ:
            if ds + 0x7B70 <= i < ds + 0x8656:
                leftover.append(f"DS:{i - ds:04X}")
            r = ("leftovers" if ds + 0x7B70 <= i < ds + 0x8656 else "stack" if ss * 16 <= i < ss * 16 + 0x4000
                 else "screen" if 0xB8000 <= i < 0xC0000 else f"other {i >> 12:02X}xxx")
            regions[r] = regions.get(r, 0) + 1
        other = sorted(i for i in differ if not (ds + 0x7B70 <= i < ds + 0x8656 or ss * 16 <= i < ss * 16 + 0x4000
                                                  or 0xB8000 <= i < 0xC0000))
        log.append({"press": n + 1, "statuses": statuses, "memory_differing": len(differ), "by_region": regions,
                    "other_ranges": _ranges(other)[:100], "leftovers_differing": leftover,
                    "initialised_equal": sides[0]["initialised"] == sides[1]["initialised"],
                    "code_data_equal": sides[0]["code_data"] == sides[1]["code_data"]})
        print({k: v for k, v in log[-1].items() if k != "other_ranges"}, flush=True)
        save()
    save()


def _ranges(idx):
    out = []
    for i in idx:
        if out and out[-1][1] == i:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [[f"{s:05X}", f"{e:05X}"] for s, e in out]


def main(argv=None):
    sys.path[:0] = [str(ROOT), str(ROOT / "runtime")]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("menu")
    m.add_argument("savestate")
    m.add_argument("--date", required=True)
    m.add_argument("--time", default="10:00:59.89")
    m.add_argument("--state", required=True)
    p = sub.add_parser("presses")
    p.add_argument("state")
    p.add_argument("--presses", type=int, default=3)
    p.add_argument("--out")
    d = sub.add_parser("diff")
    d.add_argument("state")
    d.add_argument("--presses", type=int, default=3)
    d.add_argument("--out")
    a = ap.parse_args(argv)
    {"menu": menu, "presses": presses, "diff": diff}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
