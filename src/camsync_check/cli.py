"""Command-line orchestration for reading a captured image pair."""

import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .config import ORIENTATIONS, load_camera_profile, load_capture_mode


def main() -> int:
    parser = argparse.ArgumentParser(description="Read optical timing from two saved four-view images.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--metadata", required=True, type=Path, help="Capture metadata JSON with requested_exposure_us")
    parser.add_argument("--orientation", required=True, choices=ORIENTATIONS,
                        help="Fixed orientation of the UNO R4 in the camera views")
    parser.add_argument("--camera-profile", default="builtin:b0267", help="Built-in profile or camera profile JSON")
    parser.add_argument("reference", type=Path, help="Reference four-view image")
    parser.add_argument("other", type=Path, help="Other four-view image")
    args = parser.parse_args()

    import cv2
    from .analysis import analyze_pair

    try:
        mode = load_capture_mode(args.metadata)
        camera = load_camera_profile(args.camera_profile)
        result = analyze_pair(args.reference, args.other, camera, mode, args.orientation,
                              lambda message: print(message, file=sys.stderr, flush=True))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, cv2.error) as error:
        print(f"camsync-check: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("camsync-check: interrupted", file=sys.stderr)
        return 130
    return 0
