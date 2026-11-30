# Step 11: canary, FUSED tier, stress grid (H3)

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

## H3: canary labels add detection beyond LF on slow drift: **not supported**

- FUSED vs LF on slow drift: LF minus FUSED censored delay -0.87 weeks (95% CI -2.13 to 1.40, 15 pairs).
- FUSED false alarms on the null check seeds: 1.50 per 26 weeks.
- Benign shift, share of runs with an alarm: {'FUSED': 1.0, 'LF': 1.0, 'baseline:b3': 1.0}.
- Checks: {'fused_faster_on_slow': False, 'fused_within_cap_on_check_seeds': False, 'fused_no_more_alarms_than_lf_on_benign_shift': True}.

Families [1, 2, 3, 4, 5]; best core baseline: `baseline:b3`.

| injection_type | detector | power | censored_delay | pre_onset_alarms |
|---|---|---|---|---|
| benign | FUSED | 1.000 | 0.067 | 0.000 |
| benign | LF | 1.000 | 0.000 | 0.067 |
| benign | baseline:b3 | 1.000 | 0.000 | 0.133 |
| mixed | FUSED | 0.667 | 2.400 | 0.000 |
| mixed | LF | 0.733 | 2.067 | 0.067 |
| mixed | baseline:b3 | 0.933 | 1.600 | 0.267 |
| slow | FUSED | 0.800 | 9.867 | 0.000 |
| slow | LF | 0.800 | 9.000 | 0.067 |
| slow | baseline:b3 | 0.933 | 7.067 | 0.133 |

## Canary recall estimate: coverage check (step 11 acceptance)

Share of 200 synthetic samples whose 95% CI covers the true recall, with the design's 50 stratified labels per week. The estimate is unbiased, but the interval undercovers: with so few labels, missed phishing below the threshold is rarely sampled. The design asks for at least 90%; this is not met, and the stratified estimate is monitoring only (H3 uses the blind-spot rate C1).

| mode | prevalence | n | truth | mean_estimate | coverage |
|---|---|---|---|---|---|
| realistic | 0.010 | 50.000 | 0.960 | 0.945 | 0.060 |
| dev | 0.167 | 50.000 | 0.970 | 0.976 | 0.150 |
