"""Generate the firmware lookup table from the Python package's target profile."""

import json
from pathlib import Path

Import("env")

profile = json.loads((Path(env.subst("$PROJECT_DIR")).parent /
                      "src/camsync_check/profiles/uno_r4_wifi.json").read_text())
order = profile["scan_order"]
if order != list(range(96)) or profile["slot_us"] != 250 or profile["protocol"] != "r4-rowmajor96-v2":
    raise ValueError("Expected row-major LEDs 0 through 95 at 250 us")
timing = profile
environment = env.subst("$PIOENV")
if environment != "uno_r4_wifi":
    profile_key, slot_us = {
        "uno_r4_wifi_quick": ("manual_quick_check", 20),
        "uno_r4_wifi_fine": ("manual_fine_check", 5),
    }[environment]
    timing = profile[profile_key]
    if timing != {"protocol": f"r4-rowmajor96-manual{slot_us}-v1", "slot_us": slot_us}:
        raise ValueError(f"Expected the {slot_us} us visual check protocol")
directory = Path(env.subst("$BUILD_DIR")) / "generated"
directory.mkdir(parents=True, exist_ok=True)
header = directory / "optical_protocol.h"
content = ("// Generated from the target profile; do not edit.\n#pragma once\n#include <stdint.h>\n"
           "namespace optical_protocol {\n"
           f"constexpr uint32_t slot_us = {timing['slot_us']};\n"
           f"constexpr const char *id = {json.dumps(timing['protocol'])};\n"
           "constexpr uint8_t scan_order[96] = {" + ", ".join(map(str, order)) + "};\n}\n")
if not header.exists() or header.read_text() != content:
    header.write_text(content)
env.Append(CPPPATH=[str(directory)])
