"""Read integer slots and estimate fractional exposure overlap from LED brightness."""

from dataclasses import dataclass
import math

import numpy as np


ROWS, COLUMNS = 8, 12
LED_COUNT = ROWS * COLUMNS


@dataclass(frozen=True)
class EdgeReading:
    first_slot: int | None
    last_slot: int | None
    lit_count: int
    integer_reason: str | None = None
    integration_reason: str | None = None
    start_phase_us: float | None = None
    end_phase_us: float | None = None
    first_fraction: float | None = None
    last_fraction: float | None = None
    full_signal: float | None = None
    dark_signal: float | None = None
    integration_first_slot: int | None = None
    integration_last_slot: int | None = None

    def as_dict(self) -> dict:
        return {
            "integer": {
                "status": "invalid" if self.integer_reason else "valid",
                "reason": self.integer_reason,
                "first_slot": self.first_slot,
                "last_slot": self.last_slot,
                "lit_count": self.lit_count,
            },
            "integration": {
                "status": "invalid" if self.integration_reason else "valid",
                "reason": self.integration_reason,
                "first_slot": self.integration_first_slot,
                "last_slot": self.integration_last_slot,
                "start_phase_us": self.start_phase_us,
                "end_phase_us": self.end_phase_us,
                "first_fraction": self.first_fraction,
                "last_fraction": self.last_fraction,
                "full_signal": self.full_signal,
                "dark_signal": self.dark_signal,
            },
        }


def _sample(view: np.ndarray, centers_xy: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    grid = centers_xy.reshape(ROWS, COLUMNS, 2)
    horizontal = np.linalg.norm(np.diff(grid, axis=1), axis=2)
    vertical = np.linalg.norm(np.diff(grid, axis=0), axis=2)
    pitch = np.full((ROWS, COLUMNS), np.inf)
    pitch[:, :-1] = horizontal
    pitch[:, 1:] = np.minimum(pitch[:, 1:], horizontal)
    pitch[:-1] = np.minimum(pitch[:-1], vertical)
    pitch[1:] = np.minimum(pitch[1:], vertical)
    if np.any(pitch < 6):
        return None

    signals = np.empty(LED_COUNT)
    clipped = np.empty(LED_COUNT, dtype=bool)
    for index, ((cx, cy), spacing) in enumerate(zip(centers_xy, pitch.ravel())):
        radius = 0.49 * spacing
        x0, x1 = math.ceil(cx - radius), math.floor(cx + radius) + 1
        y0, y1 = math.ceil(cy - radius), math.floor(cy + radius) + 1
        if x0 < 0 or y0 < 0 or x1 > view.shape[1] or y1 > view.shape[0]:
            return None
        yy, xx = np.ogrid[y0:y1, x0:x1]
        distance2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / spacing ** 2
        patch = view[y0:y1, x0:x1]
        core = patch[distance2 <= 0.24 ** 2]
        background = patch[(distance2 >= 0.34 ** 2) & (distance2 <= 0.49 ** 2)]
        if core.size == 0 or background.size == 0:
            return None
        signals[index] = np.mean(core) - np.median(background)
        clipped[index] = np.any(core == 255)
    return signals, clipped


def _integrated_boundary(index: int, direction: int, signals: np.ndarray, clipped: np.ndarray,
                         contrast: float, noise_floor: float) -> tuple[int, float] | None:
    adjacent = (index + direction) % LED_COUNT
    threshold = max(noise_floor, 0.2 * contrast)
    if clipped[adjacent]:
        return None
    if signals[adjacent] > threshold:
        # The spot detector can miss a partial pulse just outside a full slot.
        # Two successive partial pulses on the same boundary are ambiguous.
        beyond = (adjacent + direction) % LED_COUNT
        if (signals[index] < 0.9 * contrast or signals[adjacent] >= 0.6 * contrast
                or clipped[beyond] or signals[beyond] > threshold):
            return None
        index = adjacent
    return index, min(1.0, float(signals[index] / contrast))


def read_edges(view: np.ndarray, centers_xy: np.ndarray, lit: np.ndarray, slot_us: int) -> EdgeReading:
    """Read one view with samples in firmware scan order."""
    if view.ndim != 2 or view.dtype != np.uint8:
        raise ValueError("Expected a uint8 grayscale camera view")
    if centers_xy.shape != (LED_COUNT, 2) or not np.isfinite(centers_xy).all():
        raise ValueError("Expected 96 finite LED center coordinates")
    if lit.shape != (LED_COUNT,) or lit.dtype != np.bool_:
        raise ValueError("Expected 96 LED states in firmware scan order")
    if slot_us <= 0:
        raise ValueError("Slot duration must be positive")

    starts = np.flatnonzero(lit & ~np.roll(lit, 1))
    count = int(np.count_nonzero(lit))
    if count == 0:
        return EdgeReading(None, None, count, "no_lit_leds", "no_lit_leds")
    if count == LED_COUNT:
        return EdgeReading(None, None, count, "full_cycle", "full_cycle")
    if len(starts) != 1:
        return EdgeReading(None, None, count, "disconnected_lit_intervals", "disconnected_lit_intervals")

    first = int(starts[0])
    last = (first + count - 1) % LED_COUNT
    sampled = _sample(view, centers_xy)
    if sampled is None:
        return EdgeReading(first, last, count, integration_reason="sampling_geometry")
    signals, clipped = sampled
    if clipped[first] or clipped[last]:
        return EdgeReading(first, last, count, integration_reason="saturated_edge")

    interior = (first + np.arange(2, count - 2)) % LED_COUNT
    unclipped = interior[~clipped[interior]]
    if len(unclipped) < 4 or 2 * len(unclipped) <= len(interior):
        return EdgeReading(first, last, count, integration_reason="insufficient_full_slot_samples")
    dark = signals[~lit & ~clipped]
    if len(dark) < 4:
        return EdgeReading(first, last, count, integration_reason="insufficient_dark_slot_samples")

    full_signal = float(np.median(signals[unclipped]))
    dark_signal = float(np.median(dark))
    noise_floor = max(1.0, 6 * 1.4826 * float(np.median(np.abs(dark - dark_signal))))
    contrast = full_signal - dark_signal
    if contrast <= noise_floor:
        return EdgeReading(first, last, count, integration_reason="insufficient_contrast",
                           full_signal=full_signal, dark_signal=dark_signal)

    signals -= dark_signal
    if np.any(signals[[first, last]] <= noise_floor):
        return EdgeReading(first, last, count, integration_reason="uncertain_edge_brightness",
                           full_signal=full_signal, dark_signal=dark_signal)
    integrated_first = _integrated_boundary(first, -1, signals, clipped, contrast, noise_floor)
    integrated_last = _integrated_boundary(last, 1, signals, clipped, contrast, noise_floor)
    if integrated_first is None or integrated_last is None:
        return EdgeReading(first, last, count, integration_reason="ambiguous_edge",
                           full_signal=full_signal, dark_signal=dark_signal)

    first_index, first_fraction = integrated_first
    last_index, last_fraction = integrated_last
    period_us = LED_COUNT * slot_us
    return EdgeReading(
        first, last, count,
        start_phase_us=((first_index + 1 - first_fraction) * slot_us) % period_us,
        end_phase_us=((last_index + last_fraction) * slot_us) % period_us,
        first_fraction=first_fraction,
        last_fraction=last_fraction,
        full_signal=full_signal,
        dark_signal=dark_signal,
        integration_first_slot=first_index,
        integration_last_slot=last_index,
    )


def _cycle_offset(reference: float, other: float, period: int) -> float | None:
    half = period / 2
    offset = (other - reference + half) % period - half
    if math.isclose(abs(offset), half, rel_tol=0, abs_tol=1e-9):
        return None
    return offset


def compare_edges(reference: EdgeReading, other: EdgeReading, slot_us: int) -> dict:
    """Return two estimates of other minus reference exposure start, modulo one cycle."""
    integer = {"status": "invalid", "reason": None, "offset_slots": None, "offset_us": None}
    if reference.integer_reason or other.integer_reason:
        integer["reason"] = reference.integer_reason or other.integer_reason
    else:
        assert reference.first_slot is not None and other.first_slot is not None
        offset_slots = _cycle_offset(reference.first_slot, other.first_slot, LED_COUNT)
        if offset_slots is None:
            integer["reason"] = "ambiguous_half_cycle"
        else:
            integer.update(status="valid", offset_slots=int(offset_slots), offset_us=int(offset_slots) * slot_us)

    integration = {"status": "invalid", "reason": None, "offset_us": None}
    if reference.integration_reason or other.integration_reason:
        integration["reason"] = reference.integration_reason or other.integration_reason
    else:
        assert reference.start_phase_us is not None and other.start_phase_us is not None
        offset_us = _cycle_offset(reference.start_phase_us, other.start_phase_us, LED_COUNT * slot_us)
        if offset_us is None:
            integration["reason"] = "ambiguous_half_cycle"
        else:
            integration.update(status="valid", offset_us=offset_us)
    return {"integer": integer, "integration": integration}
