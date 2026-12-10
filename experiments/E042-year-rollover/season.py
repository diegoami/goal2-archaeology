#!/usr/bin/env python3
"""E042 (T144, #748): a season through the year rollover, the original under Unicorn against the sealed port.

    python3 experiments/E042-year-rollover/season.py original .cache/goal2/e039-r0005-date-call.sav --date 1990-10-04 --label 1990
    pypy3   experiments/E042-year-rollover/season.py port --goal-dat .cache/goal2/GOAL.DAT --date 1990-10-04 --label 1990
    pypy3   experiments/E042-year-rollover/season.py crossing --label 1990
    python3 experiments/E042-year-rollover/season.py verdict --label 1990

`original` (CPython, Unicorn): E041's oracle to the first manager menu of a new game with Denmark (E039's date-call
state, the keys of tests/test_port_new_game.py's menu cases, the name 'b', the DOS time --time), then the original's
own Play action press after press: `Route(entry="play_action")` (T140e's form, T130: the original's code under
Unicorn), its managed matches played by the original through RouteMatch, which answers a refused eleven with a legal
one by the original's SELECT TEAM keys (T124t, the owner's 2026-11-04 harness policy, recorded as "team" entries).
It stops three presses after the press that wraps the stage (4 -> 5 or 8 -> 2), or at --max presses.

`port` (PyPy): first denies itself Unicorn and every open of GOAL.EXE (E041's `deny`), then builds route.new_game's
state for the same date, time, country and name with the date-call state's load segment, tick, calibration and top of
memory (F033), and presses the sealed play_action() as many times as the original's run did, with the same harness
policy as the original's side (`press`: each match's pre_match decision answered with choose_eleven's swaps, pressed
through the original's SELECT TEAM route; every other decision its default). A MatchError is recorded and ends the
run.

`crossing` (PyPy, the same denials): the press that wraps the stage, run by the port from the original's own state
before it (`image.state_of`), compared with `state_of` of the original's memory after it, key by key and byte by byte.

`verdict`: both runs' presses on the seven compared fields (E041's `fields`: goal2's season FIELD_SPECS) and the
crossing's comparison, into out/<label>-verdict.json.

Each press's state is kept under .cache/e042/ only (it holds GOAL.DAT's bytes); the committed records under out/ hold
hashes, digests and decisions."""
import argparse
import base64
import hashlib
import importlib.util
import json
import sys
import time as clock
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
CACHE = ROOT / ".cache" / "e042"
MAX_PRESSES = 80
AFTER_CROSSING = 3


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def e041():
    return _module("e041_presses", ROOT / "experiments" / "E041-new-game-port" / "presses.py")


def tables():
    from runtime.original_match.port.tables import load
    return load(ROOT / "static" / "goal-exe" / "tables")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def keep(label, side, n, state):
    """The state after press n (0: the menu), zlib JSON under .cache/e042/; returns its sha256."""
    CACHE.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(state, sort_keys=True).encode()
    (CACHE / f"{label}-{side}-{n:03d}.json.z").write_bytes(zlib.compress(raw, 6))
    return sha(raw)


def kept(label, side, n):
    return json.loads(zlib.decompress((CACHE / f"{label}-{side}-{n:03d}.json.z").read_bytes()))


def game_word(state, tab, off, size=1):
    from runtime.original_match.port.tables import DS_PARAGRAPH, DS_INIT
    memory = zlib.decompress(base64.b64decode(state["memory"]))
    ds = (state["load"] + DS_PARAGRAPH) * 16
    init = dict(map(tuple, state["initialised"]))

    def byte(o):
        return init.get(o, tab.ds[o]) if o < DS_INIT else memory[ds + o]
    ptr = byte(0xA923) | byte(0xA924) << 8
    seg = byte(0xA925) | byte(0xA926) << 8
    at = seg * 16 + ptr + off
    return int.from_bytes(memory[at:at + size], "little")


def summary(state, tab, E):
    """What a press is checked by: the seven fields' digests and the game block's calendar bytes."""
    fields = E.fields(state, tab)
    return {"fields": {k: (sha(v)[:16] if isinstance(v, bytes) else v) for k, v in fields.items()},
            "stage": game_word(state, tab, 0x3C), "rounds": game_word(state, tab, 0x3D),
            "year": game_word(state, tab, 0x38, 2), "cursor": game_word(state, tab, 0x26, 2),
            "count": game_word(state, tab, 0x28, 2), "flag40": game_word(state, tab, 0x40)}


def press(state, tab, keys, choices):
    """One sealed play_action press with T124t's harness policy, as RouteMatch applies it on the original's side: each
    pending match is configured with pre_match_edits (T132), and at its `pre_match` decision the managed eleven is
    made legal by route_team.choose_eleven's swaps (none when it already is), pressed through the original's own
    SELECT TEAM route (PreMatchPlan); every other decision takes its default. The swaps go into `choices`."""
    from runtime.original_match import route
    from runtime.original_match.route_team import choose_eleven
    step = route.play_action(state, tab, keys)
    matches = 0
    while step.status == "match":
        match = step.match
        match.configure_route_entry(pre_match_edits=True)
        for event in match.events():
            if event.kind == "decision" and event.data.get("context") == "pre_match":
                managed = match.opts["managed"]
                squad = match._squad(managed)
                swaps = choose_eleven(squad, match._player)
                choices.append({"country": managed, "before": list(squad), "swaps": [list(x) for x in swaps]})
                match.answer(substitutions=swaps)
        matches += 1
        step = route.resume_round(step.continuation, step.match)
    return step, matches


def wrapped(before, after):
    return (before["stage"], after["stage"]) in ((4, 5), (8, 2))


def emit(path, row):
    with path.open("a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    print(json.dumps({k: row[k] for k in row if k not in ("fields", "record")}), flush=True)


def original(a):
    E = e041()
    W = _module("e041_writeset", ROOT / "experiments" / "E041-new-game-port" / "writeset.py")
    from runtime.original_match import route as R
    from runtime.original_match.image import Image, state_of
    from runtime.original_match.machine import MEM_SIZE
    tab = tables()
    keys = (0x6E, 0x0D, *[0xB1] * E.BROWSER_DOWNS[int(a.date[:4])], 0x0D, *map(ord, E.NAME), 0x0D, 0x0D, 0x0D)
    t0 = clock.time()
    t, _, after, _ = W.run(a.savestate, a.date, a.time, keys=",".join(f"{k:02X}" for k in keys))
    if t.stop != "keys done":
        raise SystemExit(f"the oracle did not reach the menu's key read: {t.stop}")
    start = Image.from_savestate(Path(a.savestate).read_bytes())
    full = bytearray(start.memory)
    full[:len(after)] = after
    image = Image(start.header + bytes(full))
    path = OUT / f"{a.label}-original.jsonl"
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    state = state_of(image, tab)
    menu = summary(state, tab, E)
    emit(path, {"press": 0, "what": "menu", "argv": sys.argv[1:], "savestate_sha256": sha(Path(a.savestate).read_bytes()),
                "date": a.date, "time": a.time, "keys": list(keys), "state_sha256": keep(a.label, "original", 0, state),
                "seconds": round(clock.time() - t0, 1), **menu})
    shared = R.Keys(dict(R.DEFAULT_KEYS))
    previous, crossing = menu, None
    for n in range(1, a.max + 1):
        t0 = clock.time()
        route = R.Route(image, entry="play_action", record_writes=False)
        route.keys = shared
        record = route.call()
        memory = route.m.read(0, MEM_SIZE)
        image = Image(route.header + bytes(memory) + route.tail)
        state = state_of(image, tab)
        now = summary(state, tab, E)
        kinds = [e for e in record if e[0] in ("action", "round_end", "team", "stop", "return")]
        row = {"press": n, "state_sha256": keep(a.label, "original", n, state), "seconds": round(clock.time() - t0, 1),
               "record": json.loads(json.dumps([[str(x) if not isinstance(x, (int, str, dict, list)) else x
                                                 for x in e] for e in kinds], default=str)),
               "matches": sum(1 for e in record if e[0] == "stop"), "wrapped": wrapped(previous, now), **now}
        emit(path, row)
        if row["wrapped"] and crossing is None:
            crossing = n
        if crossing is not None and n >= crossing + AFTER_CROSSING:
            break
        previous = now
    print(json.dumps({"crossing": crossing, "presses": n}), flush=True)
    return 0 if crossing is not None else 1


def port(a):
    E = e041()
    refused = E.deny()
    from runtime.original_match import route
    from runtime.original_match.match import MatchError
    tab = tables()
    rows = [json.loads(line) for line in (OUT / f"{a.label}-original.jsonl").read_text().splitlines()]
    menu = rows[0]
    hh, mm, rest = menu["time"].split(":")
    hmsh = (int(hh), int(mm), *map(int, rest.split(".")))
    t0 = clock.time()
    state = route.new_game(Path(a.goal_dat).read_bytes(), tab, date=menu["date"], time=hmsh, country=E.DENMARK,
                           manager_name=E.NAME, load=E.LOAD, tick=E.TICK, calibration=E.CALIBRATION,
                           memory_top=E.MEMORY_TOP)
    try:
        import unicorn  # noqa: F401
        unicorn_denied = False
    except ImportError:
        unicorn_denied = True
    path = OUT / f"{a.label}-port.jsonl"
    path.write_text("")
    emit(path, {"press": 0, "what": "new_game", "argv": sys.argv[1:], "python": sys.version.split()[0],
                "implementation": sys.implementation.name, "unicorn_denied": unicorn_denied,
                "goal_exe_opens_refused": len(refused), "state_sha256": keep(a.label, "port", 0, state),
                "seconds": round(clock.time() - t0, 1), **summary(state, tab, E)})
    keys = route.Keys(dict(route.DEFAULT_KEYS))
    for n in range(1, len(rows)):
        t0 = clock.time()
        choices = []
        try:
            step, matches = press(state, tab, keys, choices)
        except MatchError as error:
            emit(path, {"press": n, "refused": str(error), "team": choices, "seconds": round(clock.time() - t0, 1)})
            return 1
        state = step.state
        emit(path, {"press": n, "status": step.status, "matches": matches, "team": choices,
                    "state_sha256": keep(a.label, "port", n, state),
                    "seconds": round(clock.time() - t0, 1), **summary(state, tab, E)})
    return 0


def differences(a, b):
    """Key by key; for the memory, the differing linear ranges (at most 64 listed)."""
    out = {}
    for key in sorted(set(a) | set(b)):
        if key == "memory":
            x = zlib.decompress(base64.b64decode(a["memory"]))
            y = zlib.decompress(base64.b64decode(b["memory"]))
            ranges, start = [], None
            for i in range(max(len(x), len(y))):
                same = i < len(x) and i < len(y) and x[i] == y[i]
                if not same and start is None:
                    start = i
                if same and start is not None:
                    ranges.append([start, i])
                    start = None
            if start is not None:
                ranges.append([start, max(len(x), len(y))])
            if ranges:
                out["memory"] = {"ranges": len(ranges), "bytes": sum(e - s for s, e in ranges), "first": ranges[:64]}
        elif a.get(key) != b.get(key):
            out[key] = "differs"
    return out


def dead_word(state):
    """[derived: T140e, tests/test_play_action_sealed.py DEAD] The one byte pair two presses do not share: SS:3EEC,
    below the press's SP 0x3EEE. The original leaves its last pushed word there and the sealed branch its entry word
    ACTION_END; it is written by the next press before it is read. Returns (a copy of `state` with the slot set to
    ACTION_END's word, the original's word there)."""
    import copy
    from runtime.original_match import route as R
    out = copy.deepcopy(state)
    memory = bytearray(zlib.decompress(base64.b64decode(out["memory"])))
    slot = (out["load"] + R.SS_PARAGRAPH) * 16 + R.ROUND_SP
    was = memory[slot:slot + 2].hex()
    memory[slot:slot + 2] = int(R.ACTION_END.split(":")[1], 16).to_bytes(2, "little")
    out["memory"] = base64.b64encode(zlib.compress(bytes(memory), 6)).decode()
    return out, was


def crossing(a):
    E = e041()
    refused = E.deny()
    from runtime.original_match import route
    tab = tables()
    rows = [json.loads(line) for line in (OUT / f"{a.label}-original.jsonl").read_text().splitlines()]
    n = next(r["press"] for r in rows if r.get("wrapped"))
    before, after = kept(a.label, "original", n - 1), kept(a.label, "original", n)
    t0 = clock.time()
    choices = []
    step, matches = press(before, tab, route.Keys(dict(route.DEFAULT_KEYS)), choices)
    after, was = dead_word(after)
    diff = differences(after, step.state)
    result = {"dead_word": {"slot": "SS:3EEC", "original": was, "set_to": "ACTION_END"},"argv": sys.argv[1:], "label": a.label, "press": n, "status": step.status, "matches": matches, "team": choices,
              "python": sys.version.split()[0], "implementation": sys.implementation.name,
              "goal_exe_opens_refused": len(refused), "seconds": round(clock.time() - t0, 1),
              "input_sha256": rows[n - 1]["state_sha256"], "original_after_sha256": rows[n]["state_sha256"],
              "port_after_sha256": sha(json.dumps(step.state, sort_keys=True).encode()),
              "before": summary(before, tab, E), "after": summary(step.state, tab, E),
              "equal": not diff, "differences": diff}
    (OUT / f"{a.label}-crossing.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: result[k] for k in ("press", "status", "equal", "differences")}), flush=True)
    return 0 if result["equal"] else 1


def judge(label, o, p, cross):
    """The verdict from both runs' rows and the crossing's comparison (no state read: what out/ holds suffices)."""
    n = next(r["press"] for r in o if r.get("wrapped"))
    presses = []
    for x, y in zip(o, p):
        differing = sorted(k for k in x.get("fields", {}) if x["fields"][k] != y.get("fields", {}).get(k))
        presses.append({"press": x["press"], "fields_equal": not differing and "refused" not in y,
                        "differing": differing, "refused": y.get("refused"), "stage": x.get("stage"),
                        "year": x.get("year"), "team": [e for e in x.get("record", []) if e[0] == "team"]})
    result = {"label": label, "crossing_press": n, "presses_original": len(o) - 1, "presses_port": len(p) - 1,
              "presses": presses, "crossing_equal": cross["equal"],
              "crossing_input_is_the_original_before": cross["input_sha256"] == o[n - 1]["state_sha256"],
              "after_crossing": len(o) - 1 - n, "port_unicorn_denied": p[0].get("unicorn_denied"),
              "port_goal_exe_opens_refused": p[0].get("goal_exe_opens_refused"),
              "stage": [cross["before"]["stage"], cross["after"]["stage"]],
              "year": [cross["before"]["year"], cross["after"]["year"]]}
    result["equal"] = (len(o) == len(p) and all(r["fields_equal"] for r in presses) and cross["equal"]
                       and result["crossing_input_is_the_original_before"]
                       and result["after_crossing"] >= AFTER_CROSSING and result["port_unicorn_denied"] is True
                       and tuple(result["stage"]) in ((4, 5), (8, 2)) and result["year"][1] == result["year"][0] + 1)
    return result


def rows(label, side):
    return [json.loads(line) for line in (OUT / f"{label}-{side}.jsonl").read_text().splitlines()]


def verdict(a):
    cross = json.loads((OUT / f"{a.label}-crossing.json").read_text())
    result = judge(a.label, rows(a.label, "original"), rows(a.label, "port"), cross)
    (OUT / f"{a.label}-verdict.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: result[k] for k in ("label", "crossing_press", "crossing_equal", "stage", "year", "equal")}))
    return 0 if result["equal"] else 1


def main(argv=None):
    sys.path[:0] = [str(ROOT), str(ROOT / "runtime")]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("original")
    o.add_argument("savestate")
    o.add_argument("--date", required=True)
    o.add_argument("--time", default="10:37:12.34")
    o.add_argument("--label", required=True)
    o.add_argument("--max", type=int, default=MAX_PRESSES)
    p = sub.add_parser("port")
    p.add_argument("--goal-dat", required=True)
    p.add_argument("--label", required=True)
    c = sub.add_parser("crossing")
    c.add_argument("--label", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--label", required=True)
    for parser in (o, p, c, v):
        parser.add_argument("--scratch", action="store_true", help="records to .cache/e042/scratch/, not out/ (a smoke run)")
    a = ap.parse_args(argv)
    if a.scratch:
        global OUT
        OUT = CACHE / "scratch"
    return {"original": original, "port": port, "crossing": crossing, "verdict": verdict}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
