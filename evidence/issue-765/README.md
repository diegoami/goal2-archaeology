# Issue 765 headless opponent defence system

This experiment uses the sealed Python port on PyPy. The local harness opts in at a disposable route entry, applies one opponent command at the original retained `pre_match` stop, and uses the ordinary match answer to select a captain and play the rest of the friendly.

## Scenario

| Arm | Managed country | CPU country | Intervention |
| --- | --- | --- | --- |
| Stock, parent and candidate | Holland (20) | Eire (8) | Ordinary retained Play |
| Holland hold | Holland (20) | Eire (8) | Explicit hold |
| Holland treatment | Holland (20) | Eire (8) | Element 5 to full pitch |
| Eire hold | Eire (8) | Holland (20) | Explicit hold |
| Eire treatment | Eire (8) | Holland (20) | Element 5 to half pitch |

The fixture is the Holland–Eire kind-1 friendly at calendar index 9. The harness regenerates its state through sealed startup using the registered `GOAL.DAT`, DOS date `1990-12-25`, time `08:00:00.00` and manager name `K Ees`. Each hold/treatment pair starts from the same regenerated career input. The match retains the original friendly rules and setup RNG. The receipts publish the input and prefix digests, the engine's slot order, both team masks, the selected and accepted captain, and the round's official fixture record. [Lab specification](https://github.com/diegoami/Goal2-lab/blob/7291dd9e08620a7d042a08427595cdda9403d4f9/HEADLESS-DEBUG.md) · [Lab #2 fixture evidence](https://github.com/diegoami/Goal2-lab/tree/7291dd9e08620a7d042a08427595cdda9403d4f9/evidence/issue-2)

## Engine boundary

Call `match.configure_route_entry(pre_match_edits=True, headless_debug=True, debug_run_id=...)` on a fresh managed port route entry. After the engine yields its decision, `match.headless_debug.view()` supplies the command identity, controller assignment and supported values. Pass that identity to `submit()` with a unique action ID and either `action="hold"` or `action="set_team_tactic", tactic="defence_system", value="half_pitch"` or `"full_pitch"`. A successful command consumes the one opportunity and returns a fresh readback while the stop stays held. A repeat with the same ID and payload returns the original receipt. Call the regular `match.answer(...)` separately to continue the match.

F1F6 calls A4A1 before ED8A. Its A3DE/BD83 setup therefore reloads the CPU tactic before the retained stop. The debug write changes bit 4 of the target's live country tactic byte. The match reads that bit directly for element 5 through 26D7. The test captures the actual return value at its first live call for each side, the first clock sample, and any subsequent change to the targeted bit. The writer addresses in the trace are relative to the engine load address. During play C173 can invoke BD83 and related routines, and the unmanaged side's post-match BC5D path restores its default through BBFF. [F010](../../findings/F010-r008-is-a-countrys-default-team-tactics-and-both-match-engines-read-it.md) · [F026](../../findings/F026-what-each-team-tactic-changes-in-a-watched-match.md) · [Match setup](../../runtime/original_match/port/setup.py) · [Post-match reset](../../runtime/original_match/port/postmatch.py)

## Verified result

The parent stock, candidate stock and Holland debug-hold arms had the same complete event digest, first-pitch digest, 192,438-draw digest, full-time 0–1 score in engine slot order, and final match memory digest. Both paired starts matched up to the intervention. The write tap counted one byte write in each treatment and zero writes in either hold. Both treatments preserved the other country's complete held lineup, tactic mask and pending Play answer. The engine accepted the same managed captain in each pair.

| Managed side | CPU side | Hold and treatment at the first live element-5 read | Official score, Eire–Holland |
| --- | --- | --- | --- |
| Holland | Eire | Half pitch (71) vs full pitch (87) at minute 0, tick 48 | Hold 0–1, treatment 0–3 |
| Eire | Holland | Full pitch (241) vs half pitch (225) at minute 1, tick 53 | Hold 0–2, treatment 2–0 |

The first CPU overwrite in the Eire treatment was full pitch → half pitch at minute 39, subtick 36 (`0791:BC1F`). Native play set it back to full pitch at minute 84, subtick 4 (`214B:0C98`), and the post-match reset restored half pitch at minute 92, subtick 36. In the Holland treatment, the CPU restored full pitch at minute 36, subtick 17 (`0791:BC1F`). The reversed hold also changed natively at minute 81 and reset after full time. The complete sequence is in the trace.

Stale revisions, contradictory duplicate IDs, wrong side, mismatched identities, illegal values, unsupported operations and commands at a real later stop were refused. Each refusal left guest memory, registers and pending match state unchanged. An identical retry returned the original receipt. Every completed arm reached official publication in its disposable round.

The focused workflow at `4802dbebd65e4b01e9293cf397858a6776ec30a6` ran the published engine and test source under PyPy 3.11.17. It completed six arms, including the parent stock comparison. The first two workflow attempts stopped at the parent stock prefix before producing a completed arm because the trace serializer could not handle binary fields. The final workflow encodes those fields before hashing. [Passing job and exact workflow commands](https://github.com/diegoami/goal2-archaeology/actions/runs/53008772881/job/164133061877) · [Earlier attempt](https://github.com/diegoami/goal2-archaeology/actions/runs/53008601933) · [Earlier retry](https://github.com/diegoami/goal2-archaeology/actions/runs/53008635949) · [Paired traces](paired-traces.json) · [Parent stock trace](parent-stock.json)

## Reproduction

From the repository root, use PyPy 3.11 and the existing registered release asset. Set `GOAL2_765_DAT` to an absolute path if using a locally authorized copy of the same data. The test verifies its SHA-256. The parent is `2dac08a4992e77663b412a923a4698a4ca2ffcd4`. The engine implementation is `eac15c7110b0585d984a177c91abdb9e05305b97`.

```sh
python3 tools/fetch_artifact.py goal2-67cf27d6
export GOAL2_ENGINE_PYTHON=1
output="$(mktemp -d)"
mkdir -p "$output/base"
git archive 2dac08a4992e77663b412a923a4698a4ca2ffcd4 runtime/original_match | tar -x -C "$output/base"
PYTHONPATH="$output/base/runtime" tools/heavy.sh issue-765-stock -- pypy3.11 -m tests.test_headless_debug_765 stock > "$output/stock.json"
tools/heavy.sh issue-765-pairs -- pypy3.11 -m unittest -v tests.test_headless_debug_765 > "$output/experiment.log"
python3 - "$output" <<'PY'
import json
from pathlib import Path
import sys

output = Path(sys.argv[1])
stock = json.loads((output / "stock.json").read_text())
line, = [line for line in (output / "experiment.log").read_text().splitlines() if line.startswith("ISSUE765 ")]
report = json.loads(line.removeprefix("ISSUE765 "))
assert stock == report["runs"][0]["trace"] == report["runs"][1]["trace"]
(output / "paired-traces.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
PY
```

[Experiment and refusal tests](../../tests/test_headless_debug_765.py) · [Shared specification](https://github.com/diegoami/Goal2-lab/blob/7291dd9e08620a7d042a08427595cdda9403d4f9/HEADLESS-DEBUG.md) · [Upstream issue](https://github.com/diegoami/goal2-archaeology/issues/765) · [Goal2 Lab #2](https://github.com/diegoami/Goal2-lab/issues/2)
