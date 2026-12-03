# Step 10: core injection grid (H2, headline)

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

Stationary background, realistic mode (1:100), logreg; 10 families x step/ramp x 4 rates x 3 seeds = 240 injected runs. Every detector's threshold gives at most 1 false alarm per 26 weeks on the null runs.

## H2: LF detects sooner than each baseline: **not supported**

Mean censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by resampling families, Holm-adjusted p.

| baseline | mean | ci_lo | ci_hi | p | n_pairs | p_holm | lf_better | computable |
|---|---|---|---|---|---|---|---|---|
| baseline:b1 | 0.721 | -0.348 | 1.718 | 0.200 | 240 | 0.400 | False | True |
| baseline:b2 | 1.858 | 0.964 | 2.844 | 0.002 | 240 | 0.012 | True | True |
| baseline:b3 | 0.471 | -0.377 | 1.379 | 0.368 | 240 | 0.400 | False | True |
| baseline:s1 | 0.617 | -0.142 | 1.338 | 0.116 | 240 | 0.348 | False | True |
| baseline:s2 | 2.429 | 1.647 | 3.217 | 0.002 | 240 | 0.012 | True | False |
| baseline:s3 | 2.200 | 1.348 | 3.090 | 0.002 | 240 | 0.012 | True | True |

Not computable on the null (signal constant, so its null sd is 0; it never alarms and is excluded from the verdict): baseline:s2, lf:s2_only.

## Detectors

| detector | censored_delay | power | pre_onset_alarms | median_min_detectable_rate |
|---|---|---|---|---|
| LF | 4.571 | 0.487 | 0.033 | 0.200 |
| LF+E1 | 6.838 | 0.042 | 0.000 | 0.400 |
| baseline:b1 | 5.292 | 0.417 | 0.367 | 0.050 |
| baseline:b2 | 6.429 | 0.142 | 0.000 | 0.300 |
| baseline:b3 | 5.042 | 0.338 | 0.000 | 0.400 |
| baseline:s1 | 5.188 | 0.317 | 0.333 | 0.125 |
| baseline:s2 | 7.000 | 0.000 | 0.000 |  |
| baseline:s3 | 6.771 | 0.067 | 0.033 |  |

Detection power by injection type and rate:

| detector | ramp 5% | ramp 10% | ramp 20% | ramp 40% | step 5% | step 10% | step 20% | step 40% |
|---|---|---|---|---|---|---|---|---|
| LF | 0.30 | 0.33 | 0.50 | 0.73 | 0.27 | 0.40 | 0.53 | 0.83 |
| LF+E1 | 0.00 | 0.00 | 0.00 | 0.07 | 0.00 | 0.00 | 0.00 | 0.27 |
| baseline:b1 | 0.40 | 0.40 | 0.43 | 0.47 | 0.37 | 0.40 | 0.37 | 0.50 |
| baseline:b2 | 0.13 | 0.13 | 0.20 | 0.23 | 0.03 | 0.03 | 0.10 | 0.27 |
| baseline:b3 | 0.30 | 0.33 | 0.33 | 0.33 | 0.33 | 0.33 | 0.33 | 0.40 |
| baseline:s1 | 0.30 | 0.30 | 0.30 | 0.33 | 0.30 | 0.30 | 0.33 | 0.37 |
| baseline:s2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| baseline:s3 | 0.10 | 0.10 | 0.10 | 0.10 | 0.03 | 0.03 | 0.03 | 0.03 |

![power by rate](figures/power_by_rate.png)

## LF ablations

| detector | censored_delay | power | pre_onset_alarms | median_min_detectable_rate |
|---|---|---|---|---|
| LF | 4.571 | 0.487 | 0.033 | 0.200 |
| lf:anchor_only | 4.867 | 0.446 | 0.033 | 0.200 |
| lf:no_cusum | 3.992 | 0.567 | 0.233 | 0.150 |
| lf:no_d1 | 5.367 | 0.321 | 0.000 | 0.200 |
| lf:no_s4 | 5.929 | 0.275 | 0.000 | 0.400 |
| lf:no_slice | 4.804 | 0.425 | 0.000 | 0.100 |
| lf:novel_only | 6.171 | 0.175 | 0.033 | 0.300 |
| lf:risky_only | 4.312 | 0.525 | 0.133 | 0.075 |
| lf:s1_only | 6.458 | 0.125 | 0.000 | 0.400 |
| lf:s2_only | 7.000 | 0.000 | 0.000 |  |
| lf:s3_only | 6.883 | 0.050 | 0.000 | 0.400 |
