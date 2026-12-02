# Measurement Design

## Scope and timing chain

Two camera groups observe one UNO R4 WiFi target. Each input is a saved wide image with four views. The reader evaluates the views independently and selects one per image for both timing estimates. The selected views define the camera pair that was measured. Camera acquisition stays outside this repository.

```text
GPT event → GPIO update → LED pulse → exposure
          → saved images → matrix fit → boundary slots and brightness → phase difference
```

The target sweeps LEDs 0 through 95 in row-major order, yielding a cycle of 96 slots. The Python package's R4 profile holds the canonical lookup table and firmware protocol IDs. PlatformIO generates the C++ header from that profile. The supported slot lengths are 250, 20, and 5 µs. The former permuted sequence is incompatible with the current reader.

The firmware uses GPT with PCLKD, divider 1, integer period counts, and interrupt priority 2. Its GPIO updates use the ArduinoCore-renesas 1.6.0 matrix mapping. Only one LED conducts at a time and the nominal duty per LED in sweep mode is 1/96. The 250 µs firmware's corner diagnostic preserves this duty by pulsing one corner once per cycle and advancing corners every 21 cycles.

GPIO transitions follow timer interrupts. ISR latency, transition blanking, and oscillator scale contribute to optical timing. Serial status reports clock frequency, channel, period counts, and ISR count. Calibrating the oscillator and checking the timing of light pulses require independent measurements.

Prior firmware work compiled the 250 µs v2 firmware and recorded a user-reported flash of the earlier v1 firmware.

## Matrix localization

The reader detects repeated bright spots and uses their spacing and perspective to fit the 8 × 12 matrix. A valid fit needs spatial support and a plausible bright run. Unlit LED packages can help distinguish where the physical rows begin. The known orientation maps the fitted positions to physical indices. The geometry is estimated for each view, so the apparent size and angle can vary within the resolved lattice and orientation limits.

The scan order is circular. A usable image has a contiguous illuminated interval with distinct leading and trailing boundaries in that order. The request metadata identifies the nominal slot and expected approximate span. The observed edges come from the image. This model applies to a contiguous global-shutter exposure shorter than one cycle, with separated LED centers and sufficient contrast. A full cycle loses the boundary information.

## Exposure start estimates

For the integer result, let `s` be the first observed lit slot and `q` the nominal slot duration. Two images with leading slots `sA` and `sB` have a nominal start difference of `(sB − sA) × q` before cycle wrapping. If each leading slot was correctly identified, exposure starts somewhere within that slot. Slot quantization alone can then change the pair estimate by up to one slot. Missed dim edges, inaccurate geometry, and artifacts can cause further error.

For brightness integration, sample light at the boundary LED centers and subtract nearby background. Estimate the fractional coverage `f` of an edge slot by normalizing its signal to the dark and full-slot levels within that view. A dim adjacent slot can provide the boundary if its neighbor inside the bright run is consistent with a full slot and the next exterior slot is dark. For a linear response, comparable LED output, and negligible clipping, a first-slot overlap of `f` ends at the slot boundary. This gives an exposure start phase of `(s + 1 − f) × q`. At the last slot `t`, the analogous end phase is `(t + f) × q`. Reduce each phase modulo the cycle. Integration can be rejected when the edge or brightness references cannot support the estimate. The within-image brightness reference leaves residual uncertainty from LED-to-LED variation, optics, sensor response, and the pulse shape.

The reported difference is `start_other − start_reference` in the shortest signed representation modulo the cycle. Half-cycle ties are ambiguous. Converting the phase difference to an absolute exposure difference requires independent evidence that the true offset is smaller than half the cycle. Neither technique can recover the number of whole cycles separating images. Image-based evidence and a manual read of the same images can check decoder agreement. Physical accuracy needs an independently timed optical or exposure reference.

## Evidence and references

The user's `bapd8_acquisition` repository was inspected read-only at `b44b38b86d96990898676464ad7de7ef06ce0d0a` on 2026-09-04. Its hardware and capture documentation records OV9281 monochrome global-shutter sensors and a 5120 × 800 GREY composite of four 1280 × 800 views. These records are provenance for the built-in profile. Connector-to-image-slot mapping and physical exposure timing need independent evidence.

- [UNO R4 WiFi hardware](https://docs.arduino.cc/hardware/uno-r4-wifi/), [schematic](https://docs.arduino.cc/resources/schematics/ABX00087-schematics.pdf), and [datasheet](https://docs.arduino.cc/resources/datasheets/ABX00087-datasheet.pdf)
- [ArduinoCore-renesas 1.6.0 LED mapping and GPIO implementation](https://github.com/arduino/ArduinoCore-renesas/blob/1.6.0/libraries/Arduino_LED_Matrix/src/Arduino_LED_Matrix.h), [FspTimer implementation](https://github.com/arduino/ArduinoCore-renesas/blob/1.6.0/cores/arduino/FspTimer.cpp), and [board pins](https://github.com/arduino/ArduinoCore-renesas/blob/1.6.0/variants/UNOWIFIR4/variant.cpp)
- [RA4M1 Hardware Manual](https://www.renesas.com/en/document/mah/renesas-ra4m1-group-users-manual-hardware)
- [PlatformIO board support](https://docs.platformio.org/en/latest/boards/renesas-ra/uno_r4_wifi.html) and [platform 1.9.0 manifest](https://github.com/platformio/platform-renesas-ra/blob/v1.9.0/platform.json)
- [Arduino orientation photograph provenance](../src/camsync_check/references/uno_r4_wifi.json)
- [Arducam OV9281](https://docs.arducam.com/Raspberry-Pi-Camera/Native-camera/Global-Shutter/1MP-OV9281-OV9282/)
