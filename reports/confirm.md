# Step 14: confirmation, replication, sensitivity

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

## Confirm grid (H2 across mode, model and the real background)

LF vs the best core baseline; 5 families x step/ramp x 3 seeds per run. Mean censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by resampling families:

| run | baseline | mean | ci_lo | ci_hi | p | n_pairs | lf_better |
|---|---|---|---|---|---|---|---|
| stationary dev logreg 5% | baseline:b3 | 1.000 | -0.033 | 2.367 | 0.080 | 30 | False |
| stationary realistic hgb 10% | baseline:b3 | -1.433 | -2.887 | -0.200 | 0.002 | 30 | False |
| chronological realistic logreg 10% | baseline:b3 | 0.567 | -0.700 | 2.484 | 0.716 | 30 | False |

Thresholds (stationary runs: calibrated on their own null runs; chronological run: step 9):

| run | source | detector | threshold | null_alarms_per_26w_check |
|---|---|---|---|---|
| stationary dev logreg 5% | own null runs | LF | 5.47 | 0.50 |
| stationary dev logreg 5% | own null runs | baseline:b3 | 10.66 | 0.40 |
| stationary realistic hgb 10% | own null runs | LF | 2.57 | 0.70 |
| stationary realistic hgb 10% | own null runs | baseline:b3 | 1.62 | 1.30 |
| chronological realistic logreg 10% | step 9 | LF | 1.51 | 1.80 |
| chronological realistic logreg 10% | step 9 | baseline:b3 | 2.27 | 1.00 |

| run | injection_type | detector | power | censored_delay | pre_onset_alarms |
|---|---|---|---|---|---|
| chronological realistic logreg 10% | ramp | LF | 1.000 | 0.267 | 0.000 |
| chronological realistic logreg 10% | ramp | baseline:b3 | 1.000 | 1.400 | 0.800 |
| chronological realistic logreg 10% | step | LF | 0.867 | 1.067 | 0.000 |
| chronological realistic logreg 10% | step | baseline:b3 | 0.800 | 1.067 | 0.800 |
| stationary dev logreg 5% | ramp | LF | 0.400 | 7.200 | 0.000 |
| stationary dev logreg 5% | ramp | baseline:b3 | 0.133 | 8.333 | 0.000 |
| stationary dev logreg 5% | step | LF | 0.333 | 3.867 | 0.000 |
| stationary dev logreg 5% | step | baseline:b3 | 0.067 | 4.733 | 0.000 |
| stationary realistic hgb 10% | ramp | LF | 0.400 | 7.067 | 0.133 |
| stationary realistic hgb 10% | ramp | baseline:b3 | 0.667 | 5.200 | 0.200 |
| stationary realistic hgb 10% | step | LF | 0.467 | 3.467 | 0.133 |
| stationary realistic hgb 10% | step | baseline:b3 | 0.667 | 2.467 | 0.200 |

## Replication on Phishing.Database (H1 and lead time)

41 usable weeks (202451 to 202634), 4,100 phishing URLs (100 a week), own 8-week training window, same Common Crawl benign. Weeks are taken in order; gaps between usable weeks are skipped.

- H1: validation recall 0.791, last-13-week recall 0.742, difference 0.049 (95% CI -0.034 to 0.127); supported: False.
- Lead time, best lag per detector:

| signal | lag | rho | p_perm |
|---|---|---|---|
| LF | 3 | 0.111 | 0.704 |
| baseline:b1 | 0 | 0.631 | 0.019 |
| baseline:b2 | 0 | 0.578 | 0.007 |
| baseline:b3 | 0 | 0.560 | 0.013 |
| baseline:s1 | 0 | 0.088 | 0.656 |
| baseline:s2 | 3 | 0.232 | 0.307 |
| baseline:s3 | 3 | 0.195 | 0.449 |

## Sensitivity: static-set benign instead of Common Crawl (H1)

Same phishing and weekly benign counts; benign from HuggingFace or UCI (label meaning checked in step 4), domains split once into train and eval groups. These sets have no dates, so their benign does not drift: the change in recall comes from phishing.

| benign | r_val | recall_last | value | ci_lo | ci_hi | supported | fpr_median | skipped |
|---|---|---|---|---|---|---|---|---|
| huggingface | 0.925 | 0.918 | 0.007 | -0.034 | 0.049 | False | 0.022 |  |
| uci |  |  |  |  |  | None |  | 0 of 134,849 benign URLs are in scope (all root-only) |

Label delay 2 and 6 weeks: see the step 13 report.