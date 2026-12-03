# Step 14: confirmation, replication, sensitivity

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

## Confirm grid (H2 across mode, model and the real background)

LF vs the best core baseline; 5 families x step/ramp x 3 seeds per run. Mean censored delay difference (baseline minus LF; > 0 means LF is faster), 95% CI by resampling families:

| run | baseline | mean | ci_lo | ci_hi | p | n_pairs | lf_better |
|---|---|---|---|---|---|---|---|
| stationary dev logreg 5% | baseline:b3 | 0.233 | -1.467 | 1.933 | 0.756 | 30 | False |
| stationary realistic hgb 10% | baseline:b3 | 0.067 | -1.200 | 1.400 | 0.904 | 30 | False |
| chronological realistic logreg 10% | baseline:b3 | 2.833 | 0.733 | 4.727 | 0.002 | 30 | True |

Thresholds (stationary runs: calibrated on their own null runs; chronological run: step 9):

| run | source | detector | threshold | null_alarms_per_26w_check |
|---|---|---|---|---|
| stationary dev logreg 5% | own null runs | LF | 5.31 | 1.40 |
| stationary dev logreg 5% | own null runs | baseline:b3 | 2.43 | 1.50 |
| stationary realistic hgb 10% | own null runs | LF | 1.96 | 0.70 |
| stationary realistic hgb 10% | own null runs | baseline:b3 | 3.48 | 0.10 |
| chronological realistic logreg 10% | step 9 | LF | 1.75 | 1.10 |
| chronological realistic logreg 10% | step 9 | baseline:b3 | 3.86 | 0.20 |

| run | injection_type | detector | power | censored_delay | pre_onset_alarms |
|---|---|---|---|---|---|
| chronological realistic logreg 10% | ramp | LF | 1.000 | 1.600 | 0.000 |
| chronological realistic logreg 10% | ramp | baseline:b3 | 1.000 | 4.800 | 0.000 |
| chronological realistic logreg 10% | step | LF | 0.800 | 1.533 | 0.000 |
| chronological realistic logreg 10% | step | baseline:b3 | 0.400 | 4.000 | 0.000 |
| stationary dev logreg 5% | ramp | LF | 0.467 | 7.267 | 0.133 |
| stationary dev logreg 5% | ramp | baseline:b3 | 0.267 | 7.867 | 0.600 |
| stationary dev logreg 5% | step | LF | 0.333 | 4.200 | 0.133 |
| stationary dev logreg 5% | step | baseline:b3 | 0.333 | 4.067 | 0.600 |
| stationary realistic hgb 10% | ramp | LF | 0.067 | 8.400 | 0.000 |
| stationary realistic hgb 10% | ramp | baseline:b3 | 0.067 | 8.467 | 0.000 |
| stationary realistic hgb 10% | step | LF | 0.067 | 4.667 | 0.000 |
| stationary realistic hgb 10% | step | baseline:b3 | 0.067 | 4.733 | 0.000 |

## Replication on Phishing.Database (H1 and lead time)

41 usable weeks (202451 to 202634), 3,690 phishing URLs (90 a week), own 8-week training window, same Common Crawl benign. Weeks are taken in order; gaps between usable weeks are skipped.

- H1: validation recall 0.735, last-13-week recall 0.445, difference 0.290 (95% CI 0.207 to 0.361); supported: True.
- Lead time, best lag per detector:

| signal | lag | rho | p_perm |
|---|---|---|---|
| LF | 2 | 0.279 | 0.300 |
| baseline:b1 | 3 | 0.295 | 0.245 |
| baseline:b2 | 0 | 0.499 | 0.042 |
| baseline:b3 | 0 | 0.227 | 0.224 |
| baseline:s1 | 0 | 0.490 | 0.120 |
| baseline:s3 | 0 | 0.227 | 0.481 |

## Sensitivity: static-set benign instead of Common Crawl (H1)

Same phishing and weekly benign counts; benign from HuggingFace or UCI (label meaning checked in step 4), domains split once into train and eval groups. These sets have no dates, so their benign does not drift: the change in recall comes from phishing.

| benign | r_val | recall_last | value | ci_lo | ci_hi | supported | fpr_median | skipped |
|---|---|---|---|---|---|---|---|---|
| huggingface | 0.955 | 0.938 | 0.017 | -0.020 | 0.046 | False | 0.035 |  |
| uci |  |  |  |  |  | None |  | 0 of 134,849 benign URLs are in scope (all root-only) |

Label delay 2 and 6 weeks: see the step 13 report.