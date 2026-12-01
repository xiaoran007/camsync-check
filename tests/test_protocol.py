"""Check the generated firmware protocol against a literal row-major specification."""

import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Environment:
    def __init__(self, root, name):
        self.root = root
        self.name = name
        self.includes = []

    def subst(self, variable):
        if variable == '$PIOENV':
            return self.name
        return str(self.root / ('firmware' if variable == '$PROJECT_DIR' else 'build'))

    def Append(self, CPPPATH):
        self.includes.extend(CPPPATH)


class ProtocolTests(unittest.TestCase):
    def generate(self, root, profile, environment="uno_r4_wifi"):
        path = root / 'src/camsync_check/profiles/uno_r4_wifi.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(profile))
        env = Environment(root, environment)
        runpy.run_path(str(ROOT / 'firmware/generate_protocol.py'), init_globals={'Import': lambda _: None, 'env': env})
        return root / 'build/generated/optical_protocol.h'

    def test_exact_row_major_protocol_and_repeatable_generation(self):
        profile = json.loads((ROOT / 'src/camsync_check/profiles/uno_r4_wifi.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            header = self.generate(root, profile)
            text = header.read_text()
            order = [int(x) for x in re.search(r'scan_order\[96\] = \{([^}]+)\}', text)[1].split(',')]
            self.assertEqual(order, [row * 12 + column for row in range(8) for column in range(12)])
            self.assertIn('r4-rowmajor96-v2', text)
            self.assertIn('slot_us = 250', text)
            modified = header.stat().st_mtime_ns
            self.generate(root, profile)
            self.assertEqual(header.stat().st_mtime_ns, modified)

    def test_old_or_inconsistent_protocol_is_rejected(self):
        original = json.loads((ROOT / 'src/camsync_check/profiles/uno_r4_wifi.json').read_text())
        for change in ({'protocol': 'r4-permuted96-v1'}, {'scan_order': list(reversed(range(96)))}, {'slot_us': 100}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
                self.generate(Path(directory), original | change)

    def test_manual_build_uses_20_us_and_the_same_physical_order(self):
        profile = json.loads((ROOT / 'src/camsync_check/profiles/uno_r4_wifi.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            normal = self.generate(root, profile).read_text()
            quick = self.generate(root, profile, "uno_r4_wifi_quick").read_text()
            self.assertEqual(quick, normal.replace("slot_us = 250;", "slot_us = 20;")
                             .replace("r4-rowmajor96-v2", "r4-rowmajor96-manual20-v1"))
            profile["manual_quick_check"]["slot_us"] = 250
            with self.assertRaisesRegex(ValueError, "20 us"):
                self.generate(root, profile, "uno_r4_wifi_quick")

    def test_fine_build_has_480_us_cycle_in_physical_order(self):
        profile = json.loads((ROOT / 'src/camsync_check/profiles/uno_r4_wifi.json').read_text())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            header = self.generate(root, profile, "uno_r4_wifi_fine").read_text()
            order = list(map(int, re.search(r'scan_order\[96\] = \{([^}]+)\}', header)[1].split(',')))
            slot_us = int(re.search(r'slot_us = (\d+);', header)[1])
            self.assertIn('"r4-rowmajor96-manual5-v1"', header)
            self.assertEqual(order, list(range(96)))
            self.assertEqual(len(order) * slot_us, 480)
            profile["manual_fine_check"]["protocol"] = "r4-rowmajor96-manual20-v1"
            with self.assertRaisesRegex(ValueError, "5 us"):
                self.generate(root, profile, "uno_r4_wifi_fine")
