"""Read and compare one explicit pair of wide camera images."""

from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from .config import ORIENTATIONS, CameraProfile, CaptureMode, ConfigError
from .grid import locate_grid
from .timing import EdgeReading, compare_edges, read_edges

def read_frame(path: Path, camera: CameraProfile) -> np.ndarray:
    frame = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if frame is None:
        raise ConfigError(f"Cannot decode image: {path}")
    if frame.dtype != np.uint8 or frame.shape != (camera.height, camera.width):
        raise ConfigError(f"{path}: expected uint8 grayscale {camera.width}x{camera.height}, "
                          f"got {frame.dtype} {frame.shape}")
    return frame


def read_views(path: Path, frame: np.ndarray, camera: CameraProfile, mode: CaptureMode,
               order: np.ndarray, progress: Callable[[str], None]) -> tuple[dict, EdgeReading | None]:
    reports = []
    candidates = []
    for number, crop in enumerate(camera.views, start=1):
        progress(f"{path.name}: locating {crop.id} ({number}/{len(camera.views)})")
        x, y, width, height = crop.crop
        view = frame[y:y + height, x:x + width]
        grid = locate_grid(view, mode.requested_exposure_us / mode.slot_us)
        if grid is None:
            reports.append({"id": crop.id, "status": "invalid", "reason": "grid_not_found_or_ambiguous"})
            continue
        reading = read_edges(view, grid.centers_xy[order], grid.lit[order], mode.slot_us)
        valid = reading.integer_reason is None
        reports.append({"id": crop.id, "status": "valid" if valid else "invalid",
                        "reason": reading.integer_reason, "pitch_px": grid.pitch_px,
                        "reprojection_error_px": grid.reprojection_error_px, **reading.as_dict()})
        if valid:
            quality = (reading.integration_reason is None, grid.pitch_px, -grid.reprojection_error_px)
            candidates.append((quality, crop.id, reading))
    if candidates:
        _, selected_view, selected_reading = max(candidates, key=lambda candidate: candidate[0])
    else:
        selected_view, selected_reading = None, None
    return {"path": str(path), "selected_view": selected_view, "views": reports}, selected_reading


def analyze_pair(reference_path: Path, other_path: Path, camera: CameraProfile, mode: CaptureMode,
                 orientation: str, progress: Callable[[str], None]) -> dict:
    if reference_path.resolve() == other_path.resolve():
        raise ConfigError("Supply two distinct captured images")
    if orientation not in ORIENTATIONS:
        raise ConfigError(f"Unsupported fixed orientation: {orientation}")
    order = np.asarray(mode.scan_order)
    if orientation == "rotated-180":
        order = len(order) - 1 - order
    reference_frame = read_frame(reference_path, camera)
    other_frame = read_frame(other_path, camera)
    reference, left = read_views(reference_path, reference_frame, camera, mode, order, progress)
    other, right = read_views(other_path, other_frame, camera, mode, order, progress)
    if left is None or right is None:
        missing = [name for name, reading in (("reference", left), ("other", right)) if reading is None]
        invalid = {"status": "invalid", "reason": f"{'_and_'.join(missing)}_no_usable_view", "offset_us": None}
        comparison = {"integer": {**invalid, "offset_slots": None}, "integration": invalid}
    else:
        comparison = compare_edges(left, right, mode.slot_us)
    return {
        "schema_version": 1,
        "orientation": orientation,
        "requested_exposure_us": mode.requested_exposure_us,
        "slot_us": mode.slot_us,
        "cycle_us": len(order) * mode.slot_us,
        "protocol": mode.protocol,
        "offset_scope": "shortest_cycle_relative_exposure_start_other_minus_reference",
        "resolved_profiles": {"camera": camera.definition, "target": mode.definition},
        "reference": reference,
        "other": other,
        **comparison,
    }
