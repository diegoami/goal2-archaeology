"""T132 pre-match team input on the real held F1F6 Match; original assets remain private.

Surgical controls on the configuration, the published `pre_match` decision, answer()
legality and the installed plan; the original-backed driven proof (DEA6's own keys,
complete state) is T132's Done-when 2 and runs with the sealed fixtures. The pool arm
(#709's continuation): the made pool of F011, answer() pool exchanges and the driven
pool-to-squad swap through DEA6 with DBFA's gate asked.
"""
import sys
from pathlib import Path
import unittest
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'runtime')]
from original_match.match import Match, Fixture, MatchError, PLAYER_POSITION
from original_match.route_team import PreMatchPlan
from tests.test_route_sealed import _fixtures


class Configuration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def match(self):
        return Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)

    def test_pre_match_edits_is_a_boolean_validated_atomically_like_the_other_flags(self):
        for value in (0, 1, None, 'yes', []):
            with self.subTest(value=value):
                m = self.match()
                with self.assertRaises(ValueError):
                    m.configure_route_entry(pre_match_edits=value)
                self.assertIsNone(m.opts.get('pre_match_edits'))
                m.configure_route_entry(pre_match_edits=True)
                self.assertIs(m.opts['pre_match_edits'], True)

    def test_default_configuration_stays_exactly_the_entry(self):
        m = self.match()
        before = (m.st.copy(), m.opts.copy())
        m.configure_route_entry()
        self.assertEqual((m.st, m.opts), before)
        self.assertIsNone(m.opts.get('pre_match_edits'))


class PreMatchMenu(unittest.TestCase):
    """The decision publication and plan installation inside _team_menu_key need the machine
    running (T127 found the same: _decide's flush validates pending writes); they are proven by
    T132's driven Done-when 2. Here: what a fresh entry can prove."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def match(self, **config):
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)
        m.configure_route_entry(**config)
        m.st['menu_context'] = 'pre_match'
        return m

    def test_unconfigured_pre_match_menu_plays_unseen_as_before(self):
        m = self.match()                                    # no pre_match_edits
        self.assertIsNotNone(m._team_menu_key(1))            # a key: the plain play plan, no decision
        self.assertEqual(m.st['decisions'], [])
        self.assertIsNone(m.st['waiting'])

    def test_new_plan_builds_the_original_dea6_plan_for_pre_match_answers(self):
        m = self.match(pre_match_edits=True)
        eleven, bench = m._squad(m.opts['managed'])[:11], m._squad(m.opts['managed'])[11:]
        plan = m._new_plan({'substitutions': [[eleven[10], bench[0]]], 'tactics': {8: True}, 'edit_only': True},
                           'pre_match')
        self.assertIsInstance(plan, PreMatchPlan)
        self.assertEqual(plan.jobs, [('sub', eleven[10], bench[0])])
        self.assertEqual(plan.steps, ['tactics', 'select', 'play'])
        self.assertIs(plan.edit_only, True)
        pool_word = m._pool()[0]                            # [F011] a made-pool word rides the same jobs
        self.assertEqual(m._new_plan({'substitutions': [[eleven[10], pool_word]], 'edit_only': True},
                                     'pre_match').jobs, [('sub', eleven[10], pool_word)])
        empty = m._new_plan({'substitutions': [], 'tactics': {}}, 'pre_match')
        self.assertEqual((empty.jobs, empty.steps), ([], ['play']))
        other = m._new_plan({'substitutions': [[eleven[10], bench[0]]]})
        self.assertNotIsInstance(other, PreMatchPlan)        # other menus keep MenuPlan unchanged

    def test_a_played_refusal_raises_on_unconfigured_entries(self):
        from types import SimpleNamespace
        m = self.match()
        m._menu = SimpleNamespace(steps=['play'], in_screen=None, menu_reads_after_play=1)
        m.st['message'] = 'TOO MANY KEEPERS'
        with self.assertRaises(MatchError):
            m._team_menu_key(1)


class AnswerLegality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def match(self, configured):
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)
        if configured:
            m.configure_route_entry(pre_match_edits=True)
        m.st['waiting'] = {'context': 'pre_match', 'eleven': m._squad(m.opts['managed'])[:11],
                           'bench': m._squad(m.opts['managed'])[11:]}
        return m

    def squad(self, m):
        s = m._squad(m.opts['managed'])
        return s[10], s[11]

    def test_edit_only_tactics_and_swaps_are_legal_on_a_configured_entry(self):
        for answer in ({'tactics': {8: True}}, {'substitutions': [list(self.squad(self.match(True)))]},
                       {'tactics': {1: False}, 'substitutions': [list(self.squad(self.match(True)))]}):
            with self.subTest(answer=answer):
                m = self.match(True)
                m.answer(edit_only=True, **answer)
                self.assertIs(m.st['answer']['edit_only'], True)

    def test_t135_positions_and_club_are_exact_configured_edit_inputs(self):
        word = self.squad(self.match(True))[0]
        for fields in ({'positions': {word: 3}},
                       {'tactics': {8: True}, 'positions': {word: 3}},
                       {'positions': {word: 'club'}}):
            m = self.match(True)
            m.answer(edit_only=True, **fields)
            self.assertEqual(m.st['answer']['positions'], fields['positions'])
            self.assertIs(m.st['answer']['edit_only'], True)
            self.assertEqual(m._new_plan(m.st['answer'], 'pre_match').jobs,
                             [('position', word, next(iter(fields['positions'].values())))])

    def test_t136_own_overrides_are_exact_configured_edit_inputs(self):
        word = self.squad(self.match(True))[0]
        for value in (False, True, None):
            for extra in ({}, {'positions': {word: 'club'}}):
                m = self.match(True)
                m.answer(edit_only=True, own_tactics={word: {1: value}}, **extra)
                self.assertEqual(m.st['answer']['own'], {word: {1: value}})
                jobs = m._new_plan(m.st['answer'], 'pre_match').jobs
                self.assertEqual(jobs[-1], ('own', word, {1: value}, None))
                self.assertIs(m.st['answer']['edit_only'], True)

    def test_unsupported_invalid_and_unconfigured_edits_refuse(self):
        off, on = self.squad(self.match(True))
        cases = [{'tactics': {8: True}},                                          # unconfigured entry
                 {'positions': {off: 14}}, {'marking': {off: 65535}}, {'own_tactics': {off: {5: True}}},  # invalid or still unsupported
                 {'tactics': {8: True}, 'positions': {off: 14}},                  # valid tactic plus invalid position
                 {}]                                                             # nothing to make
        for configured, answer in [(False, cases[0])] + [(True, c) for c in cases[1:]]:
            with self.subTest(configured=configured, answer=answer):
                m = self.match(configured)
                with self.assertRaises(ValueError):
                    m.answer(edit_only=True, **answer)
                self.assertIsNone(m.st.get('answer'))

    def test_a_plain_answer_plays_and_carries_the_generic_validations(self):
        m = self.match(True)
        m.answer()                                          # play on: no edit, no deferral
        self.assertNotIn('edit_only', m.st['answer'])
        bad = self.match(True)
        with self.assertRaises(ValueError):
            bad.answer(substitutions=[[12345, 54321]])      # the generic squad-membership rule

    def test_a_pool_word_is_a_legal_pre_match_incoming_and_only_there(self):
        m = self.match(True)
        off, pool_word = m._squad(m.opts['managed'])[10], m._pool()[0]
        m.answer(edit_only=True, substitutions=[[off, pool_word]])
        self.assertEqual(m.st['answer']['substitutions'], [[off, pool_word]])
        never_made = self.match(True)                       # [F011] only manager 1's block is made here:
        with self.assertRaises(ValueError):                 # manager 2's first word is neither bench nor pool
            never_made.answer(edit_only=True,
                              substitutions=[[never_made._squad(m.opts['managed'])[10], pool_word + 80]])
        unconfigured = self.match(False)
        with self.assertRaises(ValueError):
            unconfigured.answer(edit_only=True, substitutions=[[off, pool_word]])


class PoolReader(unittest.TestCase):
    """[F011] The entry holds the managed manager's made pool: eighty words 0xA01..0xA50
    (manager 1's block; the words past it are zero), position-sorted as 1771:5532 left it,
    disjoint from the squad's records. The screen's own state words (scroll +0x52, cursor
    +0x5E) are the plan's to drive, proven in Driven below."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def match(self):
        return Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)

    def test_the_entry_holds_the_managed_managers_made_pool(self):
        m = self.match()
        pool, squad = m._pool(), m._squad(m.opts['managed'])
        self.assertEqual(len(pool), 80)
        self.assertTrue(all(0xA01 <= w <= 0xA50 for w in pool))       # F011: manager 1's 2561..2640
        self.assertFalse(set(pool) & set(w for w in squad if w))      # records past the 2560 squad words

    def test_the_pool_is_position_sorted_as_sort_pool_left_it(self):
        m = self.match()
        positions = [m._player(w, PLAYER_POSITION) for w in m._pool()]
        self.assertEqual(positions, sorted(positions))                # F011: sorted ascending by +6, keepers first


class Driven(unittest.TestCase):
    """The real flow on the sealed entry: the original's own DEA6 makes the swap, the decision
    returns edited, and play kicks off. The original-backed Prover comparison of Done-when 2
    (complete state, ordered writes, the key sequence against the original run) stays with the
    heavy rig; this is the behavioural proof on the actual machine."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def drive(self):
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)
        m.configure_route_entry(pre_match_edits=True)
        for ev in m.events():
            if ev.kind == 'decision' and ev.data['context'] == 'pre_match':
                return m, ev.data
        raise AssertionError('no pre_match decision')

    def test_a_consumer_swap_is_made_by_the_original_and_play_kicks_off(self):
        m, first = self.drive()
        pos = dict((w, c) for w, c in first['positions'])
        off = first['eleven'][-1]
        on = next(w for w in first['bench'] if w and pos.get(w) == pos[off])
        # [T132 Done-when 2, at T124t's site-visit strength] Every swap the flow makes is the
        # original's own code: DEA6 is visited with the mark, EA09 validates, and each key the
        # plan presses goes through a real key read (captured by wrapping the plan's act).
        dea6, ea09, keys = [], [], []
        m.m.at('0791:DEA6', lambda replay: replay or dea6.append(m.m.rd(0x0C1B)))
        m.m.at('0791:EA09', lambda replay: replay or ea09.append(1))
        real_new_plan = Match._new_plan

        def logged_new_plan(match, answer, context=None):
            plan = real_new_plan(match, answer, context)
            act = plan.act
            plan.act = lambda key: (keys.append(key), act(key))[1]
            match._menu = plan
            return plan
        import unittest.mock as mock
        with mock.patch.object(Match, '_new_plan', logged_new_plan):
            m.answer(edit_only=True, substitutions=[[off, on]])
            second = None
            for ev in m.events():
                if ev.kind == 'decision':
                    second = ev.data
                    break
            self.assertEqual((second['context'], second.get('edited'), second.get('refused')),
                             ('pre_match', True, None))
            self.assertTrue(on in second['eleven'] and off not in second['eleven'])
            m.answer()                                          # play
            played = []
            for ev in m.events():
                played.append(ev.kind)
                if ev.kind == 'minute':
                    break
        self.assertIn('commentary', played)
        self.assertGreaterEqual(m.st['minute'], 1)
        self.assertEqual(m.st['log']['substitutions'], [])  # a line-up change, not a substitution event
        self.assertTrue(dea6, 'DEA6 was never visited: the swap was not the original\'s own')
        self.assertTrue(ea09, 'EA09 never validated the eleven')
        self.assertTrue(keys and all(0 <= k <= 255 for k in keys))

    def test_a_pool_exchange_is_made_by_the_original_and_play_kicks_off(self):
        m, first = self.drive()
        self.assertEqual(first.get('pool'), m._pool())      # the decision publishes the made pool
        pos = dict((w, c) for w, c in first['positions'])
        off = first['eleven'][-1]
        on = next(w for w in first['pool'] if m._player(w, PLAYER_POSITION) == pos[off])
        # [T132 pool arm, #709; T128's pool-to-squad case] The exchange is the original's own
        # code: the pane toggle (E6C7-E6D4) is a screen key, the pool-pane Enter asks DBFA before
        # DEA6 marks, the squad-pane Enter completes through DEA6, EA09 validates the eleven.
        dea6, dbfa, ea09, keys = [], [], [], []
        m.m.at('0791:DEA6', lambda replay: replay or dea6.append(m.m.rd(0x0C1B)))
        m.m.at('0791:DBFA', lambda replay: replay or dbfa.append(1))
        m.m.at('0791:EA09', lambda replay: replay or ea09.append(1))
        real_new_plan = Match._new_plan

        def logged_new_plan(match, answer, context=None):
            plan = real_new_plan(match, answer, context)
            act = plan.act
            plan.act = lambda key: (keys.append(key), act(key))[1]
            match._menu = plan
            return plan
        import unittest.mock as mock
        with mock.patch.object(Match, '_new_plan', logged_new_plan):
            m.answer(edit_only=True, substitutions=[[off, on]])
            second = None
            for ev in m.events():
                if ev.kind == 'decision':
                    second = ev.data
                    break
            self.assertEqual((second['context'], second.get('edited'), second.get('refused')),
                             ('pre_match', True, None))
            self.assertTrue(on in second['eleven'] and off not in second['eleven'])
            self.assertIn(off, second['pool'])              # the word-list exchange: the outgoing word sits in the pool
            self.assertNotIn(on, second['pool'])
            m.answer()                                          # play
            played = []
            for ev in m.events():
                played.append(ev.kind)
                if ev.kind == 'minute':
                    break
        self.assertIn('commentary', played)
        self.assertGreaterEqual(m.st['minute'], 1)
        self.assertEqual(m.st['log']['substitutions'], [])  # a line-up change, not a substitution event
        self.assertTrue(dea6, 'DEA6 was never visited: the exchange was not the original\'s own')
        self.assertTrue(dbfa, 'DBFA was never asked: the pool-pane Enter skipped the gate')
        self.assertTrue(ea09, 'EA09 never validated the eleven')
        self.assertTrue(keys and all(0 <= k <= 255 for k in keys))
        self.assertIn(0xAE, keys)                           # the pane toggle key, pressed both ways

    def test_chained_edits_continue_inside_the_select_screen(self):
        """[T132 continuation, found by goal2 T170m] An edit-only answer after a select-screen
        edit continues inside the screen (editing_select); the continuation must build the
        pre-match plan again, so a chained tactics -> swap -> pool-exchange flow makes every
        edit through the original's own route."""
        m, first = self.drive()
        pos = dict((w, c) for w, c in first['positions'])
        element, byte = 8, first['tactics']
        want = not bool(byte >> (element - 1) & 1)
        off = first['eleven'][-1]
        on = next(w for w in first['bench'] if w and pos.get(w) == pos[off])
        m.answer(edit_only=True, tactics={element: want})          # closes the menu: no select yet
        second = None
        for ev in m.events():
            if ev.kind == 'decision':
                second = ev.data
                break
        self.assertEqual(bool(second['tactics'] >> (element - 1) & 1), want)
        m.answer(edit_only=True, substitutions=[[off, on]])        # keeps SELECT TEAM open
        third = None
        for ev in m.events():
            if ev.kind == 'decision':
                third = ev.data
                break
        self.assertIn(on, third['eleven'])
        pool_off = third['eleven'][-1]                             # the continuation answer:
        pool_word = next(w for w in third['pool'] if m._player(w, PLAYER_POSITION) == pos[pool_off])
        m.answer(edit_only=True, substitutions=[[pool_off, pool_word]])
        fourth = None
        for ev in m.events():
            if ev.kind == 'decision':
                fourth = ev.data
                break
        self.assertEqual((fourth['context'], fourth.get('edited'), fourth.get('refused')),
                         ('pre_match', True, None))
        self.assertIn(pool_word, fourth['eleven'])
        self.assertNotIn(pool_off, fourth['eleven'])
        self.assertIn(pool_off, fourth['pool'])                    # the word-list exchange both ways
        self.assertNotIn(pool_word, fourth['pool'])
        m.answer()                                                # play
        for ev in m.events():
            if ev.kind == 'minute':
                break
        self.assertGreaterEqual(m.st['minute'], 1)
        self.assertEqual(m.st['log']['substitutions'], [])

    def test_a_tactics_toggle_is_made_by_the_original_editor_before_kick_off(self):
        m, first = self.drive()
        element, byte = 8, first['tactics']
        want = not bool(byte >> (element - 1) & 1)
        m.answer(edit_only=True, tactics={element: want})
        for ev in m.events():
            if ev.kind == 'decision':
                second = ev.data
                break
        self.assertEqual((second['context'], second.get('edited'), second.get('refused')),
                         ('pre_match', True, None))
        self.assertEqual(bool(second['tactics'] >> (element - 1) & 1), want)
        m.answer()                                          # play
        played = []
        for ev in m.events():
            played.append(ev.kind)
            if ev.kind == 'minute':
                break
        self.assertIn('commentary', played)

    def test_the_flush_guard_still_fails_an_unexplained_eleven_change_outside_pre_match(self):
        from original_match.machine import GuestError
        m, first = self.drive()
        squad = m._squad(m.opts['managed'])
        baseline = squad[:10] + [squad[11]]                 # one membership difference from the live eleven
        m.st['squads'][m.side] = baseline
        m.st['menu_context'] = 'pause'                      # not the pre-match menu: still refused
        with self.assertRaises(GuestError):
            m._flush()
        m2, _ = self.drive()                                # at the pre-match menu: the managed line-up
        squad2 = m2._squad(m2.opts['managed'])
        m2.st['squads'][m2.side] = squad2[:10] + [squad2[11]]
        m2.st['menu_context'] = 'pre_match'
        m2._flush()                                         # no GuestError: the baseline takes the line-up



def _drive_to(m, flow):
    """Drive a configured route-entry Match to its second pre-match decision through one flow
    ('tactics': toggle element 8; 'swap': the last starter for a bench player of his position)."""
    def decision():
        for ev in m.events():
            if ev.kind == 'decision':
                return ev.data
        raise AssertionError('no decision')
    first = decision()
    if flow == 'tactics':
        m.answer(edit_only=True, tactics={8: not bool(first['tactics'] >> 7 & 1)})
    else:
        pos = dict((w, c) for w, c in first['positions'])
        off = first['eleven'][-1]
        m.answer(edit_only=True, substitutions=[[off, next(w for w in first['bench'] if w and pos.get(w) == pos[off])]])
    return first, decision()


class OriginalArm(unittest.TestCase):
    """[T132 Done-when 2, #709] from_route_entry's engine/ports/prove passthrough: the same entry
    on the original under Unicorn, with the constructor's own rules, publishes the same pre-match
    decision as the port arm."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def make(self, **kw):
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context, **kw)
        m.configure_route_entry(pre_match_edits=True)
        return m

    def test_the_original_arm_agrees_with_the_port_arm_at_the_pre_match_decision(self):
        from original_match.machine import Machine
        from original_match.port.engine import PortMachine
        decisions = {}
        for engine in ('port', 'original'):
            m = self.make(engine=engine)
            self.assertIs(type(m.m), PortMachine if engine == 'port' else Machine)
            self.assertEqual(m.ports is not None, engine == 'port')
            for ev in m.events():
                if ev.kind == 'decision':
                    decisions[engine] = ev.data
                    break
        fields = ('context', 'eleven', 'bench', 'positions', 'tactics', 'pool')
        self.assertEqual({k: decisions['original'][k] for k in fields}, {k: decisions['port'][k] for k in fields})

    def test_the_passthrough_keeps_the_constructors_rules(self):
        for kw in (dict(engine='unicorn'), dict(engine='port', prove=0), dict(prove_sites=['0791:DEA6']),
                   dict(engine='original', prove_sites=['0791:DEA6']), dict(engine='original', prove=0),
                   dict(engine='original', ports=['all'], prove=-1),
                   dict(engine='original', ports=['all'], prove=1)):           # > 0 needs record_draws
            with self.subTest(**{k: str(v) for k, v in kw.items()}):
                with self.assertRaises(ValueError):
                    Match.from_route_entry(self.image, Fixture(**self.fixture), self.context, **kw)
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context)
        self.assertEqual((m.engine, m.opts['engine'], m.prover), ('port', 'port', None))
        o = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context, engine='original')
        self.assertEqual((o.engine, 'engine' in o.opts, o.ports, o.prover), ('original', False, None, None))
        o.configure_route_entry()                           # the same configure discipline holds on it


class ArmedBySite(unittest.TestCase):
    """[designed: owner, 2026-12-05, #738] The Prover armed by site: a call of a routine outside the
    declared sites runs as its port, unproved, so a key read its port answers itself passes; a
    declared routine's call is proved, and a key read inside it is still refused."""

    @classmethod
    def setUpClass(cls):
        cls.image, cls.context, cls.fixture = _fixtures().entry()

    def make(self, sites, ports=('all',)):
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context, engine='original',
                                   ports=list(ports), prove=0, prove_sites=sites)
        m.configure_route_entry(pre_match_edits=True)
        return m

    def test_sites_must_be_installed_routine_entries(self):
        from original_match.port import PortError
        for sites in ([], '0791:DEA6', ['0791:DEAD'], ['0791:DEA6', '9999:0000'], 7):
            with self.subTest(sites=sites):
                with self.assertRaises(PortError):
                    self.make(sites)
        with self.assertRaises(PortError):                  # installed elsewhere is not enough: in this proof's ports
            self.make(['1771:1981'], ports=['selection'])

    def test_every_routine_armed_refuses_the_pre_match_menus_own_key_read(self):
        """The fail-before of the filter: armed everywhere (prove_sites None, the T59 proof), the
        route entry's port runs proved and the pre-match menu's key read (menu_read_move 214B:1560,
        its guest call of 08DD returning to 157C) is the port's own: refused, #738."""
        from original_match.port import PortError
        m = Match.from_route_entry(self.image, Fixture(**self.fixture), self.context, engine='original',
                                   ports=['all'], prove=0)
        m.configure_route_entry(pre_match_edits=True)
        with self.assertRaisesRegex(PortError, '214B:157C'):
            _drive_to(m, 'tactics')

    def test_a_key_read_outside_the_sites_passes_unproved_and_inside_an_armed_site_refuses(self):
        from original_match.port import PortError
        # 214B:0CF4 (the bit toggle the editor calls at 1771:1A4C) armed: the editor 1771:1981 and
        # menu_read_move 214B:1560 run unarmed, their key reads pass; the toggle is proved.
        m = self.make(['214B:0CF4'])
        first, second = _drive_to(m, 'tactics')
        self.assertEqual(second['tactics'], first['tactics'] ^ 0x80)
        summary = m.prover.summary()
        self.assertEqual(summary['214B:0CF4']['proved'], 1)
        self.assertGreaterEqual(summary['1771:1981']['unarmed'], 1)
        self.assertGreaterEqual(summary['214B:1560']['unarmed'], 2)
        self.assertEqual({a for a, v in summary.items() if v['proved'] or v['nested'] or v['before']}, {'214B:0CF4'})
        # 1771:1981 armed: the editor's own key read (its 1560 call, 157C) is inside a proved call.
        m = self.make(['1771:1981'])
        with self.assertRaisesRegex(PortError, 'a proved port answers a key read itself at 214B:157C'):
            _drive_to(m, 'tactics')



# [designed: owner, 2026-12-05 and 2026-12-07, #738; T132 Done-when 2 as amended] The proved arm installs only
# the ports whose armed calls the Prover can compare today: selection (DEA6, EA09, the SELECT TEAM screen) and
# assistant (DBFA), armed at DEA6/EA09/DBFA; with every module, DEA6/EA09 fail on kit limits #740 (3216's port
# inlines 0C57) and #741 (1F3C's DX). The tactics toggle is armed at 214B:0CF4 (runtime), the bit toggle the editor
# makes at 1771:1A47: 1771:1981 reads its own key through 214B:1560 (call 0x8dd at 214B:1579, return 157C) and
# cannot be armed. Everything else runs as the original's code under Unicorn in both arms.
PROVEN_SELECT = dict(ports=['selection', 'assistant'], sites=['0791:DEA6', '0791:EA09', '0791:DBFA'])
PROVEN_TACTICS = dict(ports=['runtime'], sites=['214B:0CF4'])
PROVEN_FLOWS = {
    'two_swaps': PROVEN_SELECT,     # two consumer (outgoing, incoming) pairs within the twenty, in one answer
    'pool': PROVEN_SELECT,          # a squad<->pool exchange (F011's made pool; DBFA asked)
    'tactics': PROVEN_TACTICS,      # team tactic element 8 toggled before kick-off
    'none': PROVEN_SELECT,          # the no-input default: an unconfigured entry plays the menu unseen
}
# The proved calls each flow must make by its decision (DEA6: two per swap, the mark and the completion; DBFA
# asked once by the pool pane's Enter, nested in DEA6; EA09 at the default's Play) and, for the edit flows, by
# the kick-off after it (EA09 at Play).
PROVEN_COUNTS = {
    'two_swaps': ({'0791:DEA6': (4, 0)}, {'0791:EA09': (1, 0)}),
    'pool': ({'0791:DEA6': (2, 0), '0791:DBFA': (0, 1)}, {'0791:EA09': (1, 0)}),
    'tactics': ({'214B:0CF4': (1, 0)}, None),
    'none': ({'0791:EA09': (1, 0)}, None),
}


def _proven_drive(image, context, fixture, flow, proved, ports=None):
    """One flow from the sealed entry to the decision after it, on the proved arm (proved=True) or the original
    (engine='original', no ports). Returns the key sequence, the complete memory and ALL16 there, the decision."""
    from original_match.machine import MEM_SIZE, REGS
    kw = dict(engine='original')
    if proved:
        kw.update(ports=list(ports or PROVEN_FLOWS[flow]['ports']), prove=0,
                  prove_sites=list(PROVEN_FLOWS[flow]['sites']))
    m = Match.from_route_entry(image, Fixture(**fixture), context, **kw)
    m.configure_route_entry(pre_match_edits=flow != 'none')
    keys, read = [], m._key_for

    def key(site):
        value = read(site)
        if value is not None:
            keys.append([site, value])
        return value
    m._key_for = key

    def decision():
        for ev in m.events():
            if ev.kind == 'decision':
                return ev.data
        raise AssertionError(f'{flow}: no decision')
    d = decision()
    answer = None
    if flow != 'none':
        pos = dict((w, c) for w, c in d['positions'])
        if flow == 'tactics':
            answer = dict(tactics={8: not bool(d['tactics'] >> 7 & 1)})
        elif flow == 'two_swaps':
            pairs, used = [], set()
            for off in reversed(d['eleven']):
                on = next((w for w in d['bench'] if w and w not in used and pos.get(w) == pos[off]), None)
                if on is not None:
                    pairs.append([off, on]); used.add(on)
                if len(pairs) == 2:
                    break
            answer = dict(substitutions=pairs)
        else:
            off = d['eleven'][-1]
            answer = dict(substitutions=[[off, next(w for w in d['pool'] if m._player(w, PLAYER_POSITION) == pos[off])]])
        m.answer(edit_only=True, **answer)
        d = decision()
    record = dict(flow=flow, arm='proved' if proved else 'original', answer=answer, keys=[list(k) for k in keys],
                  memory=m.m.read(0, MEM_SIZE), regs={k: m.m.reg(k) for k in REGS},
                  decision={k: d.get(k) for k in ('context', 'edited', 'refused', 'eleven', 'bench', 'pool',
                                                  'positions', 'tactics')})
    if proved:
        record['summary_at_decision'] = m.prover.summary()
        if PROVEN_COUNTS[flow][1] is not None:          # on to the kick-off: EA09's proved call at Play
            m.answer()
            for ev in m.events():
                if ev.kind == 'minute':
                    break
            record['summary_at_kickoff'] = m.prover.summary()
    return record


def _proven_excluded(regs):
    """[designed: T132 Done-when 2] The one declared exclusion: the stack segment below SP at the decision, the
    linear range [SS*16, SS*16 + SP). The guest's live frames are at SP and above; what lies below SP was written by
    calls that have returned (or never), and nothing reads it before writing it again (a push writes before SP moves
    onto it; the decision stops at a kit site, not inside a routine's frame)."""
    base = regs['SS'] * 16
    return base, base + (regs['ESP'] & 0xFFFF)


def _proven_compare(records):
    """The four-flow comparison: every flow present on both arms; per flow, the key sequence, ALL16 and the complete
    memory outside the declared exclusion equal, the decision equal, and the proved arm's per-call proofs (ordered
    writes inside the Prover's boundary) counted as PROVEN_COUNTS says. Returns {flow: facts}; raises on the first
    difference."""
    out = {}
    if set(records) != set(PROVEN_FLOWS):
        raise AssertionError(f'flows {sorted(records)} are not the four {sorted(PROVEN_FLOWS)}')
    for flow, (original, proved) in records.items():
        if (original['flow'], original['arm'], proved['flow'], proved['arm']) != (flow, 'original', flow, 'proved'):
            raise AssertionError(f'{flow}: the arms are not original and proved of this flow')
        if not original['keys'] or original['keys'] != proved['keys']:
            raise AssertionError(f'{flow}: the key sequences differ (or are empty)')
        if original['regs'] != proved['regs']:
            raise AssertionError(f'{flow}: ALL16 at the decision differs')
        if original['decision'] != proved['decision']:
            raise AssertionError(f'{flow}: the decision after the flow differs')
        lo, hi = _proven_excluded(original['regs'])
        a, b = original['memory'], proved['memory']
        if len(a) != len(b) or a[:lo] != b[:lo] or a[hi:] != b[hi:]:
            first = next(i for i in range(min(len(a), len(b))) if a[i] != b[i] and not lo <= i < hi)
            raise AssertionError(f'{flow}: memory differs outside the excluded stack at linear 0x{first:05X}')
        for summary, want in ((proved.get('summary_at_decision'), PROVEN_COUNTS[flow][0]),
                              (proved.get('summary_at_kickoff'), PROVEN_COUNTS[flow][1])):
            if want is None:
                continue
            got = {a: (summary[a]['proved'], summary[a]['nested']) for a in want} if summary else None
            if got != want:
                raise AssertionError(f'{flow}: proved/nested calls {got}, expected {want}')
        out[flow] = dict(keys=len(original['keys']), excluded=[lo, hi],
                         excluded_bytes_differing=sum(a[i] != b[i] for i in range(lo, hi)),
                         full_memory_equal=a == b, decision_context=original['decision']['context'])
    return out


class Proven(unittest.TestCase):
    """[T132 Done-when 2, amended 2026-12-07] The original-backed control under the Prover armed by site, for the
    four flows; an immutable receipt (out/T132/proven-*.json) binds the original image, the port sources, the
    fixtures and this test's source, and keeps a failure as it came."""

    @classmethod
    def setUpClass(cls):
        import copy, hashlib, json, os, time
        root = Path(__file__).resolve().parents[1]
        cls.image, cls.context, cls.fixture = _fixtures().entry()
        cls.records, errors = {}, {}
        for flow in PROVEN_FLOWS:
            try:
                cls.records[flow] = (_proven_drive(cls.image, cls.context, cls.fixture, flow, False),
                                     _proven_drive(cls.image, cls.context, cls.fixture, flow, True))
            except Exception as error:                  # kept in the receipt, then failed by the test
                errors[flow] = f'{type(error).__name__}: {error}'
        try:
            cls.result, cls.failure = _proven_compare(cls.records), None
        except AssertionError as error:
            cls.result, cls.failure = None, str(error)
        cls.errors = errors

        def sha(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()
        fixtures_py = root / 'experiments/E040-route-fixture-writes/out/T123/fixtures.py'
        receipt = dict(
            schema='t132-proven/1', task='T132 Done-when 2 (#709; #738 option A, 2026-12-07; kit limits #740, #741)',
            passed=cls.failure is None and not errors, failure=cls.failure, errors=errors, flows=cls.result,
            arms=dict(original="Match.from_route_entry(engine='original'): the original's code under Unicorn, no ports",
                      proved={f: dict(engine='original', **v) for f, v in PROVEN_FLOWS.items()}),
            exclusion='the stack segment below SP at the decision: linear [SS*16, SS*16+SP)',
            per_flow={f: dict(answer=o['answer'], keys_sha256=hashlib.sha256(json.dumps(o['keys']).encode()).hexdigest(),
                              key_count=len(o['keys']), regs=o['regs'],
                              original_memory_sha256=hashlib.sha256(o['memory']).hexdigest(),
                              proved_memory_sha256=hashlib.sha256(p['memory']).hexdigest(),
                              keys_equal=o['keys'] == p['keys'], decision=o['decision'],
                              summary_at_decision={a: v for a, v in p.get('summary_at_decision', {}).items()
                                                   if v['proved'] or v['nested']},
                              summary_at_kickoff={a: v for a, v in (p.get('summary_at_kickoff') or {}).items()
                                                  if v['proved'] or v['nested']})
                      for f, (o, p) in cls.records.items()},
            original=dict(entry_image_sha256=cls.image.sha256(), fixture=cls.fixture,
                          context=cls.context),
            fixtures={str(fixtures_py.relative_to(root)): sha(fixtures_py)},
            port={str(q.relative_to(root)): sha(q) for q in sorted((root / 'runtime/original_match').rglob('*.py'))},
            source={str(Path(__file__).resolve().relative_to(root)): sha(Path(__file__).resolve())},
            implementation=sys.implementation.name)
        stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        cls.receipt_path = root / 'experiments/E040-route-fixture-writes/out/T132' / f'proven-{stamp}-{os.getpid()}.json'
        with cls.receipt_path.open('x') as f:
            json.dump(receipt, f, indent=1, sort_keys=True, default=str)
            f.write('\n')
        cls.copy = copy

    def test_the_four_flows_agree_with_the_original_under_the_armed_prover(self):
        self.assertEqual(self.errors, {})
        self.assertIsNone(self.failure)
        self.assertEqual(set(self.result), set(PROVEN_FLOWS))
        two = self.records['two_swaps'][0]['decision']
        self.assertEqual(len(self.records['two_swaps'][0]['answer']['substitutions']), 2)
        for off, on in self.records['two_swaps'][0]['answer']['substitutions']:
            self.assertTrue(on in two['eleven'] and off not in two['eleven'])
        (off, on), = self.records['pool'][0]['answer']['substitutions']
        self.assertTrue(on in self.records['pool'][0]['decision']['eleven'] and off in self.records['pool'][0]['decision']['pool'])
        self.assertEqual(self.records['tactics'][0]['decision']['tactics'] ^ 0x80, self.records['none'][0]['decision']['tactics'])
        self.assertEqual([self.result[f]['decision_context'] for f in PROVEN_FLOWS],
                         ['pre_match', 'pre_match', 'pre_match', 'half_time'])

    def test_sensitive_controls_fail(self):
        records = self.records
        omitted = {f: r for f, r in records.items() if f != 'pool'}
        with self.assertRaisesRegex(AssertionError, 'not the four'):
            _proven_compare(omitted)
        for flow in PROVEN_FLOWS:
            with self.subTest(flow=flow):
                original, proved = records[flow]
                lo, hi = _proven_excluded(original['regs'])
                for at in (lo - 1, hi, self.image.DS * 16 + 0x0C1B):       # either side of the exclusion, a DS byte
                    corrupt = bytearray(proved['memory']); corrupt[at] ^= 0xFF
                    with self.assertRaisesRegex(AssertionError, f'outside the excluded stack at linear 0x{at:05X}'):
                        _proven_compare(dict(records, **{flow: (original, dict(proved, memory=bytes(corrupt)))}))
                keys = self.copy.deepcopy(proved['keys']); keys[-1][1] ^= 1
                with self.assertRaisesRegex(AssertionError, 'key sequences differ'):
                    _proven_compare(dict(records, **{flow: (original, dict(proved, keys=keys))}))
                with self.assertRaisesRegex(AssertionError, 'key sequences differ'):
                    _proven_compare(dict(records, **{flow: (original, dict(proved, keys=proved['keys'][:-1]))}))
                summary = self.copy.deepcopy(proved['summary_at_decision'])
                site = next(iter(PROVEN_COUNTS[flow][0]))
                summary[site]['proved'] += 1
                with self.assertRaisesRegex(AssertionError, 'proved/nested calls'):
                    _proven_compare(dict(records, **{flow: (original, dict(proved, summary_at_decision=summary))}))
        # The declared exclusion is the only tolerance, and the run did not need it: the memory is equal throughout.
        self.assertTrue(all(v['full_memory_equal'] and v['excluded_bytes_differing'] == 0 for v in self.result.values()))

    def test_the_armed_proof_catches_a_wrong_port_at_each_select_site(self):
        """The per-call boundary bites: a seeded port defect at DEA6 (the swap) or at its pool gate (DBFA's call)
        raises ProofError in the flows that reach it."""
        from original_match.port.prove import ProofError
        for flow, variant in (('two_swaps', 'squad-mark-clear-omitted'), ('two_swaps', 'squad-word-swap-omitted'),
                              ('pool', 'pool-gate-omitted')):
            with self.subTest(flow=flow, variant=variant):
                with self.assertRaisesRegex(ProofError, '0791:DEA6'):
                    _proven_drive(self.image, self.context, self.fixture, flow, True,
                                  ports=[f'selection.{variant}', 'assistant'])

    def test_the_receipt_is_written_once_and_binds_its_inputs(self):
        import json
        receipt = json.loads(self.receipt_path.read_text())
        self.assertTrue(receipt['passed'])
        self.assertIn('runtime/original_match/port/prove.py', receipt['port'])
        self.assertIn('tests/test_route_prematch_input_t132.py', receipt['source'])
        self.assertEqual(receipt['original']['entry_image_sha256'], self.image.sha256())
        with self.assertRaises(FileExistsError):
            self.receipt_path.open('x')


if __name__ == '__main__':
    unittest.main()
