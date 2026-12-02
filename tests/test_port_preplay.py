"""T140a: the Play action's pre-step leaves 1771:4CF7 and 000E:544D against the original under Unicorn.

Each case runs the original and the port side by side on the published E006 image (tests.test_port_stages._Calls) with
declared byte and word fixtures, never optional private captures. The routine's draws are made under seeds that reach each
branch; a falsifier variant must be caught as a difference.
"""
import unittest

from tests.test_port_stages import _Calls, RET
from original_match.match import SS_PARAGRAPH
from original_match.port import preplay as P

RET.update({'1771:4CF7': '000E:574A', '000E:544D': '000E:57D3', '1771:1B2E': '000E:5733', '000E:54F0': '000E:57A9', '000E:50D4': '000E:5721', '000E:56F3': '000E:589A', '000E:57E5': '000E:7788', '000E:5AC5': '000E:5D90', '000E:5CF4': '000E:77AC'})
SEED = 0x7B62
PARENT = 0x3F00                                    # the caller's frame: its locals and arguments, above the callee's


def player_byte(m, word, value):
    m.write(m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * word) & 0xFFFF), bytes([value & 255]))


def fixture(m, seed, active=None):
    m.wr(SEED, seed)
    for word, value in (active or {}).items():
        player_byte(m, word, value)


def screen_buffers(m):
    """DS:A96A and DS:A96E: the two 4000-byte screen buffers 000E:05F6 copies between, in free guest memory (the
    published match state has none set)."""
    m.wr(0xA96A, 0x0000)
    m.wr(0xA96C, 0x6000)
    m.wr(0xA96E, 0x0000)
    m.wr(0xA970, 0x6100)


def answer_key_waits(m):
    """214B:08DD (the news key wait) answered at its first poll with Esc, the kit's policy (T59 attach): the same site
    fires in the original and the port, so it is compared."""
    def read(replay):
        m.wr(0xA976, 0x1B1B)
        m.return_from(True)
    m.at('214B:08DD', read)


def parent_frame(m, flag, word, club):
    base = m.seg(SS_PARAGRAPH) * 16 + PARENT
    m.write(base - 0xC, bytes([flag]))
    m.write(base - 9, word.to_bytes(2, 'little'))
    m.write(base + 4, club.to_bytes(2, 'little'))


def choice_of(m):
    """Which news call 544D made, from the six argument words it left below its frame (the callee popped them, the
    bytes stay): CS:5429 and 5437 (first), CS:5438 and 5437 (second), the club and CS:5447 (third)."""
    base = m.seg(SS_PARAGRAPH) * 16 + 0x3DF2
    words = {int.from_bytes(m.read(base + 2 * i, 2), 'little') for i in range(6)}
    return 'third' if 0x5447 in words else 'first' if 0x5429 in words else 'second' if 0x5438 in words else None


class Entries(unittest.TestCase):
    def test_the_listing_abis_of_the_ten_ports(self):
        self.assertEqual({a: e.ret for a, e in P.PORTS.entries.items()},
                         {'1771:4CF7': 'retf', '000E:544D': 'ret 2', '1771:1B2E': 'retf 6', '000E:54F0': 'ret 4', '000E:50D4': 'ret 4', '000E:56F3': 'ret 6', '000E:57E5': 'ret 2', '000E:5AC5': 'ret 2', '000E:5CF4': 'ret 2',
                          '000E:772A': 'ret'})


class FindFreeSlot(_Calls):
    def run_case(self, seed, active=None, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)
        return self.call('1771:4CF7', (), specs=specs, before=lambda m: fixture(m, seed, active))

    def test_the_published_state_under_many_seeds(self):
        for seed in range(0, 0x4000, 0x1F1):
            with self.subTest(seed=seed):
                m, p = self.run_case(seed)
                self.proved(p, '1771:4CF7')

    def test_a_full_first_scan_comes_back_to_the_draw_and_draws_again(self):
        full = {w: 1 for w in range(0xA00, 0xBF5)}
        full[0x0777] = 0                          # one free record outside the first scan: the second scan ends there
        for seed in (0x0101, 0x2222, 0x7777):
            with self.subTest(seed=seed):
                m, p = self.run_case(seed, full)
                self.proved(p, '1771:4CF7')

    def test_the_first_scan_wraps_from_the_top_word_to_0xA01(self):
        top = {w: 1 for w in range(0xA01, 0xBF5)}
        top[0xA05] = 0
        for seed in range(0, 0x9000, 0x2111):
            with self.subTest(seed=seed):
                m, p = self.run_case(seed, top)
                self.proved(p, '1771:4CF7')

    def test_an_empty_record_right_after_the_draw_is_returned(self):
        empty = {w: 0 for w in range(0xA01, 0xBF5)}
        m, p = self.run_case(0x1234, empty)
        self.proved(p, '1771:4CF7')


    def test_the_wrap_limit_falsifier_is_caught(self):
        from original_match.port.prove import ProofError
        top = {w: 1 for w in range(0xA01, 0xBF5)}
        top[0xA05] = 0
        caught = 0
        for seed in range(0x0300, 0x1F00, 0x1D3):
            try:
                self.run_case(seed, top, variant='pick-wrap-limit-off-by-one')
            except ProofError:
                caught += 1
        self.assertGreater(caught, 0, 'a scan that reaches 0xBF4 wraps there: one slot late is a difference')


class RankTableInsert(_Calls):
    WORD, COUNTRY = 2603, 3
    TABLE = (100, 90, 80, 70, 60, 50, 40, 30, 20, 10)

    def run_case(self, value, flag=1, table=TABLE, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            base = m.far(0xA93B if flag else 0xA937) + self.COUNTRY * 0x8C
            for i, v in enumerate(table, 1):
                m.write(base + i * 0xE - 0x8E, v.to_bytes(2, 'little'))
                m.write(base + i * 0xE - 0x8C + 1, bytes([0x41 + i]) * 10)          # a name, to show the shift
            record = m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * self.WORD) & 0xFFFF)
            m.write(record + (0xA if flag else 8), value.to_bytes(2, 'little'))
        m, p = self.call('1771:1B2E', (self.WORD, self.COUNTRY, flag), specs=specs, before=before)
        base = m.far(0xA93B if flag else 0xA937) + self.COUNTRY * 0x8C
        return m, p, [int.from_bytes(m.read(base + i * 0xE - 0x8E, 2), 'little') for i in range(1, 11)]

    def test_every_insert_position_equals_the_original_for_both_tables(self):
        for flag in (1, 0):
            for value in (1000, 100, 95, 90, 55, 11, 10, 9, 0):
                with self.subTest(flag=flag, value=value):
                    m, p, after = self.run_case(value, flag)
                    self.proved(p, '1771:1B2E')
                    if value >= 10:
                        self.assertIn(value, after)
                    else:
                        self.assertEqual(tuple(after), self.TABLE)

    def test_an_empty_table_takes_the_first_entry_and_zero_ties_insert(self):
        for table in ((0,) * 10, (5,) * 10, (65535,) * 10):
            for value in (0, 5, 65535):
                with self.subTest(table=table[0], value=value):
                    m, p, after = self.run_case(value, 1, table)
                    self.proved(p, '1771:1B2E')

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        with self.assertRaises(ProofError):
            self.run_case(90, 1, variant='rank-compare-inclusive-dropped')
        with self.assertRaises(ProofError):
            self.run_case(95, 1, variant='rank-shift-short')


class CreateManagedReplacement(_Calls):
    RETIREE, NEW, COUNTRY, MANAGER = 2603, 2729, 5, 1

    def frame(self, m):
        base = m.seg(SS_PARAGRAPH) * 16 + PARENT
        m.write(base - 9, self.NEW.to_bytes(2, 'little'))
        m.write(base + 4, self.COUNTRY.to_bytes(2, 'little'))
        m.write(base - 7, self.MANAGER.to_bytes(2, 'little'))

    def rating(self, m, word, value):
        m.write(m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * word + 1) & 0xFFFF), bytes([value]))

    def ratings(self, m, squad_below, pool_below):
        """Rating byte +1 of the squad's twenty and the pool's eighty: `below` of each set low (below any threshold, 4
        or more), the rest high."""
        countries = m.far(0xA917) + 0xBF * self.COUNTRY
        for k in range(20):
            self.rating(m, m.word_at(countries + 2 * k), 0 if k < squad_below else 255)
        seg, off, first = m.rd(0xA929), m.rd(0xA927), m.rd(0x6D18 + 2 * self.MANAGER)
        for k in range(80):
            self.rating(m, m.word_at(seg * 16 + ((off + 2 * (first + k)) & 0xFFFF)), 0 if k < pool_below else 255)

    def run_case(self, seed, position=2, squad_below=None, pool_below=None, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            self.frame(m)
            self.rating(m, self.RETIREE, 100)
            record = m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * self.RETIREE + 7) & 0xFFFF)
            m.write(record, bytes([position]))
            if squad_below is not None:
                self.ratings(m, squad_below, pool_below or 0)
        return self.call('000E:54F0', (self.RETIREE, PARENT), specs=specs, before=before, sp=0x3E00, bp=0x3E80)

    def test_the_published_ratings_under_many_seeds_and_positions(self):
        for position in (0, 1, 3):
            for seed in range(0, 0x3000, 0x1A5):
                with self.subTest(position=position, seed=seed):
                    m, p = self.run_case(seed, position)
                    self.proved(p, '000E:54F0')

    def test_the_count_around_twenty_decides_the_strength_draw(self):
        for squad_below, pool_below in ((0, 0), (19, 0), (20, 0), (10, 10), (10, 9), (0, 20), (0, 80)):
            with self.subTest(squad_below=squad_below, pool_below=pool_below):
                m, p = self.run_case(0x0555, 2, squad_below, pool_below)
                self.proved(p, '000E:54F0')

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for variant, args in (('replacement-first-draw-dropped', (0x0555, 2)),
                              ('replacement-pool-count-dropped', (0x0555, 2, 10, 10)),
                              ('replacement-count-limit-off-by-one', (0x0555, 2, 19, 0))):
            with self.subTest(variant=variant), self.assertRaises(ProofError):
                self.run_case(*args, variant=variant)


class RetirementNews(_Calls):
    WORD, CLUB = 2603, 5

    def run_case(self, seed, caps=0, goals=0, age=34, rating=100, position=2, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            parent_frame(m, 0, 0, self.CLUB)
            record = m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * self.WORD) & 0xFFFF)
            m.write(record + 1, bytes([age]))
            m.write(record + 3, bytes([rating]))
            m.write(record + 6, bytes([position]))
            m.write(record + 8, caps.to_bytes(2, 'little'))
            m.write(record + 0xA, goals.to_bytes(2, 'little'))
        m, p = self.call('000E:50D4', (self.WORD, PARENT), specs=specs, before=before, sp=0x3E00, bp=0x3E80)
        return m, p, m.read(m.seg(SS_PARAGRAPH) * 16 + PARENT - 0xC, 1)[0]

    def test_every_branch_of_the_page_under_many_seeds(self):
        flags = set()
        for rating in (100, 255):                  # the flag set (the page only) and clear (the right column too)
            for caps, goals in ((0, 0), (1, 1), (2, 2), (5, 9), (7, 0), (8, 3), (30, 30)):
                for seed in range(0, 0x4000, 0x4C3):
                    with self.subTest(rating=rating, caps=caps, goals=goals, seed=seed):
                        m, p, flag = self.run_case(seed, caps, goals, rating=rating)
                        self.proved(p, '000E:50D4')
                        flags.add(flag)
        self.assertEqual(flags, {0, 1}, 'both verdicts of the rating test are reached')

    def test_the_flag_follows_the_rating_against_the_country(self):
        verdicts = set()
        for rating in (0, 60, 127, 128, 200, 255):
            with self.subTest(rating=rating):
                m, p, flag = self.run_case(0x0311, 9, 2, rating=rating)
                self.proved(p, '000E:50D4')
                verdicts.add(flag)
        self.assertEqual(verdicts, {0, 1})

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for variant, kw in (('retire-news-draw-dropped', {}), ('retire-news-flag-inverted', {}),
                            ('retire-news-age-text-dropped', {})):
            caught = 0
            for seed in range(0, 0x4000, 0x2C3):
                try:
                    self.run_case(seed, 9, 2, variant=variant, **kw)
                except ProofError:
                    caught += 1
            with self.subTest(variant=variant):
                self.assertGreater(caught, 0)


def squad_words(m, country):
    countries = m.far(0xA917) + 0xBF * country
    return [m.word_at(countries + 2 * k) for k in range(20)]


def pool_words(m, manager):
    seg, off, first = m.rd(0xA929), m.rd(0xA927), m.rd(0x6D18 + 2 * manager)
    return [m.word_at(seg * 16 + ((off + 2 * (first + k)) & 0xFFFF)) for k in range(80)]


def set_record(m, word, **fields):
    base = m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * word) & 0xFFFF)
    for name, value in fields.items():
        offset = int(name[1:], 16)
        m.write(base + offset, int(value).to_bytes(2 if name == 'p8' or name == 'pA' else 1, 'little'))


def retire(m, word):
    """Make 1771:7F40 retire the record: its age far past the limit with no caps."""
    set_record(m, word, p1=250, p8=0)


def keep(m, word):
    set_record(m, word, p1=20, p2=28, p8=1)


class ReplaceRetiree(_Calls):
    RETIREE, NEW, COUNTRY, MANAGER, SLOT = 2603, 2729, 5, 1, 7

    def frame(self, m, pool):
        base = m.seg(SS_PARAGRAPH) * 16 + PARENT
        m.write(base - 1, b'\x00')
        m.write(base - 3, self.SLOT.to_bytes(2, 'little'))
        m.write(base - 7, self.MANAGER.to_bytes(2, 'little'))
        m.write(base - 9, self.NEW.to_bytes(2, 'little'))
        m.write(base - 0xC, b'\x00')
        m.write(base - 0xD, bytes([pool]))
        m.write(base + 4, self.COUNTRY.to_bytes(2, 'little'))

    def run_case(self, seed, announced, pool, position=2, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            screen_buffers(m)
            answer_key_waits(m)
            self.frame(m, pool)
            set_record(m, self.RETIREE, p7=position)
        return self.call('000E:56F3', (self.RETIREE, announced, PARENT), specs=specs, before=before,
                         sp=0x3E00, bp=0x3E80)

    def test_every_branch_equals_the_original(self):
        for announced in (0, 1):
            for pool in (0, 1):
                for seed in range(0, 0x3000, 0x6A1):
                    with self.subTest(announced=announced, pool=pool, seed=seed):
                        m, p = self.run_case(seed, announced, pool)
                        self.proved(p, '000E:56F3')

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for variant in ('retirement-flag-write-dropped', 'retirement-announce-dropped', 'retiree-record-not-cleared'):
            with self.subTest(variant=variant), self.assertRaises(ProofError):
                self.run_case(0x0555, 1, 0, variant=variant)


class ManagedRetirementScan(_Calls):
    COUNTRY, MANAGER = 5, 1

    def run_case(self, seed, squad_retiree=None, pool_retiree=None, year=1, flag=0, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            screen_buffers(m)
            answer_key_waits(m)
            game = m.far(0xA923)
            m.write(game + 0x38, year.to_bytes(2, 'little'))
            m.write(game + 0x4D + self.MANAGER, bytes([flag]))
            m.write(game + 0x13 + self.MANAGER, b'\x00')
            m.write(m.far(0xA917) + 0xBF * self.COUNTRY + 0x2E, bytes([0x80 + self.MANAGER]))
            for word in squad_words(m, self.COUNTRY) + pool_words(m, self.MANAGER):
                keep(m, word)
            if squad_retiree is not None:
                retire(m, squad_words(m, self.COUNTRY)[squad_retiree])
            if pool_retiree == 'all':
                for word in pool_words(m, self.MANAGER):
                    retire(m, word)
            elif pool_retiree is not None:
                retire(m, pool_words(m, self.MANAGER)[pool_retiree])
        return self.call('000E:57E5', (self.COUNTRY,), specs=specs, before=before)

    def test_the_three_outcomes_and_the_two_returns_to_zero(self):
        cases = [dict(), dict(year=0), dict(flag=1), dict(squad_retiree=0), dict(squad_retiree=19),
                 dict(squad_retiree=7, pool_retiree=3), dict(pool_retiree=0), dict(pool_retiree=79),
                 dict(pool_retiree=40), dict(squad_retiree=3, flag=1)]
        for case in cases:
            for seed in (0x0101, 0x3333):
                with self.subTest(case=case, seed=seed):
                    m, p = self.run_case(seed, **case)
                    self.proved(p, '000E:57E5')

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for variant, case in (('scan-squad-ends-early', dict(squad_retiree=19)),
                              ('scan-pool-start-not-decremented', dict(pool_retiree='all'))):
            caught = 0
            for seed in range(0, 0x4000, 0x4C7):
                try:
                    self.run_case(seed, variant=variant, **case)
                except ProofError:
                    caught += 1
            with self.subTest(variant=variant):
                self.assertGreater(caught, 0)


class FinalsSquadPage(_Calls):
    COUNTRY = 5

    def run_case(self, seed, host_flag=0, other_is_country=False, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            screen_buffers(m)
            answer_key_waits(m)
            parent_frame(m, 0, 0, self.COUNTRY)
            game, country = m.far(0xA923), m.far(0xA917) + 0xBF * self.COUNTRY
            m.write(game + 1, b'\x01')
            m.write(game + 0x40, bytes([host_flag]))
            other = self.COUNTRY if other_is_country else self.COUNTRY + 1
            if host_flag:
                m.write(game + 0x36, other.to_bytes(2, 'little'))
            else:
                continent = m.read(country + 0x2C, 1)[0]
                m.write(game + 0x2C + 2 * continent, other.to_bytes(2, 'little'))
        m, p = self.call('000E:5AC5', (PARENT,), specs=specs, before=before, sp=0x3E00, bp=0x3E80)
        return m, p, m.read(m.far(0xA923) + 0x41 + 1, 1)[0]

    def test_the_host_and_rival_pages_under_many_seeds(self):
        for host_flag in (0, 1):
            for other_is_country in (True, False):
                for seed in range(0, 0x3000, 0x5A9):
                    with self.subTest(host_flag=host_flag, other_is_country=other_is_country, seed=seed):
                        m, p, flag = self.run_case(seed, host_flag, other_is_country)
                        self.proved(p, '000E:5AC5')
                        self.assertEqual(flag, 1)

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        with self.assertRaises(ProofError):
            self.run_case(0x0555, variant='finals-flag-write-dropped')
        caught = 0
        for seed in range(0, 0x3000, 0x5A9):
            try:
                self.run_case(seed, variant='finals-heading-draw-dropped')
            except ProofError:
                caught += 1
        self.assertGreater(caught, 0)


class FinalsSquadNews(_Calls):
    COUNTRY, MANAGER = 5, 1

    def run_case(self, seed, kind=3, found=True, f13=0, f41=0, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            screen_buffers(m)
            answer_key_waits(m)
            game = m.far(0xA923)
            m.write(game + 1, b'\x03')
            m.write(game + 0x13 + self.MANAGER, bytes([f13]))
            m.write(game + 0x41 + self.MANAGER, bytes([f41]))
            m.write(m.far(0xA917) + 0xBF * self.COUNTRY + 0x2E, bytes([0x80 + self.MANAGER]))
            m.wr(0x9B43, 5)
            m.write(m.far(0xA92B) + 5 * 8 - 6, bytes([kind]))

            def find(replay):
                m.set_reg('ax', (m.reg('ax') & 0xFF00) | int(found))
                m.return_from(True)
            m.at('1771:55FC', find)
        m, p = self.call('000E:5CF4', (self.COUNTRY,), specs=specs, before=before)
        return m, p, (m.reg('ax') & 0xFF, m.read(m.far(0xA923) + 1, 1)[0])

    def test_the_kind_set_the_flags_and_the_search(self):
        outcomes = set()
        for kind in (3, 7, 0, 1, 2, 4, 5, 6, 8):
            for found, f13, f41 in ((True, 0, 0), (False, 0, 0), (True, 1, 0), (True, 0, 1)):
                with self.subTest(kind=kind, found=found, f13=f13, f41=f41):
                    m, p, out = self.run_case(0x0311, kind, found, f13, f41)
                    self.proved(p, '000E:5CF4')
                    outcomes.add(out[0])
                    self.assertEqual(out[1], 3, 'the borrowed manager byte is put back')
        self.assertEqual(outcomes, {0, 1})

    def test_the_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        with self.assertRaises(ProofError):
            self.run_case(0x0311, variant='finals-manager-restore-dropped')
        with self.assertRaises(ProofError):
            self.run_case(0x0311, kind=3, variant='finals-window-test-inverted')


class RetirementNewsChoice(_Calls):
    def run_case(self, seed, flag=1, word=2603, club=5, variant=None):
        specs = ('preplay',) if variant is None else (f'preplay.{variant}',)

        def before(m):
            fixture(m, seed)
            parent_frame(m, flag, word, club)
        m, p = self.call('000E:544D', (PARENT,), specs=specs, before=before, sp=0x3E00, bp=0x3E80)
        return m, p, choice_of(m)

    def test_the_three_choices_and_the_flag_off_return(self):
        got = set()
        for seed in range(0, 0x5000, 0x13B):
            with self.subTest(seed=seed):
                m, p, seen = self.run_case(seed)
                self.proved(p, '000E:544D')
                got.add(seen)
        self.assertEqual(got, {'first', 'second', 'third'}, 'the seeds reach the three choices')
        m, p, seen = self.run_case(7, flag=0)
        self.proved(p, '000E:544D')

    def test_the_draw_and_text_order_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for seed in range(0, 0x5000, 0x13B):
            with self.subTest(variant='news-draw-dropped', seed=seed), self.assertRaises(ProofError):
                self.run_case(seed, variant='news-draw-dropped')
        swapped = 0
        for seed in range(0, 0x5000, 0x13B):
            try:
                self.run_case(seed, variant='news-order-swapped')
            except ProofError:
                swapped += 1
        self.assertGreater(swapped, 0)


if __name__ == '__main__':
    unittest.main()
