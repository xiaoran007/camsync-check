"""Deterministic images of known, continuously integrated target pulses."""

import cv2
import numpy as np


def target_view(start_us: float, duration_us: float, slot_us: int, *, pitch: int = 13,
                reverse: bool = False, clipped: bool = False) -> np.ndarray:
    image = np.full((280, 360), 13, dtype=np.uint8)
    cycle_us = 96 * slot_us
    for slot in range(96):
        row, col = divmod(95 - slot if reverse else slot, 12)
        scale = 1 + 0.005 * col + 0.003 * row
        x = round(81 + pitch * (col + 0.22 * row) / scale)
        y = round(72 + pitch * (row + 0.19 * col) / scale)
        left = slot * slot_us
        right = left + slot_us
        overlap = 0.0
        for period in (0, cycle_us):
            overlap += max(0.0, min(right + period, start_us + duration_us) - max(left + period, start_us))
        signal = 330 if clipped else 167
        brightness = min(255, round(23 + signal * overlap / slot_us))
        cv2.circle(image, (x, y), max(2, round(0.24 * pitch)), brightness, thickness=-1)
    return image


def wide_frame(views: dict[int, np.ndarray]) -> np.ndarray:
    frame = np.full((800, 5120), 13, dtype=np.uint8)
    for index, image in views.items():
        x = index * 1280 + 260
        frame[165:165 + image.shape[0], x:x + image.shape[1]] = image
    return frame
