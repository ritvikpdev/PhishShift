# Step 13: labeling budget, analyst noise, retraining policies (H4, part 2)

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

Recall recovered = (R_policy - R_no_retrain) / (R_oracle - R_no_retrain) over the 4 weeks after the labels arrive; runs whose oracle gap is under the minimum are undefined and excluded.

## H4 (part 2): targeted labels beat random and uncertainty: **not supported**

Paired difference in recall recovered (targeted minus other), injection runs at the main budget, 95% CI by resampling families:

| targeted | versus | mean | ci_lo | ci_hi | p | n_pairs |
|---|---|---|---|---|---|---|
| novelty | random | -0.581 | -0.813 | -0.119 | 0.002 | 3 |
| novelty | uncertainty | 1.236 | 0.871 | 1.418 | 0.002 | 3 |
| pattern | random | -0.590 | -0.693 | -0.386 | 0.002 | 3 |
| pattern | uncertainty | 1.227 | 0.604 | 1.538 | 0.002 | 3 |

Runs: 735. Undefined recovery (excluded): {'chronological main': 205, 'stationary budget': 130, 'stationary delay': 125, 'stationary flip': 65, 'stationary main': 135}.

## Recall recovered by setting

| background | grid | strategy | budget | flip_rate | delay_weeks | recall_recovered | recall_policy | injected_recall_policy | phish_labeled |
|---|---|---|---|---|---|---|---|---|---|
| chronological | main | mixed | 200 | 0.000 | 4 | -3.533 | 0.760 |  | 82.000 |
| chronological | main | novelty | 200 | 0.000 | 4 | -6.267 | 0.657 |  | 98.000 |
| chronological | main | pattern | 200 | 0.000 | 4 | -1.600 | 0.833 |  | 94.000 |
| chronological | main | random | 200 | 0.000 | 4 | -5.800 | 0.675 |  | 18.000 |
| chronological | main | uncertainty | 200 | 0.000 | 4 | -5.600 | 0.682 |  | 10.000 |
| stationary | budget | mixed | 100 | 0.000 | 4 | 0.238 | 0.861 | 1.000 | 48.000 |
| stationary | budget | mixed | 500 | 0.000 | 4 | -0.616 | 0.823 | 0.995 | 184.500 |
| stationary | budget | novelty | 100 | 0.000 | 4 | 0.925 | 0.889 | 1.000 | 79.500 |
| stationary | budget | novelty | 500 | 0.000 | 4 | -0.597 | 0.830 | 0.995 | 199.500 |
| stationary | budget | pattern | 100 | 0.000 | 4 | -0.611 | 0.829 | 0.997 | 80.000 |
| stationary | budget | pattern | 500 | 0.000 | 4 | 0.346 | 0.866 | 1.000 | 102.500 |
| stationary | budget | random | 100 | 0.000 | 4 | -0.102 | 0.843 | 1.000 | 12.500 |
| stationary | budget | random | 500 | 0.000 | 4 | -0.368 | 0.832 | 0.998 | 45.000 |
| stationary | budget | uncertainty | 100 | 0.000 | 4 | 1.634 | 0.916 | 1.000 | 14.500 |
| stationary | budget | uncertainty | 500 | 0.000 | 4 | 0.844 | 0.883 | 1.000 | 154.500 |
| stationary | delay | mixed | 200 | 0.000 | 2 | 0.665 | 0.885 | 1.000 | 91.000 |
| stationary | delay | mixed | 200 | 0.000 | 6 | -1.337 | 0.807 | 0.992 | 91.333 |
| stationary | delay | novelty | 200 | 0.000 | 2 | 1.127 | 0.886 | 1.000 | 155.000 |
| stationary | delay | novelty | 200 | 0.000 | 6 | -1.327 | 0.790 | 0.989 | 155.667 |
| stationary | delay | pattern | 200 | 0.000 | 2 | -0.174 | 0.840 | 1.000 | 96.500 |
| stationary | delay | pattern | 200 | 0.000 | 6 | -1.014 | 0.777 | 0.959 | 114.667 |
| stationary | delay | random | 200 | 0.000 | 2 | -1.553 | 0.802 | 0.988 | 18.000 |
| stationary | delay | random | 200 | 0.000 | 6 | 1.282 | 0.899 | 0.999 | 17.000 |
| stationary | delay | uncertainty | 200 | 0.000 | 2 | 0.266 | 0.857 | 1.000 | 17.500 |
| stationary | delay | uncertainty | 200 | 0.000 | 6 | -1.255 | 0.784 | 0.959 | 19.667 |
| stationary | flip | mixed | 200 | 0.100 | 4 | -10.823 | 0.359 | 0.323 | 91.000 |
| stationary | flip | novelty | 200 | 0.100 | 4 | -5.803 | 0.607 | 0.505 | 155.000 |
| stationary | flip | pattern | 200 | 0.100 | 4 | -7.531 | 0.514 | 0.483 | 96.500 |
| stationary | flip | random | 200 | 0.100 | 4 | 0.654 | 0.873 | 0.998 | 18.000 |
| stationary | flip | uncertainty | 200 | 0.100 | 4 | -0.442 | 0.824 | 0.983 | 17.500 |
| stationary | main | mixed | 200 | 0.000 | 4 | -1.151 | 0.773 | 0.927 | 88.000 |
| stationary | main | novelty | 200 | 0.000 | 4 | 0.366 | 0.875 | 0.992 | 154.667 |
| stationary | main | pattern | 200 | 0.000 | 4 | 0.357 | 0.868 | 0.984 | 89.333 |
| stationary | main | random | 200 | 0.000 | 4 | 0.947 | 0.899 | 0.994 | 16.000 |
| stationary | main | uncertainty | 200 | 0.000 | 4 | -0.870 | 0.790 | 0.927 | 16.000 |

## Alongside: recall at a matched 1% FPR

Each retrain also changes the false-alarm rate (it sees eval-domain benign through the canary), so recall at each model's own threshold compares models at different FPRs. Here every model's threshold is set on the same evaluation benign rows at 1% FPR (rows unseen by every model; benign domains unseen by every non-oracle model, so the oracle is an upper bound and recovery against it is conservative). Not the design's H4 test; on this view H4 would be not supported.

| targeted | versus | mean | ci_lo | ci_hi | p | n_pairs |
|---|---|---|---|---|---|---|
| novelty | random |  |  |  |  | 0 |
| novelty | uncertainty |  |  |  |  | 0 |
| pattern | random |  |  |  |  | 0 |
| pattern | uncertainty |  |  |  |  | 0 |

Undefined recovery on this view: {'chronological main': 210, 'stationary budget': 150, 'stationary delay': 150, 'stationary flip': 75, 'stationary main': 150}. It needs at least 100 evaluation benign rows; median per run: {'chronological': 0.0, 'stationary': 0.0}.

| background | grid | strategy | budget | flip_rate | delay_weeks | recall_recovered_1fpr | recall_1fpr_policy |
|---|---|---|---|---|---|---|---|

## Reference recalls

No retrain; retrain on supply and canary labels only; oracle. Own threshold, then matched 1% FPR:

| background | grid | delay_weeks | recall_none | recall_supply | recall_oracle | recall_1fpr_none | recall_1fpr_supply | recall_1fpr_oracle |
|---|---|---|---|---|---|---|---|---|
| chronological | main | 4 | 0.906 | 0.701 | 0.759 |  |  |  |
| stationary | budget | 4 | 0.902 | 0.803 | 0.800 |  |  |  |
| stationary | delay | 2 | 0.902 | 0.830 | 0.795 |  |  |  |
| stationary | delay | 6 | 0.902 | 0.786 | 0.802 |  |  |  |
| stationary | flip | 4 | 0.902 | 0.803 | 0.800 |  |  |  |
| stationary | main | 4 | 0.872 | 0.799 | 0.787 |  |  |  |

## Retraining policies (chronological realistic logreg)

Each retrain buys the policy budget of labels and uses the last 8 labeled weeks plus canary labels; alarm-triggered retrains happen at the step 9 LF alarms. FPR and recall at 1% FPR use benign rows from domains the model in force never trained on; `benign_per_week` is how many there were (median), so check it before reading FPR.

| policy | recall_mean | recall_min | fpr_mean | recall_at_1fpr_mean | benign_per_week | retrains | labels_budget | labels_canary |
|---|---|---|---|---|---|---|---|---|
| static | 0.899 | 0.760 | 0.212 | 0.557 | 1174.000 | 0 | 0 | 0 |
| weekly | 0.751 | 0.340 | 0.014 |  | 3.000 | 87 | 17400 | 5450 |
| every_4_weeks | 0.750 | 0.540 | 0.008 |  | 4.000 | 22 | 4400 | 5450 |
| alarm | 0.688 | 0.280 | 0.015 | 0.687 | 2.000 | 14 | 2800 | 5450 |

Cost check: projected 0.1 h (limit 24 h).