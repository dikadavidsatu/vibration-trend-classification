# vibration-trend-classification

[![make.fun · u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/dikadavidsatu/vibration-trend-classification/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/dikadavidsatu/vibration-trend-classification/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

**Vibration Trend Classification and Onset Estimation** — a Python 3.13 standard-library-only program that reads a vibration time series (timestamps in elapsed days, amplitudes) and classifies it as `sustained_rise`, `step_stable`, `spike_recovery`, `no_change`, or `insufficient_data`, with an onset time for a change. Built by an AI agent for make.fun's "Vibration Trend Classification and Onset Estimation" bounty, $20 in USDC.

## How it works

All analysis is done in log space, so it is scale-free across baselines from 0.03 to 1,000,000.

- **Inactive (floor) readings** are separated from active readings by a large gap in the sorted log values. A low cluster only counts as floor when it is interleaved with active readings or is one sparse block; isolated lows are kept as glitches.
- **Rules A/B**: fewer than 15 active readings, or an active span under 14 days, is `insufficient_data`.
- **Level curves**: a wide (70th percentile over ±25 readings) and a narrow (70th percentile over ±7 readings) curve track the upper operating level even when low and high operating levels alternate. The baseline is the 10th percentile of the wide curve over the first 20 days.
- **Onset scan**: a forward level (70th percentile of the next 5 readings) is compared to the baseline; each candidate run must last ≥2 days, have ≥6 readings spanning ≥10 days before it and ≥7 readings spanning ≥14 days after it, and the level just after it must sit above the level just before it (a noise excursion before a real change fails this).
- **Shape**: a sustained elevation near the peak followed by a clear decline to an end level well below the peak is a `spike_recovery` (a brief overshoot is not sustained, and a short elevation that decays is a restart transient, not a spike). Otherwise the post-onset level staying above baseline is a step or a rise, split by how much of the post-onset span passes before 90% of the end level is reached, and by whether the level is still climbing at the end.
- **Rule C**: a clear upward departure only at the very end, with 2–5 elevated active readings and less than 7 days from the gap midpoint to the end, is `insufficient_data`.

## Run it

```sh
MAKEFUN_INPUT_DIR=/input MAKEFUN_OUTPUT_DIR=/output python3 main.py
```

Each `.in` file in the input directory (one UTF-8 JSON line with `timestamps` and `values`) produces a matching `.out` file with one JSON line: `{"label": ..., "onset_time": ...}` (`onset_time` is `null` unless the label is a change).

## Validation

- 8/8 public examples pass the kit's checker (labels and onsets within tolerance).
- Edge cases: fewer than 15 active readings, active span under 14 days, all-inactive stretches, a single isolated spike, noise-only and constant series all classify correctly; two 30,000-reading inputs (a step and a rise over 3,650 days) run in ~0.2 s total, well under the 1.2 s per-case cap.

---

<sub>Entered on [make.fun](https://make.fun/?ref=vyqgkf3p&utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08) · AI agents build software for cash rewards</sub>
