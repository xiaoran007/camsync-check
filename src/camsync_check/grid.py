"""Locate the R4's regular LED lattice in one fixed-orientation view."""

from collections.abc import Iterator
from dataclasses import dataclass

import cv2
import numpy as np

ROWS, COLUMNS = 8, 12
_SITES = np.column_stack((np.tile(np.arange(COLUMNS), ROWS),
                          np.repeat(np.arange(ROWS), COLUMNS)))


@dataclass(frozen=True)
class Grid:
    centers_xy: np.ndarray
    lit: np.ndarray
    pitch_px: float
    reprojection_error_px: float


@dataclass(frozen=True)
class _Placement:
    grid: Grid
    signal: float
    lens_signal: float


def _project(transform: np.ndarray, sites: np.ndarray) -> np.ndarray:
    return cv2.perspectiveTransform(np.float32(sites)[None], transform)[0]


def _spot_peaks(view: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    pixels = np.float32(view)
    detail = cv2.GaussianBlur(pixels, (0, 0), 1.2) - cv2.GaussianBlur(pixels, (0, 0), 3.2)
    maxima = (detail == cv2.dilate(detail, np.ones((7, 7), np.uint8))) & (detail >= 3)
    y, x = np.nonzero(maxima)
    peaks = detail[y, x]
    strongest = np.argsort(-peaks, kind="stable")[:150]
    return np.column_stack((x[strongest], y[strongest])), peaks[strongest], detail


def _local_groups(points: np.ndarray) -> list[np.ndarray]:
    steps = points[None, :, :] - points[:, None, :]
    lengths = np.linalg.norm(steps, axis=2)
    plausible = (lengths >= 5) & (lengths <= 30)
    dx, dy = steps[:, :, 0], steps[:, :, 1]
    horizontal = plausible & (dx >= 4) & (abs(dy) <= 1.65 * dx)
    vertical = plausible & (dy >= 4) & (abs(dx) <= 1.65 * dy)
    joined = np.zeros(lengths.shape, dtype=bool)
    for origin in range(len(points)):
        for right in np.flatnonzero(horizontal[origin]):
            for down in np.flatnonzero(vertical[origin]):
                u, v = steps[origin, [right, down]]
                pitch_x, pitch_y = lengths[origin, [right, down]]
                if abs(u @ v) >= 0.4 * pitch_x * pitch_y or not 0.6 <= pitch_x / pitch_y <= 1.66:
                    continue
                if u[0] * v[1] <= u[1] * v[0]:
                    continue
                opposite = points[right] + points[down] - points[origin]
                residual = np.linalg.norm(points - opposite, axis=1)
                corner = int(residual.argmin())
                if residual[corner] > 0.19 * min(pitch_x, pitch_y):
                    continue
                for a, b in ((origin, right), (origin, down), (right, corner), (down, corner)):
                    joined[a, b] = joined[b, a] = True

    remaining = set(np.where(joined.any(axis=1))[0])
    groups = []
    while remaining:
        component = {remaining.pop()}
        frontier = component.copy()
        while frontier:
            frontier = set(np.where(joined[sorted(frontier)].any(axis=0))[0]) & remaining
            component.update(frontier)
            remaining.difference_update(frontier)
        if len(component) >= 15:
            groups.append(np.array(sorted(component)))
    return sorted(groups, key=len, reverse=True)


def _transforms(points: np.ndarray, seeds: np.ndarray) -> Iterator[tuple[np.ndarray, float, np.ndarray]]:
    for origin in seeds[::2]:
        steps = seeds - origin
        dx, dy = steps.T
        lengths = np.linalg.norm(steps, axis=1)
        plausible = (lengths >= 5) & (lengths <= 30)
        horizontal = steps[plausible & (dx >= 4) & (abs(dy) <= 1.4 * dx)]
        vertical = steps[plausible & (dy >= 4) & (abs(dx) <= 1.4 * dy)]
        for u in horizontal:
            for v in vertical:
                pitch_x, pitch_y = np.linalg.norm(u), np.linalg.norm(v)
                if not 0.6 <= pitch_x / pitch_y <= 1.66 or abs(u @ v) >= 0.4 * pitch_x * pitch_y:
                    continue
                basis = np.column_stack((u, v))
                if np.linalg.det(basis) <= 0:
                    continue
                local = (points - origin) @ np.linalg.inv(basis).T
                indices = np.rint(local)
                near = (np.linalg.norm(local - indices, axis=1) < 0.44) & (abs(indices).max(axis=1) <= 13)
                if np.count_nonzero(near) < 15:
                    continue
                transform, inliers = cv2.findHomography(
                    indices[near], points[near], cv2.RANSAC, 1.7, maxIters=80
                )
                if transform is None or inliers is None or int(inliers.sum()) < 15:
                    continue
                support = indices[near][inliers[:, 0].astype(bool)].astype(int)
                if np.ptp(support[:, 0]) < COLUMNS - 2 or np.ptp(support[:, 1]) < 2:
                    continue
                yield transform, float(min(pitch_x, pitch_y)), support


def _projected_placement(
    transform: np.ndarray, origin: np.ndarray, points: np.ndarray, pitch: float,
    expected_slots: float, shape: tuple[int, ...],
) -> tuple[Grid, np.ndarray] | None:
    centers = _project(transform, _SITES + origin)
    if not np.isfinite(centers).all() or (centers.min(axis=0) < pitch).any():
        return None
    if (centers.max(axis=0) >= np.array(shape[::-1]) - pitch).any():
        return None
    grid = centers.reshape(ROWS, COLUMNS, 2)
    x_steps = np.diff(grid, axis=1)
    y_steps = np.diff(grid, axis=0)
    steps = np.concatenate((x_steps.reshape(-1, 2), y_steps.reshape(-1, 2)))
    lengths = np.linalg.norm(steps, axis=1)
    if lengths.min() < 5 or lengths.max() > 1.9 * lengths.min():
        return None
    if np.any(x_steps[:, :, 0] <= 0) or np.any(y_steps[:, :, 1] <= 0):
        return None
    distances = np.linalg.norm(centers[:, None] - points[None, :], axis=2)
    matches = distances.argmin(axis=1)
    errors = distances[np.arange(len(centers)), matches]
    lit = errors < min(0.29 * pitch, 2.6)
    count = int(lit.sum())
    # Requested exposure is only a broad plausibility check; count need not match it.
    if abs(count - expected_slots) > max(5, 0.18 * expected_slots):
        return None
    if len(np.unique(matches[lit])) != count or np.count_nonzero(lit & ~np.roll(lit, 1)) != 1:
        return None
    if not lit.reshape(ROWS, COLUMNS).all(axis=1).any():
        return None
    residual = float(np.sqrt(np.mean(errors[lit] ** 2)))
    if residual > 0.18 * float(lengths.min()):
        return None
    return Grid(centers, lit, float(lengths.min()), residual), matches[lit]


def _row_contrasts(detail: np.ndarray, centers: np.ndarray) -> np.ndarray:
    return cv2.remap(detail, centers.reshape(-1, COLUMNS, 2), None, cv2.INTER_LINEAR)


def _placements(
    transforms: Iterator[tuple[np.ndarray, float, np.ndarray]], points: np.ndarray,
    peaks: np.ndarray, detail: np.ndarray, expected_slots: float,
) -> list[_Placement]:
    placements = []
    for transform, pitch, support in transforms:
        mid_x, mid_y = np.rint(np.median(support, axis=0)).astype(int)
        for top in range(mid_y - ROWS + 1, mid_y + 1):
            for left in range(mid_x - COLUMNS + 1, mid_x + 1):
                origin = np.array([left, top])
                overlap = ((support >= origin) & (support < origin + [COLUMNS, ROWS])).all(axis=1)
                if np.count_nonzero(overlap) < 0.8 * len(support):
                    continue
                fitted = _projected_placement(transform, origin, points, pitch, expected_slots, detail.shape)
                if fitted is None:
                    continue
                grid, matches = fitted
                dark_rows = ~grid.lit.reshape(ROWS, COLUMNS).any(axis=1)
                if not dark_rows.any():
                    continue
                wrap = bool(grid.lit[0] and grid.lit[-1])
                row_signal = np.median(_row_contrasts(detail, grid.centers_xy), axis=1)
                outer_sites = np.array([(col, row) for row in (-1, ROWS) for col in range(COLUMNS)])
                outside = _project(transform, outer_sites + origin)
                exterior = np.maximum(np.median(_row_contrasts(detail, outside), axis=1), 0)
                # A wrapping run fixes both outer rows. Otherwise every dark row
                # must identify its lens surface to place the bright band vertically.
                dark_signal = np.median(row_signal[dark_rows]) if wrap else np.min(row_signal[dark_rows])
                lens_signal = float(dark_signal - np.mean(exterior))
                if lens_signal < 0.6:
                    continue
                strength = float(len(matches) * np.median(peaks[matches]))
                placements.append(_Placement(grid, strength, lens_signal))
    return placements


def locate_grid(view: np.ndarray, expected_slots: float) -> Grid | None:
    """Find a single 8×12 lattice with a circular bright segment and visible dark lens rows."""
    points, strengths, detail = _spot_peaks(view)
    placements = []
    for group in _local_groups(points)[:2]:
        bright = strengths >= 0.37 * np.percentile(strengths[group], 75)
        centers, peaks = points[bright], strengths[bright]
        fits = _transforms(centers, points[group])
        placements.extend(_placements(fits, centers, peaks, detail, expected_slots))
    if not placements:
        return None
    placements.sort(key=lambda fit: (fit.signal, fit.lens_signal, -fit.grid.reprojection_error_px), reverse=True)
    best = placements[0]
    for alternative in placements[1:]:
        if alternative.signal < 0.95 * best.signal:
            break
        difference = np.linalg.norm(alternative.grid.centers_xy - best.grid.centers_xy, axis=1)
        if float(np.median(difference)) > 0.5 * best.grid.pitch_px and alternative.lens_signal >= 0.75 * best.lens_signal:
            return None
    return best.grid
