"""T151: the engine's compiled part (port/_fast.pyx) gives what the Python gives.

The module is built into a copy of the package, and a child process plays the existing tests of the Python engine on that copy."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
import build_fast_engine  # noqa: E402

CHILD = """
import sys, unittest
sys.path.insert(0, {package!r})
from original_match.port import engine, runtime, _compiled
assert _compiled.native is not None and runtime.Regs is _compiled.native.Regs, 'the compiled part was not used'
sys.path.insert(1, {root!r})
result = unittest.main(module=None, argv=['x', *{tests!r}], exit=False).result
assert engine.__file__.startswith({package!r}), engine.__file__
sys.exit(not result.wasSuccessful())
"""


def problem():
    if sys.implementation.name != "cpython":
        return "the compiled part is for CPython and Pyodide"
    if importlib.util.find_spec("Cython") is None:
        return "Cython not installed (pip install -r tools/fast_engine_requirements.txt)"
    return None if shutil.which("cc") or shutil.which("gcc") else "no C compiler"


@unittest.skipIf(problem(), problem())
class Compiled(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="t151-")
        cls.addClassCleanup(folder.cleanup)
        cls.package = Path(folder.name) / "original_match"
        shutil.copytree(ROOT / "runtime/original_match", cls.package, ignore=shutil.ignore_patterns("__pycache__", "_fast.*so"))
        build_fast_engine.build(cls.package)

    def child(self, code, **env):
        run = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, env={**os.environ, **env}, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout[-2000:] + run.stderr[-6000:])
        return run.stdout + run.stderr

    def play(self, *tests):
        out = self.child(CHILD.format(package=str(self.package.parent), root=str(ROOT), tests=list(tests)))
        self.assertRegex(out, r"Ran [1-9]\d* test")

    def test_the_short_and_the_ordinary_path_agree(self):
        self.play("tests.test_engine_paths_t150")

    def test_registers_writes_and_the_recorded_drive(self):
        self.play("tests.test_port_overhead_t117")

    def test_the_time_limit(self):
        self.play("tests.test_dispatch_limit_t149")

    def test_guest_calls_replay_and_the_runtime_primitives(self):
        self.play("tests.test_port_guest", "tests.test_port_replay", "tests.test_port_runtime", "tests.test_port_machine", "tests.test_port_real")

    def test_the_memory_cannot_be_resized_under_the_addresses(self):
        code = (f"import sys;sys.path.insert(0,{str(self.package.parent)!r})\n"
                "from original_match.port.engine import MEM_SIZE, PortMachine\nm = PortMachine(bytes(MEM_SIZE), 0x1000)\nview = m.port_memory()\n"
                "for held in (m._memory, m._watched):\n    try: held.append(1)\n    except BufferError: continue\n    raise SystemExit('resized')\n"
                "m.write(0, b'\\x07' * 16)\nassert view.u16(14) == 0x707\n")
        self.child(code)

    def test_the_python_engine_is_used_on_request(self):
        code = (f"import sys;sys.path.insert(0,{str(self.package.parent)!r})\n"
                "from original_match.port import _compiled, runtime\nassert _compiled.native is None and runtime.Regs is runtime.PythonRegs")
        self.child(code, GOAL2_ENGINE_PYTHON="1")


if __name__ == "__main__":
    unittest.main()
