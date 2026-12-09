#!/usr/bin/env python3
"""E041 (T143d, Done-when 4): the sealed Play action from route.new_game's state against the same presses from the
oracle's first manager menu, on the seven compared fields.

    python3 experiments/E041-new-game-port/presses.py oracle <date-call.sav> --date 1992-10-04 --state .cache/e041/t143d-oracle-1992.json
    pypy3 experiments/E041-new-game-port/presses.py compare .cache/e041/t143d-oracle-1992.json --goal-dat .cache/goal2/GOAL.DAT --out out/t143d-presses-1992.json

`oracle` (CPython, Unicorn): E039's oracle to the first manager menu of a new game with Denmark (writeset.run, the
keys of tests/test_port_new_game.py's menu cases, the name 'b', DOS time 10:00:59.89 unless --time), its memory as goal2's state
(image.state_of, as rbw.py's `menu`); written under .cache/ only (it holds GOAL.DAT and the LZEXE leftovers).

`compare` (PyPy, no Unicorn): first denies itself Unicorn (an import of `unicorn` fails) and every open of a file
named GOAL.EXE, then builds route.new_game's state for the same date, country, name and time (the oracle's load
segment, BIOS tick, delay calibration and top of memory: F033), and presses the sealed Play action three times from
each state with route.DEFAULT_KEYS, each pending match consumed with its default answers (as rbw.py's `presses`);
a press the original refuses (an ineligible player in the managed eleven: MatchError) is recorded for each side
and ends the run, which is then not `equal`.
After every press the two states are compared on the seven fields of goal2's season proofs (goal2
goal2/tests/season_oracle.py FIELD_SPECS, from E040's runner.py BLOCKS): the countries, the players, the fixtures,
the game block, the manager slots at [A91F] and the RNG words DS:7B62 and DS:8336, and the press's status. A control
then presses once from new_game's state with the DOS minute one later and must differ."""
import argparse
import base64
import builtins
import io
import json
import os
import sys
import time as clock
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DENMARK, NAME, TIME = 7, "b", "10:00:59.89"
BROWSER_DOWNS = {1990: 0, 1992: 28}           # [measured: E041 Amendment 8] Denmark's place in the browser
# [measured: F033, E039-r0005] the date-call state's load segment, BIOS tick, delay calibration and top of memory
LOAD, TICK, CALIBRATION, MEMORY_TOP = 0x823, 655438, 0x10B7, 0x7851
# [confirmed: goal2 goal2/tests/season_oracle.py FIELD_SPECS; E040 runner.py BLOCKS; F007, F011, F023]
FIELD_SPECS = (("countries", 0xA917, 0x603F), ("players", 0xA91B, 0xEF24), ("fixtures", 0xA92B, 0x4B48),
               ("game", 0xA923, 0x10E), ("A91F", 0xA91F, 0x195))
WORDS = (("7B62", 0x7B62), ("8336", 0x8336))
PRESSES = 3


def oracle(a):
    import importlib.util
    spec = importlib.util.spec_from_file_location("e041_writeset", Path(__file__).with_name("writeset.py"))
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    from runtime.original_match.image import Image, state_of
    from runtime.original_match.port.tables import load
    tables = load(ROOT / "static" / "goal-exe" / "tables")
    keys = (0x6E, 0x0D, *[0xB1] * BROWSER_DOWNS[int(a.date[:4])], 0x0D, *map(ord, NAME), 0x0D, 0x0D, 0x0D)
    t, _, after, ss = W.run(a.savestate, a.date, a.time, keys=",".join(f"{k:02X}" for k in keys))
    if t.stop != "keys done":
        raise SystemExit(f"the oracle did not reach the menu's key read: {t.stop}")
    start = Image.from_savestate(Path(a.savestate).read_bytes())
    full = bytearray(start.memory)
    full[:len(after)] = after
    state = state_of(Image(start.header + bytes(full)), tables)
    state["e041"] = {"date": a.date, "time": a.time, "country": DENMARK, "name": NAME, "keys": list(keys)}
    Path(a.state).parent.mkdir(parents=True, exist_ok=True)
    Path(a.state).write_text(json.dumps(state))
    print("oracle menu state:", a.state, t.stop)


def deny():
    """No Unicorn and no GOAL.EXE in this process, from here on."""
    sys.modules["unicorn"] = None          # `import unicorn` raises ImportError
    refused = []

    def guard(path):
        name = os.path.basename(os.fsdecode(path)) if isinstance(path, (str, bytes, os.PathLike)) else ""
        if name.upper() == "GOAL.EXE":
            refused.append(name)
            raise PermissionError(f"T143d denies GOAL.EXE: {path}")

    real_open, real_io_open, real_os_open = builtins.open, io.open, os.open

    def b_open(file, *args, **kw):
        guard(file)
        return real_open(file, *args, **kw)

    def o_open(path, *args, **kw):
        guard(path)
        return real_os_open(path, *args, **kw)
    builtins.open = io.open = b_open
    os.open = o_open
    return refused


def fields(state, tables):
    from runtime.original_match.port.tables import DS_PARAGRAPH, DS_INIT
    memory = zlib.decompress(base64.b64decode(state["memory"]))
    ds = (state["load"] + DS_PARAGRAPH) * 16
    init = dict(map(tuple, state["initialised"]))

    def byte(off):          # DS:0000..7B6F are the tables' unless the state lists the byte (image.state_of)
        return init.get(off, tables.ds[off]) if off < DS_INIT else memory[ds + off]
    word = lambda off: byte(off) | byte(off + 1) << 8
    out = {}
    for name, ptr, size in FIELD_SPECS:
        at = word(ptr) + 16 * word(ptr + 2)
        out[name] = memory[at:at + size]
    for name, off in WORDS:
        out[name] = word(off)
    return out


def press(state, tables, keys):
    from runtime.original_match import route
    step = route.play_action(state, tables, keys)
    matches = 0
    while step.status == "match":
        for _ in step.match.events():
            pass
        matches += 1
        step = route.resume_round(step.continuation, step.match)
    return step, matches


def differing(a, b):
    out = {}
    for name in a:
        if a[name] != b[name]:
            out[name] = (sum(x != y for x, y in zip(a[name], b[name])) if isinstance(a[name], bytes)
                         else [a[name], b[name]])
    return out


def compare(a):
    refused = deny()
    import datetime
    from runtime.original_match import route
    from runtime.original_match.port.tables import load
    tables = load(ROOT / "static" / "goal-exe" / "tables")
    goal_dat = Path(a.goal_dat).read_bytes()
    original = json.loads(Path(a.state).read_text())
    meta = original.pop("e041")
    date = meta["date"]
    hh, mm, rest = meta["time"].split(":")
    hmsh = (int(hh), int(mm), *map(int, rest.split(".")))

    def native(hmsh):
        t0 = clock.time()
        s = route.new_game(goal_dat, tables, date=date, time=hmsh, country=DENMARK, manager_name=NAME, load=LOAD,
                           tick=TICK, calibration=CALIBRATION, memory_top=MEMORY_TOP)
        return s, round(clock.time() - t0, 1)
    port, secs = native(hmsh)
    refused_in_new_game = len(refused)
    try:
        import unicorn  # noqa: F401
        unicorn_denied = False
    except ImportError:
        unicorn_denied = True
    try:
        open(ROOT / ".cache" / "goal2" / "GOAL.EXE", "rb")
        goal_exe_denied = False
    except PermissionError:
        goal_exe_denied = True
    result = {"argv": sys.argv[1:], "menu": meta, "python": sys.version.split()[0], "implementation":
              sys.implementation.name, "new_game_seconds": secs, "unicorn_denied": unicorn_denied,
              "goal_exe_denied": goal_exe_denied, "goal_exe_opens_refused_during_new_game": refused_in_new_game,
              "at_menu": {"differing": differing(fields(original, tables), fields(port, tables))}, "presses": []}
    print(json.dumps({k: v for k, v in result.items() if k != "presses"}), flush=True)
    sides = [original, port]
    keys = [route.Keys(dict(route.DEFAULT_KEYS)) for _ in sides]
    from runtime.original_match.match import MatchError
    for n in range(PRESSES):
        got = []
        for k in range(2):
            t0 = clock.time()
            try:
                step, matches = press(sides[k], tables, keys[k])
            except MatchError as error:    # the original refuses the eleven: the season proofs repair it, not this
                got.append({"refused": str(error), "seconds": round(clock.time() - t0, 1)})
                continue
            sides[k] = step.state
            got.append({"status": step.status, "matches": matches, "seconds": round(clock.time() - t0, 1)})
        if any("refused" in g for g in got):
            result["presses"].append({"press": n + 1, "oracle_menu": got[0], "new_game": got[1],
                                      "refused_equal": got[0].get("refused") == got[1].get("refused")})
            print(json.dumps(result["presses"][-1]), flush=True)
            break
        diff = differing(fields(sides[0], tables), fields(sides[1], tables))
        result["presses"].append({"press": n + 1, "oracle_menu": got[0], "new_game": got[1],
                                  "status_equal": got[0]["status"] == got[1]["status"],
                                  "fields_equal": not diff, "differing": diff})
        print(json.dumps(result["presses"][-1]), flush=True)
        if a.out:
            Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
    later = (hmsh[0], hmsh[1] + 1, *hmsh[2:])
    control, _ = native(later)
    step, _ = press(control, tables, route.Keys(dict(route.DEFAULT_KEYS)))
    ref, _ = press(original_again(a), tables, route.Keys(dict(route.DEFAULT_KEYS)))
    result["control_minute"] = {"time": list(later),
                                "differing": differing(fields(ref.state, tables), fields(step.state, tables))}
    result["equal"] = (len(result["presses"]) == PRESSES
                       and all(p.get("status_equal") and p.get("fields_equal") for p in result["presses"])
                       and not result["at_menu"]["differing"] and unicorn_denied and goal_exe_denied
                       and bool(result["control_minute"]["differing"]))
    print(json.dumps({"control_minute": result["control_minute"], "equal": result["equal"]}), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=1) + "\n")
    return 0 if result["equal"] else 1


def original_again(a):
    state = json.loads(Path(a.state).read_text())
    state.pop("e041")
    return state


def main(argv=None):
    sys.path[:0] = [str(ROOT), str(ROOT / "runtime")]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("oracle")
    o.add_argument("savestate")
    o.add_argument("--date", required=True)
    o.add_argument("--state", required=True)
    o.add_argument("--time", default=TIME)
    c = sub.add_parser("compare")
    c.add_argument("state")
    c.add_argument("--goal-dat", required=True)
    c.add_argument("--out")
    a = ap.parse_args(argv)
    return {"oracle": oracle, "compare": compare}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
