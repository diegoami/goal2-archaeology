"""T143 (#743): the original's new game as a sealed port, against E039's oracle (E041).

`-k title` (T143b, Done-when 2): `port.startup.title` against the original under Unicorn from the E039 date-call
state, stopped at the title's first key read, for the DOS dates 1990-10-04 and 1992-10-04. The two memories are
compared on every byte of the guest's first 1 MiB + 64 KiB outside F040's excluded ranges, each named with the
reason the port may leave it as it does; inside them the differing bytes are counted and reported. Each input has a
sensitive control: one changed input makes the comparison fail.

The oracle needs unicorn and `.cache/goal2/e039-r0005-date-call.sav` (the owner's Drive, F033); without them those
tests skip. The structural tests run everywhere.

`-k through_title` (T143c1): `port.newgame.through_title` (the title's key, GOAL.DAT, the manager count, 214B:179C and
init_new_game) against the original stopped at 0000:003A, the main program's call of the country selection, with
the keys 'n' and Enter, in the same form; its controls change GOAL.DAT, the year and the manager key. These also need
`.cache/goal2/GOAL.DAT` (goal2-67cf27d6)."""
import hashlib
import importlib.util
import json
import os
import unittest
from pathlib import Path

from runtime.original_match.image import Image, find_load_segment
from runtime.original_match.port import newgame, startup
from runtime.original_match.port.tables import DS_PARAGRAPH, load as load_tables

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "static" / "goal-exe" / "tables"
DATE_CALL = Path(os.environ.get("E041_DATE_CALL", ROOT / ".cache" / "goal2" / "e039-r0005-date-call.sav"))
DATE_CALL_SHA256 = "0d9c683023c7327f17bfc29900f2eff4e703641d21d3f353693f09654688494b"   # F033, E039-r0005
GOAL_DAT = Path(os.environ.get("E041_GOAL_DAT", next(
    (p for p in (ROOT / ".cache" / "goal2" / "GOAL.DAT", ROOT / ".cache" / "artifacts" / "goal2-67cf27d6" / "GOAL.DAT")
     if p.is_file()), ROOT / ".cache" / "goal2" / "GOAL.DAT")))
GOAL_DAT_SHA256 = "bc5e5c04434d31f350eb7803afc3810333393e049d50dde559797a5b068c60ca"   # artifacts/known.json
DATES = ("1990-10-04", "1992-10-04")
TIME = "10:00:59.89"
# [measured: F033, E039-r0005] the date-call state's load segment, BIOS tick 0040:006C and delay calibration
ORACLE_LOAD, ORACLE_TICK, ORACLE_CALIBRATION, ORACLE_MEMORY_TOP = 0x823, 655438, 0x10B7, 0x7851

try:
    import unicorn  # noqa: F401
except ImportError:
    unicorn = None


def excluded(load, memory_top, tables):
    """F040's excluded ranges at the title, linear [start, end), each with its reason. A range is a claim: the port
    neither reads it before writing it nor needs the original's bytes there [F040; E041 Amendments 2-5]."""
    module = load * 16
    ds = module + DS_PARAGRAPH * 16
    ss = (load + startup.SS_PARAGRAPH) * 16
    out = [(0, module, "dos", "the IVT, the BIOS data area, DOS and the PSP: the port neither reads nor writes them "
                              "(F040 read map, E041 out/rbw-1990-p1.json); the native start writes only a memory "
                              "control block and the PSP's first words, for image.find_load_segment")]
    areas = sorted((module + off, module + off + len(raw)) for off, raw in tables.code_data)
    at = module
    for lo, hi in areas + [(ds, ds)]:
        if at < lo:
            out.append((at, lo, "code", "GOAL.EXE's code outside its tables' code-data areas: a state leaves the "
                                        "load module out (image.state_of) and the port runs in Python"))
        at = max(at, hi)
    leftovers = "LZEXE's leftovers in DS:7B70..8655 (F040): with them zero the port's presses equal the oracle's " \
                "(E041 Amendment 2, out/diff-1990.json, out/diff-1992.json)"
    for lo, hi in ((0x7B70, 0x7C16), (0x7C2A, 0x8336), (0x8338, 0x8656)):
        out.append((ds + lo, ds + hi, "leftovers", leftovers))
    out += [(ds + 0x86CC, ds + 0x86E0, "86CC", "set by the start-up before the date call; the port writes all 20 "
                                               "bytes before it reads them (E041 Amendment 3)"),
            (ds + 0xAAAC, ds + 0xAD10, "crt-textrec-vectors", "the CRT variables, the Input and Output TextRecs and "
                                                              "the saved interrupt vectors: the port reads none of "
                                                              "them (E041 Amendment 3)"),
            (ss, ss + startup.STACK, "stack", "the title's frames, return addresses into GOAL.EXE's code: no port "
                                              "routine resumes the original at the title (the native new game, "
                                              "T143c, builds the menu's stack and is compared there)"),
            (ss + startup.STACK, ss + startup.STACK + startup.BUFFER, "screen-buffer-1",
             "214B's first screen buffer (DS:A96E): the DOS screen saved at start-up, a host value (F040)"),
            (memory_top * 16, 0xA0000, "dos-above", "DOS's memory above the program's block (HeapEnd, DS:7B48): "
                                                    "outside the program"),
            (0xA0000, startup.SIZE, "upper", "the VGA planes, the colour text screen and the ROMs: the port never "
                                             "touches the planes or the ROMs, and reads the text screen only to save "
                                             "it; with the screen zeroed its presses equal the oracle's (F040; E041 "
                                             "Amendment 2). The native start draws no title")]
    return out


def compare(oracle, port, ranges):
    """The comparison's facts: outside the ranges every byte equal (raises on the first difference), inside them the
    differing bytes counted per range."""
    if len(oracle) < startup.SIZE or len(port) != startup.SIZE:
        raise AssertionError("the memories are not the guest's first 1 MiB + 64 KiB")
    mask = bytearray(startup.SIZE)
    for lo, hi, *_ in ranges:
        mask[lo:hi] = b"\1" * (hi - lo)
    outside = [i for i in range(startup.SIZE) if not mask[i] and oracle[i] != port[i]]
    if outside:
        i = outside[0]
        raise AssertionError(f"{len(outside)} bytes differ outside the excluded ranges, the first at linear "
                             f"0x{i:05X}: oracle {oracle[i]:02X}, port {port[i]:02X}")
    return {"outside_excluded_equal": True, "compared_bytes": startup.SIZE - sum(mask),
            "excluded": {name: {"bytes": sum(hi - lo for lo, hi, n, _ in ranges if n == name),
                                "differing": sum(oracle[i] != port[i] for lo, hi, n, _ in ranges if n == name
                                                 for i in range(lo, hi)),
                                "reason": reason}
                         for _, _, name, reason in ranges}}


class TitleStructure(unittest.TestCase):
    """Without the oracle: the title memory is a program image the route's Image can open, at any load segment."""

    @classmethod
    def setUpClass(cls):
        cls.tables = load_tables(TABLES)

    def test_title_the_route_finds_the_program_and_the_module_is_the_tables(self):
        for load in (0x823, 0x1000):
            memory = startup.title(self.tables, load=load, year=1990, tick=655438)
            self.assertEqual(find_load_segment(memory), load)
            image = Image(bytes(0x78) + bytes(memory))
            self.assertEqual(image.load, load)
            state = image.state(self.tables)
            at = load * 16 + startup.SET_DS_IMMEDIATE
            self.assertEqual(int.from_bytes(memory[at:at + 2], "little"), load + DS_PARAGRAPH)
            self.assertTrue({o for o, _ in state["code_data"]} <= {startup.SET_DS_IMMEDIATE,
                                                                   startup.SET_DS_IMMEDIATE + 1})

    def test_title_the_heap_follows_the_load_segment(self):
        a = startup.title(self.tables, load=0x823, year=1990, tick=1)
        b = startup.title(self.tables, load=0x833, year=1990, tick=1, memory_top=0x7861)
        da, db = (0x823 + DS_PARAGRAPH) * 16, (0x833 + DS_PARAGRAPH) * 16
        for ptr, _ in startup.ALLOCS:
            sa = int.from_bytes(a[da + ptr + 2:da + ptr + 4], "little")
            sb = int.from_bytes(b[db + ptr + 2:db + ptr + 4], "little")
            self.assertEqual(sb - sa, 0x10, f"DS:{ptr:04X}")
            self.assertEqual(a[da + ptr:da + ptr + 2], b[db + ptr:db + ptr + 2])

    def test_title_refuses_a_memory_too_small_for_the_program(self):
        with self.assertRaises(ValueError):
            startup.title(self.tables, load=0x823, year=1990, tick=0, memory_top=0x5000)


def _oracle_title(date):
    spec = importlib.util.spec_from_file_location("e041_writeset", ROOT / "experiments" / "E041-new-game-port" /
                                                  "writeset.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    t, _, after, _ = w.run(DATE_CALL, date, TIME, keys="")
    if t.stop != "keys done":
        raise AssertionError(f"the oracle did not reach the title's key read: {t.stop}")
    return after


@unittest.skipIf(unicorn is None or not DATE_CALL.is_file(),
                 "needs unicorn and the E039 date-call state in .cache/goal2 (F033)")
class TitleAgainstTheOracle(unittest.TestCase):
    """T143b, Done-when 2."""

    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(DATE_CALL.read_bytes()).hexdigest() != DATE_CALL_SHA256:
            raise AssertionError(f"{DATE_CALL} is not E039-r0005's date-call state")
        cls.tables = load_tables(TABLES)
        cls.oracle = {d: _oracle_title(d) for d in DATES}
        cls.ranges = excluded(ORACLE_LOAD, ORACLE_MEMORY_TOP, cls.tables)

    def port(self, date, **change):
        inputs = dict(load=ORACLE_LOAD, year=int(date[:4]), tick=ORACLE_TICK, calibration=ORACLE_CALIBRATION,
                      memory_top=ORACLE_MEMORY_TOP)
        inputs.update(change)
        return startup.title(self.tables, **inputs)

    def test_title_equals_the_oracle_outside_the_excluded_ranges(self):
        for date in DATES:
            facts = compare(self.oracle[date], self.port(date), self.ranges)
            print(json.dumps({"date": date, **{k: v for k, v in facts.items() if k != "excluded"},
                              "excluded": {n: {k: v for k, v in f.items() if k != "reason"}
                                           for n, f in facts["excluded"].items()}}))

    def test_title_each_input_is_sensitive(self):
        for date in DATES:
            for change in ({"year": int(date[:4]) + 1}, {"tick": ORACLE_TICK + 1},
                           {"calibration": ORACLE_CALIBRATION + 1}, {"memory_top": ORACLE_MEMORY_TOP + 1}):
                with self.subTest(date=date, change=change), self.assertRaises(AssertionError):
                    compare(self.oracle[date], self.port(date, **change), self.ranges)
            with self.subTest(date=date, control="the other date's oracle"), self.assertRaises(AssertionError):
                compare(self.oracle[DATES[1 - DATES.index(date)]], self.port(date), self.ranges)


@unittest.skipUnless(GOAL_DAT.is_file(), "needs GOAL.DAT (tools/fetch_artifact.py goal2-67cf27d6)")
class ThroughTitleStructure(unittest.TestCase):
    """T143c1 without the oracle: what the listing says 0000:003A holds."""

    def test_through_title_game_record_and_dos_variables(self):
        tables = load_tables(TABLES)
        goal_dat = GOAL_DAT.read_bytes()
        for year, season in ((1990, 1992), (1992, 1994), (1991, 1992)):
            m, host = newgame.through_title(tables, goal_dat, load=0x900, year=year, tick=1, memory_top=0x9000)
            ds = m.DS * 16
            word = lambda a: int.from_bytes(m.read(a, 2), "little")
            far = lambda off: word(ds + off) + 16 * word(ds + off + 2)
            game = far(0xA923)
            with self.subTest(year=year):
                self.assertEqual(m.read(game, 1), b"\x01")                  # Enter: the cursor's one manager
                self.assertEqual(word(game + 0x3A), season)                  # 9B98..9BB1: year + 1, made even
                self.assertEqual(m.read(game + 0x40, 1)[0], int(season % 4 == 2))
                self.assertEqual(m.read(game + 0x6C, 4), b"\x03G-0")
                self.assertEqual(m.read(game + 0xBD, 4), b"\x03S-0")
                self.assertEqual(m.read(far(0xA92B) + 0x4B40, 3), b"\xff\x00\x00")
                self.assertEqual((word(ds + 0xA965), word(ds + 0xA967), word(ds + 0xAAA4)), (0, 0xA14, 5))
                self.assertEqual(m.read(ds + 0x9F03, 0xA14), goal_dat[-0xA14:])    # the last read, verbatim
                countries = far(0xA917)
                self.assertEqual([m.read(countries + 0xBF * c + 0x2E, 1)[0] for c in (1, 64, 128)], [1, 64, 128])

    def test_through_title_refuses_without_a_file_service_answer(self):
        from runtime.original_match.port.mem import PortError
        with self.assertRaises(PortError):
            newgame.through_title(load_tables(TABLES), b"", load=0x900, year=1992, tick=1, memory_top=0x9000,
                                  files={})


@unittest.skipIf(unicorn is None or not DATE_CALL.is_file() or not GOAL_DAT.is_file(),
                 "needs unicorn, the E039 date-call state and GOAL.DAT in .cache/goal2 (F033)")
class ThroughTitleAgainstTheOracle(unittest.TestCase):
    """T143c1: the new game from the title's key to 0000:003A."""

    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(DATE_CALL.read_bytes()).hexdigest() != DATE_CALL_SHA256:
            raise AssertionError(f"{DATE_CALL} is not E039-r0005's date-call state")
        cls.goal_dat = GOAL_DAT.read_bytes()
        if hashlib.sha256(cls.goal_dat).hexdigest() != GOAL_DAT_SHA256:
            raise AssertionError(f"{GOAL_DAT} is not goal2-67cf27d6's GOAL.DAT")
        cls.tables = load_tables(TABLES)
        spec = importlib.util.spec_from_file_location("e041_writeset", ROOT / "experiments" / "E041-new-game-port" /
                                                      "writeset.py")
        w = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(w)
        cls.oracle = {}
        for date in DATES:
            t, _, after, _ = w.run(DATE_CALL, date, TIME, keys="6E,0D", stop_at=0x3A)
            if t.stop != "at 0000:003A":
                raise AssertionError(f"the oracle did not reach 0000:003A: {t.stop}")
            cls.oracle[date] = after
        cls.ranges = excluded(ORACLE_LOAD, ORACLE_MEMORY_TOP, cls.tables)

    def port(self, date, goal_dat=None, keys=None, **change):
        inputs = dict(load=ORACLE_LOAD, year=int(date[:4]), tick=ORACLE_TICK, calibration=ORACLE_CALIBRATION,
                      memory_top=ORACLE_MEMORY_TOP)
        inputs.update(change)
        m, host = newgame.through_title(self.tables, self.goal_dat if goal_dat is None else goal_dat,
                                        manager_keys=keys, **inputs)
        return bytes(m.read(0, startup.SIZE)), host

    def test_through_title_equals_the_oracle_outside_the_excluded_ranges(self):
        for date in DATES:
            memory, host = self.port(date)
            self.assertEqual([e[0] for e in host.log], ["open"] + ["read"] * 10 + ["close", "key"])
            self.assertEqual(sum(e[3] for e in host.log if e[0] == "read"), len(self.goal_dat))
            facts = compare(self.oracle[date], memory, self.ranges)
            print(json.dumps({"date": date, **{k: v for k, v in facts.items() if k != "excluded"},
                              "excluded": {n: {k: v for k, v in f.items() if k != "reason"}
                                           for n, f in facts["excluded"].items()}}))

    def test_through_title_each_input_is_sensitive(self):
        date = DATES[1]
        # a byte of each GOAL.DAT place: the first block's first byte, a squad table byte (DS:9F03), the last byte
        for at in (0, len(self.goal_dat) - 0xA14 + 5, len(self.goal_dat) - 1):
            changed = bytearray(self.goal_dat)
            changed[at] ^= 1
            with self.subTest(goal_dat_byte=at), self.assertRaises(AssertionError):
                compare(self.oracle[date], self.port(date, goal_dat=bytes(changed))[0], self.ranges)
        with self.subTest(change="year"), self.assertRaises(AssertionError):
            compare(self.oracle[date], self.port(date, year=int(date[:4]) + 2)[0], self.ranges)
        with self.subTest(change="manager key '2'"), self.assertRaises(AssertionError):
            compare(self.oracle[date], self.port(date, keys=[0x32])[0], self.ranges)
        with self.subTest(control="the other date's oracle"), self.assertRaises(AssertionError):
            compare(self.oracle[DATES[0]], self.port(date)[0], self.ranges)

    def test_through_title_refuses_a_missing_goal_dat(self):
        from runtime.original_match.port.mem import PortError
        m_files = {"OTHER.DAT": self.goal_dat}
        with self.assertRaises(PortError):
            newgame.through_title(self.tables, None, load=ORACLE_LOAD, year=1992, tick=ORACLE_TICK, files=m_files)


if __name__ == "__main__":
    unittest.main()
