"""Goal2 Lab #15: native exchanges and isolated commands at retained live stops."""

from dataclasses import asdict
import sys
import unittest

from original_match import route
from test_headless_debug_765 import DATE, HOLLAND, TIME, digest, fixture_input, guest_snapshot
from original_match.match import MatchError


def legal_pair(team):
    players = {p["player"]: p for p in team["players"]}
    return next(
        [off, on] for off in team["eleven"][1:] for on in team["bench"] if on
        and players[off]["available"] and players[on]["available"]
        and players[off]["position"] == players[on]["position"]
    )


def run(state, tables, treatment, controller_pair=("script", "script"), owner_rules=False):
    match = route.play_action(state, tables).match
    match.configure_route_entry(
        pre_match_edits=True, substitution_control=True, record_draws=True,
        substitutions=255 if owner_rules else None,
        **(dict(headless_debug=True, debug_run_id="live-conformance",
                debug_controllers=controller_pair, debug_live=True) if controller_pair else {}),
    )
    debug = match.headless_debug
    events, exchanges, refusals = [], [], []
    for event in match.events():
        events.append(asdict(event))
        if event.kind != "decision":
            continue
        phase = event.data["context"]
        if phase == "pre_match":
            if debug:
                while (view := debug.view())["identity"]:
                    debug.submit(**view["identity"], action_id=f"setup-{view['identity']['slot']}", action="hold")
            match.answer()
            continue
        if not debug:
            match.answer(**({"opportunity": "timeout"} if phase == "substitution_opportunity" else {}))
            continue
        view = debug.live_view()
        while view["identity"]:
            identity = view["identity"]
            command = dict(identity, action_id=f"live-{identity['decision']}-{identity['slot']}", action="hold")
            if treatment and phase == "half_time":
                command.update(action="exchange", value=legal_pair(view["team"]))
                held = guest_snapshot(match)
                for invalid in (dict(command, slot=1 - identity["slot"]),
                                dict(command, value=command["value"][::-1]),
                                dict(command, revision=2)):
                    try:
                        debug.submit_live(**invalid)
                    except ValueError as exc:
                        refusals.append(str(exc))
                    else:
                        raise AssertionError("invalid substitution accepted")
                    assert guest_snapshot(match) == held and debug.live_view() == view
                try:
                    match.answer()
                except MatchError:
                    pass
                else:
                    raise AssertionError("unauthorized answer consumed the held debug stop")
            receipt = debug.submit_live(**command)
            assert receipt == debug.submit_live(**command)
            if command["action"] == "exchange":
                exchanges.append(receipt)
            view = debug.live_view()
        debug.advance_live(view["decision"])
    result = match.result()
    return dict(result=result, trace=digest(events), draws=digest(match.st["draws"]),
                exchanges=exchanges, refusals=refusals,
                events=[event for event in events if event["kind"] in ("substitution", "full_time")])


def conformance():
    dat, tables = fixture_input()
    state = route.new_game(dat, tables, date=DATE, time=TIME, country=HOLLAND, manager_name="K Ees")
    digest_before = digest(state)
    stock = run(state, tables, False, None)
    held = run(state, tables, False)
    assert (stock["trace"], stock["draws"], stock["result"]) == (held["trace"], held["draws"], held["result"])
    treated = run(state, tables, True, owner_rules=True)
    assert treated["result"]["substitution_budget"] == [255, 255]
    assert len(treated["exchanges"]) == 2 and len(treated["refusals"]) == 6
    assert [row["after"]["substitutions_left"] for row in treated["exchanges"]] == [254, 254]
    assert digest(state) == digest_before
    return dict(stock=stock, held=held, treated=treated)


def pause_conformance():
    dat, tables = fixture_input()
    state = route.new_game(dat, tables, date=DATE, time=TIME, country=HOLLAND, manager_name="K Ees")
    match = route.play_action(state, tables).match
    match.configure_route_entry(pre_match_edits=True, substitution_control=True, ticks=True,
                                headless_debug=True, debug_run_id="pause-conformance",
                                debug_controllers=("script", "script"), debug_live=True)
    debug = match.headless_debug
    asked = False
    seen = []
    for event in match.events():
        if event.kind == "tick" and not asked and event.minute >= 5:
            match.pause()
            asked = True
        if event.kind != "decision":
            continue
        if event.data["context"] == "pre_match":
            while (view := debug.view())["identity"]:
                debug.submit(**view["identity"], action_id=f"setup-{view['identity']['slot']}", action="hold")
            match.answer()
            continue
        view = debug.live_view()
        assert view["phase"] == "pause"
        while view["identity"]:
            slot = view["identity"]["slot"]
            command = dict(view["identity"], action_id=f"live-{view['decision']}-{slot}", action="hold")
            if slot == match.side:
                assert view["actions"]["request_substitution"]["pending"] == bool(len(seen) == 1)
                if len(seen) < 2:
                    command.update(action="request_substitution", value=not seen)
            elif not seen:
                command.update(action="fixed_defence_system",
                               value={"value": "full_pitch", "minutes": [0, 10], "stops": ["pause"]})
            debug.submit_live(**command)
            view = debug.live_view()
        seen.append(view["decision"])
        debug.advance_live(view["decision"])
        if len(seen) == 3:
            break
    assert len(set(seen)) == 3
    assert len(debug.fixed_applications) == 3
    assert {row["effective"] for row in debug.fixed_applications} == {"full_pitch"}
    assert len({row["ticks"] for row in debug.fixed_applications}) == 1
    return debug.fixed_applications


class TestHeadlessLive(unittest.TestCase):
    def test_shared_stop_exchanges_and_official_result(self):
        if sys.implementation.name == "pypy":
            conformance()
        else:
            from port_test_runtime import call_in_pypy
            call_in_pypy("test_headless_live", "conformance")

    def test_native_request_cancel_and_fixed_profile(self):
        if sys.implementation.name == "pypy":
            pause_conformance()
        else:
            from port_test_runtime import call_in_pypy
            call_in_pypy("test_headless_live", "pause_conformance")
