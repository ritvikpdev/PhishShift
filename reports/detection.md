# Step 9: null, threshold calibration, real drift, lead time

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

## Thresholds (matched false-alarm rate)

Each detector's CUSUM threshold is the smallest giving at most 1 alarm per 26 monitored weeks on the stationary null runs (calibration seeds), checked on separate seeds.

| detector | threshold | null_alarms_per_26w_calib | null_alarms_per_26w_check |
|---|---|---|---|
| LF | 1.75 | 1.00 | 1.10 |
| baseline:b1 | 1.89 | 1.00 | 0.90 |
| baseline:b2 | 2.01 | 1.00 | 1.60 |
| baseline:b3 | 3.86 | 1.00 | 0.20 |
| baseline:s1 | 1.59 | 1.00 | 2.50 |
| baseline:s2 |  | 0.00 | 0.00 |
| baseline:s3 | 2.58 | 1.00 | 0.30 |
| FUSED:LF | 2.89 | 0.50 |  |
| FUSED:canary | 4.00 | 0.50 |  |
| FUSED |  | 1.00 | 0.80 |

No threshold (signal constant on the null, so its null sd is 0; it never alarms): baseline:s2. LF averages only its finite signals.

## Real drift (chronological realistic run)

Alarms over the monitored weeks with the calibrated thresholds. These are real-drift alarms, not false alarms: the chronological stream contains real drift (H1).

| tier | alarms | first_alarm_week |
|---|---|---|
| LF | 54 | 202514 |
| LF+E1 | 22 | 202538 |
| baseline:b1 | 0 | <NA> |
| baseline:b2 | 77 | 202511 |
| baseline:b3 | 63 | 202517 |
| baseline:s1 | 86 | 202511 |
| baseline:s2 | 0 | <NA> |
| baseline:s3 | 68 | 202512 |

## Lead time (signal at week w vs recall drop at w + lag)

Best lag per detector (Spearman rho; block-permutation p):

| signal | lag | rho | p_perm |
|---|---|---|---|
| LF | 4 | 0.273 | 0.054 |
| baseline:b1 | 0 | 0.116 | 0.317 |
| baseline:b2 | 0 | 0.597 | 0.001 |
| baseline:b3 | 0 | 0.325 | 0.034 |
| baseline:s1 | 1 | 0.357 | 0.021 |
| baseline:s2 | 0 | 0.410 | 0.001 |
| baseline:s3 | 1 | 0.346 | 0.021 |

