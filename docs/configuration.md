# Configuration and Results

## Inputs

Pass the reference image and the other image in that order. Each argument names one wide frame from a four-view camera group. Supply the capture's `--metadata` JSON and choose a fixed `--orientation` for both frames. Pair frames using the capture associations from your acquisition software.

- `canonical` uses the [Arduino orientation photograph](../src/camsync_check/references/uno_r4_wifi.png). In this orientation USB is on the left and LEDs 0 through 95 run left to right and top to bottom.
- `rotated-180` uses the opposite orientation. The algorithm still measures the LED lattice perspective in each view.

## Capture metadata

The tool reads a top-level `requested_exposure_us` to select the target mode. Use the firmware and requested shutter combination implemented by the capture setup.

| `requested_exposure_us` | Nominal slot | Cycle | Firmware protocol |
| ---: | ---: | ---: | --- |
| 10000 | 250 µs | 24 ms | `r4-rowmajor96-v2` |
| 1000 | 20 µs | 1.92 ms | `r4-rowmajor96-manual20-v1` |
| 250 | 5 µs | 480 µs | `r4-rowmajor96-manual5-v1` |

Verify the firmware mode with serial `?` before capture. The requested exposure identifies the mode and supplies the expected approximate length of the bright run for the geometry check. The optical readings come from the pixels. Acquisition timestamps and manual labels are unnecessary for decoding.

## Camera profiles

The default `--camera-profile builtin:b0267` specifies 5120 × 800 uint8 grayscale images with four global-shutter 1280 × 800 horizontal views. The same profile is applied to both input images. Image positions identify the profile crops. Physical camera identity depends on the acquisition setup.

Pass `--camera-profile /path/to/camera.json` to use a complete custom profile. For example, the following describes four 640 × 480 horizontal views.

```json
{
  "schema_version": 1,
  "kind": "camera",
  "model": "My four-view camera group",
  "image": {"width": 2560, "height": 480, "channels": 1, "dtype": "uint8"},
  "shutter": "global",
  "views": [
    {"id": "left", "crop_xywh": [0, 0, 640, 480]},
    {"id": "center_left", "crop_xywh": [640, 0, 640, 480]},
    {"id": "center_right", "crop_xywh": [1280, 0, 640, 480]},
    {"id": "right", "crop_xywh": [1920, 0, 640, 480]}
  ]
}
```

Image size, type, and crop boundaries are validated. Use global-shutter images with separated LED centers and visible matrix boundaries.

## JSON output

The tool writes JSON with `schema_version: 1` on stdout and progress on stderr. Redirect stdout to a file to save the result. The output includes `resolved_profiles`, the fixed orientation, and the requested exposure, slot length, cycle length, and target protocol. The `reference` and `other` records include a `selected_view` ID and diagnostics for all four `views`. A usable integration estimate takes priority when choosing a view, followed by wider LED spacing and lower grid fit error. Both methods use the selected pair.

| Result | Meaning |
| --- | --- |
| `integer.offset_slots` and `integer.offset_us` | Signed difference between the first observed lit slots, in slots and microseconds |
| `integration.offset_us` | Signed difference between the exposure start phases estimated from boundary LED brightness |
| `status` and `reason` | Result validity and the reason for a rejected reading. Rejected values are `null`. |

Both methods report the other image minus the reference image modulo one LED cycle, centered on zero. Exactly half a cycle has two equally short signed representations and is ambiguous. A result of zero slots means both first observed lit slots match. See the [measurement model](design.md) for timing assumptions.

Review the per-view diagnostics when an image has no reliable lattice. Typical causes include occlusion, low contrast, merged LED spots, a board pointing in a different direction from the configuration, and ambiguity over which row is first. Clipped boundary pixels or too few usable full LEDs can invalidate the brightness estimate while preserving the integer result.

Exit code 0 means processing completed. Check each result's `status` before consuming its offset. An invalid input file or unsupported configuration returns exit code 2.
