"""T146 part A (goal2 #570): watching another country's match through the sealed route.

The player's tick on the fixture list (the original's `1771:7BA2`, Enter on a pending fixture with no managed side: the
first byte 0xFF "auto result" becomes 0xFE "to be watched", F030) and the route's own question (`0791:E80D` ask_watch_match,
reached through the gate `000E:6C21` from `000E:6CA7` at 6D79-6DAC) are the original's whole mechanism. The sealed route plays
a computer-against-computer match when the route's key policy answers Y at `214B:157C<0791:E86E`: the pending Match then has
`side is None` (no managed side), asks for no decision, and `resume_round` goes on. Nothing here is new in the engine: the tests
pin what a caller (goal2's season session) may rely on. Every run is on the sealed route under PyPy 3.11 from the published
E006-r0001 manager-menu state (the same state tests/test_play_action_sealed.py uses).

The worker functions (`headline`, `variants`, ...) are module level so that `call_in_pypy` and the experiment's records
(experiments/E044-fixture-list-edits/watch.py) run the same code.
"""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'runtime'), str(ROOT / 'tools')]
from original_match import route as R
from original_match.assets import reference_image
from original_match.image import Image, FIXTURES_PTR, GAME_PTR
from original_match.machine import MEM_SIZE
from original_match.port.tables import load as load_tables, to_record, from_record

IMAGE = ROOT / '.cache' / 'dl' / 'e0afff6751747233-e006-1000-r0001.sav'
IMAGE_SHA = 'e0afff6751747233f6ab8b9ba73dab0790b7509f15257ed7ae24f528b935657d'
WATCH_ASK = R.MENU_SITE + '<0791:E86E'          # [confirmed: F030 section 3] ask_watch_match's key read through 214B:1560
KEY_Y, KEY_N = ord('y'), ord('n')
TICKED, UNTICKED = 0xFE, 0xFF                   # [confirmed: F030, 1771:7DF6-7E08] to be watched; auto result
KEYS = 0xA976                                   # [confirmed: 214B:08DD] the key and the last key
SEEDS = (0x7B62, 0x8336)                        # [confirmed: F004, F006] the main and the speaker seeds


def entry_state():
    """The published E006-r0001 manager-menu state as goal2's state, and the tables it was made against."""
    data = reference_image(ROOT / '.cache' / 'dl')
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA:
        raise AssertionError(f'{IMAGE} is not the published E006-r0001 state')
    tables = load_tables(ROOT / 'static/goal-exe/tables')
    return Image.from_savestate(data).state(tables), tables


# -- worker side (PyPy) ------------------------------------------------------------------------------------------------
def fixture_bytes(state, tables, n):
    image = Image.from_state(state, tables)
    at = image.far(FIXTURES_PTR) + 8 * n - 8
    return bytes(image.memory[at:at + 8]).hex()


def edited(state, tables, edits):
    """The state with the fixture records' bytes edited, as the player's tick edits them: {fixture n: {offset: value}}."""
    image = Image.from_state(state, tables)
    base = image.far(FIXTURES_PTR)
    for n, fields in edits.items():
        for offset, value in fields.items():
            image.memory[base + 8 * n - 8 + offset] = value
    return image.state(tables)


def digest(state, tables):
    """The whole guest memory's hash and the two seeds of a state."""
    image = Image.from_state(state, tables)
    memory = bytes(image.memory[:MEM_SIZE])
    quiet = bytearray(memory)
    quiet[image.DS * 16 + KEYS:image.DS * 16 + KEYS + 2] = bytes(2)         # the key echo DS:A976/A977 (08DD)
    return dict(memory=hashlib.sha256(memory).hexdigest(), seeds=[image.rd(a) for a in SEEDS],
                memory_without_key_echo=hashlib.sha256(bytes(quiet)).hexdigest())


def drive(state, tables, answers, presses, tracked=(), play=lambda step: True):
    """`presses` presses of the manager menu's Play (route.play_action), the watch question answered from `answers` (a key, or
    a list of keys one per question; a question past the list takes the last), every match played to its end and resumed.
    `play(step)` False stops at that match, unplayed. Returns (the record, the last state)."""
    asked = []
    queue = list(answers) if isinstance(answers, (list, tuple)) else [answers]

    def answer(route, site):
        game = route.m.far(GAME_PTR)
        cursor = route.m.word_at(game + 0x26)
        asked.append(dict(site=site, fixture=cursor, record=route.m.read(route.m.far(FIXTURES_PTR) + 8 * cursor - 8, 8).hex()))
        return queue.pop(0) if len(queue) > 1 else queue[0]
    policy = dict(R.DEFAULT_KEYS)
    policy[WATCH_ASK] = answer
    keys = R.Keys(policy)
    out = dict(presses=[])
    for number in range(presses):
        step = R.play_action(state, tables, keys)
        record = dict(press=number + 1, status=[step.status], stops=[], asked_before=len(asked))
        while step.status == 'match':
            match = step.match
            stop = dict(fixture=match.opts['index'], kind=match.opts['kind'], first=match.opts['first'], second=match.opts['second'],
                        side=match.side, managed=match.opts.get('managed'))
            record['stops'].append(stop)
            if not play(step):
                stop['played'] = False
                out['presses'].append(record)
                out['asked'] = asked
                return out, step.state, step
            events = decisions = 0
            for event in match.events():
                events += 1
                if event.kind == 'decision':
                    decisions += 1
                    match.answer()
            stop.update(played=True, events=events, decisions=decisions, over=match.over)
            step = R.resume_round(step.continuation, match)
            record['status'].append(step.status)
        record['asked_after'] = len(asked)
        out['presses'].append(record)
        state = step.state
    out['asked'] = asked
    out['final'] = dict(digest(state, tables), fixtures={n: fixture_bytes(state, tables, n) for n in tracked})
    return out, state, None


def headline(state, record, ticks, answers, presses=2, tracked=(2,)):
    """Mark the fixtures `ticks` (a list of fixture numbers) to be watched and play `presses` presses: the probe of #570."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(record)
    marked = edited(state, tables, {n: {0: TICKED} for n in ticks})
    result, _, _ = drive(marked, tables, answers, presses, tracked)
    result['ticks'] = list(ticks)
    result['before'] = {n: fixture_bytes(marked, tables, n) for n in tracked}
    return result


def after_first_press(state, record):
    """The state after press 1 (the managed match of fixture 1 played), the cheap start of every variant."""
    tables = from_record(record)
    _, state1, _ = drive(state, tables, KEY_N, 1)
    return state1


def variant(state1, record, edits, answers, play='none', presses=1, tracked=(2,)):
    """From the state after press 1, edit fixture records and press Play. `play`: 'none' stops at the first Match, unplayed
    (a second, not a minute); 'cvc' plays the matches with no managed side and stops at the first managed one."""
    tables = from_record(record)
    marked = edited(state1, tables, edits)
    rule = (lambda step: False) if play == 'none' else (lambda step: step.match.side is None)
    result, state, stopped = drive(marked, tables, answers, presses, tracked, play=rule)
    result['edits'] = {str(n): {str(o): v for o, v in f.items()} for n, f in edits.items()}
    result['before'] = {n: fixture_bytes(marked, tables, n) for n in tracked}
    result['after'] = {n: fixture_bytes(state, tables, n) for n in tracked}
    result['digest'] = digest(state, tables)
    return result


def asked_for(result, fixture):
    return len([a for a in result['asked'] if a['fixture'] == fixture])


def ask_table(state1, record, kinds, answer=KEY_N):
    """How often the route asks the watch question about fixture 2, for each kind and first byte, with every answer N."""
    out = {}
    for kind in kinds:
        for byte in (TICKED, UNTICKED):
            result = variant(state1, record, {2: {0: byte, 2: kind}}, answer)
            out[f'{kind}/{byte:#04x}'] = dict(asked=asked_for(result, 2), first_stop=result['presses'][0]['stops'][:1],
                                              after=result['after'][2])
    return out


def variants_all(state, record):
    """Every cheap variant, from the state after press 1, in one worker: the ask table, the answers (Y, y, Enter, Esc), a
    ticked managed fixture, a ticked fixture of the unplayed class (kind 0), a ticked fixture a round later."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(record)
    state1 = after_first_press(state, record)
    out = dict(start=digest(state1, tables))
    out['ask_table'] = ask_table(state1, record, (1, 2, 8, 200, 201, 203, 101, 103))
    out['answers'] = {name: variant(state1, record, {2: {0: TICKED}}, key) for name, key in
                      (('y', KEY_Y), ('Y', ord('Y')), ('n', KEY_N), ('enter', 13), ('esc', 27))}
    out['unticked'] = variant(state1, record, {2: {0: UNTICKED}}, KEY_Y)
    out['managed_ticked'] = variant(state1, record, {5: {0: TICKED}}, KEY_Y, tracked=(5,))
    out['managed_unticked'] = variant(state1, record, {5: {0: UNTICKED}}, KEY_Y, tracked=(5,))
    out['unplayed_ticked'] = variant(state1, record, {2: {0: TICKED, 2: 0}}, KEY_Y)
    out['unplayed_unticked'] = variant(state1, record, {2: {0: UNTICKED, 2: 0}}, KEY_Y)
    out['later_round_ticked'] = variant(state1, record, {7: {0: TICKED}}, KEY_Y, tracked=(7,))
    return out


def check_watched(result):
    """The contract of a Y answer to a ticked fixture 2 over two presses from the reference state: press 1 ends at the managed
    match of fixture 1 (side 1) with no question; press 2 asks once, about fixture 2, stops at its Match with no managed
    side and no decision, plays it to its end, resumes, stops at the managed match of fixture 5 (side 0) and completes."""
    first, second = result['presses']
    assert first['status'] == ['match', 'complete'], first
    assert [(s['fixture'], s['side'], s['decisions'] > 0) for s in first['stops']] == [(1, 1, True)], first
    assert first['asked_after'] == 0, 'a question before the ticked fixture'
    assert [(a['fixture'], a['site']) for a in result['asked']] == [(2, WATCH_ASK)], result['asked']
    assert result['asked'][0]['record'] == 'fe00010006002000', 'the question is about the ticked record'
    assert second['status'] == ['match', 'match', 'complete'], second
    cvc, managed = second['stops']
    assert (cvc['fixture'], cvc['side'], cvc['decisions'], cvc['over']) == (2, None, 0, True), cvc
    assert cvc['events'] > 0
    assert (managed['fixture'], managed['side'], managed['over']) == (5, 0, True), managed
    assert int(result['final']['fixtures'][2][:2], 16) < 0xFE, 'played'


# [measured: E044 out/T146/watch-y1-r0001.json, watch-y2-r0001.json, watch-n-r0001.json] the two seeds and the whole memory's hash
Y_FINAL = dict(memory='1f0afbdb4633c9d07af00aa227007d9874206e9dd618c89633ce632f4d22a1aa', seeds=[9809, 19670], fixture2='0102010106002000')


N_FINAL = dict(memory='d4cdb17f244055e604b1c4b0d70fecd171ea31f27d96b6d134c0f2fe7b2565c1', seeds=[9809, 61501], fixture2='0300010006002000')


class Headline(unittest.TestCase):
    """Part A: the sealed route plays another country's match when the key policy answers Y to its own watch question."""

    @classmethod
    def setUpClass(cls):
        from port_test_runtime import call_in_pypy
        cls.state, cls.tables = entry_state()
        cls.record = to_record(cls.tables)
        cls.call = staticmethod(lambda *a, **k: call_in_pypy('tests.test_watch_other_match_t146', *a, **k))
        cls.y1 = cls.call('headline', args=(cls.state, cls.record, [2], KEY_Y))
        cls.y2 = cls.call('headline', args=(cls.state, cls.record, [2], KEY_Y))
        cls.n = cls.call('headline', args=(cls.state, cls.record, [2], KEY_N))

    def test_a_ticked_fixture_is_asked_once_and_watched_with_no_managed_side(self):
        check_watched(self.y1)
        self.assertEqual({k: v for k, v in self.y1['final'].items() if k != 'memory_without_key_echo'},
                         dict(memory=Y_FINAL['memory'], seeds=Y_FINAL['seeds'], fixtures={2: Y_FINAL['fixture2']}))

    def test_two_runs_with_the_same_answers_end_in_the_same_state_and_seeds(self):
        self.assertEqual(self.y1['final'], self.y2['final'])
        self.assertEqual(self.y1['presses'], self.y2['presses'])
        check_watched(self.y2)

    def test_the_no_run_asks_once_too_and_goes_another_way(self):
        """N: the same question, no Match for fixture 2 (it is simulated), a different state and a different main seed."""
        self.assertEqual([a['fixture'] for a in self.n['asked']], [2])
        self.assertEqual([s['fixture'] for s in self.n['presses'][1]['stops']], [5])
        self.assertEqual(self.n['final']['memory'], N_FINAL['memory'])
        self.assertEqual(self.n['final']['fixtures'][2], N_FINAL['fixture2'])
        self.assertNotEqual(self.n['final']['memory'], self.y1['final']['memory'])
        self.assertEqual(self.n['final']['seeds'], N_FINAL['seeds'])       # the speaker's word differs; the main seed is the last match's
        self.assertNotEqual(self.n['final']['seeds'], self.y1['final']['seeds'])
        n2, y2 = self.n['final']['fixtures'][2], self.y1['final']['fixtures'][2]
        self.assertEqual((n2[4:6], n2[8:]), (y2[4:6], y2[8:]), 'the kind and the sides stay')
        self.assertNotEqual(self.n['final']['fixtures'][2], self.y1['final']['fixtures'][2])

    def test_the_contract_check_is_not_vacuous(self):
        """The same check fails on the N run (no Match for fixture 2) and on the Y run with its question removed."""
        with self.assertRaises(AssertionError):
            check_watched(self.n)
        with self.assertRaises(AssertionError):
            check_watched(dict(self.y1, asked=[]))


class Variants(unittest.TestCase):
    """What the route asks, and what the answers do, from the state after press 1 (cheap: no match is played)."""

    @classmethod
    def setUpClass(cls):
        from port_test_runtime import call_in_pypy
        state, tables = entry_state()
        cls.v = call_in_pypy('tests.test_watch_other_match_t146', 'variants_all', args=(state, to_record(tables)))

    def test_the_question_is_asked_by_the_mark_and_by_the_kind(self):
        """[confirmed: F030 section 3] A ticked (0xFE) fixture of a kind outside the set is asked once, an unticked (0xFF) one
        never; a kind of {8, 200, 201, 203} (and 101, 103 when the second country's continent has a manager) is asked once
        whatever the mark and, ticked, a second time after N."""
        table = self.v['ask_table']
        for kind in (1, 2):
            self.assertEqual((table[f'{kind}/0xfe']['asked'], table[f'{kind}/0xff']['asked']), (1, 0), kind)
        for kind in (8, 200, 201, 203, 101, 103):
            self.assertEqual((table[f'{kind}/0xfe']['asked'], table[f'{kind}/0xff']['asked']), (2, 1), kind)

    def test_y_and_enter_watch_n_and_esc_do_not(self):
        """y and Y: the pending Match is the computer's (side None); Enter takes the previous answer (DS:0ABE, 1 in this state:
        yes); n and Esc simulate it, leaving the managed match of fixture 5 as the first stop."""
        answers = self.v['answers']
        quiet = 'memory_without_key_echo'          # the answers' keys differ in DS:A976/7 and nowhere else
        for name in ('y', 'Y', 'enter'):
            self.assertEqual([(s['fixture'], s['side']) for s in answers[name]['presses'][0]['stops']], [(2, None)], name)
            self.assertEqual(answers[name]['digest'][quiet], answers['y']['digest'][quiet], name)
            self.assertEqual(answers[name]['digest']['seeds'], answers['y']['digest']['seeds'], name)
        for name in ('n', 'esc'):
            self.assertEqual([(s['fixture'], s['side']) for s in answers[name]['presses'][0]['stops']], [(5, 0)], name)
            self.assertEqual(answers[name]['digest'][quiet], answers['n']['digest'][quiet], name)
        self.assertNotEqual(answers['y']['digest'][quiet], answers['n']['digest'][quiet])
        self.assertNotEqual(answers['y']['digest']['memory'], answers['Y']['digest']['memory'], 'the control: the key echo differs')

    def test_an_unticked_fixture_is_not_asked_and_has_no_match_of_its_own(self):
        """The falsifier of the tick: the same Y policy on fixture 2 at 0xFF is never consulted and the press stops at the managed match."""
        unticked = self.v['unticked']
        self.assertEqual(unticked['asked'], [])
        self.assertEqual([(s['fixture'], s['side']) for s in unticked['presses'][0]['stops']], [(5, 0)])
        self.assertNotEqual(unticked['digest']['memory_without_key_echo'], self.v['answers']['y']['digest']['memory_without_key_echo'])

    def test_a_managed_fixture_is_never_asked_and_an_unticked_one_is_simulated_not_played(self):
        """A managed fixture is 0xFE from the start and is played watched with no question; a managed fixture at 0xFF (which
        the list never makes) is auto-resulted: no managed match, the press goes on to the next ticked or asked fixture."""
        ticked = self.v['managed_ticked']
        self.assertEqual(ticked['asked'], [])
        self.assertEqual([(s['fixture'], s['side']) for s in ticked['presses'][0]['stops']], [(5, 0)])
        unticked = self.v['managed_unticked']
        self.assertNotIn(5, [s['fixture'] for s in unticked['presses'][0]['stops']])
        self.assertEqual(unticked['after'][5][:2], '02')           # the record holds a result now

    def test_a_ticked_fixture_of_the_unplayed_class_is_asked_and_prepared_not_played(self):
        """Kind 0 (cancelled), ticked: the question, then 0791:BB2F on Y: no Match, the first byte 0; unticked: not asked."""
        ticked = self.v['unplayed_ticked']
        self.assertEqual([a['fixture'] for a in ticked['asked']], [2])
        self.assertEqual([(s['fixture'], s['side']) for s in ticked['presses'][0]['stops']], [(5, 0)])
        self.assertEqual(ticked['after'][2], '0000000006002000')
        self.assertEqual(self.v['unplayed_unticked']['asked'], [])

    def test_a_tick_on_a_later_round_waits_for_its_round(self):
        later = self.v['later_round_ticked']
        self.assertEqual(later['asked'], [])
        self.assertEqual(later['after'][7], 'fe0001001f000300')


class Contract(unittest.TestCase):
    """Cheap checks, in CPython: the fixtures the tests tick are what the state holds, the policy's site is the route's."""

    @classmethod
    def setUpClass(cls):
        cls.state, cls.tables = entry_state()

    def test_the_reference_round_has_managed_and_unmanaged_fixtures(self):
        got = {n: fixture_bytes(self.state, self.tables, n) for n in (1, 2, 5)}
        self.assertEqual(got, {1: 'fe0001001b000700', 2: 'ff00010006002000', 5: 'fe01020007000500'})

    def test_the_watch_question_is_a_site_of_the_route_and_declined_by_default(self):
        self.assertIn(WATCH_ASK, R.READS)
        self.assertEqual(R.DEFAULT_KEYS[WATCH_ASK], R.KEY_N)


if __name__ == '__main__':
    unittest.main()
