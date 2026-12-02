"""Validation of explicit capture metadata and complete four-view profiles."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from camsync_check.config import ConfigError, load_camera_profile, load_capture_mode


class ConfigTests(unittest.TestCase):
    def test_builtin_camera_profile(self) -> None:
        camera = load_camera_profile("builtin:b0267")
        self.assertEqual((camera.width, camera.height), (5120, 800))
        self.assertEqual([view.id for view in camera.views], [f"view_{index}" for index in range(4)])
        self.assertEqual(camera.views[3].crop, (3840, 0, 1280, 800))

    def test_custom_profile_accepts_explicit_crops(self) -> None:
        data = copy.deepcopy(load_camera_profile("builtin:b0267").definition)
        data["image"]["width"] = 1280
        for index, view in enumerate(data["views"]):
            view["crop_xywh"] = [index * 320, 0, 320, 800]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "camera.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            camera = load_camera_profile(str(path))
            self.assertEqual(camera.definition, data)
            self.assertEqual(camera.views[2].crop, (640, 0, 320, 800))
            data["views"][2]["crop_xywh"] = [639, 0, 320, 800]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ConfigError, "overlaps"):
                load_camera_profile(str(path))

    def test_rejects_unsupported_camera_profiles(self) -> None:
        original = load_camera_profile("builtin:b0267").definition
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "camera.json"
            for change, reason in (({"shutter": "rolling"}, "global-shutter"),
                                   ({"views": []}, "four camera views"),
                                   ({"schema_version": True}, "version 1")):
                with self.subTest(change=change):
                    path.write_text(json.dumps(original | change), encoding="utf-8")
                    with self.assertRaisesRegex(ConfigError, reason):
                        load_camera_profile(str(path))

    def test_metadata_selects_firmware_mode_and_not_reported_exposure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metadata.json"
            for requested, slot_us, protocol in (
                (10000, 250, "r4-rowmajor96-v2"),
                (1000, 20, "r4-rowmajor96-manual20-v1"),
                (250, 5, "r4-rowmajor96-manual5-v1"),
            ):
                with self.subTest(requested=requested):
                    path.write_text(json.dumps({"requested_exposure_us": requested, "exposure_us": 123,
                                                "timestamp_ns": 100}), encoding="utf-8")
                    mode = load_capture_mode(path)
                    self.assertEqual((mode.slot_us, mode.protocol), (slot_us, protocol))
                    self.assertEqual(mode.scan_order, tuple(range(96)))
            for value in (None, True, [], "250", 245, 100):
                with self.subTest(value=value):
                    path.write_text(json.dumps({"requested_exposure_us": value}), encoding="utf-8")
                    with self.assertRaisesRegex(ConfigError, "requested_exposure_us"):
                        load_capture_mode(path)
