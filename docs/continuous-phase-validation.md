# Ten-minute optical validation of continuous phase control

## Measurement

The reported result is an average of about 21 µs over ten minutes on a shared clock. Preserve the original calculation, timestamp event, camera pair, sample selection and denominator. Those details determine whether an optical result is directly comparable. For the new experiment, report both signed mean offset and mean absolute error (MAE) of exposure start, with positive offset when camera B starts later. A controller that alternates between +40 and −40 µs has zero signed mean and 40 µs MAE.

Ansari et al. reset synchronization before each of 239 alignment trials. Their Table II reports a maximum timestamp phase error of 21 µs and a mean absolute phase error of 7 µs. Their independent two-phone optical measurement gave a maximum of 121 µs and a mean absolute error of 32 µs. Our experiment uses their independent optical check and follows the controller throughout each run. [ICCP 2019, sections VI-A and VI-B](https://ar5iv.labs.arxiv.org/html/1812.09366#S6)

## Target and camera settings

| Stage | Slot | Full cycle | Requested shutter | Exposure span | Conditional pair half-width |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current geometry and capture check | 250 µs | 24 ms | 1/100 s | 40 slots | 500 µs |
| Proposed continuous tracking measurement | 6 µs | 576 µs | 1/4000 s | about 42 slots | 12 µs |

Use fixed exposure, gain and frame rate on all eight views. Record the effective exposure and its provenance. Check the dimmest view for clear boundary LEDs and the brightest for clipping. Keep the controller's update rate and timestamp semantics the same across comparison runs. The short-exposure result applies to that camera configuration.

Only the 250 µs protocol exists today. The 6 µs candidate retains the 96-LED binary sequence and assumes at most one missed boundary slot per camera. Its ideal unambiguous range is ±288 µs. An independently established per-pair limit of ±250 µs would leave margin for the conditional interval. A ten-minute average establishes no such limit. To measure loss of lock, acquire a coarse observation independent of controller error estimates and tied to the same frame pairs, such as independently timed exposure-active edges with a verified relationship to exposure start. Without cycle disambiguation, report phase modulo 576 µs and leave absolute excursions unresolved. [Measurement model](design.md)

## Qualify the instrument

1. Check the existing 250 µs mode on both boards' camera views. Add a versioned 6 µs protocol to firmware and decoder before attempting fine-mode capture. On the bench, compare a timer reference against the LED waveform using a photodiode and oscilloscope. Check light-on duration, slot spacing, blanking, missed steps and timing over ten minutes. At 6 µs the interrupt path has about 288 CPU cycles per slot at 48 MHz.
2. Blind the decoder to independently measured delays. Include 0, both signs near 21 µs, and larger offsets such as ±100 µs. Sample multiple phases within a slot and positions around the LED cycle. Include a varying-delay sequence with sign changes and a known MAE near 21 µs. A programmed trigger delay alone does not establish actual exposure skew. Record reference uncertainty and use separate data for tuning and verification.
3. As a proposed instrument goal, require the ten-minute optical MAE to agree with the independent reference MAE within 5 µs across the held-out near-21 µs sequences, accounting for reference uncertainty. Check signed bias, coverage and phase dependence for each reported camera pair. This is an empirical goal for the aggregate. Each frame still carries its conditional interval. If calibration cannot support the goal, retain the interval and use the independent exposure measurement for the quantitative comparison. Do not assume that averaging removes a fixed offset or threshold bias.

## Ten-minute comparisons

Start with three matched pairs of runs. In each pair use the same initialization procedure, exposure, frame rate, load and clock topology. Alternate condition order. After initial acquisition of lock, start a 600 s measurement window. Keep initial acquisition time separately and retain the entire subsequent window, including any loss and recovery.

| Condition | Controller during the 600 s window | Question |
| --- | --- | --- |
| Align once | Freeze phase corrections after initial alignment | How far do the cameras drift without tracking? |
| Continuous | Keep the production controller and its update cadence active | What error, drift and excursions remain under feedback? |

Log acquisition-supplied frame pairs, shared-clock timestamps with event semantics, correction commands and application frames when known, lock state, and all optical results and rejection reasons. Use the target only for observation. Preserve logs for both four-view sources even when they share an acquisition node. If recovery is a performance requirement, add a separate run with a documented phase step at a known time; measure peak error and elapsed time to sustained re-entry into a tolerance and dwell time declared before that run.

## Report

- Compare the historical metric and optical metric on common valid pairs. Also show timestamp results for all available pairs, the valid optical fraction and gaps over time. A gap can conceal a loss of lock.
- Show one signed offset trace against elapsed time, overlay correction events, and summarize every 10 s. Report full-run signed mean, MAE, P95 of absolute offset, maximum observed absolute offset and longest excursion beyond a predeclared application tolerance. Keep invalid or cycle-ambiguous spans visible. The existing CLI's P95 of residuals about the median measures a different quantity.
- Publish the selected representative pair, all 16 cross-board results, and the six within-board pairs for each board. Use independently restarted runs for repeatability. Consecutive frames and camera pairs sharing a sensor are correlated.
- State the measured reference uncertainty, empirical aggregate error, slot interval assumptions and exposure. Compare the two conditions per run. A claim about ten-minute average performance and a claim about every frame require separate evidence.
