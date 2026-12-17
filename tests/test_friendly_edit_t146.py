"""T146 part B (goal2 #571) and the toggle of part A: the fixture list's edits, the sealed port against the original.

`1771:7BA2` country_fixture_list is called as one far call from a private frame (goal2's `far_menu_call`) on the original under
Unicorn and on the sealed port under PyPy 3.11 (`install_menu_ports`), with one key script served at 214B:08DD and 214B:0723
(experiments/E044-fixture-list-edits/fixture_list.py). The final memories must be equal outside the load module's code, except the
dead stack below the call's SP (T145's class: the frames of the picker, 13 bytes). Each case is a visit of the list: ticks (the
watch mark), cancels, rearranges, the refusals; the expected effect is also derived independently from the named code
(`list_model`). The effect on the next Play: a cancelled managed fixture bounds the call by 0791:BB2F, a rearranged friendly
plays against the new opponent, each by the sealed press and by the original's route under Unicorn.

The original needs unicorn and the published E006-r0001 state (.cache/dl); the port runs in a PyPy 3.11 worker (GOAL2_PORT_PYTHON).
"""
import hashlib
import importlib.util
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
from tests import test_watch_other_match_t146 as W

IMAGE, IMAGE_SHA = W.IMAGE, W.IMAGE_SHA
try:
    import unicorn  # noqa: F401
except ImportError:
    unicorn = None


def _list_module():
    path = ROOT / 'experiments/E044-fixture-list-edits/fixture_list.py'
    name = '_t146_fixture_list'
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


F = _list_module()


# -- the worker side (PyPy 3.11) --------------------------------------------------------------------------------------------
def port_case(state, table_record, country, keys, stubs=True, omit=()):
    """The sealed port's visit of the list: the final memory, the registers, the key sites, the display stubs it ran."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(table_record)
    image = Image.from_state(state, tables)
    return F.run_port(image, country, list(keys), stubs=stubs, omit=tuple(omit))


def press_after(state, table_record, memory, presses=1):
    """The sealed press of Play on `state` with its memory replaced by `memory` (a visit's result): status, the stop's
    fixture, the state it ends in."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(table_record)
    image = Image.from_state(state, tables)
    image.memory[:MEM_SIZE] = memory
    step = R.play_action(image.state(tables), tables, R.DEFAULT_KEYS)
    out = dict(status=step.status, state=step.state, record=[e for e in step.record if e[0] == 'action'])
    if step.status == 'match':
        match = step.match
        out['stop'] = dict(index=match.opts['index'], first=match.opts['first'], second=match.opts['second'],
                           kind=match.opts['kind'], side=match.side)
        out['regs'] = {k: v for k, v in step.record[-1][2].items()}
    return out


def toggle_report(state, table_record, fixtures):
    """toggle_watch on each fixture of the entry state: the new mark and state, or the refusal."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(table_record)
    out = {}
    for n in fixtures:
        try:
            new = F.toggle_watch(state, tables, n)
        except ValueError as error:
            out[n] = dict(refused=str(error))
        else:
            out[n] = dict(mark=W.fixture_bytes(new, tables, n)[:2] and int(W.fixture_bytes(new, tables, n)[:2], 16), state=new)
    return out


def toggle_equivalence(state, table_record, play=False):
    """From the state after press 1: the tick of fixture 2 by the ported list (country 6's list) and by writing the mark byte
    (0xFF -> 0xFE), each pressed on with Y to the Match of the watched computer, which `play` plays to its end (up to the
    next managed match): the two states at that stop."""
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    tables = from_record(table_record)
    state1 = W.after_first_press(state, table_record)
    image = Image.from_state(state1, tables)
    view = F.View(image.memory, image.DS)
    ported = F.run_port(image, 6, F.tick_keys(view, 6, 2))
    ported_image = Image.from_state(state1, tables)
    ported_image.memory[:MEM_SIZE] = ported['memory']
    written = W.edited(state1, tables, {2: {0: W.TICKED}})
    out = {}
    rule = (lambda step: step.match.side is None) if play else (lambda step: False)
    for name, start in (('ported', ported_image.state(tables)), ('written', written)):
        result, state_after, step = W.drive(start, tables, W.KEY_Y, 1, play=rule)
        out[name] = dict(stops=result['presses'][0]['stops'], asked=result['asked'], state=state_after, seeds=W.digest(state_after, tables)['seeds'])
    return out


# -- the model of the list edits, from the named code (an independent check of the reading) ------------------------------
FIRST_CLASS_1 = 1361        # [confirmed: globals.tsv DS:6936 class_first_fixture[1]]


def model_remove(words, number):
    """[confirmed: 1771:78BA] the entry equal to `number` is dropped: the older ones move one word toward the newest end,
    the first word becomes 0."""
    words = list(words)
    if number not in words:
        return words
    at = words.index(number)
    return [0] + words[:at] + words[at + 1:]


def model_append(words, number):
    """[confirmed: 1771:793F] the list moves one word toward the oldest end (the oldest is dropped), the number is the
    newest, and moves toward the older end while it is smaller than the entry before it and both are on one side of 1361."""
    words = list(words[1:]) + [number]
    k = len(words) - 1
    while k > 0 and words[k - 1] > words[k] and (words[k] >= FIRST_CLASS_1) == (words[k - 1] >= FIRST_CLASS_1):
        words[k - 1], words[k] = words[k], words[k - 1]
        k -= 1
    return words


# -- the cases ------------------------------------------------------------------------------------------------------------
def changes(before, after, ds):
    """The fixture records and the lists that differ between two memories (views): {n: (before, after)}, {country: (...)}."""
    vb, va = F.View(before, ds), F.View(after, ds)
    fixtures = {n: (vb.fixture(n).hex(), va.fixture(n).hex()) for n in range(1, 2410) if vb.fixture(n) != va.fixture(n)}
    lists = {c: (vb.list_of(c), va.list_of(c)) for c in range(0, 129) if vb.list_of(c) != va.list_of(c)}
    return fixtures, lists


def run_case(case, data, tables, record, state_for_press1=None):
    """One case on both backends: the original under Unicorn here, the port in the PyPy worker; the comparison."""
    from port_test_runtime import call_in_pypy
    if case.base == 'press1':
        original = F.original_from_state(state_for_press1, tables, data)
        for edit in case.edits:
            edit(original)
    else:
        original = F.original_image(data, case.edits)
    sealed = F.sealed_image(original, tables)
    view = F.View(original.memory, original.DS)
    keys = case.keys(view)
    ran = F.run_original(original, case.country, keys)
    port = call_in_pypy('tests.test_friendly_edit_t146', 'port_case', args=(sealed.state(tables), record, case.country, keys))
    spans, inside = F.compare(ran['memory'], port['memory'], original, tables)
    fixtures, lists = changes(original.memory, ran['memory'], original.DS)
    return dict(case=case, keys=keys, original=ran, port=port, before=bytes(original.memory[:MEM_SIZE]), image=original,
                spans=spans, classes=F.classify(spans, original), fixtures=fixtures, lists=lists,
                regs_equal=ran['regs'] == port['regs'], sites_equal=ran['sites'] == port['sites'])


# what each case leaves: the fixture records that differ (after) and, for the lists, how the model changes them
TICK = {2: 'fe00010006002000'}
EXPECT = {
    'tick-f2-list-of-6': TICK,
    'tick-f2-twice': {},
    'tick-f2-list-of-32': TICK,
    'tick-f100-later-round': {100: 'fe00010003000600'},
    'tick-played-f2': {},
    'tick-cancelled-f2': {2: 'fe00000006002000'},
    'enter-managed-kind2-f5-own-list': {},
    'enter-managed-kind2-f5-other-list': {},
    'enter-managed-friendly-f1-other-list': {},
    'cancel-f1': {1: 'fe0000001b000700'},
    'cancel-f104': {104: 'fe00000007001400'},
    'cancel-f1-and-f104': {1: 'fe0000001b000700', 104: 'fe00000007001400'},
    'cancel-played-friendly': {},
    'rearrange-f1-to-3': {1: 'fe00010003000700'},
    'rearrange-f1-to-old-opponent-27': {},
    'rearrange-f1-to-own-country-7': {1: 'fe0000001b000700'},
    'rearrange-f1-escape-in-picker': {1: 'fe0000001b000700'},
    'rearrange-f104-to-3': {104: 'fe00010007000300'},
    'rearrange-f193-to-3': {193: 'fe00010003000700'},
    'rearrange-f1-to-last-in-picker': {1: 'fe00010076000700'},
    'rearrange-f1-to-first-in-picker': {1: 'fe0000001b000700'},
    'rearrange-f1-to-6-the-other-matchs-country': {1: 'fe00010006000700'},
    'rearrange-f1-world-order-picker': {1: 'fe00010003000700'},
    'rearrange-f1-then-cancel-and-rearrange-again': {1: 'fe00010004000700'},
    'rearrange-refused-opponent-list-full-of-pending': {1: 'fe0000001b000700'},
    'rearrange-refused-oldest-entry-pending': {1: 'fe0000001b000700'},
    'rearrange-not-refused-oldest-entry-played': {1: 'fe00010003000700'},
    'rearrange-full-list-oldest-played-drops-it': {1: 'fe00010003000700'},
    'rearrange-c29-record0-byte-0xFE-refuses': {1: 'fe0000001b000700'},
    'rearrange-c29-record0-byte-0xFD-passes': {1: 'fe00010003000700'},
    'p1-cancel-played-f1': {},
    'p1-cancel-f104': {104: 'fe00000007001400'},
    'p1-rearrange-f104-to-3': {104: 'fe00010007000300'},
    'p1-tick-f2-list-of-6': TICK,
}
# the lists a rearrange moves a fixture between: number, from the old opponent's list to the new one's
MOVES = {
    'rearrange-f1-to-3': (1, 27, 3),
    'rearrange-f104-to-3': (104, 20, 3),
    'rearrange-f193-to-3': (193, 2, 3),
    'rearrange-f1-to-last-in-picker': (1, 27, 0x76),
    'rearrange-f1-to-6-the-other-matchs-country': (1, 27, 6),
    'rearrange-f1-world-order-picker': (1, 27, 3),
    'rearrange-f1-then-cancel-and-rearrange-again': (1, 27, 4),
    'rearrange-not-refused-oldest-entry-played': (1, 27, 3),
    'rearrange-full-list-oldest-played-drops-it': (1, 27, 3),
    'rearrange-c29-record0-byte-0xFD-passes': (1, 27, 3),
    'p1-rearrange-f104-to-3': (104, 20, 3),
}


class Matrix(unittest.TestCase):
    """Every case on both backends (the original needs unicorn; the port runs in PyPy)."""

    @classmethod
    def setUpClass(cls):
        if unicorn is None:
            raise AssertionError("T146's oracle needs unicorn (pip install -r runtime/emul/requirements.txt)")
        cls.data = reference_image(ROOT / '.cache' / 'dl')
        if hashlib.sha256(cls.data).hexdigest() != IMAGE_SHA:
            raise AssertionError(f'{IMAGE} is not the published E006-r0001 state')
        cls.tables = load_tables(ROOT / 'static/goal-exe/tables')
        cls.record = to_record(cls.tables)
        cls.results = {}
        cls._state1 = None

    @classmethod
    def state1(cls):
        """The state after press 1 (fixture 1's managed match played), made once by the sealed route in the PyPy worker."""
        if cls._state1 is None:
            from port_test_runtime import call_in_pypy
            state, _ = W.entry_state()
            cls._state1 = call_in_pypy('tests.test_watch_other_match_t146', 'after_first_press', args=(state, cls.record))
        return cls._state1

    @classmethod
    def result(cls, name):
        if name not in cls.results:
            case = [c for c in F.cases() + F.cases_after_press1() if c.name == name][0]
            cls.results[name] = run_case(case, cls.data, cls.tables, cls.record, cls.state1() if case.base == 'press1' else None)
        return cls.results[name]

    def all_cases(self):
        return F.cases() + F.cases_after_press1()

    def test_there_is_an_expectation_for_every_case(self):
        self.assertEqual(sorted(c.name for c in self.all_cases()), sorted(EXPECT))

    def test_every_case_leaves_the_same_memory_on_both_backends(self):
        """All guest memory outside the load module's code, and the registers and key sites, equal; the dead stack below the
        entry SP is the only class that may differ (the picker's 13 bytes), and no byte is unclassified."""
        for case in self.all_cases():
            with self.subTest(case=case.name):
                r = self.result(case.name)
                self.assertEqual(r['classes']['unclassified'], [], r['classes'])
                self.assertIn(r['classes']['dead_stack_bytes'], (0, 13))
                self.assertEqual(r['classes']['dead_stack_bytes'] == 13, 'rearrange' in case.name)
                self.assertTrue(r['regs_equal'])
                self.assertTrue(r['sites_equal'])
                self.assertEqual(sorted(r['port']['stubs']), [] if 'rearrange' not in case.name else ['1771:0AF8', '1771:1527'])
                before, after = F.View(r['before'], r['image'].DS), F.View(r['original']['memory'], r['image'].DS)
                self.assertEqual([before.ds16(a) for a in (0x7B62, 0x8336)], [after.ds16(a) for a in (0x7B62, 0x8336)],
                                 'a visit of the list draws no random number')

    def test_the_effects_are_the_derived_ones(self):
        """Fixture records and lists: exactly the expected ones changed, the lists as the named code's model moves them."""
        for case in self.all_cases():
            with self.subTest(case=case.name):
                r = self.result(case.name)
                self.assertEqual({n: after for n, (before, after) in r['fixtures'].items()}, EXPECT[case.name])
                moved = MOVES.get(case.name)
                self.assertEqual(sorted(r['lists']), sorted({moved[1], moved[2]} if moved else ()))
                if moved:
                    number, old, new = moved
                    before = F.View(r['before'], r['image'].DS)
                    self.assertEqual(r['lists'][old][1], model_remove(before.list_of(old), number))
                    self.assertEqual(r['lists'][new][1], model_append(before.list_of(new), number))

    def test_cancel_changes_the_kind_and_nothing_else_a_rearrange_the_kind_the_side_and_the_lists(self):
        r = self.result('cancel-f1')
        self.assertEqual(r['fixtures'], {1: ('fe0001001b000700', 'fe0000001b000700')})
        self.assertEqual(r['lists'], {})
        r = self.result('rearrange-f104-to-3')            # the managed side first: the second is replaced
        self.assertEqual(r['fixtures'], {104: ('fe00010007001400', 'fe00010007000300')})
        r = self.result('rearrange-f193-to-3')            # the managed side second: the first is replaced
        self.assertEqual(r['fixtures'], {193: ('fe00010002000700', 'fe00010003000700')})

    def test_a_refused_rearrange_leaves_the_friendly_cancelled_and_every_list_alone(self):
        for name in ('rearrange-refused-opponent-list-full-of-pending', 'rearrange-refused-oldest-entry-pending',
                     'rearrange-c29-record0-byte-0xFE-refuses', 'rearrange-f1-to-own-country-7', 'rearrange-f1-escape-in-picker'):
            with self.subTest(case=name):
                r = self.result(name)
                self.assertEqual(r['fixtures'], {1: ('fe0001001b000700', 'fe0000001b000700')})
                self.assertEqual(r['lists'], {})

    def test_the_c29_refusal_byte_is_read_at_the_wrapped_offset_and_is_zero_in_the_reference_state(self):
        """[measured] A list whose first word is zero is tested at ES:[off - 8 mod 64K] of the fixtures' segment (not the
        bytes before fixture 1); a byte of 0xFE refuses, 0xFD does not; the byte is 0 in the published state."""
        r = self.result('rearrange-c29-record0-byte-0xFE-refuses')
        view = F.View(r['before'], r['image'].DS)
        at = view.refusal_byte_at(0)
        self.assertEqual(at, view.far(FIXTURES_PTR) - 8 + 0x10000)
        self.assertEqual(r['before'][at], 0xFE)
        plain = F.View(Image.from_savestate(self.data).memory, r['image'].DS)
        self.assertEqual(plain.memory[at], 0)
        self.assertTrue(all(plain.memory[i] == 0 for i in range(plain.far(0xA93F) + 0x1E0, 0x88510)), 'the free heap is zero')

    def test_toggle_watch_is_the_tick_of_the_original_and_refuses_what_the_list_refuses(self):
        """The helper's state is the original's memory after the same visit; a played fixture, a managed one, one that is not in
        a list, and a fixture number out of range are refused and write nothing."""
        from port_test_runtime import call_in_pypy
        state, _ = W.entry_state()
        got = call_in_pypy('tests.test_friendly_edit_t146', 'toggle_report', args=(state, self.record, (2, 100, 1, 5, 99999)))
        r = self.result('tick-f2-list-of-6')
        ticked = Image.from_state(got[2]['state'], self.tables)
        spans, _ = F.compare(r['original']['memory'], ticked.memory[:MEM_SIZE], r['image'], self.tables)
        self.assertEqual(spans, [])
        self.assertEqual(got[2]['mark'], 0xFE)
        self.assertEqual(got[100]['mark'], 0xFE)
        for n in (1, 5, 99999):
            self.assertIn('refused', got[n], got[n])
        self.assertIn('managed side', got[1]['refused'])

    def test_the_comparison_is_not_vacuous(self):
        """Controls: the port's visit with a routine of the rearrange left out, and with other keys, differs from the original's."""
        from port_test_runtime import call_in_pypy
        r = self.result('rearrange-f1-to-3')
        original = r['image']
        sealed = F.sealed_image(original, self.tables)
        for omit, what in (('1771:793F', 'the append to the new opponent'), ('1771:78BA', 'the removal from the old one')):
            with self.subTest(omitted=what):
                port = call_in_pypy('tests.test_friendly_edit_t146', 'port_case',
                                    args=(sealed.state(self.tables), self.record, 7, r['keys'], True, (omit,)))
                spans, _ = F.compare(r['original']['memory'], port['memory'], original, self.tables)
                self.assertTrue(F.classify(spans, original)['unclassified_count'] > 0)
        other = F.rearrange_keys(F.View(original.memory, original.DS), 7, 1, 4)
        port = call_in_pypy('tests.test_friendly_edit_t146', 'port_case', args=(sealed.state(self.tables), self.record, 7, other))
        spans, _ = F.compare(r['original']['memory'], port['memory'], original, self.tables)
        self.assertTrue(F.classify(spans, original)['unclassified_count'] > 0)


class ToggleEquivalence(unittest.TestCase):
    """Writing the mark byte (0xFF -> 0xFE) is the player's tick: the press that follows stops at the same Match in a state
    that differs from the one after the ported list's tick only in the dead stack the list's frames left below SP."""

    def test_the_two_ticks_stop_at_the_same_match_in_states_equal_but_for_the_dead_stack(self):
        from port_test_runtime import call_in_pypy
        if unicorn is None:
            self.skipTest('classification needs only the tables, but the module is the oracle suite')
        state, tables = W.entry_state()
        got = call_in_pypy('tests.test_friendly_edit_t146', 'toggle_equivalence', args=(state, to_record(tables)))
        ported, written = got['ported'], got['written']
        self.assertEqual(ported['stops'], written['stops'])
        self.assertEqual([(s['fixture'], s['side']) for s in ported['stops']], [(2, None)])
        self.assertEqual(ported['asked'], written['asked'])
        a, b = Image.from_state(ported['state'], tables), Image.from_state(written['state'], tables)
        spans, _ = F.compare(a.memory[:MEM_SIZE], b.memory[:MEM_SIZE], a, tables)
        classes = F.classify(spans, a)
        self.assertEqual(classes['unclassified'], [])
        self.assertGreater(classes['dead_stack_bytes'], 0)        # the control: the ported visit did leave frames there
        self.assertEqual(ported['seeds'], written['seeds'])


class Effects(unittest.TestCase):
    """The next press of Play on the changed state: the sealed press against the original's route under Unicorn."""

    @classmethod
    def setUpClass(cls):
        Matrix.setUpClass.__func__(Matrix)
        cls.data, cls.tables, cls.record = Matrix.data, Matrix.tables, Matrix.record

    def original_press(self, original_image, memory, stop):
        image = Image.from_savestate(self.data)
        image.memory[:MEM_SIZE] = memory
        route = R.Route(image, entry='play_action', match_entry=True)
        if stop:
            from tests.test_play_action_sealed import _stop_at_the_match, _Stopped
            _stop_at_the_match(route)
            try:
                route.call()
            except _Stopped:
                pass
        else:
            route.call()
        return route

    def compare_press(self, name, stops):
        r = Matrix.result(name)
        original = r['image']
        sealed_state = F.sealed_image(original, self.tables).state(self.tables)
        from port_test_runtime import call_in_pypy
        sealed = call_in_pypy('tests.test_friendly_edit_t146', 'press_after',
                              args=(sealed_state, self.record, r['port']['memory']))
        route = self.original_press(original, r['original']['memory'], stops)
        decisions = [e for e in route.record if e[0] == 'action']
        self.assertEqual(sealed['record'], decisions)
        if stops:
            stop = [e for e in route.record if e[0] == 'stop'][-1]
            self.assertEqual(sealed['status'], 'match')
            self.assertEqual({k.lower(): v for k, v in sealed['regs'].items() if k.lower() != 'eip'}, dict(stop[2]))
        # the whole memory after the press, the dead slot of the entry word aside, as test_play_action_sealed compares it
        from tests.test_play_action_sealed import RETURN_WORD, DEAD
        image = Image.__new__(Image)
        image.header, image.load, image.DS = route.header, route.m.load, route.m.DS
        image.memory = bytearray(route.m.read(0, MEM_SIZE) + route.tail)
        if not stops:
            slot = (route.m.load + R.SS_PARAGRAPH) * 16 + DEAD
            image.memory[slot:slot + 2] = RETURN_WORD
        image.tables = self.tables
        theirs = Image.from_state(image.state(self.tables), self.tables)
        ours = Image.from_state(sealed['state'], self.tables)
        spans, _ = F.compare(theirs.memory[:MEM_SIZE], ours.memory[:MEM_SIZE], theirs, self.tables)
        classes = F.classify(spans, theirs)
        self.assertEqual(classes['unclassified'], [])
        return sealed, route, classes

    def test_a_cancelled_managed_fixture_bounds_the_press_with_the_unplayed_preparation(self):
        """Fixture 1 cancelled (kind 0): 0791:BB2F prepares it (RNG drawn, first byte 0), no Match is made and the press ends
        after it, as the original's route does: its record holds draws of the main seed and no match."""
        r = Matrix.result('cancel-f1')
        sealed, route, classes = self.compare_press('cancel-f1', stops=False)
        self.assertEqual(sealed['status'], 'complete')
        self.assertIn(('action', 'play_round'), sealed['record'])
        self.assertEqual(route.matches, [])
        self.assertTrue([e for e in route.record if e[0] == 'rng'], 'BB2F draws')
        after = Image.from_state(sealed['state'], self.tables)
        view = F.View(after.memory, after.DS)
        self.assertEqual(view.fixture(1)[0], 0)
        self.assertEqual(view.fixture(1)[2], 0)
        before = F.View(r['original']['memory'], after.DS)
        self.assertNotEqual(view.ds16(0x7B62), before.ds16(0x7B62))

    def test_a_rearranged_friendly_plays_as_a_friendly_against_the_new_opponent(self):
        sealed, route, classes = self.compare_press('rearrange-f1-to-3', stops=True)
        self.assertEqual(sealed['stop'], dict(index=1, first=3, second=7, kind=1, side=1))


if __name__ == '__main__':
    unittest.main()
