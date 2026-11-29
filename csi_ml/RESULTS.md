# CSI presence detection: model selection results

Data: `cleaned_data/`, 4 recordings, ~20 packets/s, 980 subcarriers, magnitude and phase as separate files.
Empty room and one person, 10 min and 3 min each.

**Test protocol:** never train and test on the same recording.
- Split A: train on the 10-min pair, test on the 3-min pair.
- Split B: train on the 3-min pair, test on the 10-min pair (less training data, so harder).

Every score is **balanced accuracy, worst of the two splits**.

## Decision

| | Choice |
|---|---|
| Data | **Magnitude.** Phase stays near chance in every setup; adding it to magnitude adds nothing. |
| Feature | **One number per 2-s window:** log of (slow 0.5–3 Hz energy ÷ fast 5–10 Hz energy), median over 49 subcarrier groups |
| Model | **Logistic regression on that one feature**, which equals a threshold at ≈ 0.05 |
| Room decision | Average the last 15 windows (**30 s**); occupied if > 0.5 |
| Result | 2-s windows: 81% · 30-s decision: **100%** · 60-s decision: **100%**, on both splits |
| Size | 2 numbers (`results/final_model.json`), no calibration needed |

### Why this feature works
In an empty room the CSI fluctuations are just noise, spread evenly over all frequencies. The expected log ratio for that is log(6/11) = −0.61, and we measured −0.62 and −0.55 in the two empty sessions. A person adds body-motion energy at 0.5–3 Hz, so the ratio rises (medians 1.17 and 0.78). Being a ratio, it cancels each session's own noise level. That is exactly what broke the first experiment.

Learned threshold: 0.06 from the 10-min data, 0.03 from the 3-min data, 0.05 from all data. It is stable.

## What was tested

| Experiment | Script | Best worst-split result |
|---|---|---|
| v1: grouped stats / PCA-stats, 6 models, no smoothing | `experiment.py` | **~50% (chance)**: models learned each session's noise level, not the person |
| v2: smoothed + band-ratio features, ± empty-room calibration, 5–6 models | `experiment_v2.py` | 30 s: **100%** (several configs); 2 s: 89% (smoothed std + calibration + LogReg) |
| Small 1D CNN (5,249 params) on raw 2-s windows | `experiment_cnn.py` | seed 0: 91% at 2 s, but **seeds 1–2 collapse to 50–68% on split B**, so unstable with only 3 min of training data |
| Old pipeline (PCA + TSFEL, `best_csi_model.pkl`) | `cleaned_data/ML.py` | see below |

Other configurations that reached 100% at 30 s: magnitude + calibration + 4 robust features + HistGB / RandomForest (85% at 2 s, but 200–900 kB). They are no better for room decisions, and much bigger.

## Caveats (be honest in the pitch)
- Only **2 sessions per class**, all from one setup. 100% at 30 s means 6 + 6 decisions in split A and 20 + 20 in split B. That is promising, not proven. More rooms and days would be the real test.
- Single 2-s windows are wrong about 1 time in 5. A person sitting very still looks empty for a while. That is why the room decision uses 30–60 s, which suits ghost-booking detection (a matter of minutes) anyway.
- Not tested: 2+ people, a different room, a moving router.

## Deployment
Per 2-s window: average 980 subcarriers into 49 groups, then a 40-point FFT per group (or just energy in two bands), a median, a log, and one comparison. This runs easily on a XIAO ESP32-S3 or the PSOC Edge E84, and needs no ML runtime.
