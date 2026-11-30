# Step 10: core injection grid (H2, headline)

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

Stationary background, realistic mode (1:100), logreg; 10 families x step/ramp x 4 rates x 3 seeds = 240 injected runs. Every detector's threshold gives at most 1 false alarm per 26 weeks on the null runs.

## H2: LF detects sooner than each baseline: **not supported**

Mean censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by resampling families, Holm-adjusted p.

| baseline | mean | ci_lo | ci_hi | p | n_pairs | p_holm | lf_better |
|---|---|---|---|---|---|---|---|
| baseline:b1 | 2.008 | 0.689 | 3.223 | 0.004 | 240 | 0.012 | True |
| baseline:b2 | 2.596 | 1.427 | 3.703 | 0.002 | 240 | 0.012 | True |
| baseline:b3 | -0.679 | -1.561 | 0.102 | 0.100 | 240 | 0.200 | False |
| baseline:s1 | 2.308 | 1.702 | 2.954 | 0.002 | 240 | 0.012 | True |
| baseline:s2 | 2.479 | 1.148 | 3.579 | 0.002 | 240 | 0.012 | True |
| baseline:s3 | 1.042 | -0.346 | 2.290 | 0.132 | 240 | 0.200 | False |

## Detectors

| detector | censored_delay | power | pre_onset_alarms | median_min_detectable_rate |
|---|---|---|---|---|
| LF | 3.779 | 0.637 | 0.200 | 0.100 |
| LF+E1 | 7.000 | 0.000 | 0.000 |  |
| baseline:b1 | 5.787 | 0.221 | 0.033 | 0.050 |
| baseline:b2 | 6.375 | 0.138 | 0.067 | 0.200 |
| baseline:b3 | 3.100 | 0.771 | 0.167 | 0.100 |
| baseline:s1 | 6.088 | 0.208 | 0.167 | 0.200 |
| baseline:s2 | 6.258 | 0.163 | 0.067 | 0.050 |
| baseline:s3 | 4.821 | 0.525 | 0.000 | 0.100 |

Detection power by injection type and rate:

| detector | ramp 5% | ramp 10% | ramp 20% | ramp 40% | step 5% | step 10% | step 20% | step 40% |
|---|---|---|---|---|---|---|---|---|
| LF | 0.30 | 0.47 | 0.73 | 0.97 | 0.37 | 0.57 | 0.77 | 0.93 |
| LF+E1 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| baseline:b1 | 0.33 | 0.33 | 0.27 | 0.23 | 0.17 | 0.17 | 0.13 | 0.13 |
| baseline:b2 | 0.13 | 0.10 | 0.17 | 0.23 | 0.10 | 0.10 | 0.10 | 0.17 |
| baseline:b3 | 0.43 | 0.67 | 1.00 | 1.00 | 0.40 | 0.70 | 0.97 | 1.00 |
| baseline:s1 | 0.17 | 0.17 | 0.20 | 0.30 | 0.13 | 0.17 | 0.23 | 0.30 |
| baseline:s2 | 0.23 | 0.17 | 0.23 | 0.20 | 0.10 | 0.10 | 0.13 | 0.13 |
| baseline:s3 | 0.23 | 0.40 | 0.70 | 0.80 | 0.27 | 0.40 | 0.60 | 0.80 |

![power by rate](figures/power_by_rate.png)

## LF ablations

| detector | censored_delay | power | pre_onset_alarms | median_min_detectable_rate |
|---|---|---|---|---|
| LF | 3.779 | 0.637 | 0.200 | 0.100 |
| lf:anchor_only | 3.983 | 0.621 | 0.333 | 0.100 |
| lf:no_cusum | 3.654 | 0.658 | 0.500 | 0.100 |
| lf:no_d1 | 4.379 | 0.558 | 0.200 | 0.075 |
| lf:no_s4 | 4.075 | 0.608 | 0.167 | 0.150 |
| lf:no_slice | 3.942 | 0.613 | 0.233 | 0.200 |
| lf:novel_only | 5.167 | 0.400 | 0.333 | 0.200 |
| lf:risky_only | 3.837 | 0.621 | 0.333 | 0.100 |
| lf:s1_only | 4.117 | 0.583 | 0.133 | 0.100 |
| lf:s2_only | 6.225 | 0.150 | 0.167 | 0.075 |
| lf:s3_only | 4.796 | 0.533 | 0.000 | 0.100 |
