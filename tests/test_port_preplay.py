"""T140a: the Play action's pre-step leaves 1771:4CF7 and 000E:544D against the original under Unicorn.

Each case runs the original and the port side by side on the published E006 image (tests.test_port_stages._Calls) with
declared byte and word fixtures, never optional private captures. The routine's draws are made under seeds that reach each
branch; a falsifier variant must be caught as a difference.
"""
import unittest

from tests.test_port_stages import _Calls, RET
from original_match.match import SS_PARAGRAPH
from original_match.port import preplay as P

RET.update({'1771:4CF7': '000E:574A', '000E:544D': '000E:57D3', '1771:1B2E': '000E:5733', '000E:54F0': '000E:57A9', '000E:50D4': '000E:5721'})
SEED = 0x7B62
PARENT = 0x3F00                                    # the caller's frame: its locals and arguments, above the callee's


def player_byte(m, word, value):
    m.write(m.rd(0xA91D) * 16 + ((m.rd(0xA91B) + 20 * word) & 0xFFFF), bytes([value & 255]))


def fixture(m, seed, active=None):
    m.wr(SEED, seed)
    for word, value in (active or {}).items():
        player_byte(m, word, value)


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
    def test_the_two_listing_abis(self):
        self.assertEqual({a: e.ret for a, e in P.PORTS.entries.items()},
                         {'1771:4CF7': 'retf', '000E:544D': 'ret 2', '1771:1B2E': 'retf 6', '000E:54F0': 'ret 4', '000E:50D4': 'ret 4'})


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
