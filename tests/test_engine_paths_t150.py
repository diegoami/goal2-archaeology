"""T150: the plain engine's short path does what the ordinary one does.

A machine with an io_tap and a write recorder takes the ordinary path (registers through reg/set_reg, stack words collected
and written in runs, every write through write_as), so each case runs the same thing on both and compares."""
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runtime")]
from original_match.machine import MEM_SIZE  # noqa: E402
from original_match.port import guest  # noqa: E402
from original_match.port.engine import PortMachine  # noqa: E402
from original_match.port.mem import PortError  # noqa: E402
from original_match.port.runtime import Regs, invoke  # noqa: E402

LOAD, SS, NAMES = 0x1000, 0x5000, ("ax", "bx", "cx", "dx", "si", "di", "es", "sp", "bp")
REGISTERS = ("eax", "ebx", "ecx", "edx", "esi", "edi", "ebp", "esp", "eip", "eflags", "cs", "ds", "es", "ss")


def machine(ordinary, seed=1):
    rng = random.Random(seed)
    m = PortMachine(rng.randbytes(MEM_SIZE), LOAD)
    for name in REGISTERS:
        m.set_reg(name, rng.getrandbits(32))
    for name, value in (("cs", LOAD + 0x100), ("ds", m.DS), ("ss", SS), ("sp", 0xF000), ("bp", 0xF100)):
        m.set_reg(name, value)
    if ordinary:
        m.io_tap = lambda *told: None
        m.set_recorder(lambda *written: None)
    return m


def state(m):
    return bytes(m._memory), [m._registers[name] for name in REGISTERS]


class Registers(unittest.TestCase):
    def work(self, m, seed):
        """A random routine: register arithmetic, frames, locals, nested calls, flags, one or more stores."""
        mem, rng, seen = m.port_memory(), random.Random(seed), []
        mem._entries.append((m.reg("sp") & 0xFFFF, False))
        R = Regs(mem, resumed=rng.random() < 0.5)

        def body(mem, R, depth):
            R.enter(rng.choice((0, 2, 7, 40)))
            for _ in range(rng.randrange(12)):
                kind, name, value = rng.randrange(9), rng.choice(NAMES[:7]), rng.randrange(-70000, 140000)
                if kind == 0:setattr(R, name, value)
                elif kind == 1:seen.append(getattr(R, name))
                elif kind == 2:R.al = value
                elif kind == 3:R.ah = value
                elif kind == 4:R.local8(-rng.randrange(1, 30), value)
                elif kind == 5:R.local16(-rng.randrange(2, 30), value)
                elif kind == 6:R.arith(value & 0x8D5)
                elif kind == 7:(R.std if value & 1 else R.cld)()
                elif depth < 4:invoke(mem, R, rng.choice((None, 0x791)), value & 0xFFFF, body, depth + 1, pushes=(value, 3))
            seen.append((R.ax, R.al, R.ah, R.ss))
            R.leave()
        for _ in range(3):
            body(mem, R, 0)
            R.store(stack=rng.random() < 0.5)
        return seen

    def test_random_routines_leave_the_same_memory_and_registers(self):
        for seed in range(60):
            fast, slow = machine(False, seed), machine(True, seed)
            self.assertEqual(self.work(fast, seed), self.work(slow, seed), seed)
            self.assertEqual(state(fast), state(slow), seed)

    def test_the_stack_pointer_wraps_the_same_way(self):
        for sp in (0, 1, 2, 3, 0xFFFF):
            ends = []
            for ordinary in (False, True):
                m = machine(ordinary)
                m.set_reg("sp", sp)
                mem = m.port_memory()
                mem._entries.append((sp, True))
                R = Regs(mem)
                R.push(0x1234);R.enter(2);R.local16(-2, 0xBEEF);R.leave();R.store(stack=True)
                ends.append(state(m))
            self.assertEqual(*ends, sp)


class Listeners(unittest.TestCase):
    def test_a_write_reaches_a_listener_exactly_from_its_first_to_its_last_address(self):
        for size in (1, 2):
            m, told = machine(False), []
            m.on_write(0x30010, 0x30013, lambda *w: told.append((*w, m.pc())))
            mem = m.port_memory()
            at = "0791:1234"
            for linear in range(0x3000E, 0x30016):
                getattr(mem, f"w{8 * size}")(linear, 0x11FE, at)
            self.assertEqual(told, [(linear, size, 0x11FE & (1 << 8 * size) - 1, m.lin(at)) for linear in range(0x30010, 0x30014)])

    def test_a_listener_on_the_stack_hears_a_routines_frame(self):
        m, told = machine(False), []
        m.on_write(SS * 16, SS * 16 + 0xFFFF, lambda *w: told.append(w))
        mem = m.port_memory()
        mem._entries.append((0xF000, False))
        R = Regs(mem)
        R.push(0xABCD)
        R.store()
        self.assertEqual(told, [(SS * 16 + 0xEFFE, 2, 0xABCD)])

    def test_a_listener_added_after_the_view_was_made_is_heard(self):
        m, told = machine(False), []
        mem = m.port_memory()
        mem.w8(0x30010, 1, "0791:0001")
        m.on_write(0x30010, 0x30010, lambda *w: told.append(w))
        mem.w8(0x30010, 2, "0791:0001")
        self.assertEqual(told, [(0x30010, 1, 2)])


class Bounds(unittest.TestCase):
    def test_the_last_byte_is_inside_and_the_next_is_refused(self):
        mem = machine(False).port_memory()
        for size, call in ((1, "u8"), (2, "u16"), (4, "farptr"), (1, "w8"), (2, "w16")):
            args = (7, "0791:0001") if call[0] == "w" else ()
            getattr(mem, call)(MEM_SIZE - size, *args)
            for linear in (-1, MEM_SIZE - size + 1, MEM_SIZE):
                with self.subTest(call=call, linear=linear), self.assertRaises(PortError):
                    getattr(mem, call)(linear, *args)


class Calls(unittest.TestCase):
    """Two small ports that call each other through the guest's stack, near and far, with arguments and values."""
    ENTRY, HELPER, END = "0100:0010", "0100:0400", "0100:0F00"

    def run_calls(self, ordinary):
        from original_match import port
        registry = port.Registry("t150", "two routines")

        @registry.port(self.ENTRY, ret="ret")
        def outer(mem, variant):
            total = 0
            for i in range(20):
                total += yield guest.call(self.HELPER, i, 0x55AA, ret_to="0100:0020", far=False)
            return total & 0xFFFF

        @registry.port(self.HELPER, ret="ret 4")
        def helper(mem, variant):
            R = Regs(mem)
            R.enter(4);R.local16(-2, mem.arg(0));R.leave();R.store()
            return mem.arg(1) * 3
        m = machine(ordinary)
        mem, calls = m.port_memory(), {}
        for address, entry in registry.entries.items():
            m.port(address, port.runner(entry, None, mem, calls))
        m.set_reg("cs", m.seg(0x100));m.set_reg("ip", 0x10)
        m.write(SS * 16 + 0xF000, (0xF00).to_bytes(2, "little"))
        with patch.object(m, "_dispatch", wraps=m._dispatch) as slow, patch.object(m, "write_as", wraps=m.write_as) as listened:
            m.run(m.lin(self.END), 60, fresh=True)
        return state(m), calls, slow.call_count, listened.call_count

    def test_calls_agree_and_the_short_path_leaves_the_ordinary_one_unused(self):
        fast, slow = self.run_calls(False), self.run_calls(True)
        self.assertEqual(fast[:2], slow[:2])
        self.assertEqual(fast[1], {self.ENTRY: 1, self.HELPER: 20})
        self.assertEqual(fast[0][1][0] & 0xFFFF, sum(i * 3 for i in range(20)))
        self.assertEqual(fast[2:], (0, 0))
        self.assertGreater(min(slow[2:]), 20)


if __name__ == "__main__":
    unittest.main()
