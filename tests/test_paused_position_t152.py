"""[designed: #763] A player's position at an ordinary pause: the original's R and C, without a substitution due.

[confirmed: opengoal2 98663526, matchday.pas, `select_team_screen` 0791:E44F, `'R', 'C': if tactics_locked = 0`; manage.pas,
`edit_player_position` 1771:4952]
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'tools')]

from original_match import screens as S
from original_match.assets import reference_image
from original_match.image import Image
from original_match.match import Fixture, Match, PLAYER_POSITION
from original_match.port.tables import from_record, load as load_tables, to_record
from port_test_runtime import call_in_pypy
from tests import test_stopped_edit_663
from tests.test_paused_own_t147 import next_pause

CLUB = 7            # [confirmed: F008] the club position in a player's record
MINUTES = 6         # of play compared after the pause


class Guards(unittest.TestCase):
    def match(self, context='pause', allowed=False):
        match = test_stopped_edit_663.StoppedEdit().match(context, allowed)
        match._player = lambda word, offset: 2
        match._available = lambda word: True
        return match

    def test_a_position_is_taken_at_an_ordinary_pause(self):
        match = self.match()
        match.answer(positions={105: 6}, edit_only=True)
        self.assertEqual(match.st['answer']['positions'], {105: 6})
        self.assertIsNone(match.st['waiting'])

    def test_a_wrong_position_player_or_company_does_not_consume_the_pause(self):
        for fields in ({'positions': {105: 14}}, {'positions': {105: -1}}, {'positions': {105: True}}, {'positions': {105: 'club'}},
                       {'positions': {255: 6}}, {'positions': {0: 6}}, {'positions': {'x': 6}}, {'positions': {105: 6, '105': 7}},
                       {'positions': [(105, 6)]}, {'positions': {105: 6}, 'tactics': {1: True}},
                       {'positions': {105: 6}, 'marking': {105: 0}}, {'positions': {105: 6}, 'own_tactics': {105: {2: True}}},
                       {'positions': {105: 6}, 'names': {105: 'A Name'}}, {'positions': {105: 6}, 'substitutions': [(105, 112)]},
                       {'positions': {105: 6}, 'request_substitution': True}, {'positions': {105: 6}, 'quick': True}):
            with self.subTest(fields=fields):
                match = self.match()
                with self.assertRaises(ValueError):
                    match.answer(edit_only=True, **fields)
                self.assertEqual(match.st['waiting'], {'context': 'pause'})
                self.assertIsNone(match.st['answer'])


def drive(image, engine, substitutions, *, edited=True):
    """What the match holds after each change at a pause of the third minute, and the minutes after Play."""
    match = Match(image, Fixture(7, 19, 21), managed=7, seed=257, tail=False, engine=engine, live_players=True,
                  substitution_control=True, substitutions=substitutions)
    before = next_pause(match, start=True)
    assert before.data['substitutions_now'] is False and before.data['substitutions_left'] == substitutions
    managed = match._squad(7)
    outfield = [word for word in managed if word and match._player(word, PLAYER_POSITION) >= 2]
    starter, reserve = outfield[3], next(word for word in outfield if word in managed[11:])
    seen = []
    first = match._player(starter, PLAYER_POSITION)
    for player, code in ((starter, (first + 1) % 14), (starter, (first + 2) % 14), (starter, match._player(starter, CLUB)),
                         (reserve, 9), (starter, (first + 2) % 14)) if edited else ():
        match.answer(edit_only=True, positions={player: code})
        after = next_pause(match)
        assert after.data['edited'] is True and match._player(player, PLAYER_POSITION) == code
        assert (after.minute, after.score) == (before.minute, before.score)
        for field in ('eleven', 'bench', 'substitutions_left', 'substitutions_now', 'request_substitution'):
            assert before.data[field] == after.data[field], field
        seen.append([after.data['player_records'], match.m.read(match.m.DS * 16 + S.MARKING, 80).hex()])
    try:
        match.answer(edit_only=True, substitutions=[(starter, reserve)])
    except ValueError:
        assert match.waiting is not None
    else:
        raise AssertionError('a pair was taken at an ordinary pause')
    match.answer()
    played = []
    for event in match.events():
        if event.kind == 'decision':
            match.answer()
        played.append([event.kind, event.minute, list(event.score), event.data.get('text')])
        if event.kind == 'minute' and event.minute >= before.minute + MINUTES:
            break
    return [seen, played, match.m.rd(0x7B62)]


def port(state, tables, substitutions, edited=True):
    return drive(Image.from_state(state, from_record(tables)), 'port', substitutions, edited=edited)


class ActualPause(unittest.TestCase):
    def test_positions_at_a_pause_and_the_play_after_them_are_the_originals(self):
        image = Image.from_savestate(reference_image())
        tables = load_tables(ROOT / 'static/goal-exe/tables')
        arguments = image.state(tables), to_record(tables)
        for substitutions in (2, 0):        # with some left, and with none
            with self.subTest(substitutions=substitutions):
                original = drive(image, 'original', substitutions)
                played = call_in_pypy('tests.test_paused_position_t152', 'port', (*arguments, substitutions))
                self.assertEqual(played, original)
        untouched = call_in_pypy('tests.test_paused_position_t152', 'port', (*arguments, 0, False))
        self.assertNotEqual(untouched[1:], played[1:], 'the new position changed nothing in the play')


if __name__ == '__main__':
    unittest.main()
