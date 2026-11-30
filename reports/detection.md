# Step 9: null, threshold calibration, real drift, lead time

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

## Thresholds (matched false-alarm rate)

Each detector's CUSUM threshold is the smallest giving at most 1 alarm per 26 monitored weeks on the stationary null runs (calibration seeds), checked on separate seeds.

| detector | threshold | null_alarms_per_26w_calib | null_alarms_per_26w_check |
|---|---|---|---|
| LF | 1.51 | 1.00 | 1.80 |
| baseline:b1 | 2.73 | 1.00 | 0.30 |
| baseline:b2 | 4.41 | 1.00 | 0.10 |
| baseline:b3 | 2.27 | 1.00 | 1.00 |
| baseline:s1 | 3.93 | 1.00 | 1.20 |
| baseline:s2 | 2.05 | 1.00 | 1.30 |
| baseline:s3 | 2.93 | 1.00 | 0.40 |
| FUSED:LF | 2.05 | 0.50 |  |
| FUSED:canary | 2.87 | 0.50 |  |
| FUSED |  | 1.00 | 1.50 |

## Real drift (chronological realistic run)

Alarms over the monitored weeks with the calibrated thresholds. These are real-drift alarms, not false alarms: the chronological stream contains real drift (H1).

| tier | alarms | first_alarm_week |
|---|---|---|
| LF | 14 | 202515 |
| LF+E1 | 0 | <NA> |
| baseline:b1 | 38 | 202519 |
| baseline:b2 | 1 | 202523 |
| baseline:b3 | 12 | 202513 |
| baseline:s1 | 4 | 202523 |
| baseline:s2 | 0 | <NA> |
| baseline:s3 | 12 | 202523 |

## Lead time (signal at week w vs recall drop at w + lag)

Best lag per detector (Spearman rho; block-permutation p):

| signal | lag | rho | p_perm |
|---|---|---|---|
| LF | 4 | -0.061 | 0.632 |
| baseline:b1 | 0 | 0.799 | 0.001 |
| baseline:b2 | 4 | -0.011 | 0.927 |
| baseline:b3 | 2 | -0.058 | 0.613 |
| baseline:s1 | 1 | 0.158 | 0.171 |
| baseline:s3 | 4 | 0.097 | 0.448 |

Undefined (constant signal): baseline:s2.