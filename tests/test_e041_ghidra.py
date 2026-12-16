"""Dependency-free checks for E041's synthetic fixtures and independent arithmetic."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/E041-ghidra-12-2"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixtures = load_module("e041_fixtures", EXPERIMENT / "fixtures/make_fixtures.py")
inputs = load_module("e041_inputs", EXPERIMENT / "build_inputs.py")


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.manifests = {item["name"]: item for item in fixtures.build(self.root)}

    def tearDown(self):
        self.temporary.cleanup()

    def image(self, name: str) -> bytes:
        return (self.root / name / "fixture.exe").read_bytes()

    def test_mz_declared_lengths_and_relocations(self):
        for name, manifest in self.manifests.items():
            with self.subTest(name=name):
                image = self.image(name)
                self.assertEqual(len(image), manifest["bytes"])
                pages, last = struct.unpack_from("<HH", image, 4)[0], struct.unpack_from("<H", image, 2)[0]
                declared = pages * 512 if last == 0 else (pages - 1) * 512 + last
                self.assertEqual(len(image), declared)
                header_bytes = struct.unpack_from("<H", image, 8)[0] * 16
                self.assertEqual(header_bytes, manifest["header_bytes"])
                relocations = struct.unpack_from("<H", image, 6)[0]
                for index in range(relocations):
                    offset, segment = struct.unpack_from("<HH", image, 0x1C + 4 * index)
                    site = header_bytes + segment * 16 + offset
                    self.assertEqual(image[site - 3], 0x9A)  # FAR CALL with a segment word

    def test_relative_branch_bytes_and_stock_formula(self):
        image = self.image("relative-branches")
        header = self.manifests["relative-branches"]["header_bytes"]
        expected = {
            "0800:0100": (0x0200, 0x18200, 0x18200),
            "0800:1000": (0x8F03, 0x20F03, 0x10F03),
            "0800:FFF0": (0x0013, 0x18013, 0x28013),
        }
        for branch in self.manifests["relative-branches"]["branches"]:
            with self.subTest(source=f"{branch['segment']}:{branch['offset']}"):
                segment = int(branch["segment"], 16)
                offset = int(branch["offset"], 16)
                target = int(branch["target"], 16)
                code = bytes.fromhex(branch["opcode"])
                start = header + segment * 16 + offset
                self.assertEqual(image[start:start + 3], code)
                displacement = int.from_bytes(code[1:], "little", signed=True)
                self.assertEqual((offset + 3 + displacement) & 0xFFFF, target)
                next_linear = (segment + 0x1000) * 16 + offset + 3
                stock = (next_linear & ~0xFFFF) | ((next_linear + displacement) & 0xFFFF)
                wanted_target, wanted_linear, wanted_stock = expected[f"{branch['segment']}:{branch['offset']}"]
                self.assertEqual(target, wanted_target)
                self.assertEqual((segment + 0x1000) * 16 + target, wanted_linear)
                self.assertEqual(stock, wanted_stock)

    def test_segment_trigger_and_unaffected_control(self):
        image = self.image("segment-start")
        header = self.manifests["segment-start"]["header_bytes"]
        affected = image[header + 0x100:header + 0x110]
        neighbor = image[header + 0x200:header + 0x210]
        self.assertEqual(affected[:7], b"\x55\x8B\xEC\x89\xEC\x5D\xCB")
        self.assertEqual(affected.index(0xCB), 6)
        self.assertNotIn(0xCB, neighbor)
        call = image[header + 0x210:header + 0x213]
        displacement = int.from_bytes(call[1:], "little", signed=True)
        self.assertEqual(call[0], 0xE8)
        self.assertEqual((0x10 + 3 + displacement) & 0xFFFF, 0x16)

    def test_generator_is_deterministic(self):
        with tempfile.TemporaryDirectory() as other:
            fixtures.build(Path(other))
            for path in self.root.rglob("*"):
                if path.is_file():
                    relative = path.relative_to(self.root)
                    self.assertEqual(path.read_bytes(), (Path(other) / relative).read_bytes(),
                                     str(relative))

    def test_tracked_fixtures_match_the_generator(self):
        for path in self.root.rglob("*"):
            if path.is_file():
                relative = path.relative_to(self.root)
                self.assertEqual(path.read_bytes(),
                                 (EXPERIMENT / "fixtures/mz" / relative).read_bytes(),
                                 str(relative))


class ListingCensusTests(unittest.TestCase):
    def test_pinned_census_and_required_cases(self):
        with tempfile.TemporaryDirectory() as temporary:
            manifest = inputs.build(ROOT / "static/goal-exe/code", Path(temporary))
            self.assertEqual(manifest["branches"], 8018)
            self.assertEqual(manifest["near_calls"], 2270)
            self.assertEqual(manifest["ip_wraps"], 59)
            self.assertEqual(manifest["required_cases"],
                             {"000E:054B": "045D", "0791:2581": "A260", "1771:9810": "10E7"})
            generated = json.loads((Path(temporary) / "input-manifest.json").read_text())
            self.assertEqual(generated, manifest)


if __name__ == "__main__":
    unittest.main()
