"""T145: F2 (rename a player) at the held team menus of a running Match, through the original's own keys.

The reference is T341's route (goal2 native_player_name.py, read only): the original's 1771:4859 `edit_player_name` on a
private PortMachine copy of the state, the typed characters and Enter supplied at the editor's key site 214B:112B.
Original bytes stay private; the entry state comes from the published E040-r0004 state (tests/test_route_sealed.py).
"""
import hashlib
import json
import sys
import unittest
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT / 'tools')]
from original_match import screens as S
from original_match.match import Match, Fixture, MatchError, NAME_CONTEXTS, SITE_NAME_KEY, KP_NAME
from original_match.image import Image
from original_match.machine import MEM_SIZE, REGS
from original_match.port.tables import from_record, to_record
from tests.test_route_sealed import _fixtures
from tests import test_stopped_edit_663 as stopped
from port_test_runtime import call_in_pypy

INITIALS, SURNAMES, FLAG = 0x9B70, 0x9B6C, 0x0C1A       # [confirmed: 1771:4859] DS far pointers and the flag byte
# [confirmed: T341 measurements/T341/f2-measured.txt, goal2] what the original's editor leaves of these texts typed over
# 'P Schmeichel', as (initial, surname); reproduced below by running the same routine, not asserted from there
TEXTS = ('q jones', 'X Zorro', 'Pele', 'ab cd', 'z-y', 'XAbcdefghijk', 'Z', 'X ZORRO', 'A B C D', '1 23')


# -- the reference: T341's private run of the original's own routine ---------------------------------------------------
class RefKeys:
    """[confirmed: 214B:112B] The keyboard of the original's editor: the typed characters, then Enter (T341's _Keys)."""

    def __init__(self, machine, text):
        self.machine, self.queue, self.read = machine, [ord(c) for c in text] + [13], 0

    def keypressed(self, site):
        return bool(self.queue)

    def key(self, site):
        if site != SITE_NAME_KEY or not self.queue:
            raise RuntimeError('the original name editor asked for an unexpected key at ' + site)
        key = self.queue.pop(0)
        self.read += 1
        self.machine.wr(0xA976, key | (key << 8))
        self.machine.set_reg('ax', (self.machine.reg('ax') & 0xFF00) | key)
        return key


def _upper(char):
    return chr(ord(char) - 32) if 'a' <= char <= 'z' else char          # [confirmed: 23E4:19B2 on ASCII]


def predict_regions(before, text):
    """[derived: T341, goal2 native_player_name.editor_text and renamed, measured on this routine: measurements/T341/f2-measured.txt]
    The (initial, surname record, flag) 1771:4859 leaves after `text` is typed over the name `before` holds: the editor's temporary
    capitalises the first character and each after a space; unchanged stores nothing; else the first character is the initial and
    the rest, without one following space, the surname (first character capitalised, at most 10, a Pascal string stored over
    the old record, whose tail stays); an empty rest leaves the surname."""
    initial, record, flag = before
    old = chr(initial[0]) + ' ' + record[1:1 + record[0]].decode('cp437')
    typed, previous = [], ' '
    for char in text:
        typed.append(_upper(char) if previous == ' ' else char)
        previous = char
    typed = ''.join(typed)
    if typed == old[:S.NAME_MAX]:
        return before
    rest = typed[2:] if typed[1:2] == ' ' else typed[1:]
    if not rest:
        return (typed[0].encode('cp437'), record, b'\x01')
    surname = (_upper(rest[0]) + rest[1:])[:S.NAME_SURNAME].encode('cp437')
    return (typed[0].encode('cp437'), bytes([len(surname)]) + surname + record[1 + len(surname):], b'\x01')


def reference_full(state, tables, player, text):
    """T341's whole script on a manager-menu state (the squad screen's PREPARE and EXIT around the editor), and the editor alone
    on the same state: the three regions each way, and the managed country PREPARE was given."""
    image = Image.from_state(state, from_record(tables))
    country, = image.managed_countries()
    full = reference_run(state, tables, player, text, preparation=country)[0]
    alone = reference_run(state, tables, player, text)[0]
    return dict(country=country, full=full, alone=alone, before=region_bytes(image_machine(image), player))


def image_machine(image):
    from original_match.port.engine import PortMachine
    return PortMachine(bytearray(image.memory), image.load)


def far_menu_call(machine, target, args, return_to):
    """[derived: T183a, as goal2 native_squad_menu.far_menu_call] A private far-call frame outside any retained Match."""
    ss, sp = machine.seg(0x3052), 0x3000
    stop = machine.far_call(target, args, return_to, ss, sp)
    machine.set_reg('bp', 0x3456)
    machine.run(stop, fresh=True)
    if machine.frames or machine.pc() != stop or machine.reg('sp') != sp + 4 + 2 * len(args):
        raise RuntimeError(f'{target} did not return with its original ABI')


def install_menu_ports(machine, keys):
    """The ports of every module without the declared stubs (goal2 native_squad_menu.install_menu_ports)."""
    from original_match import port
    specs = []
    for registry, variant in port.load(['all']):
        real = port.Registry(registry.name, registry.doc)
        for entry in registry.entries.values():
            if entry.stub is None:
                real._add(entry)
        specs.append((real, variant))
    return port.install(machine, specs, keys=keys)


def region_bytes(machine, player):
    """The three regions a rename may change: (initial, the 11-byte surname record, DS:0C1A)."""
    return (bytes(machine.read(machine.far(INITIALS) + player, 1)),
            bytes(machine.read(machine.far(SURNAMES) + 11 * player, 11)),
            bytes(machine.read(machine.DS * 16 + FLAG, 1)))


def region_ranges(machine, player):
    ds = machine.DS * 16
    return sorted([(machine.far(INITIALS) + player, machine.far(INITIALS) + player + 1),
                   (machine.far(SURNAMES) + 11 * player, machine.far(SURNAMES) + 11 * player + 11),
                   (ds + FLAG, ds + FLAG + 1)])


def diff_spans(before, after, gap=8):
    """Changed byte runs of two equal-length memories as [start, end] (inclusive), runs closer than `gap` joined."""
    spans = []
    for i in (i for i in range(len(before)) if before[i] != after[i]):
        if spans and i - spans[-1][1] <= gap:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    return spans


def _outside(spans, ranges):
    """The changed bytes of `spans`' memory not inside `ranges` (half-open) is computed by the caller on bytes; here the
    spans clipped to what lies outside every range."""
    out = []
    for a, b in spans:
        cur = a
        for s, e in sorted(ranges):
            if e <= cur or s > b:
                continue
            if s > cur:
                out.append([cur, s - 1])
            cur = max(cur, e)
        if cur <= b:
            out.append([cur, b])
    return out


def reference_run(state, tables, player, text, preparation=None):
    """T341's script on a private copy of the state: the original's edit_player_name on a PortMachine, the typed text and
    Enter at the editor's key site. preparation: the squad screen's PREPARE (1771:52CC) and EXIT (1771:5532) around it, for a
    manager-menu state (country given), as T341 does; None for a match-entry state, where the editor alone is called.
    Returns the three regions after and the memory (before, after)."""
    from original_match.port.engine import PortMachine
    image = Image.from_state(state, from_record(tables))
    before = bytes(image.memory[:MEM_SIZE])
    machine = PortMachine(bytearray(image.memory), image.load)
    keys = RefKeys(machine, text)
    install_menu_ports(machine, keys)
    machine.wr(0xC20, 0, 1)
    if preparation is not None:
        far_menu_call(machine, '1771:52CC', (preparation,), '0791:E491')
    far_menu_call(machine, '1771:4859', (player, 8, 2), '0791:E700')
    if preparation is not None:
        far_menu_call(machine, '1771:5532', (), '0791:E7E7')
    if keys.queue or keys.read != len(text) + 1:
        raise RuntimeError('the original name editor did not take the typed name')
    return region_bytes(machine, player), before, machine.read(0, MEM_SIZE)


# -- the match side ------------------------------------------------------------------------------------------------
def entry_match(state, tables, fixture, context, **opts):
    m = Match.from_route_entry(Image.from_state(state, from_record(tables)), Fixture(**fixture), context)
    m.configure_route_entry(pre_match_edits=True, record_draws=True, substitutions=2, **opts)
    return m


def next_decision(m, events=None):
    for ev in m.events():
        if events is not None:
            events.append(asdict(ev))
        if ev.kind == 'decision':
            return ev.data
    raise AssertionError('no decision')


def prematch_visit(state, tables, fixture, context, answers, text_player=None):
    """A fresh Match at its pre_match decision, then each answer (edit_only) in turn: the memory at the decision before,
    after each answer, and the regions of `text_player` after."""
    m = entry_match(state, tables, fixture, context)
    events = []
    d = next_decision(m, events)
    memories = [m.m.read(0, MEM_SIZE)]
    out = dict(decision=d, regions=[], keys=[], events=events, memory=memories)
    previous = m._key_for

    def key(site):
        v = previous(site)
        if v is not None:
            out['keys'].append([site, v])
        return v
    m._key_for = key
    for answer in answers:
        answer = answer(d) if callable(answer) else answer
        m.answer(edit_only=True, **answer)
        d = next_decision(m, events)
        memories.append(m.m.read(0, MEM_SIZE))
        if text_player is not None:
            out['regions'].append(region_bytes(m.m, text_player(d) if callable(text_player) else text_player))
    out['final_decision'] = d
    out['ranges'] = None
    out['m'] = None
    return out


# -- the synthetic coordinator: validation, contexts, recording, the plans' keys (no original bytes) -----------------------
class Synthetic(unittest.TestCase):
    def match(self, context='half_time', allowed=True, configured=True):
        m = stopped.StoppedEdit().match(context, allowed)
        m.opts['pre_match_edits'] = configured
        m._pool = lambda: list(range(301, 381))
        m.actions = []
        m._replay_action = lambda *args: m.actions.append(deepcopy(args))
        return m

    def test_every_named_context_takes_a_rename_and_records_it_for_replay(self):
        for context in NAME_CONTEXTS:
            with self.subTest(context=context):
                m = self.match(context, allowed=False)
                m.answer(edit_only=True, names={105: 'q jones', '106': 'Pele'})
                self.assertEqual(m.st['answer']['names'], {105: 'q jones', 106: 'Pele'})
                self.assertTrue(m.st['answer']['edit_only'])
                self.assertEqual(m.actions[0][1]['names'], {105: 'q jones', 106: 'Pele'})
                self.assertEqual(m.st['decisions'][-1]['answer']['names'], [(105, 'q jones'), (106, 'Pele')])
                self.assertIsNone(m.st['waiting'])
        # the recorded action replays as a keyword call: string keys (JSON) are the same words
        m = self.match()
        m.answer(**json_roundtrip({'edit_only': True, 'names': {105: 'q jones'}}))
        self.assertEqual(m.st['answer']['names'], {105: 'q jones'})

    def test_other_contexts_and_plain_play_refuse_and_name_the_context(self):
        for context in ('set_piece', 'shootout_order', 'post_match', 'substitution_opportunity', 'other:0791:1234'):
            m = self.match(context)
            m.opts['substitution_control'] = True
            m.st['waiting'] = dict(context=context, available=[105, 106])
            before = deepcopy(m.st)
            with self.subTest(context=context), self.assertRaises(ValueError) as caught:
                m.answer(edit_only=True, names={105: 'x'})
            self.assertEqual(m.st, before)
            self.assertEqual(m.actions, [])
            if context in ('set_piece', 'shootout_order', 'other:0791:1234'):
                self.assertIn(context, str(caught.exception))
        for context in NAME_CONTEXTS:
            m = self.match(context)
            before = deepcopy(m.st)
            with self.subTest(plain=context), self.assertRaisesRegex(ValueError, 'edit_only'):
                m.answer(names={105: 'x'})
            self.assertEqual(m.st, before)
        m = self.match('pre_match', configured=False)
        before = deepcopy(m.st)
        with self.assertRaisesRegex(ValueError, 'pre_match only when configured'):
            m.answer(edit_only=True, names={105: 'x'})
        self.assertEqual(m.st, before)

    def test_bad_names_raise_before_the_decision_is_consumed(self):
        pre = self.match('pre_match')
        bad = [{999: 'x'}, {0: 'x'}, {201: 'x'}, {105: ''}, {105: 'x' * 13}, {105: 'é'}, {105: 'a\x7f'}, {105: 'a\x1f'},
               {105: ' x'}, {105: 'ab\tc'}, {105: None}, {105: 5}, {105: b'x'}, {True: 'x'}, {105.0: 'x'}, {'abc': 'x'},
               {105: 'ok', 999: 'x'}, {105: 'ok', '105': 'dup'}, ['x'], 'x', {105: 'ok', 106: ''}]
        for names in bad:
            for m in (self.match(), pre):
                before = deepcopy(m.st)
                with self.subTest(names=names, context=m.st['waiting']['context']), self.assertRaises(ValueError):
                    m.answer(edit_only=True, names=names)
                self.assertEqual(m.st, before)
                self.assertEqual(m.actions, [])
        # the made pool is a pre_match domain only
        m = self.match()
        with self.assertRaises(ValueError):
            m.answer(edit_only=True, names={301: 'x'})
        pre.answer(edit_only=True, names={301: 'x'})
        self.assertEqual(pre.st['answer']['names'], {301: 'x'})

    def test_twelve_characters_is_the_editors_limit(self):
        m = self.match()
        m.answer(edit_only=True, names={105: 'abcdefghijkl'})
        self.assertEqual(m.st['answer']['names'], {105: 'abcdefghijkl'})
        m = self.match()
        with self.assertRaises(ValueError):
            m.answer(edit_only=True, names={105: 'abcdefghijklm'})

    def test_a_rename_never_widens_the_other_inputs(self):
        # no substitutions: the legal bench still needs its budget; a rename does not stand in for it
        for context, changes in (('half_time', dict(substitutions=[(105, 112)])), ('half_time', dict(positions={105: 2})),
                                 ('substitution', dict(marking={105: 201})), ('pause', dict(positions={105: 2})),
                                 ('pause', dict(substitutions=[(105, 112)])), ('extra_time', dict(own_tactics={105: {1: True}}))):
            m = self.match(context, allowed=False)
            before = deepcopy(m.st)
            with self.subTest(context=context, changes=changes), self.assertRaises(ValueError):
                m.answer(edit_only=True, names={105: 'x'}, **changes)
            self.assertEqual(m.st, before)
        for context in ('pause', 'extra_time'):
            m = self.match(context, allowed=False)
            m.answer(edit_only=True, names={105: 'x'}, tactics={1: True})
            self.assertEqual(m.st['answer']['tactics'], {1: True})
        m = self.match('half_time', allowed=True)
        m.answer(edit_only=True, names={105: 'x'}, substitutions=[(105, 112)], positions={106: 3})
        self.assertEqual(m.st['answer']['substitutions'], [[105, 112]])
        self.assertEqual(m.st['answer']['names'], {105: 'x'})
        for other in (dict(quick=True), dict(speed=1), dict(shootout_order=[1]), dict(taker=105)):
            m = self.match()
            with self.assertRaises(ValueError):
                m.answer(edit_only=True, names={105: 'x'}, **other)
            self.assertIsNotNone(m.st['waiting'])

    def test_a_rename_alone_opens_the_menu_at_a_substitution_notice(self):
        m = self.match('substitution')
        m.st['notice'] = None
        m.st['pending_subs'] = []
        m.st['prompt'] = None
        m.answer(edit_only=True, names={105: 'x'})
        m._extras = lambda answer: None
        m.m = SimpleNamespace(stack_word=lambda i: 0, rd=lambda *a: 1)
        m._decide = lambda *a, **k: self.fail('answered already')
        m._on_notice(False)
        self.assertEqual(m.st['prompt'], {'kind': 'notice', 'key': S.ENTER})
        self.assertEqual(m.st['notice']['names'], {105: 'x'})
        plan = m._new_plan(m.st['notice'])
        self.assertEqual(plan.jobs, [('name', 105, 'x')])
        self.assertEqual(plan.steps, ['select', 'play'])

    def test_both_plans_get_the_names(self):
        for context in (None, 'pre_match'):
            m = self.match()
            plan = m._new_plan({'names': {105: 'x'}, 'edit_only': True}, context)
            self.assertEqual(plan.jobs, [('name', 105, 'x')])
            self.assertEqual(type(plan).__name__, 'PreMatchPlan' if context else 'MenuPlan')

    def test_save_codec_restores_the_decision_pairs(self):
        decisions = [{'answer': {'names': [[105, 'x']], 'positions': [[1, 2]]}}]
        Match._restore_decision_pairs(decisions)
        self.assertEqual(decisions[0]['answer']['names'], [(105, 'x')])


def json_roundtrip(value):
    return json.loads(json.dumps(value))


class PlanKeys(unittest.TestCase):
    """The key plans (no machine): F2 at the highlighted player, the editor's keys, and the witnesses of its visit."""

    def state(self, **kw):
        base = dict(cursor=1, squad=list(range(101, 121)), pool=list(range(301, 381)), pool_scroll=2, pool_cursor=2,
                    allowed=1, request=0, subs_left=5, position=lambda p: 3, club_position=lambda p: 3,
                    own_set=lambda p: 0)
        return {**base, **kw}

    def visit(self, plan, s, player, text):
        """One F2 visit: the plan presses F2, the original enters 1771:4859, the editor reads the keys, E44F returns."""
        key = plan.select_key(s)
        self.assertEqual(key, S.KEY_F2)
        plan.observe_name_entry(player, 8, 2, S.KEY_F2)
        keys = []
        while plan.name_keys:
            keys.append(plan.name_key())
        plan.observe_name_return(player)
        self.assertEqual(keys, [ord(c) for c in text] + [S.ENTER])

    def test_menu_plan_moves_the_cursor_presses_f2_and_serves_the_editor(self):
        plan = S.MenuPlan(0, names={105: 'q jones'})
        self.assertEqual(plan.steps, ['select', 'play'])
        s = self.state(cursor=1)
        s['squad'] = list(range(101, 121))
        self.assertEqual(plan.select_key(s), S.DOWN)
        s['cursor'] = 5
        self.assertEqual(plan.select_key(s), S.KEY_F2)
        plan = S.MenuPlan(0, names={105: 'q jones'})
        s['cursor'] = 5
        self.visit(plan, s, 105, 'q jones')
        self.assertEqual(plan.select_key(s), S.ESC)
        self.assertEqual(plan.done, [('name', 105, 'q jones')])

    def test_the_visit_needs_the_originals_own_witnesses(self):
        s = self.state(cursor=5)
        plan = S.MenuPlan(0, names={105: 'x'})
        plan.select_key(s)
        with self.assertRaises(S.ScreenError):             # F2 pressed, no entry of the original's routine seen
            plan.select_key(s)
        for entry in ((106, 8, 2, S.KEY_F2), (105, 7, 2, S.KEY_F2), (105, 8, 3, S.KEY_F2), (105, 8, 2, S.KEY_R)):
            plan = S.MenuPlan(0, names={105: 'x'})
            plan.select_key(s)
            with self.subTest(entry=entry), self.assertRaises(S.ScreenError):
                plan.observe_name_entry(*entry)
        plan = S.MenuPlan(0, names={105: 'x'})
        plan.select_key(s)
        plan.observe_name_entry(105, 8, 2, S.KEY_F2)
        with self.assertRaises(S.ScreenError):             # returned with Enter unread
            plan.observe_name_return(105)
        plan.name_key()
        plan.name_key()
        with self.assertRaises(S.ScreenError):
            plan.observe_name_return(106)
        plan.observe_name_return(105)
        with self.assertRaises(S.ScreenError):
            plan.name_key()                                # the editor asked for more than was typed
        with self.assertRaises(S.ScreenError):
            S.MenuPlan(0, names={105: 'x'}).name_key()

    def test_a_rename_is_the_last_job_of_the_visit(self):
        plan = S.MenuPlan(0, subs=[(101, 112)], positions={103: 5}, own={104: {1: True}}, names={102: 'a', 110: 'b'})
        self.assertEqual([job[0] for job in plan.jobs], ['sub', 'position', 'own', 'name', 'name'])
        from original_match.route_team import PreMatchPlan
        plan = PreMatchPlan(0, subs=[(101, 112)], positions={103: 5}, own={104: {1: True}}, names={102: 'a'})
        self.assertEqual([job[0] for job in plan.jobs], ['sub', 'position', 'own', 'name'])
        plan = PreMatchPlan(0, names={102: 'a'}, positions={103: 5})
        self.assertEqual([job[0] for job in plan.jobs], ['position', 'name'])

    def test_pre_match_plan_reaches_a_pool_player_in_his_pane(self):
        from original_match.route_team import PreMatchPlan
        plan = PreMatchPlan(0, names={305: 'pool guy'})
        s = self.state(cursor=1, pool_scroll=2, pool_cursor=2)
        self.assertEqual(plan.select_key(s), S.LEFT)                    # to the pool pane
        self.assertEqual(plan.select_key(s), S.DOWN)                    # list index 4 = scroll + cursor - 2
        s.update(pool_scroll=2, pool_cursor=2 + 5)
        self.assertEqual(plan.select_key(s), S.UP)
        s.update(pool_cursor=4)                                          # scroll 2 + cursor 4 = index 4 + 2
        self.visit(plan, s, 305, 'pool guy')
        self.assertEqual(plan.select_key(s), S.LEFT)                    # back to the squad pane before Esc
        self.assertEqual(plan.select_key(s), S.ESC)
        plan = PreMatchPlan(0, names={105: 'x'})
        s.update(cursor=5)
        self.visit(plan, s, 105, 'x')

    def test_pre_match_plan_refuses_a_player_who_left(self):
        from original_match.route_team import PreMatchPlan
        plan = PreMatchPlan(0, names={999: 'x'})
        with self.assertRaises(MatchError):
            plan.select_key(self.state())

    def test_the_kits_key_services_answer_for_the_editor(self):
        m = stopped.StoppedEdit().match()
        m._menu = S.MenuPlan(0, names={105: 'ab'})
        m._menu.begin_name(m._menu.jobs[0])
        self.assertTrue(m._key_waiting(KP_NAME))
        self.assertEqual([m._key_for(SITE_NAME_KEY) for _ in range(3)], [97, 98, S.ENTER])
        self.assertFalse(m._key_waiting(KP_NAME))
        m._menu = None
        self.assertFalse(m._key_waiting(KP_NAME))
        m._fail = lambda message: (_ for _ in ()).throw(RuntimeError(message))
        with self.assertRaises(RuntimeError):
            m._key_for(SITE_NAME_KEY)


# -- the real engine: the sealed port on PyPy, the original under Unicorn as its oracle --------------------------------
from original_match.image import N_PLAYERS


def name_arrays(machine):
    """The initials and the surname records of every player word."""
    return (bytes(machine.read(machine.far(INITIALS), N_PLAYERS)),
            bytes(machine.read(machine.far(SURNAMES), 11 * N_PLAYERS)))


def pick(d, domain):
    return {'xi': d['eleven'][0], 'bench': d['bench'][0], 'pool': d['pool'][0], 'keeper_bench': d['bench'][-1]}[domain]


def drive_prematch(m, domain, text, replay=False, play_on=True):
    """At the pre_match decision rename one player by F2 (answer names=, edit_only), then play to the first minute. The
    result holds what the original did, in plain values equal across the two backends."""
    events, keys = [], []
    previous = m._key_for

    def key(site):
        v = previous(site)
        if v is not None:
            keys.append([site, v])
        return v
    m._key_for = key
    d = next_decision(m, events)
    word = pick(d, domain)
    before = name_arrays(m.m)
    old = m._text()[0](word)
    regions_before = region_bytes(m.m, word)
    at = len(events)
    m.answer(edit_only=True, names={word: text})
    d2 = next_decision(m, events)
    after = name_arrays(m.m)
    out = dict(domain=domain, text=text, word=word, old=old, new=m._text()[0](word), regions=region_bytes(m.m, word),
               regions_before=regions_before,
               edit_events=events[at:], keys=keys, decision_lists=[[d[k] for k in ('eleven', 'bench', 'pool')],
                                                                 [d2[k] for k in ('eleven', 'bench', 'pool')]],
               left=d2['substitutions_left'] == d['substitutions_left'], edited=d2.get('edited'))
    # nobody else's name moved: every other word's initial and surname record are what they were
    mask = {word}
    out['others_equal'] = all(before[0][w] == after[0][w] and before[1][11 * w:11 * w + 11] == after[1][11 * w:11 * w + 11]
                              for w in range(N_PLAYERS) if w not in mask)
    out['mem_after_edit'] = m.m.read(0, MEM_SIZE) if False else None
    if replay:
        loaded = Match.load(m.save())
        out['replay'] = (loaded.m.read(0, MEM_SIZE) == m.m.read(0, MEM_SIZE)
                         and all(loaded.m.reg(r) == m.m.reg(r) for r in REGS)
                         and region_bytes(loaded.m, word) == out['regions'])
    if play_on:
        at = len(events)
        m.answer()
        for ev in m.events():
            events.append(asdict(ev))
            if ev.kind == 'decision':
                raise AssertionError('unexpected decision before the first minute')
            if ev.kind == 'minute':
                break
        out['first_minute_events'] = events[at:]
        out['draws'] = [list(x) for x in m.st['draws']]
        out['seed'] = m.m.rd(0x7B62)
        out['regions_after_play'] = region_bytes(m.m, word)
    return out


def candidate(state, tables, fixture, context, domain, text, replay=True):
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    return drive_prematch(entry_match(state, tables, fixture, context), domain, text, replay)


def native_match(image, fixture, context):
    m = Match(image, Fixture(**fixture), engine='original', tail=False, record_draws=True, substitutions=2)
    assert m.m.read(0, MEM_SIZE) == bytes(image.memory[:MEM_SIZE])
    for r, v in context.items():
        m.m.set_reg(r, v)
    m.opts['pre_match_edits'] = True      # reference key-policy declaration only (as T134)
    return m


def reference(state, tables, fixture, context, word, text):
    regions, before, after = reference_run(state, tables, word, text)
    return regions


# one match through every decision that opens the team menu: kind 8 (a decider) and seed 5 make a level game after 90 minutes
LONG = dict(first=7, second=27, index=3, kind=8)
LONG_SEED = 5
# (context, minute or None, player slot in the eleven, typed text) in the order the match reaches them
RENAMES = (('pre_match', 0, 0, 'q jones'), ('half_time', 46, 1, 'ab cd'), ('pause', None, 2, 'Pele'),
           ('substitution', None, 3, 'z-y'), ('extra_time', 89, 4, 'X Zorro'), ('extra_time', 105, 5, 'x Yy'))


def drive_contexts(m, rename=True, pause_at=56, replay=()):
    """One match, the decisions answered as a manager would: a rename (edit_only, names=) at each team menu RENAMES lists
    (when rename), a substitution requested at the pause so that the original offers one, plain play-on elsewhere. Returns
    the events, the names the original holds for the renamed players at the end, the per-visit regions and the draws."""
    events, visits, wanted, replays = [], [], {}, []
    state = dict(paused=False, requested=False, extra=0, opp=0)
    jobs = list(RENAMES)

    def visit(context, d):
        job = next(j for j in jobs if j[0] == context)
        jobs.remove(job)
        word = d['eleven'][job[2]]
        wanted[word] = job[3]
        if rename:
            at = len(events)
            before = region_bytes(m.m, word)
            m.answer(edit_only=True, names={word: job[3]})
            d2 = next_decision(m, events)
            assert d2['context'] == context and d2.get('edited') is True, (context, d2['context'])
            visits.append(dict(context=context, minute=m.minute, word=word, text=job[3], before=before,
                               regions=region_bytes(m.m, word), name=m._text()[0](word),
                               ticks=[e['kind'] for e in events[at:] if e['kind'] in ('tick', 'minute')]))
            if context in replay:
                # the saved match replays its recorded actions (the names with them) to the same memory and registers
                loaded = Match.load(m.save())
                replays.append((context, loaded.m.read(0, MEM_SIZE) == m.m.read(0, MEM_SIZE)
                                and all(loaded.m.reg(r) == m.m.reg(r) for r in REGS)
                                and region_bytes(loaded.m, word) == visits[-1]['regions']
                                and loaded._text()[0](word) == visits[-1]['name']))
            return d2
        return d
    gen = m.events()
    for ev in gen:
        events.append(asdict(ev))
        if ev.kind == 'minute' and ev.minute >= pause_at and not state['paused']:
            state['paused'] = True
            m.pause()
        if ev.kind != 'decision':
            continue
        d = ev.data
        context = d['context']
        if context == 'pause':
            if not d.get('edited'):
                d = visit('pause', d)
            if not state['requested']:
                state['requested'] = True
                m.answer(request_substitution=True, edit_only=True)
        elif context == 'substitution_opportunity':
            m.answer(opportunity='accept' if state['opp'] == 0 else 'dismiss')
            state['opp'] += 1
        elif context == 'substitution':
            if not d.get('edited') and any(j[0] == 'substitution' for j in jobs):
                visit('substitution', d)
        elif context in ('pre_match', 'half_time', 'extra_time'):
            if not d.get('edited') and any(j[0] == context for j in jobs if context != 'extra_time' or j[1] == m.minute):
                visit(context, d)
    return dict(events=events, visits=visits, wanted=wanted, replays=replays, score=list(m.score),
                final={w: m._text()[0](w) for w in wanted}, regions={w: region_bytes(m.m, w) for w in wanted},
                draws=[list(x) for x in m.st['draws']], seed=m.m.rd(0x7B62), contexts=[(e['data']['context'], e['minute'])
                for e in events if e['kind'] == 'decision'])


def long_match(image, engine, **extra):
    m = Match(image, Fixture(**LONG), engine=engine, tail=False, record_draws=True, substitutions=2, seed=LONG_SEED,
              substitution_control=True, **extra)
    m.opts['pre_match_edits'] = True      # reference key-policy declaration only (as T134)
    return m


def candidate_contexts(state, tables, context, rename=True, replay=()):
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    image = Image.from_state(state, from_record(tables))
    m = long_match(image, 'port')
    for r, v in context.items():
        m.m.set_reg(r, v)
    return drive_contexts(m, rename, replay=replay)


def snapshot(m):
    return (m.m.read(0, MEM_SIZE), {r: m.m.reg(r) for r in REGS}, deepcopy(m.opts), deepcopy(m.st), deepcopy(m._queue),
            deepcopy(m.inputs), deepcopy(getattr(m, '_replay_actions', None)), getattr(m, '_replay_events', None),
            deepcopy(m._frame_state()))


def guards(state, tables, fixture, context):
    """Every refusal leaves the waiting decision, the memory, the replay record and the seeds as they were."""
    assert sys.implementation.name == 'pypy'
    m = entry_match(state, tables, fixture, context)
    d = next_decision(m)
    xi, bench, pool = d['eleven'], d['bench'], d['pool']
    foreign = m._squad(m.opts['second'])[0]
    bad = [{xi[0]: ''}, {xi[0]: 'x' * 13}, {xi[0]: 'café'}, {xi[0]: 'a\x7f'}, {xi[0]: 'a\x1f'}, {xi[0]: ' x'},
           {foreign: 'x'}, {65535: 'x'}, {0: 'x'}, {3060 + 10: 'x'}, {xi[0]: 'ok', foreign: 'x'}, {xi[0]: 'ok', pool[0]: ''},
           {xi[0]: 'ok', '%d' % xi[0]: 'again'}, {xi[0]: 7}, {xi[0]: None}, [xi[0]], 'x']
    for names in bad:
        before = snapshot(m)
        try:
            m.answer(edit_only=True, names=names)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid rename accepted: %r' % (names,))
        assert snapshot(m) == before
    # a bad batch: a valid pair of renames and a swap the original cannot take, in one answer
    before = snapshot(m)
    try:
        m.answer(edit_only=True, names={xi[0]: 'ok'}, substitutions=[[xi[0], xi[0]]])
    except ValueError:
        pass
    else:
        raise AssertionError('bad batch accepted')
    assert snapshot(m) == before
    # plain Play never carries a rename, nor does an unconfigured pre_match decision
    for fields in (dict(names={xi[0]: 'x'}),):
        before = snapshot(m)
        try:
            m.answer(**fields)
        except ValueError as exc:
            assert 'edit_only' in str(exc)
        else:
            raise AssertionError('Play silently took a rename')
        assert snapshot(m) == before
    m.opts.pop('pre_match_edits')
    before = snapshot(m)
    try:
        m.answer(edit_only=True, names={xi[0]: 'x'})
    except ValueError as exc:
        assert 'pre_match only when configured' in str(exc)
    else:
        raise AssertionError('unconfigured pre_match rename accepted')
    assert snapshot(m) == before
    m.opts['pre_match_edits'] = True
    # a context the team menu does not open SELECT TEAM at, and one that is no longer the pre_match decision
    for context_name in ('set_piece', 'shootout_order', 'post_match'):
        m.st['waiting']['context'] = context_name
        before = snapshot(m)
        try:
            m.answer(edit_only=True, names={xi[0]: 'x'})
        except ValueError:
            pass
        else:
            raise AssertionError('rename accepted at ' + context_name)
        assert snapshot(m) == before
    m.st['waiting']['context'] = 'pre_match'
    # the pool is a pre_match domain: at half time the same word is refused (the squad pane is all F2 reaches there)
    m.st['waiting']['context'] = 'half_time'
    before = snapshot(m)
    try:
        m.answer(edit_only=True, names={pool[0]: 'x'})
    except ValueError:
        pass
    else:
        raise AssertionError('a pool word accepted in play')
    assert snapshot(m) == before
    m.st['waiting']['context'] = 'pre_match'
    # and after all the refusals the decision still takes a good rename
    m.answer(edit_only=True, names={xi[0]: 'o go'})
    d = next_decision(m)
    assert d.get('edited') and m._text()[0](xi[0]) == 'Go', (d.get('edited'), m._text()[0](xi[0]))
    return len(bad) + 8             # the bad inputs, the bad batch, Play, unconfigured, three contexts, the pool in play, one good rename


def combined(state, tables, fixture, context):
    """One answer with a pool exchange, a position, an own-tactic override and two renames (one of the incoming player), against
    the same operations as separate answers: the same squad, pool, positions, names."""
    assert sys.implementation.name == 'pypy'
    out = []
    for mode in ('one', 'sequence'):
        m = entry_match(state, tables, fixture, context)
        d = next_decision(m)
        off = d['bench'][-1]
        on = next(w for w in d['pool'] if m._available(w) and m._player(w, 6) != m._player(off, 6))
        keeper = d['eleven'][0]
        pos = (m._player(d['eleven'][3], 6) + 1) % 14
        answers = [dict(substitutions=[[off, on]]), dict(positions={d['eleven'][3]: pos}),
                   dict(own_tactics={d['eleven'][4]: {1: True}}),
                   dict(names={on: 'q jones', keeper: 'ab cd'})]
        if mode == 'one':
            merged = {}
            for a in answers:
                merged.update(a)
            m.answer(edit_only=True, **merged)
            d = next_decision(m)
            visits = 1
        else:
            for a in answers:
                m.answer(edit_only=True, **a)
                d = next_decision(m)
            visits = len(answers)
        out.append(dict(mode=mode, eleven=sorted(d['eleven']), bench=sorted(d['bench']), pool=d['pool'], on=on, off=off,
                        positions=sorted(d['positions']), names=[m._text()[0](w) for w in (on, keeper)],
                        regions=[region_bytes(m.m, w) for w in (on, keeper)], on_in_bench=on in d['bench'] + d['eleven'],
                        own=m._player(d['eleven'][4], 0x0F), visits=visits))
    return out


CASES = (('xi', 'q jones'), ('xi', 'X Zorro'), ('xi', 'Pele'), ('xi', 'z-y'), ('xi', 'P Schmeichel'), ('xi', 'Z'),
         ('bench', 'ab cd'), ('bench', 'X ZORRO'), ('keeper_bench', 'XAbcdefghijk'), ('pool', 'q jones'), ('pool', 'A B C D'),
         ('pool', '1 23'))


class RealEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()
        cls.args = (cls.image.state(cls.image.tables), to_record(cls.image.tables), cls.fixture, cls.context)

    def pypy(self, name, *extra, **kwargs):
        return call_in_pypy('tests.test_player_rename_t145', name, args=self.args + extra, kwargs=kwargs)

    def test_pre_match_rename_equals_the_original_and_the_reference_route(self):
        """Each rename on the sealed port equals the original under Unicorn (regions, keys, events, draws, seed, the decision
        lists) and T341's private run of 1771:4859 (the three regions); the saved match replays to the same memory."""
        for domain, text in CASES:
            with self.subTest(domain=domain, text=text):
                port = self.pypy('candidate', domain, text)
                native = drive_prematch(native_match(self.image, self.fixture, self.context), domain, text)
                ref = self.pypy('reference', port['word'], text)
                for field in ('word', 'old', 'new', 'regions', 'edit_events', 'keys', 'decision_lists', 'left', 'edited',
                              'others_equal', 'first_minute_events', 'draws', 'seed', 'regions_after_play'):
                    self.assertEqual(port[field], native[field], field)
                self.assertEqual(port['regions'], ref)
                self.assertEqual(port['regions_after_play'], ref)
                self.assertEqual(port['regions'], predict_regions(port['regions_before'], text))
                self.assertTrue(port['replay'])
                self.assertTrue(port['others_equal'] and port['left'] and port['edited'])
                self.assertEqual([e['kind'] for e in port['edit_events']], ['player_name', 'decision'])
                self.assertEqual(port['edit_events'][0]['data'], dict(player=port['word'], initial=chr(ref[0][0]),
                                                                       name=port['new']))
                typed = [v for site, v in port['keys'] if site == SITE_NAME_KEY]
                self.assertEqual(typed, [ord(c) for c in text] + [S.ENTER])
                self.assertIn([ '0791:E61F', S.KEY_F2], port['keys'])
                # the rest of the first minute is the no-rename play's: the draws match across the two backends and the
                # editor drew nothing from the main RNG (the seed word is the same before and after the edit visit)
                self.assertTrue(port['draws'])
                print('T145_RECEIPT ' + json.dumps(dict(domain=domain, text=text, word=port['word'], old=port['old'],
                      new=port['new'], initial=chr(ref[0][0]), surname=ref[1].hex(), flag=ref[2].hex(),
                      port_equals_original_equals_reference=True, draws=len(port['draws']), seed=port['seed']),
                      sort_keys=True), flush=True)

    def test_invalid_renames_leave_the_waiting_decision_untouched(self):
        self.assertEqual(self.pypy('guards'), 25)

    def test_a_rename_visit_changes_only_the_three_regions_and_the_editors_scratch(self):
        """Against a visit that renames nothing at the same held decision, every changed byte is in the three regions or in
        the editor's scratch (the screen pages, its stack frames, the held menu's BP-2 byte, the key bytes, DS:AAB2); the
        sealed port and the original under Unicorn change the same number of bytes in each class."""
        for domain, text in (('xi', 'q jones'), ('bench', 'z-y'), ('pool', 'Pele'), ('keeper_bench', 'XAbcdefghijk')):
            with self.subTest(domain=domain, text=text):
                port = self.pypy('candidate_measure', domain, text)
                native = measure_visit(lambda: native_match(self.image, self.fixture, self.context), domain, text)
                for result in (port, native):
                    counts, other = result['noop_visit_to_rename']
                    self.assertEqual(other, [])
                    self.assertTrue(set(counts) <= SCRATCH | {'initial of the player', 'surname record of the player',
                                                              'DS:0C1A name-changed flag'}, counts)
                    self.assertEqual(counts['initial of the player'], 1)
                self.assertEqual(port['noop_visit_to_rename'], native['noop_visit_to_rename'])
                # raw stack residue differs by a byte across the backends (T80: no raw cross-backend identity); no other class does
                stack = "stack below the held SP (the editor's frames)"
                for key in ('held_to_rename', 'held_to_noop_visit'):
                    one = {k: v for k, v in port[key][0].items() if k != stack}
                    two = {k: v for k, v in native[key][0].items() if k != stack}
                    self.assertEqual(one, two, key)
                    self.assertEqual((port[key][1], native[key][1]), ([], []), key)
                    self.assertLessEqual(abs(port[key][0][stack] - native[key][0][stack]), 8, key)
                self.assertEqual(port['regions'], native['regions'])

    def test_the_whole_t341_script_on_the_manager_menu_state_leaves_the_same_regions(self):
        """T341's script (PREPARE 1771:52CC, F2's edit_player_name, EXIT 1771:5532) on the new game's manager menu (E006-r0001)
        and the editor alone give the regions the match's F2 gives for the same player and text."""
        from original_match.assets import reference_image
        raw = reference_image(ROOT / '.cache' / 'dl')
        image = Image.from_savestate(raw)
        image.tables = from_record(self.args[1])
        state, tables = image.state(image.tables), to_record(image.tables)
        word = 121                       # the managed squad's first player there and in the entry state: P Schmeichel
        for text in ('q jones', 'ab cd', 'z-y'):
            with self.subTest(text=text):
                whole = call_in_pypy('tests.test_player_rename_t145', 'reference_full', args=(state, tables, word, text))
                port = self.pypy('candidate', 'xi', text)
                self.assertEqual(port['word'], word)
                self.assertEqual(whole['before'], port['regions_before'])
                self.assertEqual(whole['full'], whole['alone'])
                self.assertEqual(whole['full'], port['regions'])

    def test_one_answer_with_swaps_positions_own_tactics_and_names_equals_the_same_answers_in_turn(self):
        one, sequence = self.pypy('combined')
        self.assertEqual(one['visits'], 1)
        for field in ('eleven', 'bench', 'pool', 'positions', 'names', 'regions', 'own', 'on_in_bench'):
            self.assertEqual(one[field], sequence[field], field)
        self.assertEqual(one['names'], ['Jones', 'B Cd'])
        self.assertTrue(one['on_in_bench'])
        self.assertNotIn(one['on'], one['pool'])




def commentary_about(events, word):
    return [(i, e) for i, e in enumerate(events) if e['kind'] == 'commentary' and word in e['data']['players']]


def without_visits(events):
    """The events with each rename visit taken out: its player_name event and the decision that follows it."""
    out, skip = [], False
    for e in events:
        if e['kind'] == 'player_name':
            skip = True
        elif skip and e['kind'] == 'decision':
            skip = False
        else:
            out.append(e)
    return out


NAMEY = frozenset({'text', 'name', 'off_name', 'on_name', 'man_of_the_match_name', 'marking_name', 'screen_sha256'})


def masked(x):
    if isinstance(x, dict):
        return {k: masked(v) for k, v in x.items() if k not in NAMEY}
    if isinstance(x, list):
        return [masked(v) for v in x]
    return x


class EveryContext(unittest.TestCase):
    """One decider match (kind 8, seed 5: level after 90 minutes, so extra time and a shoot-out follow) through every
    decision that opens the original's team menu, a player renamed at each; the sealed port against the original under
    Unicorn, and the original with the renames against the original without them."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def native(self, rename):
        m = long_match(self.image, 'original')
        for r, v in self.context.items():
            m.m.set_reg(r, v)
        return drive_contexts(m, rename, replay=tuple(dict.fromkeys(j[0] for j in RENAMES)))

    def test_every_team_menu_takes_f2_and_the_rest_of_the_match_is_the_same(self):
        args = (self.image.state(self.image.tables), to_record(self.image.tables), self.context)
        port = call_in_pypy('tests.test_player_rename_t145', 'candidate_contexts', args=args, kwargs=dict(replay=('half_time',)))
        renamed, plain = self.native(True), self.native(False)
        # the sealed port is the original, event for event, in the whole decider match
        for field in ('events', 'visits', 'final', 'regions', 'draws', 'seed', 'contexts', 'score', 'wanted'):
            self.assertEqual(port[field], renamed[field], field)
        self.assertEqual(port['replays'], [('half_time', True)])
        self.assertEqual(renamed['replays'], [(c, True) for c in ('pre_match', 'half_time', 'pause', 'substitution', 'extra_time', 'extra_time')])
        # the contexts, where each was reached, and no match tick between a visit and its answer
        self.assertEqual([(v['context'], v['minute']) for v in port['visits']],
                         [('pre_match', 0), ('half_time', 46), ('pause', 56), ('substitution', 60), ('extra_time', 89),
                          ('extra_time', 105)])
        self.assertEqual([v['ticks'] for v in port['visits']], [[]] * 6)
        # what the original's editor left is what the derived rule says, and it is still there at the end of the match
        for visit in port['visits']:
            self.assertEqual(visit['regions'], predict_regions(visit['before'], visit['text']), visit['context'])
            self.assertEqual(port['regions'][visit['word']], visit['regions'])
        self.assertEqual(port['final'], {121: 'Jones', 122: 'B Cd', 123: 'Ele', 124: '-y', 125: 'Zorro', 126: 'Yy'})
        # the rest of the match: nothing but the name text differs from the same match without the renames
        self.assertEqual(renamed['draws'], plain['draws'])
        self.assertEqual((renamed['seed'], renamed['score'], renamed['contexts'][:1]), (plain['seed'], plain['score'], plain['contexts'][:1]))
        shown = without_visits(renamed['events'])
        self.assertEqual(len(shown), len(plain['events']))
        self.assertEqual([masked(e) for e in shown], [masked(e) for e in plain['events']])
        differing = [e['kind'] for e, p in zip(shown, plain['events']) if e != p]
        self.assertEqual(set(differing), {'commentary', 'shootout_kick', 'full_time'})
        # and the names are used from the visit on: the commentary and the full-time board
        seen_after = 0
        marks = [i for i, e in enumerate(renamed['events']) if e['kind'] == 'player_name']
        self.assertEqual(len(marks), 6)
        for mark, visit in zip(marks, port['visits']):
            new = renamed['events'][mark]['data']['name']
            old = visit['before'][1][1:1 + visit['before'][1][0]].decode('cp437')
            self.assertEqual(new, port['final'][visit['word']])
            for i, e in commentary_about(renamed['events'], visit['word']):
                if i > mark:
                    seen_after += 1
                    self.assertIn(new, e['data']['text'])
                else:
                    self.assertIn(old, e['data']['text'])
        self.assertGreater(seen_after, 10)
        self.assertNotEqual(renamed['events'][-1]['data'].get('screen_sha256'), plain['events'][-1]['data'].get('screen_sha256'))
        print('T145_RECEIPT ' + json.dumps(dict(match='decider kind 8 seed 5', visits=[(v['context'], v['minute'], v['word'], v['text'], v['regions'][1].hex()) for v in port['visits']],
              events=len(renamed['events']), draws=len(renamed['draws']), seed=renamed['seed'], score=renamed['score'],
              commentary_lines_with_new_names=seen_after, port_equals_original=True, rest_equals_plain_match=True), sort_keys=True), flush=True)



# -- what else a rename visit changes: the scratch of F2's editor (measurements: experiments/E043-player-rename) ------------
def classes(machine, player):
    """The named areas a visit's changes fall in, as (name, start, end) half-open linear ranges of this held machine."""
    ds, ss = machine.DS * 16, machine.reg('ss') * 16
    sp, bp = ss + machine.reg('sp'), ss + machine.reg('bp')
    named = [('initial of the player', machine.far(INITIALS) + player, machine.far(INITIALS) + player + 1),
             ('surname record of the player', machine.far(SURNAMES) + 11 * player, machine.far(SURNAMES) + 11 * player + 11),
             ('DS:0C1A name-changed flag', ds + FLAG, ds + FLAG + 1),
             ('text page (DS:A96A far pointer, 25 rows)', machine.far(0xA96A), machine.far(0xA96A) + 4000),
             ('back buffer (DS:A96E far pointer, 25 rows)', machine.far(0xA96E), machine.far(0xA96E) + 4000),
             ('stack below the held SP (the editor\'s frames)', sp - 0x800, sp),
             ('held menu frame, BP-2', bp - 2, bp - 1),
             ('DS:AAB2 crt_text_attr (display state)', ds + 0xAAB2, ds + 0xAAB3),
             ('stack from the held SP up 0x40 (the visit moved the hold point from the team menu to SELECT TEAM)', sp, sp + 0x40),
             ('DS:0C1B squad cursor', ds + 0xC1B, ds + 0xC1C),
             ('DS:A976/A977 key and last key', ds + 0xA976, ds + 0xA978)]
    return named


SCRATCH = frozenset(name for name, start, end in classes(SimpleNamespace(DS=0, reg=lambda r: 0, far=lambda p: 0), 0)
                    if not name.startswith(('initial', 'surname', 'DS:0C1A')))


def classify_diff(machine, player, before, after):
    """{class name: changed byte count}, plus the changed bytes in none of them as absolute addresses."""
    named = classes(machine, player)
    counts, other = {}, []
    for i in (i for i in range(len(before)) if before[i] != after[i]):
        for name, start, end in named:
            if start <= i < end:
                counts[name] = counts.get(name, 0) + 1
                break
        else:
            other.append(i)
    return counts, other


def measure_visit(make, domain, text, reference_args=None):
    """The held pre_match decision (M0), a visit that renames nothing (M1: the player's position set to its own value) and the
    rename visit (M2), each from a fresh entry `make()` gives: the changed bytes M0->M2, M1->M2 and M0->M1 by class. With
    reference_args=(state, tables) the reference route's own changes on a private copy too (PyPy: the editor alone)."""
    m = make()
    d = next_decision(m)
    word = pick(d, domain)
    m0 = m.m.read(0, MEM_SIZE)
    m.answer(edit_only=True, positions={word: m._player(word, 6)})
    next_decision(m)
    m1 = m.m.read(0, MEM_SIZE)
    m = make()
    next_decision(m)
    m.answer(edit_only=True, names={word: text})
    next_decision(m)
    m2 = m.m.read(0, MEM_SIZE)
    out = dict(word=word, text=text, domain=domain, regions=region_bytes(m.m, word),
               held_to_rename=classify_diff(m.m, word, m0, m2), noop_visit_to_rename=classify_diff(m.m, word, m1, m2),
               held_to_noop_visit=classify_diff(m.m, word, m0, m1),
               held=dict(DS=m.m.DS * 16, SS=m.m.reg('ss') * 16, SP=m.m.reg('sp'), BP=m.m.reg('bp')))
    if reference_args is not None:
        regions, ref_before, ref_after = reference_run(*reference_args, word, text)
        assert regions == out['regions']
        out['reference_changes'] = classify_diff(m.m, word, ref_before, ref_after)
    return out


def candidate_measure(state, tables, fixture, context, domain, text):
    assert sys.implementation.name == 'pypy' and sys.version_info[:2] == (3, 11)
    return measure_visit(lambda: entry_match(state, tables, fixture, context), domain, text, (state, tables))
