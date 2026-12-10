# E042 year rollover

Copied from the task's contract when the experiment is created. After the first record this file is append-only.

- **Task**: T144 (#748, a request from goal2 #509: the owner's 2026-12-10 decision that m3 needs the year rollover)
- **Question**: does the sealed port, with 80DA's year branch ported and the deferred boundary lifted, cross the
  year as the original does: from stage 4's last round into stage 5 (the start year 1992 of a DOS 1990 game), and
  from stage 8's into stage 2 (the start year 1994 of a DOS 1992 game), and then go on into the next season?
- **Static first** (rule 22): the year branch was read in the listing (`seg_1771_12.asm` 8118-81E1) before it was
  ported (`port/ageing.py`), and proved against the original routine by routine (`tests/test_port_rollover.py`,
  T124f's Prover form). These runs check the whole press against the original's own season.
- **Oracle**: the original's code under Unicorn. E041's oracle (`writeset.run`, E039's `DateTrace`) from
  `e039-r0005-date-call.sav` (sha256 `0d9c683023c7327f17bfc29900f2eff4e703641d21d3f353693f09654688494b`) to the first
  manager menu of a new game with Denmark: E041's menu-case keys, the name 'b', DOS time 10:37:12.34 (T143d's
  clock, whose first three presses were equal on both dates; E041 Amendment 9). Then the original's Play action,
  press after press, by `Route(entry="play_action")` (T140e, T130). Its managed matches are played by the original
  through RouteMatch, which answers a refused eleven with a legal one through the SELECT TEAM keys (T124t; the
  owner's 2026-11-04 harness policy). Each such answer is a "team" entry in the press's record.
- **Port**: PyPy 3.11, with Unicorn and every open of GOAL.EXE denied (E041's `deny`). `route.new_game` builds the
  same new game, with the date-call state's load segment, tick, calibration and top of memory (F033). Then
  `play_action` presses under the same harness policy: each pending match is configured with `pre_match_edits`
  (T132), and its `pre_match` decision is answered with `route_team.choose_eleven`'s swaps (none when the eleven is
  legal), pressed through the original's own SELECT TEAM route (`PreMatchPlan`). Every other decision takes its
  default. The swaps are recorded per press, and a MatchError ends the run.
- **Design** (`season.py`):
  - `original`: one jsonl row per press: the seven fields' digests, the calendar bytes and the decisions. It stops
    three presses after the press that wraps the stage (4 → 5 or 8 → 2).
  - `port`: the same number of presses.
  - `crossing`: the wrapping press run by the port from the original's own state before it (`image.state_of`),
    compared key by key and byte by byte with `state_of` of the original's memory after it.
  - `verdict`: every press compared on the seven fields, plus the crossing.
  - States stay under `.cache/e042/`, which is never committed: they hold GOAL.DAT's bytes.
- **Outputs**: `out/<label>-original.jsonl`, `out/<label>-port.jsonl`, `out/<label>-crossing.json` and
  `out/<label>-verdict.json`, with labels 1990 and 1992; each run's log beside them.

## Records

- 2026-12-10, main cloud session, at `fe69ec85` and its parents `66a277cd`, `7568b18f` (the port's year branch at `c0b43477`):
  - `out/1990-original.jsonl`: the original's season from the DOS 1990 start, 28 presses. Press 25 wraps stage 4 →
    5 with the year word 0 → 1. 22 matches, 7 of them with the harness's legal-eleven swaps (presses 7, 8, 9, 11, 19,
    20, 27).
  - `out/1992-original.jsonl`: the DOS 1992 start, 25 presses. Press 22 wraps stage 8 → 2 with the year word 0 → 1.
    16 matches, 7 with swaps (presses 5, 7, 8, 13, 15, 16, 24).
  - `out/1990-crossing.json` and `out/1992-crossing.json`: the wrapping press run by the port (PyPy 3.11.13) from
    the original's state before it. Each is **equal** to the original's state after it, key by key and byte by
    byte, once the original's dead stack word SS:3EEC is set as T140e sets it. A same-input check of 1992's press 24
    (swap 135 → 127) first showed that word as the only difference (one byte, linear 0x3C63C), before `crossing`
    declared it.
  - `out/1990-port.jsonl` and `out/1992-port.jsonl`: the port's seasons from `route.new_game`, with Unicorn
    denied and no open of GOAL.EXE. They have the same press counts and make the same swaps at the same presses.
  - `out/1990-verdict.json` and `out/1992-verdict.json`: every press equal on the seven fields, including press 0
    (the menu). Both crossings are equal and three presses follow each. `equal` is true on both.
