"""T143 (#743): the original's new game as a sealed port, against E039's oracle (E041).

`-k title` (T143b, Done-when 2): `port.startup.title` against the original under Unicorn from the E039 date-call
state, stopped at the title's first key read, for the DOS dates 1990-10-04 and 1992-10-04. The two memories are
compared on every byte of the guest's first 1 MiB + 64 KiB outside F040's excluded ranges, each named with the
reason the port may leave it as it does; inside them the differing bytes are counted and reported. Each input has a
sensitive control: one changed input makes the comparison fail.

The oracle needs unicorn and `.cache/goal2/e039-r0005-date-call.sav` (the owner's Drive, F033); without them those
tests skip. The structural tests run everywhere."""
import hashlib
import importlib.util
import json
import os
import unittest
from pathlib import Path

from runtime.original_match.image import Image, find_load_segment
from runtime.original_match.port import startup
from runtime.original_match.port.tables import DS_PARAGRAPH, load as load_tables

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "static" / "goal-exe" / "tables"
DATE_CALL = Path(os.environ.get("E041_DATE_CALL", ROOT / ".cache" / "goal2" / "e039-r0005-date-call.sav"))
DATE_CALL_SHA256 = "0d9c683023c7327f17bfc29900f2eff4e703641d21d3f353693f09654688494b"   # F033, E039-r0005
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


if __name__ == "__main__":
    unittest.main()
