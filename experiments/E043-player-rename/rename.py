"""E043 (T145): the measurements of the rename visit. See README.md; runs write new files under out/T145, never over one.

    python3 -B experiments/E043-player-rename/rename.py bytes|reference|contexts [RUN]

Needs unicorn, PyPy 3.11 (GOAL2_PORT_PYTHON) and the published states in .cache/dl (the tests' fixtures). The helpers are the
tests': tests/test_player_rename_t145.py."""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "out" / "T145"
sys.path[:0] = [str(ROOT), str(ROOT / "runtime"), str(ROOT / "tools")]
from tests import test_player_rename_t145 as T          # noqa: E402
from original_match.port.tables import to_record         # noqa: E402
from port_test_runtime import call_in_pypy               # noqa: E402

MODULE = "tests.test_player_rename_t145"


def write(name, run, value):
    path = OUT / f"{name}-{run}.json"
    if path.exists():
        raise SystemExit(f"{path} exists: a record is never overwritten")
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, sort_keys=True, default=lambda o: o.hex() if isinstance(o, bytes) else str(o)) + "\n")
    print("wrote", path.relative_to(ROOT))


def inputs(image):
    return {"entry_state_sha256": image.sha256(), "tables_sha256": dict(image.tables.sha256),
            "state_asset": "f8b22081eeb072e5-e006-1337-r0004.sav",
            "state_asset_sha256": hashlib.sha256((ROOT / ".cache/dl/f8b22081eeb072e5-e006-1337-r0004.sav").read_bytes()).hexdigest()}


def spans(addresses, gap=1):
    out = []
    for a in addresses:
        if out and a - out[-1][1] <= gap:
            out[-1][1] = a
        else:
            out.append([a, a])
    return out


def pack(result):
    """A measure_visit result with the unclassified bytes as spans, hex strings."""
    out = {k: v for k, v in result.items() if not isinstance(v, tuple)}
    for key, value in result.items():
        if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], dict):
            counts, other = value
            out[key] = {"changed_bytes_by_class": counts, "unclassified_spans": [[hex(a), hex(b)] for a, b in spans(other)],
                        "unclassified_count": len(other)}
    return out


CASES = (("xi", "q jones"), ("xi", "X Zorro"), ("bench", "z-y"), ("pool", "Pele"), ("keeper_bench", "XAbcdefghijk"),
         ("xi", "P Schmeichel"))


def stack(packed):
    return packed["changed_bytes_by_class"].get("stack below the held SP (the editor's frames)", 0)


def same_classes(a, b):
    ignore = "stack below the held SP (the editor's frames)"
    one = {k: v for k, v in a["changed_bytes_by_class"].items() if k != ignore}
    two = {k: v for k, v in b["changed_bytes_by_class"].items() if k != ignore}
    return one == two and a["unclassified_count"] == b["unclassified_count"] == 0 and (ignore in a["changed_bytes_by_class"]) == (ignore in b["changed_bytes_by_class"])


def run_bytes(run):
    image, context, fixture = T._fixtures().entry()
    args = (image.state(image.tables), to_record(image.tables), fixture, context)
    rows = []
    for domain, text in CASES:
        t = time.time()
        port = pack(call_in_pypy(MODULE, "candidate_measure", args=args + (domain, text)))
        native = pack(T.measure_visit(lambda: T.native_match(image, fixture, context), domain, text))
        rows.append({"domain": domain, "text": text, "port": port, "original_under_unicorn": native,
                     # raw stack residue is not identical across the backends (T80: no cross-backend raw identity), here by a byte
                     # in the stack below SP; every other class and the visit-against-visit comparison are equal
                     "noop_visit_to_rename_equal": port["noop_visit_to_rename"] == native["noop_visit_to_rename"],
                     "held_to_rename_same_classes": same_classes(port["held_to_rename"], native["held_to_rename"]),
                     "stack_residue_counts_held_to_rename": [stack(port["held_to_rename"]), stack(native["held_to_rename"])],
                     "seconds": round(time.time() - t, 1)})
        print(domain, text, rows[-1]["noop_visit_to_rename_equal"], rows[-1]["held_to_rename_same_classes"], flush=True)
    write("bytes", run, {"inputs": inputs(image), "classes": "tests/test_player_rename_t145.py: classes()", "cases": rows})


def run_reference(run):
    from original_match.assets import reference_image
    from original_match.image import Image
    from original_match.port.tables import load
    raw = reference_image(ROOT / ".cache" / "dl")
    image = Image.from_savestate(raw)
    image.tables = load(ROOT / "static/goal-exe/tables")
    entry, context, fixture = T._fixtures().entry()
    rows = []
    for text in T.TEXTS:
        whole = call_in_pypy(MODULE, "reference_full", args=(image.state(image.tables), to_record(image.tables), 121, text))
        port = call_in_pypy(MODULE, "candidate", args=(entry.state(entry.tables), to_record(entry.tables), fixture, context, "xi", text))
        rows.append({"text": text, "player": 121, "before": whole["before"], "t341_script_regions": whole["full"],
                     "editor_alone_regions": whole["alone"], "match_f2_regions": port["regions"],
                     "predicted_regions": T.predict_regions(whole["before"], text),
                     "all_equal": whole["full"] == whole["alone"] == port["regions"] == T.predict_regions(whole["before"], text)})
        print(text, rows[-1]["all_equal"], flush=True)
    write("reference", run, {"manager_menu_state_sha256": hashlib.sha256(raw).hexdigest(), "inputs": inputs(entry), "texts": rows})


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def summary(result):
    keep = {k: v for k, v in result.items() if k not in ("events", "draws")}
    keep["events"], keep["events_sha256"] = len(result["events"]), digest(result["events"])
    keep["draws"], keep["draws_sha256"] = len(result["draws"]), digest(result["draws"])
    return keep


def run_contexts(run):
    from concurrent.futures import ThreadPoolExecutor
    image, context, fixture = T._fixtures().entry()
    args = (image.state(image.tables), to_record(image.tables), context)

    def port(rename):
        t = time.time()
        r = call_in_pypy(MODULE, "candidate_contexts", args=args, kwargs=dict(rename=rename, replay=("half_time", "pause", "substitution", "extra_time")),
                         timeout=1800)
        return r, round(time.time() - t, 1)

    def native(rename):
        t = time.time()
        m = T.long_match(image, "original")
        for r, v in context.items():
            m.m.set_reg(r, v)
        r = T.drive_contexts(m, rename, replay=tuple(dict.fromkeys(j[0] for j in T.RENAMES)))
        return r, round(time.time() - t, 1)
    with ThreadPoolExecutor(2) as pool:
        jobs = {("port", True): pool.submit(port, True), ("port", False): pool.submit(port, False)}
        for rename in (True, False):
            jobs[("original", rename)] = pool.submit(native, rename)
        done = {key: job.result() for key, job in jobs.items()}
    p1, p0, n1, n0 = (done[k][0] for k in (("port", True), ("port", False), ("original", True), ("original", False)))
    strip = T.without_visits
    rest = [T.masked(e) for e in strip(p1["events"])] == [T.masked(e) for e in p0["events"]]
    write("contexts", run, {
        "inputs": inputs(image), "match": dict(T.LONG, seed=T.LONG_SEED, substitution_control=True, substitutions=2),
        "renames": T.RENAMES, "seconds": {f"{k[0]}-{'rename' if k[1] else 'plain'}": v[1] for k, v in done.items()},
        "port_equals_original": {"rename": all(p1[k] == n1[k] for k in ("events", "visits", "final", "regions", "draws", "seed", "contexts", "score")),
                                 "plain": all(p0[k] == n0[k] for k in ("events", "draws", "seed", "contexts", "score"))},
        "rest_of_match_equals_plain_match_modulo_names": {"port": rest,
            "original": [T.masked(e) for e in strip(n1["events"])] == [T.masked(e) for e in n0["events"]]},
        "draws_equal_rename_vs_plain": {"port": p1["draws"] == p0["draws"], "original": n1["draws"] == n0["draws"]},
        "seed_after": {"port": [p1["seed"], p0["seed"]], "original": [n1["seed"], n0["seed"]]},
        "replays": {"port": p1["replays"], "original": n1["replays"]},
        "port_rename": summary(p1), "port_plain": summary(p0), "original_rename": summary(n1), "original_plain": summary(n0)})


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("bytes", "reference", "contexts"):
        raise SystemExit(__doc__)
    {"bytes": run_bytes, "reference": run_reference, "contexts": run_contexts}[sys.argv[1]](sys.argv[2] if len(sys.argv) > 2 else "r0001")
