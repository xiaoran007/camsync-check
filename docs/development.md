# Development and Setup

## Python environment

Use Python 3.11+ in the repository `.venv`. Agents must obtain authorization before using a system interpreter to create a missing environment and before installing missing dependencies; see [AGENTS.md](../AGENTS.md).

```sh
python3 -m venv .venv                 # One-time bootstrap with your approved interpreter
.venv/bin/python -m pip install -e .
```

All subsequent Python work uses `.venv/bin/python`. Runtime dependencies are NumPy and OpenCV headless. The pair reader runs locally with no model downloads.

## Firmware environment

Use Docker with Compose and Make, or VS Code's **Reopen in Container** command. Both use `.devcontainer/compose.yaml` and the same Dockerfile.

```sh
make image
make dev
make firmware
```

Inside the container, the equivalent build is `pio run -d firmware -e uno_r4_wifi`. Builds always run in the container. The environment pins the Debian Bookworm base image by digest, PlatformIO Core 6.1.18, `renesas-ra@1.9.0`, and ArduinoCore-renesas 1.6.0. Linux amd64 is used, with emulation on ARM hosts. The completed build used GCC 7.2.1. Transitive dependencies are not exhaustively locked.

Firmware products are in `firmware/.pio/build/uno_r4_wifi/`; packages are cached in `.cache/platformio/`. `firmware/generate_protocol.py` generates the C++ protocol header from the packaged target profile and rejects any table other than LEDs 0 through 95 for v2. Do not alter the table without changing protocol semantics and tests.

## Host upload and serial monitor

The host Arduino CLI handles USB; container passthrough is not needed. On macOS, with installation authorized:

```sh
brew install arduino-cli
arduino-cli core update-index
arduino-cli core install arduino:renesas_uno@1.6.0
```

```sh
make ports
make upload PORT=/dev/cu.usbmodemXXXX
make monitor PORT=/dev/cu.usbmodemXXXX
```

Replace the example port with the reported device. Set `ARDUINO_CLI=/path/to/arduino-cli` for an executable outside PATH. The wrapper uses `.venv` and only supports `BOARD=uno_r4_wifi`. It requires explicit ports, rejects missing/empty firmware, propagates errors, and never installs tools or retries automatically.

Upload writes the existing binary to RA4M1 and replaces its current application, retaining the ESP32-S3 bridge firmware. It does not rebuild; run `make firmware` after source changes. Close the monitor before uploading. If necessary, double-press RESET just after power-up, query ports again, and retry. See the [official board datasheet](https://docs-content.arduino.cc/resources/datasheets/ABX00087-datasheet.pdf) and [Arduino CLI upload reference](https://docs.arduino.cc/arduino-cli/commands-reference/arduino-cli_upload).

Serial uses 115200 baud. `?` reports protocol, timer clock, period counts, readiness, mode, and ISR count. In the 250 µs firmware, `s` selects the sweep, `c` runs the corner diagnostic, and `d` turns the matrix off. The firmware starts sweeping after boot. Compare the reported mode with the [capture settings](configuration.md#capture-metadata).

## Tests

```sh
make test
make firmware
```

`make test` uses standard-library `unittest`. Tests cover upload and monitor commands, protocol generation, camera profiles, matrix localization, phase decoding, and pair-reader output. End-to-end fixtures use synthetic exposures with known timing. Fake upload tools never access hardware.

Use affected tests while developing and run the complete suite before finishing a change. Regression tests accompany fixes. Remaining validation includes real captures across cameras/scenes, installed firmware behavior, ISR latency, electrical effects, and optical timing accuracy. Synthetic success and compiler success do not validate those properties. GPU inference, training, and benchmarking are not part of this implementation.

## Orientation photograph

The orientation photograph is Arduino's unmodified `featured.png` from `arduino/docs-content` commit `e0be49c2e6dfcf68923c3ddba166a982cea0c68a`. [Reference metadata](../src/camsync_check/references/uno_r4_wifi.json) records its source, creator, SHA-256, and license. Its canonical view has USB on the left, digital headers along the top, and the LED matrix at the lower right. The photograph and upstream license are kept under CC BY-SA 4.0.

## Layout and documentation

- `firmware/`: PlatformIO project and board-specific timer/GPIO code.
- `src/camsync_check/`: offline pair analysis, CLI, profiles, and orientation photograph.
- `scripts/read_target_pair.py`: repository entry point for the pair reader.
- `scripts/board.py`: host upload/monitor orchestration.
- `tests/`: automated tests and deterministic fixture generators.

README is the user entry point. Detailed configuration belongs in `configuration.md`, development/setup here, and measurement reasoning in `design.md`. Keep contributor rules in root `AGENTS.md`. Captures, private settings, results, `.venv`, and caches stay out of Git. Use small English commits; do not push automatically.
