"""[designed: T148, goal2 #1177] `Match.quick()`: the original's R in play, without a decision and without a managed side.

[confirmed: seg_0791_08.c] 0791:9372 match_key_poll passes R to 0791:92FC switch_to_quick_result; neither looks at a
managed side.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'tools')]

from original_match import screens as S
from original_match.assets import reference_image
from original_match.image import Image
from original_match.match import Fixture, Match, MatchError
from port_test_runtime import call_in_pypy
from tests.test_port_replay import ReplayMatch

QUICK_FLAG = 0x9A3E            # [confirmed: 92FC] set when R is taken
FIRST, SECOND, MANAGED = 12, 19, 7


def play(image, engine, *, press_at=20, managed=MANAGED, first=FIRST, reload=False):
    """One match with R pressed at the first event of minute `press_at` (None: never)."""
    match = Match(image, Fixture(first, SECOND, 21), managed=managed, seed=257, tail=False, engine=engine,
                  record_draws=True)
    events, pressed, stream = [], False, match.events()
    while (event := next(stream, None)) is not None:
        events.append((event.kind, event.minute, tuple(event.score), repr(event.data)))
        if press_at is not None and not pressed and event.kind == 'minute' and event.minute >= press_at:
            match.quick()
            pressed = True
            if reload:                                 # R is asked and not yet read: the save replays it
                match = Match.load(match.save())
                assert match.st['poll_keys'] == [S.KEY_R]
                stream = match.events()
    result = {k: v for k, v in match.result().items() if k != 'ports'}     # which ports ran, not the match
    return {'side': match.side, 'events': events, 'flag': match.m.rd(QUICK_FLAG, 1), 'result': result,
            'memory': hashlib.sha256(match.memory_component()).hexdigest()}


CASES = {'computer': {}, 'reloaded': {'reload': True}, 'managed': {'first': MANAGED}}


def play_port(image, names):
    """In one PyPy process, on the whole image, so that every byte of memory is compared."""
    return {name: play(image, 'port', **CASES[name]) for name in names}


class Guards(unittest.TestCase):
    def match(self, **state):
        match = ReplayMatch()
        match.side = None                              # neither side is managed
        match.st.update(state)
        return match

    def test_r_is_queued_once_without_a_managed_side(self):
        match = self.match()
        with self.assertRaisesRegex(MatchError, 'neither side is managed'):
            match.pause()
        match.quick()
        match.quick()
        self.assertEqual(match.st['poll_keys'], [S.KEY_R])

    def test_refusals_queue_nothing(self):
        for state, why in (({'waiting': {'context': 'pause'}}, 'a decision is waiting'), ({'over': True}, 'match is over'),
                           ({'full_time': True}, 'match is over'), ({'stage': 'shootout'}, 'shoot-out')):
            with self.subTest(state=state):
                match = self.match(**state)
                with self.assertRaisesRegex(MatchError, why):
                    match.quick()
                self.assertEqual(match.st['poll_keys'], [])


class ActualMatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = Image.from_savestate(reference_image())
        cls.original = play(cls.image, 'original')
        cls.port = call_in_pypy('tests.test_quick_key_t148', 'play_port', (cls.image, tuple(CASES)))

    def test_a_computer_match_goes_quick_as_the_original(self):
        original, port = self.original, self.port['computer']
        for field in original:                         # every event, draw and byte of memory
            self.assertEqual(port[field], original[field], field)
        self.assertIsNone(original['side'])
        self.assertNotIn('decision', {e[0] for e in original['events']})
        self.assertEqual(original['flag'], 1)

    def test_r_changes_only_what_follows_it(self):
        quick, watched = self.original, play(self.image, 'original', press_at=None)
        self.assertEqual((quick['flag'], watched['flag']), (1, 0))
        cut = next(n for n, e in enumerate(quick['events']) if e[0] == 'minute' and e[1] >= 20) + 1
        self.assertEqual(watched['events'][:cut], quick['events'][:cut])
        self.assertLess(quick['result']['draws'], watched['result']['draws'])

    def test_a_save_after_r_replays_it(self):
        self.assertEqual(self.port['reloaded'], self.port['computer'])

    def test_a_managed_side_may_press_r_in_play_too(self):
        original = play(self.image, 'original', **CASES['managed'])
        for field in original:
            self.assertEqual(self.port['managed'][field], original[field], field)
        self.assertEqual((original['side'], original['flag']), (0, 1))


if __name__ == '__main__':
    unittest.main()
