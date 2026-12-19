"""[designed: #754] Verified ordinary-pause player edits on the retained Match interface."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'tools')]

from original_match import screens as S
from original_match.assets import reference_image
from original_match.image import Image
from original_match.match import Fixture, Match, PLAYER_POSITION, PLAYER_STATUS
from original_match.port.tables import from_record, load as load_tables, to_record
from port_test_runtime import call_in_pypy
from tests import test_stopped_edit_663


class PausedGuards(unittest.TestCase):
    def test_zero_without_protection_requires_a_key(self):
        plan = S.MenuPlan(0, marking={105: 0})
        plan.require_protected_mark = True
        self.assertEqual(plan.own_key(5, 0, 0, 0, True), S.ENTER)
        plan.observe_mark_state(0x40)
        self.assertEqual(plan.own_key(5, 0, 0, 0, True), S.ESC)

    def test_player_tactic_can_be_submitted_at_an_ordinary_pause(self):
        match = test_stopped_edit_663.StoppedEdit().match('pause', False)
        match.answer(own_tactics={105: {2: True}}, edit_only=True)
        self.assertEqual(match.st['answer']['own'], {105: {2: True}})
        self.assertIsNone(match.st['waiting'])

    def test_bad_player_and_swap_do_not_consume_the_pause(self):
        for fields in ({'own_tactics': {255: {2: True}}}, {'own_tactics': {105: {2: 'yes'}}},
                       {'marking': {105: 255}}, {'substitutions': [(105, 112)]},
                       {'own_tactics': {105: {2: True}}, 'request_substitution': True}):
            with self.subTest(fields=fields):
                match = test_stopped_edit_663.StoppedEdit().match('pause', False)
                match._player = lambda word, offset: 2
                match._available = lambda word: True
                match.m.rd = lambda address, *args: int(address == 0x0C1E)
                with self.assertRaises(ValueError):
                    match.answer(edit_only=True, **fields)
                self.assertEqual(match.st['waiting'], {'context': 'pause'})
                self.assertIsNone(match.st['answer'])


def next_pause(match, *, start=False):
    for event in match.events():
        if start and event.kind == 'minute' and event.minute >= 3:
            match.pause()
            start = False
        if event.kind == 'decision':
            if event.data['context'] != 'pause':
                raise AssertionError(f'expected ordinary pause, got {event.data["context"]}')
            return event
        if not start and match.st.get('menu_context') == 'pause':
            assert event.kind not in ('minute', 'tick'), event.kind
    raise AssertionError('the match ended without a pause')


def play_paused_edit(state, tables):
    return drive_paused_edit(Image.from_state(state, from_record(tables)), 'port')


def drive_paused_edit(image, engine):
    match = Match(image, Fixture(7, 19, 21), managed=7, seed=257, tail=False, engine=engine,
                  live_players=True, substitution_control=True)
    before = next_pause(match, start=True)
    assert before.data['substitutions_now'] is False
    match.answer(edit_only=True, request_substitution=True)
    before = next_pause(match)
    assert before.data['request_substitution'] is True
    managed = match._squad(7)
    players = [word for word in managed if word and match._available(word)
               and match._player(word, PLAYER_POSITION) >= 2]
    player = players[0]
    opponent = next(word for word in match._squad(19)[1:11] if word and match._available(word))
    bench_player = next(word for word in players if word in managed[11:])
    accepted = []
    assert not match._player(player, PLAYER_STATUS) & 0x40
    for change in ({'own_tactics': {player: {2: True}}}, {'own_tactics': {player: {2: None}}},
                   {'marking': {player: 0}}, {'marking': {player: opponent}},
                   {'marking': {player: 0}}, {'marking': {bench_player: opponent}}):
        match.answer(edit_only=True, **change)
        after = next_pause(match)
        assert after.data['edited'] is True
        assert (after.minute, after.score) == (before.minute, before.score)
        for field in ('eleven', 'bench', 'substitutions_left', 'substitutions_now', 'request_substitution'):
            assert before.data[field] == after.data[field], field
        changed = bench_player if change == {'marking': {bench_player: opponent}} else player
        status = match._player(changed, PLAYER_STATUS)
        own = next(bytes.fromhex(raw)[15] for word, raw in after.data['player_records'] if word == changed)
        target = match.m.rd(S.MARKING + 40 * match.side + 2 * managed.index(changed))
        if 'own_tactics' in change:
            wanted = change['own_tactics'][player][2]
            actual = bool(own & 2) if own & (1 << 5) else None
            assert actual is wanted
        else:
            assert status & 0x40
            assert target == change['marking'][changed]
        accepted.append((after.minute, tuple(after.score), own, status, target))
    match.answer(edit_only=True, request_substitution=False)
    assert next_pause(match).data['request_substitution'] is False
    match.answer()
    assert next(event for event in match.events() if event.kind in ('minute', 'decision')).kind == 'minute'
    return accepted


class ActualPause(unittest.TestCase):
    def test_paused_player_tactics_and_marking_match_the_original(self):
        image = Image.from_savestate(reference_image())
        tables = load_tables(ROOT / 'static/goal-exe/tables')
        original = drive_paused_edit(image, 'original')
        port = call_in_pypy('tests.test_paused_own_t147', 'play_paused_edit',
                            (image.state(tables), to_record(tables)))
        self.assertEqual(port, original)
