"""Check edge timing against integrated rectangular optical pulses."""

import unittest

import cv2
import numpy as np

from camsync_check.timing import compare_edges, read_edges


CENTERS = np.float32([(30 + column * 16, 30 + row * 16)
                     for row in range(8) for column in range(12)])


def exposure(start_us: float, duration_us: float, slot_us: int,
             background: int = 25, full_pulse: int = 160) -> tuple[np.ndarray, np.ndarray]:
    view = np.full((180, 240), background, dtype=np.uint8)
    observed = np.zeros(96, dtype=bool)
    for index, center in enumerate(CENTERS):
        overlap_us = 0.0
        for cycle in range(-1, 3):
            pulse_start_us = (cycle * 96 + index) * slot_us
            overlap_us += max(0, min(start_us + duration_us, pulse_start_us + slot_us)
                              - max(start_us, pulse_start_us))
        observed[index] = overlap_us > 0
        value = min(255, round(background + 12 + full_pulse * overlap_us / slot_us))
        cv2.circle(view, tuple(center.astype(int)), 4, value, -1)
    return view, observed


class PairTimingTests(unittest.TestCase):
    def test_wraparound_offsets_and_exposure_phases_at_each_speed(self) -> None:
        for slot_us in (5, 20, 250):
            with self.subTest(slot_us=slot_us):
                reference_pixels, reference_lit = exposure(95.2 * slot_us, 20.4 * slot_us, slot_us)
                other_pixels, other_lit = exposure(96.45 * slot_us, 14.1 * slot_us, slot_us,
                                                   background=50, full_pulse=100)
                reference = read_edges(reference_pixels, CENTERS, reference_lit, slot_us)
                other = read_edges(other_pixels, CENTERS, other_lit, slot_us)
                self.assertEqual((reference.first_slot, reference.last_slot, reference.lit_count), (95, 19, 21))
                self.assertEqual((other.first_slot, other.last_slot, other.lit_count), (0, 14, 15))
                self.assertAlmostEqual(reference.start_phase_us, 95.2 * slot_us, places=9)
                self.assertAlmostEqual(reference.end_phase_us, 19.6 * slot_us, places=9)
                self.assertAlmostEqual(other.first_fraction, 0.55)
                self.assertAlmostEqual(other.last_fraction, 0.55)
                comparison = compare_edges(reference, other, slot_us)
                self.assertEqual(comparison["integer"]["offset_slots"], 1)
                self.assertEqual(comparison["integer"]["offset_us"], slot_us)
                self.assertAlmostEqual(comparison["integration"]["offset_us"], 1.25 * slot_us, places=9)
                reverse = compare_edges(other, reference, slot_us)
                self.assertEqual(reverse["integer"]["offset_slots"], -1)
                self.assertAlmostEqual(reverse["integration"]["offset_us"], -1.25 * slot_us, places=9)

    def test_equal_integer_slot_still_has_fractional_offset(self) -> None:
        slot_us = 5
        left_pixels, left_lit = exposure(67.5, 100, slot_us)
        right_pixels, right_lit = exposure(66.25, 100, slot_us)
        result = compare_edges(read_edges(left_pixels, CENTERS, left_lit, slot_us),
                               read_edges(right_pixels, CENTERS, right_lit, slot_us), slot_us)
        self.assertEqual(result["integer"]["offset_us"], 0)
        self.assertAlmostEqual(result["integration"]["offset_us"], -1.25)

    def test_saturated_edge_preserves_integer_result(self) -> None:
        view, lit = exposure(21, 51, 5)
        cv2.circle(view, tuple(CENTERS[4].astype(int)), 4, 255, -1)
        reading = read_edges(view, CENTERS, lit, 5)
        result = compare_edges(reading, reading, 5)
        self.assertEqual(result["integer"]["offset_us"], 0)
        self.assertEqual(result["integration"]["reason"], "saturated_edge")
        self.assertIsNone(result["integration"]["offset_us"])

    def test_clipped_interior_requires_an_unsaturated_majority(self) -> None:
        view, lit = exposure(21, 101, 5)
        cv2.circle(view, tuple(CENTERS[9].astype(int)), 4, 255, -1)
        self.assertIsNone(read_edges(view, CENTERS, lit, 5).integration_reason)
        for index in range(6, 23):
            cv2.circle(view, tuple(CENTERS[index].astype(int)), 4, 255, -1)
        reading = read_edges(view, CENTERS, lit, 5)
        self.assertEqual(reading.integration_reason, "insufficient_full_slot_samples")
        self.assertIsNone(reading.integer_reason)

    def test_substantial_signal_outside_run_makes_integration_ambiguous(self) -> None:
        view, lit = exposure(21, 101, 5)
        cv2.circle(view, tuple(CENTERS[3].astype(int)), 4, 100, -1)
        reading = read_edges(view, CENTERS, lit, 5)
        self.assertEqual(reading.first_slot, 4)
        self.assertEqual(reading.integration_reason, "ambiguous_edge")

    def test_integrates_weak_slots_omitted_by_bright_spot_detection(self) -> None:
        view, lit = exposure(478.75, 102.5, 5)
        lit[[95, 20]] = False
        reading = read_edges(view, CENTERS, lit, 5)
        self.assertEqual((reading.first_slot, reading.last_slot), (0, 19))
        self.assertEqual((reading.integration_first_slot, reading.integration_last_slot), (95, 20))
        self.assertAlmostEqual(reading.start_phase_us, 478.75)
        self.assertAlmostEqual(reading.end_phase_us, 101.25)

    def test_half_cycle_sign_is_ambiguous(self) -> None:
        slot_us = 20
        left_pixels, left_lit = exposure(2.25 * slot_us, 20 * slot_us, slot_us)
        right_pixels, right_lit = exposure(50.25 * slot_us, 20 * slot_us, slot_us)
        result = compare_edges(read_edges(left_pixels, CENTERS, left_lit, slot_us),
                               read_edges(right_pixels, CENTERS, right_lit, slot_us), slot_us)
        for mode in ("integer", "integration"):
            self.assertEqual(result[mode]["reason"], "ambiguous_half_cycle")
            self.assertIsNone(result[mode]["offset_us"])

    def test_invalid_patterns_carry_no_timing(self) -> None:
        view = np.zeros((180, 240), np.uint8)
        for lit, reason in ((np.zeros(96, dtype=bool), "no_lit_leds"),
                            (np.ones(96, dtype=bool), "full_cycle"),
                            (np.isin(np.arange(96), [95, 0, 4]), "disconnected_lit_intervals")):
            with self.subTest(reason=reason):
                reading = read_edges(view, CENTERS, lit, 5)
                self.assertEqual(reading.integer_reason, reason)
                self.assertEqual(reading.integration_reason, reason)
                self.assertIsNone(reading.first_slot)
                self.assertIsNone(reading.start_phase_us)
