# Step 6: models and decay (H1)

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

H1: a classifier trained once (first 8 weeks) loses recall at its fixed 1% FPR threshold. Statistic: validation recall minus recall over the last 13 weeks; supported if the 95% CI is above 0. Primary run: **realistic logreg**.

| run | r_val | recall_last | value | ci_lo | ci_hi | supported | n_last_phish |
|---|---|---|---|---|---|---|---|
| realistic logreg | 0.942 | 0.855 | 0.088 | 0.045 | 0.129 | True | 1300 |
| realistic hgb | 0.480 | 0.407 | 0.073 | -0.002 | 0.143 | False | 1300 |
| dev logreg | 0.851 | 0.714 | 0.137 | 0.120 | 0.157 | True | 17526 |

## Weekly recall

| mode | model | weeks | recall_first | recall_median | recall_last | fpr_median | recall_at_1fpr_median |
|---|---|---|---|---|---|---|---|
| realistic | logreg | 99 | 0.930 | 0.910 | 0.790 | 0.212 | 0.570 |
| realistic | hgb | 99 | 0.440 | 0.420 | 0.330 | 0.033 | 0.330 |
| dev | logreg | 99 | 0.798 | 0.767 | 0.686 | 0.080 | 0.615 |

![decay curve](figures/decay_curve.png)
