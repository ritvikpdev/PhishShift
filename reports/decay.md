# Step 6: models and decay (H1)

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

H1: a classifier trained once (first 8 weeks) loses recall at its fixed 1% FPR threshold. Statistic: validation recall minus recall over the last 13 weeks; supported if the 95% CI is above 0. Primary run: **realistic logreg**.

| run | r_val | recall_last | value | ci_lo | ci_hi | supported | n_last_phish |
|---|---|---|---|---|---|---|---|
| realistic logreg | 0.795 | 0.459 | 0.336 | 0.273 | 0.403 | True | 1170 |
| realistic hgb | 0.571 | 0.310 | 0.260 | 0.175 | 0.348 | True | 1170 |
| dev logreg | 0.904 | 0.566 | 0.338 | 0.321 | 0.356 | True | 17526 |

## Weekly recall

| mode | model | weeks | recall_first | recall_median | recall_last | fpr_median | recall_at_1fpr_median |
|---|---|---|---|---|---|---|---|
| realistic | logreg | 99 | 0.700 | 0.500 | 0.422 | 0.011 | 0.489 |
| realistic | hgb | 99 | 0.422 | 0.311 | 0.300 | 0.007 | 0.356 |
| dev | logreg | 99 | 0.860 | 0.643 | 0.533 | 0.018 | 0.547 |

![decay curve](figures/decay_curve.png)
