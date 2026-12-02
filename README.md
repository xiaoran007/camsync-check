# camsync-check

Compare the exposure start times in two saved camera images using an Arduino UNO R4 WiFi LED target. The tool finds the matrix in each image, selects one usable view per camera group, and reports both an integer-slot reading and an estimate from boundary LED brightness.

## What to capture

- Capture the same sweeping target with both camera groups and save the two original grayscale images from the same capture pair.
- Keep the complete 8 × 12 matrix visible and the board in the same known orientation in both images. Clear spacing between LEDs helps localization. Brightness integration needs unclipped highlights.
- Save the capture's `metadata.json` containing `requested_exposure_us`. Set the shutter to the value associated with the firmware you are running.
- The built-in B0267 camera profile expects 5120 × 800 uint8 grayscale images with four horizontal views. Other layouts use an [explicit camera profile](docs/configuration.md#camera-profiles).

## Quick start

Use Docker with Compose and Make to build the target, Arduino CLI to upload it, and a project Python 3.11+ `.venv` to read images. See [development setup](docs/development.md) for installation.

| Slot | Requested shutter | `requested_exposure_us` | Build | Upload with `PORT=…` |
| --- | --- | ---: | --- | --- |
| 250 µs | 1/100 s | 10000 | `make firmware` | `make upload` |
| 20 µs | 1/1000 s | 1000 | `make firmware-quick` | `make upload-quick` |
| 5 µs | 1/4000 s | 250 | `make firmware-fine` | `make upload-fine` |

Run `make ports` to find the board's port. The target starts sweeping on power-up. Use `make monitor PORT=…` and send `?` to check `slot_us` and the [protocol ID](docs/configuration.md#capture-metadata).

Run the pair reader from the repository root with the reference image first.

```sh
shot=/path/to/capture/shot
.venv/bin/python scripts/read_target_pair.py \
  --metadata "$shot/metadata.json" \
  --orientation rotated-180 \
  "$shot/board-1.png" "$shot/board-2.png"
```

Use `canonical` when the board faces the same way as the [orientation photograph](src/camsync_check/references/uno_r4_wifi.png), or `rotated-180` when it is upside down. The installed `camsync-check` command takes the same arguments.

JSON output includes the selected views and both readings. Positive phase differences mean the second exposure starts later within the shortest signed representation of one LED cycle. The target repeats, so interpreting the phase difference as an absolute offset requires independent evidence that the true offset is smaller than half a cycle. If only integer localization succeeds, the brightness reading carries its own rejection reason.

## More information

- [Configuration and JSON output](docs/configuration.md)
- [Development and setup](docs/development.md)
- [Measurement design](docs/design.md)
- [Contributor rules](AGENTS.md)

Code uses [GPL v3](LICENSE). The Arduino orientation photograph retains its [upstream CC BY-SA 4.0 license](src/camsync_check/references/LICENSE-Arduino.txt).
