"""#769: opposing native choice sites and side-owned stopped-menu input."""

from collections import Counter
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import sys
import unittest

from original_match import Fixture, Image, Match, route, screens as S
from original_match.headless_opponent import BENCH, CAPTAIN, ORDER, STOPS, TAKER
from test_headless_debug_765 import DATE, EIRE, HOLLAND, ROOT, TIME, digest, fixture_input, guest_snapshot


def opener(state, tables, debug_mode):
    match = route.play_action(state, tables).match
    options = dict(pre_match_edits=True, substitution_control=True, set_piece=True, ticks=True, record_draws=True)
    if debug_mode:
        options.update(headless_debug=True, debug_run_id="opponent-769",
                       debug_controllers=("script", "script"), debug_live=True)
    match.configure_route_entry(**options)
    return match


def setup(match):
    debug = match.headless_debug
    if debug:
        while (view := debug.view())["identity"]:
            debug.submit(**view["identity"], action_id=f"setup-{view['identity']['slot']}", action="hold")
    match.answer()


def legal_pair(team):
    player = {row["player"]: row for row in team["players"]}
    return next([off, on] for off in team["eleven"][1:] for on in team["bench"] if on
                and player[off]["available"] and player[on]["available"]
                and player[off]["position"] == player[on]["position"])


def available_role(team):
    player = {row["player"]: row for row in team["players"]}
    counts = Counter(player[w]["position"] for w in team["eleven"])
    return next([w, role] for w in team["eleven"][1:] for role in range(2, 14)
                if player[w]["available"] and role == player[w]["position"] + 1 and counts[role] < 3)


def reject(command, match):
    debug = match.headless_debug
    held = guest_snapshot(match)
    view = debug.live_view()
    try:
        debug.submit_live(**command)
    except ValueError:
        pass
    else:
        raise AssertionError("unapproved opposing command succeeded")
    assert debug.live_view() == view and guest_snapshot(match) == held


def run_friendly(state, tables, mode):
    match = opener(state, tables, mode != "stock")
    debug = match.headless_debug
    if debug:
        debug.enable_opponent_choices()
    pauses = [5, 8, 11]
    seen, witness = [], {}
    pause_inputs = 0
    position = None
    other_slot = 1 - match.side
    for event in match.events():
        phase = event.data.get("context")
        if phase not in STOPS and event.kind != "tick":
            seen.append(asdict(event))
        if event.kind == "tick":
            if position:
                word, role, before = position
                team = debug.observe()["teams"][other_slot]
                assert next(p["position"] for p in team["players"] if p["player"] == word) == role
                after = next(post for post in team["posts"] if post[0] == word)
                assert after != before
                witness["position"] = dict(player=word, role=role, before=before, after=after)
                position = None
            if pauses and event.minute >= pauses[0]:
                match.pause()
                pauses.pop(0)
        if event.kind == "substitution" and (event.data["off"], event.data["on"]) == tuple(witness.get("pair", ())):
            witness["native_exchange"] = asdict(event)
        if event.kind != "decision":
            continue
        if phase == "pre_match":
            setup(match)
            continue
        if not debug:
            match.answer(**({"opportunity": "timeout"} if phase == "substitution_opportunity" else {}))
            continue
        context = match.waiting
        view = debug.live_view()
        while (identity := view["identity"]):
            mine = view["team"]
            actions = view["actions"]
            command = dict(identity, action_id=f"{view['decision']}-{identity['slot']}", action="hold")
            if mode == "change":
                if phase == CAPTAIN:
                    assert view["order"] == [other_slot]
                    command.update(action=phase, value=next(w for w in actions[phase]["available"]
                                                            if w != actions[phase]["default"]))
                    reject(dict(command, value=0), match)
                    reject(dict(command, slot=match.side), match)
                if phase == "pause":
                    if "opponent_position" in actions and event.minute == 5:
                        word, role = available_role(mine)
                        position = (word, role, next(p for p in mine["posts"] if p[0] == word))
                        command.update(action="opponent_position", value=[[word, role]])
                        reject(dict(command, value=[[word, 0]]), match)
                    if event.minute == 8 and pause_inputs < 2:
                        action = "opponent_request_substitution" if identity["slot"] == other_slot else "request_substitution"
                        command.update(action=action, value=pause_inputs == 0)
                        if pause_inputs:
                            assert match.m.rd(S.SUBS_REQUEST, 1) == 1
                            assert actions[action]["pending"]
                    if event.minute == 11 and "opponent_request_substitution" in actions:
                        assert not actions["opponent_request_substitution"]["pending"]
                        assert not match.m.rd(S.SUBS_REQUEST, 1)
                        command.update(action="opponent_request_substitution", value=True)
                if phase == BENCH:
                    assert view["order"] == [other_slot] and event.minute >= 11
                    assert not match.m.rd(S.SUBS_REQUEST, 1)
                    pair = legal_pair(mine)
                    witness["pair"] = pair
                    command.update(action="exchange", value=pair)
                    reject(dict(command, value=pair[::-1]), match)
                if phase == TAKER and "restart" not in witness:
                    command.update(action=phase, value=next(w for w in actions[phase]["available"]
                                                            if w != actions[phase]["default"]))
                    witness["restart"] = command["value"]
            managed = debug.observe()["teams"][match.side]
            native_request = match.m.rd(S.SUBS_REQUEST, 1)
            receipt = debug.submit_live(**command)
            assert receipt == debug.submit_live(**command) and match.waiting is context
            if identity["slot"] == other_slot:
                assert debug.observe()["teams"][match.side] == managed
                assert match.m.rd(S.SUBS_REQUEST, 1) == native_request
            if phase == BENCH and command["action"] == "exchange":
                assert receipt["before"]["substitutions_left"] - receipt["after"]["substitutions_left"] == 1
            view = debug.live_view()
        if phase == "pause" and event.minute == 8:
            pause_inputs += 1
        debug.advance_live(view["decision"])
    result = match.result()
    if mode == "change":
        log = debug.opponent_choices
        captain, = [row for row in log if row["phase"] == CAPTAIN]
        assert captain["submitted"] == captain["kickoff_player"] != captain["default"]
        assert witness["position"] and witness["native_exchange"]
        assert witness["native_exchange"]["data"]["team"] == other_slot
        assert any(row["phase"] == TAKER and row.get("restart_player") == witness.get("restart") for row in log)
        witness["choices"] = log
    return dict(events=digest(seen), draws=digest(match.st["draws"]), result=result, witness=witness)


def friendly_proof():
    dat, tables = fixture_input()
    reports = {}
    for country in (HOLLAND, EIRE):
        state = route.new_game(dat, tables, date=DATE, time=TIME, country=country, manager_name="K Ees")
        original = digest(state)
        if country == HOLLAND:
            assert run_friendly(state, tables, "stock") == run_friendly(state, tables, "hold")
        run = run_friendly(state, tables, "change")
        assert digest(state) == original
        reports[country] = dict(score=run["result"]["score"], witness=run["witness"])
    return reports


def cup_proof(path):
    source = Path(path).read_bytes()
    expected = "e0afff6751747233f6ab8b9ba73dab0790b7509f15257ed7ae24f528b935657d"
    assert hashlib.sha256(source).hexdigest() == expected
    match = Match.debug_fixture(Image.from_savestate(source), Fixture(7, 19, 42, 200),
                                managed=7, seed=None, delay_byte=0, substitutions=5,
                                controllers=("script", "script"), run_id="opposing-shootout")
    debug = match.headless_debug
    debug.enable_opponent_choices()
    chosen, kicks = [], []
    for event in match.events():
        if event.kind == "shootout_kick" and event.data["team"] == 1:
            kicks.append(event.data["player"])
        if event.kind != "decision":
            continue
        phase = event.data["context"]
        if phase == "pre_match":
            setup(match)
            continue
        view = debug.live_view()
        while (identity := view["identity"]):
            command = dict(identity, action_id=f"{view['decision']}-{identity['slot']}", action="hold")
            if phase == ORDER:
                assert view["order"] == [1]
                chosen = view["actions"][phase]["available"][:2]
                reject(dict(command, action=phase, value=chosen[:1] * 2), match)
                command.update(action=phase, value=chosen)
            debug.submit_live(**command)
            view = debug.live_view()
        debug.advance_live(view["decision"])
    assert chosen and kicks[:2] == chosen
    assert Path(path).read_bytes() == source
    return dict(chosen=chosen, kicks=kicks, score=match.result()["shootout"]["score"])


def native_handoff():
    dat, tables = fixture_input()
    state = route.new_game(dat, tables, date=DATE, time=TIME, country=HOLLAND, manager_name="K Ees")
    match = route.play_action(state, tables).match
    match.configure_route_entry(pre_match_edits=True, substitution_control=True, set_piece=True,
                                headless_debug=True, debug_run_id="native-handoff",
                                debug_controllers=("script", "native"), debug_live=True)
    debug = match.headless_debug
    debug.enable_opponent_choices()
    checked = set()
    for event in match.events():
        if event.kind != "decision":
            continue
        phase = event.data["context"]
        if phase == "pre_match":
            setup(match)
            continue
        view = debug.live_view()
        held = match.waiting
        if view["identity"] is not None:
            assert view["identity"]["slot"] != match.side
            debug.submit_live(**view["identity"], action_id=str(view["decision"]), action="hold")
            assert match.waiting is held
        if phase in STOPS:
            with unittest.TestCase().assertRaisesRegex(ValueError, "native manager"):
                debug.advance_live(view["decision"], native_answer={})
            assert match.waiting is held
            debug.advance_live(view["decision"])
        else:
            answer = {}
            if phase == "set_piece":
                answer = {"taker": event.data["available"][-1]}
            if phase == "substitution_opportunity":
                answer = {"opportunity": "timeout"}
            debug.advance_live(view["decision"], native_answer=answer)
            checked.add(phase)
    assert {"half_time", "set_piece"} <= checked and match.over
    assert any(row["answer"].get("taker") is not None for row in match.result()["decisions"])


class TestHeadlessOpponent(unittest.TestCase):
    def test_native_manager_retains_human_answer(self):
        if sys.implementation.name == "pypy":
            native_handoff()
        else:
            from port_test_runtime import call_in_pypy
            call_in_pypy("test_headless_opponent", "native_handoff")

    def test_retained_both_orientations_and_official_results(self):
        if sys.implementation.name == "pypy":
            friendly_proof()
        else:
            from port_test_runtime import call_in_pypy
            call_in_pypy("test_headless_opponent", "friendly_proof")

    def test_opposing_order_consumed_by_original_kicks(self):
        path = Path(os.environ.get(
            "GOAL2_769_IMAGE", ROOT / ".cache/dl/e0afff6751747233-e006-1000-r0001.sav"))
        if not path.is_file():
            self.skipTest("published E006-r0001 image not available")
        if sys.implementation.name == "pypy":
            cup_proof(path)
        else:
            from port_test_runtime import call_in_pypy
            call_in_pypy("test_headless_opponent", "cup_proof", args=(str(path),))
