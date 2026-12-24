"""T149: the port's time limit is on work, not on the time that passed (goal2 #565).

A loop of two ports that never reaches its end stands for a runaway stretch. The machine's two clocks are the
test's: each step says how long it took and how much of that the processor worked."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runtime")]
from original_match.machine import MEM_SIZE  # noqa: E402
from original_match.port import engine  # noqa: E402
from original_match.port.mem import PortError  # noqa: E402


class Clock:
    def __init__(self):
        self.wall = self.cpu = 100.0

    def monotonic(self):
        return self.wall

    def process_time(self):
        return self.cpu


class DispatchLimit(unittest.TestCase):
    def run_steps(self, step, *, steps, timeout_s=60):
        """Run `steps` dispatches, each `step(n)` = (wall, cpu) seconds; the count made, or PortError."""
        clock, made = Clock(), []
        machine = engine.PortMachine(bytes(MEM_SIZE), 0x1000)
        here, there, end = (0x2000, 0x10), (0x2000, 0x20), (0x2000, 0x30)
        linear = lambda at: at[0] * 16 + at[1]

        def runner(m):
            wall, cpu = step(len(made))
            clock.wall += wall
            clock.cpu += cpu
            made.append(wall)
            m.set_reg("ip", (end if len(made) == steps else there if len(made) % 2 else here)[1])

        machine._ports = {linear(here): runner, linear(there): runner}
        machine.set_reg("cs", here[0])
        machine.set_reg("ip", here[1])
        with patch.object(engine, "time", clock):
            try:
                self.assertIsNone(machine.run(linear(end), timeout_s, fresh=True))
            except PortError as error:
                self.assertIn("time limit exceeded", str(error))
                return "limit", len(made)
        return "end", len(made)

    def test_a_computer_that_slept_during_a_step_plays_on(self):
        # Ten hours in one step; the second case is a clock that charges the sleep to the process.
        for cpu in (0.0, 36000.0):
            with self.subTest(cpu=cpu):
                step = lambda n: (36000.0, cpu) if n == 3 else (0.01, 0.01)
                self.assertEqual(self.run_steps(step, steps=100), ("end", 100))

    def test_a_loaded_computer_plays_on(self):
        # Eight seconds pass for each second of work: 160 s passed, 20 s worked.
        self.assertEqual(self.run_steps(lambda n: (0.8, 0.1), steps=200), ("end", 200))

    def test_a_stretch_that_works_past_the_limit_ends(self):
        kind, made = self.run_steps(lambda n: (0.5, 0.5), steps=100000)
        self.assertEqual((kind, made), ("limit", 121))

    def test_a_runaway_on_a_loaded_computer_ends_too(self):
        kind, made = self.run_steps(lambda n: (0.8, 0.1), steps=100000)
        self.assertEqual(kind, "limit")
        self.assertLess(made, 620)


if __name__ == "__main__":
    unittest.main()
