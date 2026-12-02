"""Exercise both command entry points from saved synthetic image pairs."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np

from fixtures import target_view, wide_frame

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.left = self.root / "board-1.png"
        self.right = self.root / "board-2.png"
        self.metadata = self.root / "metadata.json"
        self.metadata.write_text('{"requested_exposure_us": 250, "timestamp_ns": 0}', encoding="utf-8")

    def capture(self, first: dict[int, np.ndarray], other: dict[int, np.ndarray]) -> None:
        self.assertTrue(cv2.imwrite(str(self.left), wide_frame(first)))
        self.assertTrue(cv2.imwrite(str(self.right), wide_frame(other)))

    def run_cli(self, *, module: bool = False, orientation: str = "rotated-180") -> subprocess.CompletedProcess[str]:
        entry = ["-m", "camsync_check"] if module else [str(ROOT / "scripts/read_target_pair.py")]
        return subprocess.run([sys.executable, *entry, "--metadata", str(self.metadata),
                               "--orientation", orientation, str(self.left), str(self.right)],
                              cwd=ROOT, capture_output=True, text=True, timeout=40)

    def test_reads_integer_and_integrated_offset_from_same_automatically_selected_views(self) -> None:
        self.capture({0: target_view(237.0, 250, 5, reverse=True, pitch=10),
                      1: target_view(237.0, 250, 5, reverse=True)},
                     {3: target_view(242.75, 250, 5, reverse=True)})
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["cycle_us"], 480)
        self.assertEqual(report["protocol"], "r4-rowmajor96-manual5-v1")
        self.assertEqual(report["reference"]["selected_view"], "view_1")
        self.assertEqual(report["other"]["selected_view"], "view_3")
        self.assertEqual(len(report["reference"]["views"]), 4)
        self.assertEqual(len(report["other"]["views"]), 4)
        self.assertEqual(report["integer"]["status"], "valid")
        self.assertEqual(report["integer"]["offset_slots"], 1)
        self.assertEqual(report["integer"]["offset_us"], 5)
        self.assertEqual(report["integration"]["status"], "valid", report)
        self.assertAlmostEqual(report["integration"]["offset_us"], 5.75, delta=0.3)
        self.assertIn("view_3 (4/4)", result.stderr)

    def test_report_keeps_integer_when_integration_unavailable(self) -> None:
        self.capture({0: target_view(237.0, 250, 5, clipped=True)},
                     {2: target_view(242.75, 250, 5)})
        result = self.run_cli(module=True, orientation="canonical")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["integer"]["offset_us"], 5)
        self.assertEqual(report["integration"]["status"], "invalid")
        self.assertIsNone(report["integration"]["offset_us"])
        self.assertEqual(report["integration"]["reason"], "insufficient_full_slot_samples")

    def test_other_target_modes_report_both_offsets(self) -> None:
        for requested, slot_us, start_us, other_us in ((1000, 20, 606, 631), (10000, 250, 300, 590)):
            with self.subTest(slot_us=slot_us):
                self.metadata.write_text(json.dumps({"requested_exposure_us": requested}), encoding="utf-8")
                self.capture({2: target_view(start_us, requested, slot_us)},
                             {1: target_view(other_us, requested, slot_us)})
                result = self.run_cli(orientation="canonical")
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["slot_us"], slot_us)
                self.assertEqual(report["integer"]["offset_us"], slot_us)
                self.assertEqual(report["integration"]["status"], "valid", report)
                self.assertAlmostEqual(report["integration"]["offset_us"], other_us - start_us,
                                       delta=0.05 * slot_us)

    def test_invalid_view_is_reported_without_a_zero_offset(self) -> None:
        self.capture({}, {1: target_view(237.0, 250, 5)})
        result = self.run_cli(orientation="canonical")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertIsNone(report["reference"]["selected_view"])
        self.assertEqual(report["other"]["selected_view"], "view_1")
        self.assertEqual(report["integer"]["reason"], "reference_no_usable_view")
        for method in ("integer", "integration"):
            self.assertEqual(report[method]["status"], "invalid")
            self.assertIsNone(report[method]["offset_us"])

    def test_rejects_invalid_metadata_and_png_pixel_layout(self) -> None:
        self.metadata.write_text('{}', encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("requested_exposure_us", result.stderr)
        self.assertEqual(result.stdout, "")
        self.metadata.write_text('{"requested_exposure_us": 250}', encoding="utf-8")
        self.assertTrue(cv2.imwrite(str(self.left), np.zeros((800, 5120, 3), dtype=np.uint8)))
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("expected uint8 grayscale 5120x800", result.stderr)
        self.assertEqual(result.stdout, "")
