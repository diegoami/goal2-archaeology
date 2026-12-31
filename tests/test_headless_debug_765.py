"""Run the #765 paired retained-match experiment with the registered GOAL.DAT."""

from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# A separate runtime directory may be supplied for the parent stock comparison.
sys.path.append(str(ROOT / "runtime"))
sys.path.append(str(ROOT / "tools"))

from original_match import route
from original_match.image import TACTICS
from original_match.machine import MEM_SIZE
from original_match.match import MatchError, MINUTE, SEED, SUBTICK
from original_match.port.tables import load as load_tables

DATA_SHA256 = "bc5e5c04434d31f350eb7803afc3810333393e049d50dde559797a5b068c60ca"
TABLES = ROOT / "static" / "goal-exe" / "tables"
DATE, TIME = "1990-12-25", (8, 0, 0, 0)
HOLLAND, EIRE = 20, 8


def digest(value):
    def encode(raw):
        if isinstance(raw, bytes):
            return {"bytes_hex": raw.hex()}
        raise TypeError(f"cannot hash trace value of type {type(raw).__name__}")

    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=encode)
    return hashlib.sha256(encoded.encode()).hexdigest()


def fixture_input():
    path = Path(os.environ.get(
        "GOAL2_765_DAT", ROOT / ".cache/artifacts/goal2-67cf27d6/GOAL.DAT"))
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == DATA_SHA256, "registered GOAL.DAT required"
    return data, load_tables(TABLES)


def guest_snapshot(match):
    snap = match.m.snapshot()
    return (snap["memory"], snap["regs"], match.port_frames(), deepcopy(match.st),
            deepcopy(match.inputs), match.m.stop_reason)


def refusal(match, errors, label, expected, message, invoke):
    before = guest_snapshot(match)
    try:
        invoke()
    except expected as error:
        assert message in str(error), (label, str(error))
        errors.append({"case": label, "error": str(error)})
    else:
        raise AssertionError(f"{label} was accepted")
    assert guest_snapshot(match) == before, f"{label} changed the match"


def arm(state, tables, managed, mode):
    source = digest(state)
    step = route.play_action(state, tables)
    assert step.status == "match", step.status
    match = step.match
    m = match.m
    countries = (match.opts["first"], match.opts["second"])
    fixture = (match.opts["index"], match.opts["kind"], *countries)
    assert fixture[:2] == (9, 1) and set(countries) == {HOLLAND, EIRE}, fixture
    assert match.opts["managed"] == managed, match.opts["managed"]
    target = countries[1 - match.side]
    errors = []
    stock = mode == "stock"
    if not stock:
        refusal(match, errors, "invalid opt-in", ValueError, "run ID",
                lambda: match.configure_route_entry(pre_match_edits=True, headless_debug=True))
    config = dict(pre_match_edits=True, ticks=True, record_draws=True)
    if not stock:
        config.update(headless_debug=True, debug_run_id=f"765-{managed}-{mode}")
    match.configure_route_entry(**config)
    debug = getattr(match, "headless_debug", None)
    assert (debug is None) == stock

    captain_prompts, effective = [], {}
    captain_pending = False

    def captain_prompt(replay):
        nonlocal captain_pending
        if not replay and not captain_prompts:
            captain_pending = m.stack_word(2) == 1 and m.stack_word(4) == match.side

    def captain_accepted(replay):
        nonlocal captain_pending
        if not replay and captain_pending:
            captain_prompts.append(m.reg("ax"))
            captain_pending = False

    def record_effective(site, replay):
        if replay or not captain_prompts or len(effective) == 2:
            return
        # These are the three F026 return sites for 26D7(element 5).
        # The suspended caller still has the far argument for the pitch record.
        element, seg, off = m.frames[-1].waiting.args
        assert element == 5, (site, element)
        word = m.word_at(seg * 16 + off + 0xD)
        country = match._player(word, 0)
        if country in countries and country not in effective:
            effective[country] = dict(site=site, minute=m.rd(MINUTE), subtick=m.rd(SUBTICK),
                                      ticks=match.st["ticks"], value=m.reg("al"), player=word)

    m.at("0791:CC7B", captain_prompt)
    m.at("0791:D010", captain_accepted)
    for site in ("0791:4689", "0791:4B1A", "0791:4CEB"):
        m.at(site, lambda replay, site=site: record_effective(site, replay))

    stream = match.events()
    events = []
    for event in stream:
        events.append(asdict(event))
        if event.kind == "decision":
            assert event.data["context"] == "pre_match", event.data["context"]
            break
    else:
        raise AssertionError("missing retained pre_match stop")

    def tactics():
        return {country: m.read(match._country(country) + TACTICS, 1)[0]
                for country in countries}

    waiting = deepcopy(match.waiting)
    captain = next(player for player in waiting["eleven"] if match._available(player))
    before = {"seed": m.rd(SEED), "clock": [m.rd(MINUTE), m.rd(SUBTICK)],
              "score": match.score, "masks": tactics(), "captain_input": captain,
              "lineups_sha256": digest({country: match._squad(country) for country in countries})}
    snap = guest_snapshot(match)
    prefix = digest([step.record, events, before, snap[1], hashlib.sha256(snap[0]).hexdigest()])
    writes = []
    receipt = None
    if debug is not None:
        view = debug.view()
        command = dict(view["identity"], action_id="decision-1", action="hold")
        if mode == "set":
            desired = "half_pitch" if before["masks"][target] & 16 else "full_pitch"
            if target == EIRE:
                assert before["masks"] == {EIRE: 71, HOLLAND: 241}, before["masks"]
                assert desired == "full_pitch"
            command.update(action="set_team_tactic", tactic="defence_system", value=desired)
            refusal(match, errors, "play without action", MatchError, "submit", lambda: match.answer())
            refusal(match, errors, "implicit resume", MatchError, "explicitly",
                    lambda: next(stream))
            stream = match.events()  # the refused generator is closed; the same match is held
            cases = (
                ("run", {"run_id": "another-run"}, "different run"),
                ("fixture", {"fixture": (10, *fixture[1:])}, "different run"),
                ("decision", {"decision": 2}, "different run"),
                ("stale", {"revision": 0}, "stale"),
                ("wrong-side", {"slot": match.side, "team": managed}, "opponent"),
                ("crossed-slot", {"slot": match.side}, "opponent"),
                ("wrong-phase", {"phase": "half_time"}, "retained"),
                ("illegal", {"value": "toggle"}, "supported"),
                ("wrong-type", {"value": True}, "invalid"),
                ("unsupported", {"tactic": "marking"}, "supported"),
                ("unsupported action", {"action": "set_lineup"}, "unsupported"),
            )
            for label, change, message in cases:
                refusal(match, errors, label, ValueError, message,
                        lambda: debug.submit(**(command | change)))

        m.write_tap = lambda address, data: writes.append((address, data.hex()))
        receipt = debug.submit(**command)
        assert debug.submit(**command) == receipt
        errors.append({"case": "identical duplicate", "returned_original_receipt": True})
        refusal(match, errors, "contradictory duplicate", ValueError, "already used",
                lambda: debug.submit(**(command | {"action": "different"})))
        refusal(match, errors, "second action", ValueError, "consumed",
                lambda: debug.submit(**(command | {"action_id": "second", "revision": 2})))
        m.write_tap = None
        assert debug.view()["identity"]["revision"] == 2
        assert debug.observe() == receipt["after"]
        assert receipt["applications"] == len(writes) == int(mode == "set")
        after_snap = guest_snapshot(match)
        if mode == "set":
            address = match._country(target) + TACTICS
            expected = before["masks"][target] ^ 16
            assert writes == [(address, f"{expected:02x}")]
            assert after_snap[0] == snap[0][:address] + bytes([expected]) + snap[0][address + 1:]
            assert after_snap[1:4] == snap[1:4] and after_snap[5] == snap[5]
        else:
            assert after_snap == snap
    else:
        assert debug is None
        refusal(match, errors, "stock opponent input", TypeError, "country",
                lambda: match.answer(country=target, tactics={5: True}))

    immediate = tactics()
    assert match.waiting == waiting and not captain_prompts
    match.answer(captain=captain)
    first_tick = None
    for event in stream:
        events.append(asdict(event))
        if event.kind == "tick" and first_tick is None:
            assert captain_prompts == [captain], captain_prompts
            first_tick = dict(minute=event.minute, subtick=event.data["subtick"],
                              masks=tactics(), pitch_sha256=digest(match.pitch()))
            assert first_tick["masks"][managed] == before["masks"][managed]
            assert first_tick["masks"][target] & 16 == immediate[target] & 16
        if event.kind == "decision":
            if event.data["context"] == "half_time" and debug is not None:
                expired = command | {"action_id": "after-kickoff"}
                refusal(match, errors, "actual later stop", ValueError, "retained",
                        lambda: debug.submit(**expired))
            match.answer()

    assert first_tick is not None and match.over and set(effective) == set(countries)
    for country in countries:
        assert effective[country]["value"] == bool(immediate[country] & 16), effective
    native = debug.native_changes if debug is not None else []
    result = match.result()
    final_fixture = next(row for row in route.resume_round(step.continuation, match).played_fixtures
                         if row["fixture"] == fixture[0])
    assert tuple(final_fixture["score"]) == tuple(result["score"]), final_fixture
    assert digest(state) == source, "the source career was mutated"
    trace = dict(prefix_sha256=prefix, before=before, immediate=immediate, first_tick=first_tick,
                 effective=effective, captain_accepted=captain_prompts[0],
                 decisions=[row["context"] for row in result["decisions"]],
                 events_sha256=digest(events), match_result_sha256=digest(result),
                 final_state_sha256=hashlib.sha256(m.read(0, MEM_SIZE)).hexdigest(),
                 draws=result["draws"], draws_sha256=result["draws_digest"],
                 official_fixture=final_fixture)
    return dict(mode=mode, managed=managed, target=target, fixture=fixture, source_sha256=source,
                trace=trace, receipt=receipt, refusals=errors, native_changes=native)


def experiment(stock_only=False):
    data, tables = fixture_input()
    holland = route.new_game(data, tables, date=DATE, time=TIME, country=HOLLAND, manager_name="K Ees")
    stock = arm(holland, tables, HOLLAND, "stock")
    if stock_only:
        return stock["trace"]
    runs = [stock, arm(holland, tables, HOLLAND, "hold"), arm(holland, tables, HOLLAND, "set")]
    eire = route.new_game(data, tables, date=DATE, time=TIME, country=EIRE, manager_name="K Ees")
    runs.extend([arm(eire, tables, EIRE, "hold"), arm(eire, tables, EIRE, "set")])
    assert runs[0]["trace"] == runs[1]["trace"], "stock and debug hold differed"
    for hold, treatment in (runs[1:3], runs[3:5]):
        assert hold["source_sha256"] == treatment["source_sha256"]
        assert hold["trace"]["prefix_sha256"] == treatment["trace"]["prefix_sha256"]
        assert hold["trace"]["captain_accepted"] == treatment["trace"]["captain_accepted"]
        assert hold["trace"]["effective"][hold["target"]]["value"] != (
            treatment["trace"]["effective"][treatment["target"]]["value"])
    return dict(runtime=sys.version.splitlines()[0], backend="port", rules="original friendly",
                goal_dat_sha256=DATA_SHA256, date=DATE, time=TIME, runs=runs)


class HeadlessDebugExperiment(unittest.TestCase):
    def test_paired_retained_matches(self):
        if sys.implementation.name == "pypy":
            report = experiment()
        else:
            from port_test_runtime import call_in_pypy
            report = call_in_pypy("test_headless_debug_765", "experiment")
        print("ISSUE765 " + json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["stock"]:
        print(json.dumps(experiment(stock_only=True), sort_keys=True))
    else:
        unittest.main()
