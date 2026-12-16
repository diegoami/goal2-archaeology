"""E044 (T146): the measurements. See README.md; a run writes new files under out/T146, never over one.

    python3 -B experiments/E044-fixture-list-edits/run.py watch-headline y1|y2|n|unticked RUN
    python3 -B experiments/E044-fixture-list-edits/run.py watch-variants RUN
    python3 -B experiments/E044-fixture-list-edits/run.py friendly RUN        # part B (added with its tests)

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
    else:
        raise SystemExit(f"unknown command {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
