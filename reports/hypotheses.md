# Hypothesis report (H1 to H4)

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings. LF results (H2) are listed before results that use canary labels (H3).

| hypothesis | statistic | value | ci_lo | ci_hi | supported | notes |
|---|---|---|---|---|---|---|
| H1 | validation recall minus last-13-week recall | 0.088 | 0.045 | 0.129 | True | provisional; primary run realistic logreg |
| H1 (replication) | same, Phishing.Database usable weeks | 0.049 | -0.034 | 0.127 | False | provisional; 41 usable weeks |
| H1 (sensitivity: huggingface benign) | same, static-set benign | 0.007 | -0.034 | 0.049 | False | provisional |
| H1 (sensitivity: uci benign) | same, static-set benign |  |  |  | False | provisional; skipped: 0 of 134,849 benign URLs are in scope (all root-only) |
| H2 | baseline:b1 minus LF censored delay (weeks) | 2.008 | 0.689 | 3.223 | True | provisional; Holm p 0.012 |
| H2 | baseline:b2 minus LF censored delay (weeks) | 2.596 | 1.427 | 3.703 | True | provisional; Holm p 0.012 |
| H2 | baseline:b3 minus LF censored delay (weeks) | -0.679 | -1.561 | 0.102 | False | provisional; Holm p 0.200 |
| H2 | baseline:s1 minus LF censored delay (weeks) | 2.308 | 1.702 | 2.954 | True | provisional; Holm p 0.012 |
| H2 | baseline:s2 minus LF censored delay (weeks) | 2.479 | 1.148 | 3.579 | True | provisional; Holm p 0.012 |
| H2 | baseline:s3 minus LF censored delay (weeks) | 1.042 | -0.346 | 2.290 | False | provisional; Holm p 0.200 |
| H2 (all baselines) | LF faster than every baseline |  |  |  | False | provisional; 240 injected runs |
| H2 (confirm: stationary dev logreg 5%) | baseline:b3 minus LF censored delay (weeks) | 1.000 | -0.033 | 2.367 | False | provisional; 30 pairs |
| H2 (confirm: stationary realistic hgb 10%) | baseline:b3 minus LF censored delay (weeks) | -1.433 | -2.887 | -0.200 | False | provisional; 30 pairs |
| H2 (confirm: chronological realistic logreg 10%) | baseline:b3 minus LF censored delay (weeks) | 0.567 | -0.700 | 2.484 | False | provisional; 30 pairs |
| H3 | LF minus FUSED censored delay on slow drift (weeks) | -0.867 | -2.133 | 1.400 | False | provisional; checks {'fused_faster_on_slow': False, 'fused_within_cap_on_check_seeds': False, 'fused_no_more_alarms_than_lf_on_benign_shift': True} |
| H4 (themes) | share of step runs (rate >= 10%) whose family a theme recovers | 0.533 |  |  | False | provisional; target 0.8; 90 runs |
| H4 (budget) | novelty minus random recall recovered | -0.581 | -0.813 | -0.119 | False | provisional; 3 pairs |
| H4 (budget) | novelty minus uncertainty recall recovered | 1.236 | 0.871 | 1.418 | True | provisional; 3 pairs |
| H4 (budget) | pattern minus random recall recovered | -0.590 | -0.693 | -0.386 | False | provisional; 3 pairs |
| H4 (budget) | pattern minus uncertainty recall recovered | 1.227 | 0.604 | 1.538 | True | provisional; 3 pairs |
| H4 (budget, overall) | novelty or pattern beats random and uncertainty |  |  |  | False | provisional; undefined runs {'chronological main': 205, 'stationary budget': 130, 'stationary delay': 125, 'stationary flip': 65, 'stationary main': 135} |
