"""Goal2 Lab #14: retained setup, native sort and first live pitch for both sides."""

from collections import Counter
from dataclasses import asdict
import sys
import unittest

from test_headless_debug_765 import DATE, EIRE, HOLLAND, TIME, digest, fixture_input, guest_snapshot
from original_match import route
from original_match.match import MatchError


def configuration(view, slot):
    mine, other = view['teams'][slot], view['teams'][1 - slot]
    players = {p['player']: p for p in mine['players']}
    eleven = mine['eleven']
    targets = [p['player'] for p in other['players'] if p['player'] in other['eleven']
               and p['position'] >= 2 and p['available']]
    available = [w for w in mine['bench'] if w and players[w]['available']]
    counts = Counter(players[w]['position'] for w in eleven)
    off, on = next((off, on) for off in reversed(eleven) for on in available
                   if players[off]['position'] >= 2 and
                   (players[on]['position'] == players[off]['position'] or
                    (players[on]['position'] >= 2 and counts[players[on]['position']] < 3)))
    marker = next(w for w in eleven if w != off and players[w]['position'] >= 2)
    new_eleven = [on if w == off else w for w in eleven]
    counts[players[off]['position']] -= 1
    counts[players[on]['position']] += 1
    current_role = players[marker]['position']
    role = next(p for p in range(2, 14) if counts[p] < 3 and p != current_role)
    return dict(eleven=new_eleven, positions=[[marker, role]], own_tactics=[[marker, [True, None, None, None]]],
                marking=[[marker, targets[0]]],
                defence_system='half_pitch' if mine['defence_system'] == 'full_pitch' else 'full_pitch')


def run(state, tables, controllers, treatment):
    step = route.play_action(state, tables)
    assert step.status == 'match'
    match = step.match
    args = dict(pre_match_edits=True, ticks=True)
    if controllers is not None:
        args.update(headless_debug=True, debug_run_id='setup-14', debug_controllers=controllers)
    match.configure_route_entry(**args)
    debug = match.headless_debug
    stream = match.events()
    captains = []
    captain_pending = False

    def captain_prompt(replay):
        nonlocal captain_pending
        if not replay and not captains:
            captain_pending = match.m.stack_word(2) == 1 and match.m.stack_word(4) == match.side

    def accepted_captain(replay):
        nonlocal captain_pending
        if not replay and captain_pending:
            captains.append(match.m.reg('ax'))
            captain_pending = False

    match.m.at('0791:CC7B', captain_prompt)
    match.m.at('0791:D010', accepted_captain)
    prefix = []
    for event in stream:
        prefix.append(asdict(event))
        if event.kind == 'decision':
            break
    assert match.waiting['context'] == 'pre_match'
    original_prompt = match.waiting
    commands = []
    accepted = {}
    if debug:
        for slot, owner in enumerate(controllers):
            if owner == 'native':
                continue
            view = debug.view()
            assert view['identity']['slot'] == slot
            command = dict(view['identity'], action_id=f'pre-{slot}', action='hold')
            baseline = guest_snapshot(match)
            if treatment:
                setup = configuration(view['readback'], slot)
                if slot == match.side:
                    setup['captain'] = setup['eleven'][3]
                invalid = dict(setup, eleven=setup['eleven'][:10] + setup['eleven'][:1])
                try:
                    debug.submit(**(command | dict(action='configure_team', setup=invalid)))
                except ValueError:
                    pass
                else:
                    raise AssertionError('duplicate starter accepted')
                command.update(action='configure_team', setup=setup)
            try:
                debug.submit(**(command | dict(slot=1 - slot)))
            except ValueError:
                pass
            else:
                raise AssertionError('wrong side accepted')
            assert guest_snapshot(match) == baseline and debug.view() == view
            receipt = debug.submit(**command)
            assert debug.submit(**command) == receipt
            altered = dict(command, team=1 + command['team'])
            try:
                debug.submit(**altered)
            except ValueError:
                pass
            else:
                raise AssertionError('contradictory action ID accepted')
            assert receipt['before']['teams'][1 - slot] == receipt['after']['teams'][1 - slot]
            assert match.waiting is original_prompt
            commands.append(receipt)
            if treatment:
                accepted[slot] = setup
        assert debug.view()['order'] == []
    if debug and debug.captain is not None:
        match.answer(captain=debug.captain)
    else:
        match.answer()
    for event in stream:
        if event.kind == 'decision':
            match.answer()
        if event.kind == 'tick':
            break
    assert match.st['live'] and event.kind == 'tick'
    if debug and debug.captain is not None:
        assert captains == [debug.captain], (captains, debug.captain)
    live = debug.observe() if debug else None
    if debug:
        for slot, setup in accepted.items():
            team = live['teams'][slot]
            assert set(team['eleven']) == set(setup['eleven'])
            assert set(post[0] for post in team['posts']) == set(setup['eleven'])
            assert team['defence_system'] == setup['defence_system']
            marker, role = setup['positions'][0]
            player = next(p for p in team['players'] if p['player'] == marker)
            assert player['position'] == role
            assert player['own'] == [True, None, None, None]
            assert player['marking'] == setup['marking'][0][1]
    return dict(prefix=digest(prefix), event=asdict(event), pitch=match.pitch(), commands=commands,
                captains=captains,
                live=live, native_changes=debug.native_changes if debug else [])


def experiment():
    dat, tables = fixture_input()
    pairs = []
    for managed in (HOLLAND, EIRE):
        state = route.new_game(dat, tables, date=DATE, time=TIME, country=managed, manager_name='K Ees')
        source = digest(state)
        stock = run(state, tables, None, False)
        for controllers in (('native', 'native'), ('script', 'native'), ('native', 'script'), ('script', 'script')):
            hold = run(state, tables, controllers, False)
            assert stock['prefix'] == hold['prefix'] and stock['pitch'] == hold['pitch'] and stock['event'] == hold['event']
            if controllers != ('native', 'native'):
                treatment = run(state, tables, controllers, True)
                assert treatment['prefix'] == hold['prefix']
                for slot, owner in enumerate(controllers):
                    if owner == 'native':
                        assert treatment['live']['teams'][slot]['eleven'] == hold['live']['teams'][slot]['eleven']
                        assert treatment['live']['teams'][slot]['tactics'] == hold['live']['teams'][slot]['tactics']
                    else:
                        assert treatment['live']['teams'][slot]['posts'] != hold['live']['teams'][slot]['posts']
                pairs.append(dict(managed=managed, controllers=controllers, hold=hold, treatment=treatment))
        assert source == digest(state)
    return pairs


class TestHeadlessSetup(unittest.TestCase):
    def test_retained_fixture_slots_and_effective_setup(self):
        if sys.implementation.name == 'pypy':
            pairs = experiment()
        else:
            from port_test_runtime import call_in_pypy
            pairs = call_in_pypy('test_headless_setup', 'experiment')
        self.assertEqual(len(pairs), 6)
