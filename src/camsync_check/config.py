"""Camera profiles and timing modes for a captured image pair."""

from dataclasses import dataclass
from importlib.resources import files
import json
from pathlib import Path
import re

ORIENTATIONS = ("canonical", "rotated-180")


class ConfigError(ValueError):
    """An invalid or unsupported input configuration."""


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ConfigError(f"{path}: expected a JSON object")
    return value


def keys(value: object, required: set[str], location: str) -> None:
    if not isinstance(value, dict):
        raise ConfigError(f"{location}: expected an object")
    missing, extra = required - value.keys(), value.keys() - required
    if missing or extra:
        raise ConfigError(f"{location}: missing {sorted(missing)}, unknown {sorted(extra)}")


def integer(value: object, location: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigError(f"{location}: expected an integer between {minimum} and {maximum}")
    return value


def identifier(value: object, location: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ConfigError(f"{location}: use letters, numbers, underscores, or hyphens")
    return value


def profile(reference: str, kind: str) -> dict:
    if reference.startswith("builtin:"):
        name = identifier(reference.removeprefix("builtin:"), "built-in profile")
        resource = files("camsync_check").joinpath("profiles", f"{name}.json")
        result = json.loads(resource.read_text(encoding="utf-8"))
    else:
        result = read_json(Path(reference))
    if (not isinstance(result, dict) or type(result.get("schema_version")) is not int
            or result["schema_version"] != 1 or result.get("kind") != kind):
        raise ConfigError(f"{reference}: expected a version 1 {kind} profile")
    return result


@dataclass(frozen=True)
class CameraView:
    id: str
    crop: tuple[int, int, int, int]


@dataclass(frozen=True)
class CameraProfile:
    width: int
    height: int
    views: tuple[CameraView, ...]
    definition: dict


def load_camera_profile(reference: str) -> CameraProfile:
    data = profile(reference, "camera")
    keys(data, {"schema_version", "kind", "model", "image", "shutter", "views"}, reference)
    image = data["image"]
    keys(image, {"width", "height", "channels", "dtype"}, f"{reference}.image")
    if (data["shutter"] != "global" or type(image["channels"]) is not int
            or image["channels"] != 1 or image["dtype"] != "uint8"):
        raise ConfigError(f"{reference}: expected a global-shutter uint8 grayscale profile")
    if not isinstance(data["model"], str) or not data["model"].strip():
        raise ConfigError(f"{reference}: expected a camera model name")
    width = integer(image["width"], f"{reference}.image.width", 1, 65536)
    height = integer(image["height"], f"{reference}.image.height", 1, 65536)
    if not isinstance(data["views"], list) or len(data["views"]) != 4:
        raise ConfigError(f"{reference}: expected exactly four camera views")
    views: list[CameraView] = []
    for view in data["views"]:
        keys(view, {"id", "crop_xywh"}, f"{reference}.views")
        name = identifier(view["id"], "view.id")
        if any(previous.id == name for previous in views):
            raise ConfigError(f"{reference}: duplicate view ID {name}")
        crop = view["crop_xywh"]
        if not isinstance(crop, list) or len(crop) != 4:
            raise ConfigError(f"{name}: crop_xywh must have four integers")
        x, y, w, h = (integer(value, f"{name}.crop_xywh", minimum, limit)
                      for value, minimum, limit in zip(crop, (0, 0, 1, 1), (width, height, width, height)))
        if x + w > width or y + h > height:
            raise ConfigError(f"{name}: crop exceeds configured image size")
        for previous in views:
            px, py, pw, ph = previous.crop
            if x < px + pw and px < x + w and y < py + ph and py < y + h:
                raise ConfigError(f"{name}: crop overlaps {previous.id}")
        views.append(CameraView(name, (x, y, w, h)))
    return CameraProfile(width, height, tuple(views), data)


@dataclass(frozen=True)
class CaptureMode:
    requested_exposure_us: int
    slot_us: int
    protocol: str
    scan_order: tuple[int, ...]
    definition: dict


def load_capture_mode(metadata_path: Path) -> CaptureMode:
    requested = read_json(metadata_path).get("requested_exposure_us")
    profile_keys = {10000: None, 1000: "manual_quick_check", 250: "manual_fine_check"}
    if type(requested) is not int or requested not in profile_keys:
        raise ConfigError(f"{metadata_path}: requested_exposure_us must be 10000, 1000, or 250")
    target = profile("builtin:uno_r4_wifi", "target")
    profile_key = profile_keys[requested]
    timing = target if profile_key is None else target[profile_key]
    scan_order = tuple(target["scan_order"])
    if scan_order != tuple(range(96)):
        raise ConfigError("The UNO R4 firmware and decoder require the shared row-major scan order")
    return CaptureMode(requested, timing["slot_us"], timing["protocol"], scan_order, target)
