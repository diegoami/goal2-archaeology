"""E044 (T146): the measurements. See README.md; a run writes new files under out/T146, never over one.

    python3 -B experiments/E044-fixture-list-edits/run.py watch-headline y1|y2|n|unticked RUN
    python3 -B experiments/E044-fixture-list-edits/run.py watch-variants RUN
    python3 -B experiments/E044-fixture-list-edits/run.py toggle-equivalence RUN
    python3 -B experiments/E044-fixture-list-edits/run.py friendly RUN        # every visit of the list, both backends
    python3 -B experiments/E044-fixture-list-edits/run.py effects RUN         # the next press after a cancel and a rearrange
    python3 -B experiments/E044-fixture-list-edits/run.py refusal-byte RUN    # C29: the byte a zero list word is tested at

Needs PyPy 3.11 (GOAL2_PORT_PYTHON), unicorn for part B, and the published state in .cache/dl (the tests' fixture)."""
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out" / "T146"
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "tools")]
from tests import test_watch_other_match_t146 as W            # noqa: E402
from original_match.port.tables import to_record               # noqa: E402
from port_test_runtime import call_in_pypy                     # noqa: E402

MODULE = "tests.test_watch_other_match_t146"


def write(name, run, value):
    path = OUT / f"{name}-{run}.json"
    if path.exists():
        raise SystemExit(f"{path} exists: a record is never overwritten")
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, sort_keys=True, default=str) + "\n")
    print("wrote", path.relative_to(ROOT), flush=True)


ENTER_NAMES = {0xAC: "UP", 0xB1: "DOWN", 0xAB: "HOME", 0xB0: "END", 0x0D: "ENTER", 0x1B: "ESC"}


def inputs(tables):
    return {"state_asset": W.IMAGE.name, "state_asset_sha256": W.IMAGE_SHA, "tables_sha256": dict(tables.sha256)}


def main(argv):
    command, run = argv[0], argv[-1]
    state, tables = W.entry_state()
    started = time.time()
    if command == "watch-headline":
        unit = argv[1]
        ticks, answer = {"y1": ([2], W.KEY_Y), "y2": ([2], W.KEY_Y), "n": ([2], W.KEY_N), "unticked": ([], W.KEY_Y)}[unit]
        value = call_in_pypy(MODULE, "headline", args=(state, to_record(tables), ticks, answer))
        value.update(unit=unit, answer=chr(answer), inputs=inputs(tables), seconds=round(time.time() - started))
        write(f"watch-{unit}", run, value)
    elif command == "watch-variants":
        value = call_in_pypy(MODULE, "variants_all", args=(state, to_record(tables)))
        value.update(inputs=inputs(tables), seconds=round(time.time() - started))
        write("watch-variants", run, value)
    elif command == "toggle-equivalence":
        from tests import test_friendly_edit_t146 as T
        value = {}
        for play in (False, True):
            got = call_in_pypy("tests.test_friendly_edit_t146", "toggle_equivalence", args=(state, to_record(tables), play))
            a, b = T.Image.from_state(got["ported"]["state"], tables), T.Image.from_state(got["written"]["state"], tables)
            spans, _ = T.F.compare(a.memory[:T.MEM_SIZE], b.memory[:T.MEM_SIZE], a, tables)
            value["played_to_the_end" if play else "at_the_stop"] = dict(
                stops=got["ported"]["stops"], stops_equal=got["ported"]["stops"] == got["written"]["stops"],
                seeds=got["ported"]["seeds"], seeds_equal=got["ported"]["seeds"] == got["written"]["seeds"],
                classes=T.F.classify(spans, a), spans=[[hex(x), y - x] for x, y in spans],
                memory_ported=T.F.sha(a.memory[:T.MEM_SIZE]), memory_written=T.F.sha(b.memory[:T.MEM_SIZE]))
        value.update(inputs=inputs(tables), seconds=round(time.time() - started))
        write("toggle-equivalence", run, value)
    elif command == "friendly":
        from tests import test_friendly_edit_t146 as T
        T.Matrix.setUpClass()
        names = {k: ENTER_NAMES.get(k, str(k)) for k in range(256)}
        out = {}
        for case in T.F.cases() + T.F.cases_after_press1():
            r = T.Matrix.result(case.name)
            view_before = T.F.View(r["before"], r["image"].DS)
            view_after = T.F.View(r["original"]["memory"], r["image"].DS)
            sites = {}
            for kind, site, key in r["original"]["sites"]:
                sites[f"{kind} {site}"] = sites.get(f"{kind} {site}", 0) + 1
            out[case.name] = dict(
                why=case.why, base=case.base, country=case.country, edits=len(case.edits), keys=r["keys"],
                key_names=[names[k] for k in r["keys"]], sites=sites, port_sites_equal=r["sites_equal"], regs_equal=r["regs_equal"],
                dead_stack_bytes=r["classes"]["dead_stack_bytes"], unclassified_count=r["classes"]["unclassified_count"],
                spans=[[hex(a), b - a] for a, b in r["spans"]], display_stubs_reached=r["port"]["stubs"],
                fixtures_changed={str(n): list(v) for n, v in r["fixtures"].items()},
                lists_changed={str(c): dict(before=[w for w in b if w], after=[w for w in a if w]) for c, (b, a) in r["lists"].items()},
                seeds_before=[view_before.ds16(x) for x in (0x7B62, 0x8336)], seeds_after=[view_after.ds16(x) for x in (0x7B62, 0x8336)],
                memory_before=T.F.sha(r["before"]), memory_after_original=T.F.sha(r["original"]["memory"]),
                memory_after_port=T.F.sha(r["port"]["memory"]))
        write("friendly", run, dict(cases=out, inputs=inputs(tables), seconds=round(time.time() - started),
                                    keys="UP 0xAC, DOWN 0xB1, HOME 0xAB, ENTER 0x0D, ESC 0x1B"))
    elif command == "effects":
        from tests import test_friendly_edit_t146 as T
        T.Matrix.setUpClass()
        out = {}
        for name, stops in (("cancel-f1", False), ("rearrange-f1-to-3", True)):
            e = T.Effects()
            e.data, e.tables, e.record = T.Matrix.data, T.Matrix.tables, T.Matrix.record
            sealed, route, classes = e.compare_press(name, stops)
            decisions = [list(x) for x in route.record if x[0] == "action"]
            out[name] = dict(sealed_status=sealed["status"], decisions=decisions, stop=sealed.get("stop"), classes=classes,
                             original_route_matches=[(m.opts["index"], m.opts["first"], m.opts["second"], m.opts["kind"])
                                                     for m in route.matches])
        write("effects", run, dict(cases=out, inputs=inputs(tables), seconds=round(time.time() - started)))
    elif command == "refusal-byte":
        from tests import test_friendly_edit_t146 as T
        out = {}
        for name in ("e0afff6751747233-e006-1000-r0001.sav", "f8b22081eeb072e5-e006-1337-r0004.sav"):
            raw = (ROOT / ".cache" / "dl" / name).read_bytes()
            image = T.Image.from_savestate(raw)
            view = T.F.View(image.memory, image.DS)
            end = view.far(0xA93F) + 0x1E0
            out[name] = dict(sha256=hashlib.sha256(raw).hexdigest(), fixtures_far=[hex(view.ds16(0xA92D)), hex(view.ds16(0xA92B))], byte_at=hex(view.refusal_byte_at(0)),
                             value=image.memory[view.refusal_byte_at(0)], last_heap_block_ends=hex(end),
                             nonzero_bytes_from_there_to_0x88510=sum(1 for i in range(end, 0x88510) if image.memory[i]))
        value = dict(states=out, inputs=inputs(tables), seconds=round(time.time() - started))
        write("refusal-byte", run, value)
    else:
        raise SystemExit(f"unknown command {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
