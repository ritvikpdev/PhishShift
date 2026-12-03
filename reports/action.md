# Step 13: labeling budget, analyst noise, retraining policies (H4, part 2)

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

Recall recovered = (R_policy - R_no_retrain) / (R_oracle - R_no_retrain) over the 4 weeks after the labels arrive; runs whose oracle gap is under the minimum are undefined and excluded.

## H4 (part 2): targeted labels beat random and uncertainty: **not supported**

Paired difference in recall recovered (targeted minus other), injection runs at the main budget, 95% CI by resampling families:

| targeted | versus | mean | ci_lo | ci_hi | p | n_pairs |
|---|---|---|---|---|---|---|
| novelty | random | -0.412 | -0.834 | -0.056 | 0.020 | 24 |
| novelty | uncertainty | -0.199 | -0.570 | 0.183 | 0.268 | 24 |
| pattern | random | -0.061 | -0.338 | 0.166 | 0.684 | 24 |
| pattern | uncertainty | 0.153 | -0.162 | 0.559 | 0.404 | 24 |

Runs: 1335. Undefined recovery (excluded): {'chronological main': 50, 'stationary budget': 50, 'stationary delay': 55, 'stationary flip': 25, 'stationary main': 30}.

## Recall recovered by setting

| background | grid | strategy | budget | flip_rate | delay_weeks | recall_recovered | recall_policy | injected_recall_policy | phish_labeled |
|---|---|---|---|---|---|---|---|---|---|
| chronological | main | mixed | 200 | 0.000 | 4 | 0.843 | 0.671 |  | 23.947 |
| chronological | main | novelty | 200 | 0.000 | 4 | 0.958 | 0.684 |  | 21.342 |
| chronological | main | pattern | 200 | 0.000 | 4 | 0.928 | 0.686 |  | 13.243 |
| chronological | main | random | 200 | 0.000 | 4 | 0.957 | 0.682 |  | 1.842 |
| chronological | main | uncertainty | 200 | 0.000 | 4 | 0.931 | 0.678 |  | 32.171 |
| stationary | budget | mixed | 100 | 0.000 | 4 | 1.105 | 0.824 | 0.905 | 10.200 |
| stationary | budget | mixed | 500 | 0.000 | 4 | 0.736 | 0.825 | 0.943 | 53.300 |
| stationary | budget | novelty | 100 | 0.000 | 4 | 0.596 | 0.786 | 0.870 | 13.100 |
| stationary | budget | novelty | 500 | 0.000 | 4 | 0.352 | 0.764 | 0.864 | 59.200 |
| stationary | budget | pattern | 100 | 0.000 | 4 | 0.390 | 0.809 | 0.952 | 58.800 |
| stationary | budget | pattern | 500 | 0.000 | 4 | 0.670 | 0.828 | 0.988 | 87.800 |
| stationary | budget | random | 100 | 0.000 | 4 | 0.561 | 0.829 | 0.933 | 0.900 |
| stationary | budget | random | 500 | 0.000 | 4 | 0.555 | 0.795 | 0.893 | 5.800 |
| stationary | budget | uncertainty | 100 | 0.000 | 4 | 0.586 | 0.826 | 0.934 | 6.000 |
| stationary | budget | uncertainty | 500 | 0.000 | 4 | 0.654 | 0.810 | 0.916 | 78.500 |
| stationary | delay | mixed | 200 | 0.000 | 2 | 0.696 | 0.825 | 0.984 | 19.333 |
| stationary | delay | mixed | 200 | 0.000 | 6 | 0.564 | 0.799 | 0.870 | 18.400 |
| stationary | delay | novelty | 200 | 0.000 | 2 | 0.598 | 0.833 | 0.998 | 29.222 |
| stationary | delay | novelty | 200 | 0.000 | 6 | 0.302 | 0.795 | 0.903 | 29.000 |
| stationary | delay | pattern | 200 | 0.000 | 2 | 0.520 | 0.838 | 0.996 | 73.778 |
| stationary | delay | pattern | 200 | 0.000 | 6 | 0.551 | 0.825 | 0.993 | 74.900 |
| stationary | delay | random | 200 | 0.000 | 2 | 0.501 | 0.824 | 0.994 | 1.444 |
| stationary | delay | random | 200 | 0.000 | 6 | 0.324 | 0.766 | 0.844 | 1.500 |
| stationary | delay | uncertainty | 200 | 0.000 | 2 | 0.881 | 0.845 | 0.999 | 13.889 |
| stationary | delay | uncertainty | 200 | 0.000 | 6 | 0.249 | 0.767 | 0.858 | 13.600 |
| stationary | flip | mixed | 200 | 0.100 | 4 | 0.312 | 0.776 | 0.868 | 18.900 |
| stationary | flip | novelty | 200 | 0.100 | 4 | 0.754 | 0.812 | 0.903 | 28.700 |
| stationary | flip | pattern | 200 | 0.100 | 4 | 0.502 | 0.829 | 0.982 | 74.500 |
| stationary | flip | random | 200 | 0.100 | 4 | 0.469 | 0.791 | 0.882 | 1.300 |
| stationary | flip | uncertainty | 200 | 0.100 | 4 | 0.445 | 0.770 | 0.835 | 13.600 |
| stationary | main | mixed | 200 | 0.000 | 4 | 0.359 | 0.764 | 0.813 | 27.167 |
| stationary | main | novelty | 200 | 0.000 | 4 | 0.367 | 0.736 | 0.764 | 26.167 |
| stationary | main | pattern | 200 | 0.000 | 4 | 0.719 | 0.813 | 0.911 | 70.875 |
| stationary | main | random | 200 | 0.000 | 4 | 0.779 | 0.804 | 0.857 | 2.292 |
| stationary | main | uncertainty | 200 | 0.000 | 4 | 0.566 | 0.784 | 0.827 | 33.208 |

## Alongside: recall at a matched 1% FPR

Each retrain also changes the false-alarm rate (it sees eval-domain benign through the canary), so recall at each model's own threshold compares models at different FPRs. Here every model's threshold is set on the same evaluation benign rows at 1% FPR (rows unseen by every model; benign domains unseen by every non-oracle model, so the oracle is an upper bound and recovery against it is conservative). Not the design's H4 test; on this view H4 would be not supported.

| targeted | versus | mean | ci_lo | ci_hi | p | n_pairs |
|---|---|---|---|---|---|---|
| novelty | random | -0.032 | -0.122 | 0.042 | 0.516 | 30 |
| novelty | uncertainty | -0.211 | -0.345 | -0.079 | 0.002 | 30 |
| pattern | random | 0.146 | 0.059 | 0.243 | 0.002 | 30 |
| pattern | uncertainty | -0.033 | -0.153 | 0.093 | 0.600 | 30 |

Undefined recovery on this view: {'chronological main': 20, 'stationary budget': 0, 'stationary delay': 5, 'stationary flip': 0, 'stationary main': 0}. It needs at least 100 evaluation benign rows; median per run: {'chronological': 13348.0, 'stationary': 12241.0}.

| background | grid | strategy | budget | flip_rate | delay_weeks | recall_recovered_1fpr | recall_1fpr_policy |
|---|---|---|---|---|---|---|---|
| chronological | main | mixed | 200 | 0.000 | 4 | 0.582 | 0.691 |
| chronological | main | novelty | 200 | 0.000 | 4 | 0.492 | 0.675 |
| chronological | main | pattern | 200 | 0.000 | 4 | 0.465 | 0.673 |
| chronological | main | random | 200 | 0.000 | 4 | 0.440 | 0.667 |
| chronological | main | uncertainty | 200 | 0.000 | 4 | 0.664 | 0.705 |
| stationary | budget | mixed | 100 | 0.000 | 4 | 0.070 | 0.661 |
| stationary | budget | mixed | 500 | 0.000 | 4 | 0.421 | 0.730 |
| stationary | budget | novelty | 100 | 0.000 | 4 | 0.033 | 0.658 |
| stationary | budget | novelty | 500 | 0.000 | 4 | 0.216 | 0.697 |
| stationary | budget | pattern | 100 | 0.000 | 4 | 0.242 | 0.713 |
| stationary | budget | pattern | 500 | 0.000 | 4 | 0.362 | 0.743 |
| stationary | budget | random | 100 | 0.000 | 4 | 0.001 | 0.655 |
| stationary | budget | random | 500 | 0.000 | 4 | 0.089 | 0.668 |
| stationary | budget | uncertainty | 100 | 0.000 | 4 | 0.186 | 0.672 |
| stationary | budget | uncertainty | 500 | 0.000 | 4 | 0.590 | 0.759 |
| stationary | delay | mixed | 200 | 0.000 | 2 | 0.302 | 0.729 |
| stationary | delay | mixed | 200 | 0.000 | 6 | 0.168 | 0.676 |
| stationary | delay | novelty | 200 | 0.000 | 2 | 0.213 | 0.717 |
| stationary | delay | novelty | 200 | 0.000 | 6 | 0.092 | 0.674 |
| stationary | delay | pattern | 200 | 0.000 | 2 | 0.299 | 0.725 |
| stationary | delay | pattern | 200 | 0.000 | 6 | 0.260 | 0.724 |
| stationary | delay | random | 200 | 0.000 | 2 | 0.204 | 0.716 |
| stationary | delay | random | 200 | 0.000 | 6 | -0.035 | 0.642 |
| stationary | delay | uncertainty | 200 | 0.000 | 2 | 0.428 | 0.748 |
| stationary | delay | uncertainty | 200 | 0.000 | 6 | 0.252 | 0.683 |
| stationary | flip | mixed | 200 | 0.100 | 4 | 0.196 | 0.679 |
| stationary | flip | novelty | 200 | 0.100 | 4 | 0.181 | 0.681 |
| stationary | flip | pattern | 200 | 0.100 | 4 | 0.234 | 0.715 |
| stationary | flip | random | 200 | 0.100 | 4 | -0.007 | 0.650 |
| stationary | flip | uncertainty | 200 | 0.100 | 4 | 0.157 | 0.675 |
| stationary | main | mixed | 200 | 0.000 | 4 | 0.356 | 0.728 |
| stationary | main | novelty | 200 | 0.000 | 4 | 0.167 | 0.704 |
| stationary | main | pattern | 200 | 0.000 | 4 | 0.345 | 0.758 |
| stationary | main | random | 200 | 0.000 | 4 | 0.199 | 0.712 |
| stationary | main | uncertainty | 200 | 0.000 | 4 | 0.378 | 0.740 |

## Reference recalls

No retrain; retrain on supply and canary labels only; oracle. Own threshold, then matched 1% FPR:

| background | grid | delay_weeks | recall_none | recall_supply | recall_oracle | recall_1fpr_none | recall_1fpr_supply | recall_1fpr_oracle |
|---|---|---|---|---|---|---|---|---|
| chronological | main | 4 | 0.465 | 0.670 | 0.705 | 0.562 | 0.669 | 0.760 |
| stationary | budget | 4 | 0.744 | 0.809 | 0.847 | 0.598 | 0.644 | 0.850 |
| stationary | delay | 2 | 0.744 | 0.829 | 0.857 | 0.598 | 0.706 | 0.842 |
| stationary | delay | 6 | 0.744 | 0.780 | 0.863 | 0.598 | 0.639 | 0.851 |
| stationary | flip | 4 | 0.744 | 0.809 | 0.847 | 0.598 | 0.644 | 0.850 |
| stationary | main | 4 | 0.661 | 0.781 | 0.838 | 0.609 | 0.697 | 0.864 |

## Retraining policies (chronological realistic logreg)

Each retrain buys the policy budget of labels and uses the last 8 labeled weeks plus canary labels; alarm-triggered retrains happen at the step 9 LF alarms. FPR and recall at 1% FPR use benign rows from domains the model in force never trained on; `benign_per_week` is how many there were (median), so check it before reading FPR.

| policy | recall_mean | recall_min | fpr_mean | recall_at_1fpr_mean | benign_per_week | retrains | labels_budget | labels_canary |
|---|---|---|---|---|---|---|---|---|
| static | 0.482 | 0.189 | 0.011 | 0.469 | 9000.000 | 0 | 0 | 0 |
| weekly | 0.666 | 0.267 | 0.013 | 0.651 | 4421.000 | 87 | 17400 | 9875 |
| every_4_weeks | 0.658 | 0.289 | 0.013 | 0.639 | 4354.000 | 22 | 4400 | 9875 |
| alarm | 0.656 | 0.267 | 0.013 | 0.640 | 4421.000 | 53 | 10600 | 9875 |

Cost check: projected 2.4 h (limit 24 h).