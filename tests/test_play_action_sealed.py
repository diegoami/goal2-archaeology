"""T140e (#705): the sealed manager-menu Play action, press by press, against the original under Unicorn.

`Route(entry="play_action")` (T130: the original's own code under Unicorn) and `play_action()` (the sealed port, no
Unicorn) take the same published E006-r0001 state, declared in-memory changes and presses; after each press the sealed
step's state, its decisions and its status must equal the original's: the retirement-only press (a retiree replaced, no
round), the finals-squad-news press (no round), and the press that plays (the pending managed match, at the real
0791:F1F6 entry, the registers of the original's stop equal). The pre-step ports are proved one by one in
tests/test_port_preplay.py; this is the whole branch.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runtime"), str(ROOT / "tools"), str(ROOT / "tests")]
from original_match import route as R  # noqa: E402
from original_match.image import Image, GAME_PTR, FIXTURES_PTR  # noqa: E402
from original_match.machine import MEM_SIZE  # noqa: E402
from original_match.port.tables import load as load_tables  # noqa: E402

IMAGE = ROOT / ".cache" / "dl" / "e0afff6751747233-e006-1000-r0001.sav"
IMAGE_SHA = "e0afff6751747233f6ab8b9ba73dab0790b7509f15257ed7ae24f528b935657d"
PLAYERS_PTR, COUNTRIES_PTR = 0xA91B, 0xA917


class _Stopped(Exception):
    """The match is not played: the press is compared where it reaches the match."""


def _stop_at_the_match(route):
    def stop():
        regs = {k: route.m.reg(k) for k in ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp", "eflags", "cs",
                                              "ds", "es", "ss", "fs", "gs")}
        route.record.append(("stop", R.MATCH_AT, regs))
        raise _Stopped()
    route._match = stop
    return route


def _far(image, off):
    return image.rd(off + 2) * 16 + image.rd(off)


def with_a_retiree(image):
    """Year 1, the managed country's first squad player past retirement (age 60, no caps): 57E5's squad scan retires
    him (the T130 control's declared change)."""
    game = _far(image, GAME_PTR)
    image.memory[game + 0x38:game + 0x3A] = (1).to_bytes(2, "little")
    manager = image.memory[game + 1]
    country = image.memory[_far(image, 0xA91F) + (manager + 0x80) * 3]
    slot0 = int.from_bytes(image.memory[_far(image, COUNTRIES_PTR) + 0xBF * country:][:2], "little")
    player = _far(image, PLAYERS_PTR) + 0x14 * slot0
    image.memory[player + 1] = 60
    image.memory[player + 8:player + 10] = bytes(2)
    return image


def with_finals_kinds(image):
    """The fixtures from the cursor on are finals (kind 3): 5CF4's next managed fixture is in the set {3, 7}."""
    game = _far(image, GAME_PTR)
    cursor = int.from_bytes(image.memory[game + 0x26:game + 0x28], "little")
    fixtures = _far(image, FIXTURES_PTR)
    for index in range(cursor, cursor + 40):
        image.memory[fixtures + 8 * (index - 1) + 2] = 3
    return image


def with_two_managers(image):
    """The count [A923] + 0 is 2: the press for manager 1 is not for the last manager, so it moves on (77C4)."""
    image.memory[_far(image, GAME_PTR)] = 2
    return image


DEAD = R.ROUND_SP                      # SS:3EEC, below the press's SP 0x3EEE: the entry's word, then each call's pushes
RETURN_WORD = int(R.ACTION_END.split(":")[1], 16).to_bytes(2, "little")


class Sealed(unittest.TestCase):
    """[derived: T140e] The sealed branch keeps the original's frame (its calls push at SP 0x3EEC) and puts its entry
    word ACTION_END back in that dead slot when the press ends; the original leaves its last pushed word there. It is
    below SP and written by the next press before it is read, so the comparison sets the original's slot to the same
    word: it is the one byte pair of the memory the two presses do not share."""

    @classmethod
    def setUpClass(cls):
        import hashlib
        try:
            import unicorn  # noqa: F401
        except ImportError as exc:
            raise AssertionError("T140e's proofs need unicorn (pip install -r runtime/emul/requirements.txt)") from exc
        if not IMAGE.is_file():
            raise AssertionError(f"{IMAGE} is missing: gh release download E006 --pattern {IMAGE.name} --dir .cache/dl")
        cls.data = IMAGE.read_bytes()
        if hashlib.sha256(cls.data).hexdigest() != IMAGE_SHA:
            raise AssertionError(f"{IMAGE} is not the published E006-r0001 state")
        cls.tables = load_tables(ROOT / "static/goal-exe/tables")

    def image(self, *changes):
        image = Image.from_savestate(self.data)
        for change in changes:
            change(image)
        return image

    def state_of(self, route, dead=True):
        image = Image.__new__(Image)
        image.header, image.load, image.DS = route.header, route.m.load, route.m.DS
        image.memory = bytearray(route.m.read(0, MEM_SIZE) + route.tail)
        if dead:
            slot = (route.m.load + R.SS_PARAGRAPH) * 16 + DEAD
            image.memory[slot:slot + 2] = RETURN_WORD
        image.tables = self.tables
        return image.state(self.tables)

    def original(self, *changes):
        return R.Route(self.image(*changes), entry="play_action", match_entry=True)

    @staticmethod
    def press_original(route):
        try:
            route.call()
        except _Stopped:
            pass
        return [e for e in route.record if e[0] == "action"]

    def press_sealed(self, state):
        step = R.play_action(state, self.tables, R.DEFAULT_KEYS)
        return step, [e for e in step.record if e[0] == "action"]

    def test_the_retirement_only_press_equals_the_original(self):
        route = self.original(with_a_retiree)
        decisions = self.press_original(route)
        self.assertEqual(decisions, [("action", "retirements", 1)])
        step, got = self.press_sealed(self.image(with_a_retiree).state(self.tables))
        self.assertEqual((step.status, got), ("retirements", decisions))
        self.assertEqual(step.state, self.state_of(route))
        self.assertEqual((step.played_fixtures, step.match, step.continuation), ((), None, None))

    def test_the_finals_news_press_equals_the_original(self):
        route = self.original(with_finals_kinds)
        decisions = self.press_original(route)
        self.assertEqual(decisions, [("action", "retirements", 0), ("action", "finals_news", 1)])
        step, got = self.press_sealed(self.image(with_finals_kinds).state(self.tables))
        self.assertEqual((step.status, got), ("finals_news", decisions))
        self.assertEqual(step.state, self.state_of(route))
        self.assertEqual(len(step.news_pages), 1)

    def test_the_press_that_plays_stops_at_the_match_entry_the_original_stops_at(self):
        route = _stop_at_the_match(self.original())
        decisions = self.press_original(route)
        self.assertEqual(decisions, [("action", "retirements", 0), ("action", "finals_news", 0), ("action", "play_round")])
        step, got = self.press_sealed(self.image().state(self.tables))
        self.assertEqual((step.status, got), ("match", decisions))
        stop = [e for e in route.record if e[0] == "stop"][-1]
        self.assertEqual(step.record[-1][0], "stop")
        sealed = {k.lower(): v for k, v in step.record[-1][2].items() if k.lower() != "eip"}
        self.assertEqual(sealed, dict(stop[2]))
        self.assertEqual(step.state, self.state_of(route, dead=False))

    def test_presses_in_sequence_retire_then_show_the_finals_then_play(self):
        changes = (with_a_retiree, with_finals_kinds)
        route = _stop_at_the_match(self.original(*changes))
        first, second = [], []
        route.call()                                           # press 1: the retirement
        first = [e for e in route.record if e[0] == "action"]
        step1, got1 = self.press_sealed(self.image(*changes).state(self.tables))
        self.assertEqual((step1.status, got1), ("retirements", first))
        self.assertEqual(step1.state, self.state_of(route))
        route.call()                                           # press 2: the retirement flag is set: the finals news
        step2, got2 = self.press_sealed(step1.state)
        self.assertEqual(step2.status, "finals_news")
        self.assertEqual(got2, [e for e in route.record if e[0] == "action"][len(first):])
        self.assertEqual(step2.state, self.state_of(route))

    def test_a_press_for_a_manager_that_is_not_the_last_moves_on(self):
        route = self.original(with_two_managers)
        decisions = self.press_original(route)
        self.assertEqual(decisions, [("action", "retirements", 0), ("action", "finals_news", 0), ("action", "next_manager")])
        step, got = self.press_sealed(self.image(with_two_managers).state(self.tables))
        self.assertEqual((step.status, got), ("next_manager", decisions))
        self.assertEqual(step.state, self.state_of(route))

    def variant_press(self, variant, *changes):
        """The sealed press with one variant of the branch port loaded in place of the proved port."""
        from unittest import mock
        from original_match import port
        real = port.load

        def load(specs):
            return [(reg, variant if reg.name == "preplay" else v) for reg, v in real(specs)]
        with mock.patch.object(port, "load", load):
            return self.press_sealed(self.image(*changes).state(self.tables))

    def test_the_falsifiers_of_the_branch_are_caught_by_the_original(self):
        route = self.original(with_two_managers)
        self.press_original(route)
        step, got = self.variant_press("action-next-manager-dropped", with_two_managers)
        self.assertNotEqual(step.state, self.state_of(route))
        route = self.original()
        decisions = self.press_original(_stop_at_the_match(route))
        step, got = self.variant_press("action-finals-before-retirements")
        self.assertNotEqual(got, decisions)

    def test_the_press_runs_in_the_pypy_worker_without_unicorn_or_the_original_files(self):
        """The production backend: PyPy 3.11 with Unicorn imports and the original's file types denied (T123's guard)."""
        from port_test_runtime import call_in_pypy
        from original_match.port.tables import to_record
        for changes, status in (((with_a_retiree,), "retirements"), ((with_finals_kinds,), "finals_news"), ((), "match")):
            with self.subTest(status=status):
                state = self.image(*changes).state(self.tables)
                got = call_in_pypy("test_play_action_sealed", "_press", args=(state, to_record(self.tables)))
                local, decisions = self.press_sealed(state)
                self.assertEqual((got[0], got[2]), (status, decisions))
                self.assertEqual(got[1], local.state)


def _press(state, table_record):
    import sys
    assert sys.implementation.name == "pypy" and sys.version_info[:2] == (3, 11)
    from test_route_sealed import _denials
    _denials()
    from original_match.port.tables import from_record
    step = R.play_action(state, from_record(table_record), R.DEFAULT_KEYS)
    return step.status, step.state, [e for e in step.record if e[0] == "action"]


if __name__ == "__main__":
    unittest.main()
