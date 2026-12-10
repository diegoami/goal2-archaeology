"""T144 (#748): the year rollover on the sealed port.

`unit`: 80DA's year branch (new stages 2 and 5) proved against the original under Unicorn by the Prover, on the
published E006 image with declared byte fixtures, as T124f proved its in-season path (tests/test_port_in_season_ageing.py);
each falsifier is caught. The round's end at stage 8 now goes on into stage_end 8208, and a state at the old
deferred boundary is refused before anything runs.
"""
import unittest

from tests.test_port_stages import _Calls
import tests.test_port_in_season_ageing  # noqa: F401  (RET's ageing return sites, T124f)
from original_match import port
from original_match.port import Registry, ageing as A
from original_match.port.engine import PortMachine
from original_match.machine import MEM_SIZE

COUNTRY_SIZE = 0xBF
HISTORY, HISTORY_TO, HISTORY_LEN = 0x3B, 0x41, 0x36


def specs(variant=None):
    """T124f's ageing closure plus the year branch's own callees: Move 214B:003C and FillChar 214B:0018."""
    wanted = set(A.PORTS.entries) | {'214B:06B1', '1771:0B77', '1771:10E7', '1771:3431', '1771:3558', '1771:2FFB',
                                     '1771:33CD', '23E4:08DF', '214B:0C79', '214B:0CA1', '214B:003C', '214B:0018'}
    result = []
    for reg, _ in port.load(['all']):
        sub = Registry(reg.name, reg.doc)
        for address, e in reg.entries.items():
            if address in wanted:
                assert not e.stub
                sub._add(e)
        if sub.entries:
            sub.variants = dict(reg.variants)
            result.append((sub, variant if reg.name == 'ageing' else None))
    assert {a for reg, _ in result for a in reg.entries} == wanted
    return result


def country_at(m, c):
    return m.far(0xA917) + COUNTRY_SIZE * c


def managed(m):
    """The countries whose manager byte +0x2E is a manager (0x81..), as 0B77 decides it on this image."""
    return [c for c in range(1, 129) if m.read(country_at(m, c) + 0x2E, 1)[0] > 0x80]


def best_at(m, c, old40):
    return m.far(0xA923) + 0x19 + 6 * old40 + m.read(country_at(m, c) + 0x2E, 1)[0] - 0x80


class YearBranch(_Calls):
    """80DA at a new stage 2 or 5, port against original (Prover), then the year's writes checked one by one."""

    def age(self, stage, old40, result, best, *, variant=None):
        saved = {}

        def before(m):
            g = m.far(0xA923)
            m.write(g + 0x3C, bytes([stage]))
            m.write(g + 0x40, bytes([old40]))
            saved['managed'] = managed(m)
            assert saved['managed'], 'the E006 image has a managed country'
            c = saved['managed'][0]
            m.write(country_at(m, c) + HISTORY, bytes([result]))
            m.write(best_at(m, c, old40), bytes([best]))
            computer = next(k for k in range(1, 129) if k not in saved['managed'])
            m.write(country_at(m, computer) + HISTORY, bytes([0x7F]))    # a computer country's result: never a best
            saved['computer'] = computer
            saved['year'] = m.word_at(g + 0x38)
            saved['countries'] = [m.read(country_at(m, k), COUNTRY_SIZE) for k in range(1, 129)]
            saved['game'] = m.read(g, 0x10E)
        m, p = self.call('1771:80DA', (), specs=specs(variant), before=before)
        return m, p, saved

    def test_year_branch_writes_the_year_best_and_history(self):
        for stage, old40 in ((5, 0), (2, 1)):          # 4 -> 5 (old +0x40 = 0), 8 -> 2 (old +0x40 = 1)
            for result, best, want in ((9, 3, 9), (3, 9, 9), (6, 6, 6)):
                with self.subTest(stage=stage, result=result, best=best):
                    m, p, saved = self.age(stage, old40, result, best)
                    self.proved(p, '1771:80DA')
                    g = m.far(0xA923)
                    self.assertEqual(m.word_at(g + 0x38), (saved['year'] + 1) & 0xFFFF)
                    c = saved['managed'][0]
                    self.assertEqual(m.read(best_at(m, c, old40), 1)[0], want)
                    for k in range(1, 129):
                        old, new = saved['countries'][k - 1], m.read(country_at(m, k), COUNTRY_SIZE)
                        self.assertEqual(new[HISTORY_TO:HISTORY_TO + HISTORY_LEN], old[HISTORY:HISTORY + HISTORY_LEN])
                        self.assertEqual(new[HISTORY:HISTORY + 6], bytes(6))
                    # the game block: only the year word and the managed best byte change
                    after = m.read(g, 0x10E)
                    changed = {i for i in range(0x10E) if after[i] != saved['game'][i]}
                    allowed = {0x38, 0x39, best_at(m, c, old40) - g}
                    self.assertLessEqual(changed, allowed)

    def test_in_season_stages_take_no_year_branch(self):
        for stage in (3, 7):
            with self.subTest(stage=stage):
                m, p, saved = self.age(stage, 0, 9, 3)
                self.proved(p, '1771:80DA')
                self.assertEqual(m.word_at(m.far(0xA923) + 0x38), saved['year'])
                c = saved['managed'][0]
                self.assertEqual(m.read(country_at(m, c) + HISTORY, 1)[0], 9)

    def test_year_falsifiers_are_caught(self):
        from original_match.port.prove import ProofError
        for variant, stage, result, best in (('year-word-dropped', 5, 9, 3),
                                             ('history-shift-reversed', 5, 9, 3),
                                             ('best-result-inclusive', 2, 6, 6),
                                             ('best-result-computer', 5, 9, 3),
                                             ('year-branch-in-season', 3, 9, 3)):
            with self.subTest(variant=variant), self.assertRaises(ProofError):
                self.age(stage, 1 if stage == 2 else 0, result, best, variant=variant)


class RoundEnd(unittest.TestCase):
    def test_stage8_last_round_goes_on_into_stage_end(self):
        """[T144] The port body 000E:70B9 at stage 8, rounds 1, cursor = count now calls stage_end 8208 (T123's
        deferred stop is gone); the same frame as T124f's StageEightTerminalGuard, which asserted the opposite."""
        m = PortMachine(bytearray(MEM_SIZE), 0)
        m.wr(0xA923, 0x100)
        m.wr(0xA925, 0x5000)
        m.write(0x50100 + 0x3C, bytes([8, 1]))
        m.write(0x50100 + 0x26, (7).to_bytes(2, 'little'))
        m.write(0x50100 + 0x28, (7).to_bytes(2, 'little'))
        for n, v in [('ss', 0x7000), ('sp', 0x3000), ('bp', 0x3F00), ('ds', m.DS), ('es', m.DS),
                     ('cs', m.seg(0xE)), ('eip', 0x70B9), ('ax', 0xCAFE)]:
            m.set_reg(n, v)
        entered = []

        def stage_end(replay):
            entered.append(True)
            m.stop('1771:8208 entered')
        loaded = []
        for reg, variant in port.load(['all']):
            real = port.Registry(reg.name, reg.doc)
            for entry in reg.entries.values():
                if entry.stub is None:
                    real._add(entry)
            if real.entries:
                loaded.append((real, variant))
        port.install(m, loaded)
        m.at('1771:8208', stage_end)
        from original_match.port.mem import PortError
        try:
            m.run(m.lin('1771:8208') + 1, fresh=True)
        except PortError:
            pass
        self.assertEqual(entered, [True])


class OldBoundary(unittest.TestCase):
    def test_a_state_at_the_old_deferred_boundary_is_refused_before_anything_runs(self):
        """T123's boundary (stage 4 or 8's last round played, 8208 not run) is refused by both entries, the state
        unchanged; one round earlier (rounds 2) is not that boundary."""
        import json
        from original_match import route
        from tests.test_route_sealed import terminal_state
        for stage in (4, 8):
            with self.subTest(stage=stage):
                state, tables = terminal_state(stage)
                before = json.dumps(state, sort_keys=True)
                for entry in (route.play_round, route.play_action):
                    with self.assertRaises(ValueError) as caught:
                        entry(state, tables)
                    self.assertEqual(str(caught.exception), route.DEFERRED)
                    self.assertEqual(json.dumps(state, sort_keys=True), before)
                image = route.Image.from_state(state, tables)
                self.assertTrue(route._deferred_image(image))
                game = image.far(0xA923)
                image.memory[game + 0x3D] = 2                       # control: rounds 2 is not the boundary
                self.assertFalse(route._deferred_image(image))


class Records(unittest.TestCase):
    """[T144 Done-when 2-4] E042's committed records: for each season, the verdict recomputed from the rows equals the
    committed one and is `equal`; one changed digest of a port press, a crossing that differs, or a crossing input
    that is not the original's state before the press each fail it (sensitive controls)."""
    LABELS = ("1990", "1992")

    @classmethod
    def setUpClass(cls):
        import importlib.util
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("e042_season", root / "experiments/E042-year-rollover/season.py")
        cls.S = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.S)

    def load(self, label):
        import json
        S = self.S
        cross = json.loads((S.OUT / f"{label}-crossing.json").read_text())
        return S.rows(label, "original"), S.rows(label, "port"), cross

    def test_each_season_crosses_the_year_equal_to_the_original(self):
        import json
        for label in self.LABELS:
            with self.subTest(label=label):
                o, p, cross = self.load(label)
                result = self.S.judge(label, o, p, cross)
                self.assertEqual(result, json.loads((self.S.OUT / f"{label}-verdict.json").read_text()))
                self.assertTrue(result["equal"])
                self.assertIn(tuple(result["stage"]), ((4, 5), (8, 2)))

    def test_sensitive_controls(self):
        import copy
        for label in self.LABELS:
            o, p, cross = self.load(label)
            n = next(r["press"] for r in o if r.get("wrapped"))
            for what in ("port digest", "crossing", "crossing input"):
                with self.subTest(label=label, what=what):
                    o2, p2, c2 = copy.deepcopy(o), copy.deepcopy(p), copy.deepcopy(cross)
                    if what == "port digest":
                        digest = p2[n]["fields"]["players"]
                        p2[n]["fields"]["players"] = ("0" if digest[0] != "0" else "1") + digest[1:]
                    elif what == "crossing":
                        c2["equal"] = False
                    else:
                        c2["input_sha256"] = o[n]["state_sha256"]
                    self.assertFalse(self.S.judge(label, o2, p2, c2)["equal"])


if __name__ == '__main__':
    unittest.main()
