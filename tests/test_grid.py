"""Exercise the image detector with independently projected LED centers."""

import unittest

import numpy as np

from camsync_check.grid import locate_grid


def render_grid(
    first: int, count: int, *, pitch: float = 10.0, angle: float = 0.32,
    perspective: float = 0.008, dark_signal: float = 24.0, seed: int = 421,
    missing: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:280, :360]
    image = 16 + x * 0.009 + y * 0.014 + rng.normal(0, 0.6, x.shape)
    slots = np.arange(96)
    col, row = slots % 12, slots // 12
    denominator = 1 + perspective * (col - 0.7 * row)
    x_grid = 127 + pitch * (col * np.cos(angle) - row * np.sin(angle)) / denominator
    y_grid = 89 + pitch * (col * np.sin(angle) + row * np.cos(angle)) / denominator
    lit = (slots - first) % 96 < count
    if missing is not None:
        lit[missing] = False
    for cx, cy, on in zip(x_grid, y_grid, lit, strict=True):
        strength = rng.uniform(152, 181) if on else dark_signal
        image += strength * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * (pitch * 0.145) ** 2))
    # Unrelated bright lights and ordinary image texture must not set the origin.
    image += 195 * np.exp(-((x - 61.5) ** 2 + (y - 190.8) ** 2) / 7)
    image += 165 * np.exp(-((x - 290.4) ** 2 + (y - 61.0) ** 2) / 9)
    return np.clip(np.rint(image), 0, 255).astype(np.uint8), np.column_stack((x_grid, y_grid)), lit


class GridTests(unittest.TestCase):
    def assert_grid(self, first: int, count: int, **settings: float) -> None:
        image, expected_centers, expected_lit = render_grid(first, count, **settings)
        found = locate_grid(image, float(count))
        self.assertIsNotNone(found)
        assert found is not None
        np.testing.assert_array_equal(found.lit, expected_lit)
        errors = np.linalg.norm(found.centers_xy - expected_centers, axis=1)
        self.assertLess(float(errors.max()), 2.2)
        self.assertLess(found.reprojection_error_px, 1.0)

    def test_contiguous_band_finds_absolute_row(self) -> None:
        self.assert_grid(28, 40)

    def test_wrapping_band_finds_both_parts(self) -> None:
        self.assert_grid(66, 49, pitch=13.0, angle=-0.45, perspective=0.004)

    def test_plausibility_does_not_force_exact_exposure(self) -> None:
        image, _, lit = render_grid(4, 49)
        found = locate_grid(image, 50.0)
        self.assertIsNotNone(found)
        assert found is not None
        np.testing.assert_array_equal(found.lit, lit)
        self.assertIsNone(locate_grid(image, 30.0))

    def test_invisible_dark_rows_leave_absolute_position_ambiguous(self) -> None:
        image, _, _ = render_grid(30, 48, dark_signal=0.0)
        self.assertIsNone(locate_grid(image, 50.0))

    def test_blank_and_solid_grid_are_rejected(self) -> None:
        self.assertIsNone(locate_grid(np.zeros((280, 360), dtype=np.uint8), 50.0))
        image, _, _ = render_grid(0, 96)
        self.assertIsNone(locate_grid(image, 50.0))

    def test_missing_interior_lamp_does_not_form_a_valid_run(self) -> None:
        image, _, _ = render_grid(28, 40, missing=45)
        self.assertIsNone(locate_grid(image, 40.0))

    def test_two_equally_supported_targets_are_ambiguous(self) -> None:
        image, _, _ = render_grid(28, 40)
        self.assertIsNone(locate_grid(np.hstack((image, image)), 40.0))
