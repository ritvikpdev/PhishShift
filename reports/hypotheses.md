# Hypothesis report (H1 to H4)

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings. LF results (H2) are listed before results that use canary labels (H3).

| hypothesis | statistic | value | ci_lo | ci_hi | supported | notes |
|---|---|---|---|---|---|---|
| H1 | validation recall minus last-13-week recall | 0.336 | 0.273 | 0.403 | True | final; primary run realistic logreg |
| H1 (replication) | same, Phishing.Database usable weeks | 0.290 | 0.207 | 0.361 | True | final; 41 usable weeks |
| H1 (sensitivity: huggingface benign) | same, static-set benign | 0.017 | -0.020 | 0.046 | False | final |
| H1 (sensitivity: uci benign) | same, static-set benign |  |  |  | False | final; skipped: 0 of 134,849 benign URLs are in scope (all root-only) |
| H2 | baseline:b1 minus LF censored delay (weeks) | 0.721 | -0.348 | 1.718 | False | final; Holm p 0.400 |
| H2 | baseline:b2 minus LF censored delay (weeks) | 1.858 | 0.964 | 2.844 | True | final; Holm p 0.012 |
| H2 | baseline:b3 minus LF censored delay (weeks) | 0.471 | -0.377 | 1.379 | False | final; Holm p 0.400 |
| H2 | baseline:s1 minus LF censored delay (weeks) | 0.617 | -0.142 | 1.338 | False | final; Holm p 0.348 |
| H2 | baseline:s2 minus LF censored delay (weeks) | 2.429 | 1.647 | 3.217 | False | final; Holm p 0.012; not computable (constant on the null): excluded |
| H2 | baseline:s3 minus LF censored delay (weeks) | 2.200 | 1.348 | 3.090 | True | final; Holm p 0.012 |
| H2 (all baselines) | LF faster than every computable baseline |  |  |  | False | final; 240 injected runs; excluded (constant on the null): baseline:s2 |
| H2 (confirm: stationary dev logreg 5%) | baseline:b3 minus LF censored delay (weeks) | 0.233 | -1.467 | 1.933 | False | final; 30 pairs |
| H2 (confirm: stationary realistic hgb 10%) | baseline:b3 minus LF censored delay (weeks) | 0.067 | -1.200 | 1.400 | False | final; 30 pairs |
| H2 (confirm: chronological realistic logreg 10%) | baseline:b3 minus LF censored delay (weeks) | 2.833 | 0.733 | 4.727 | True | final; 30 pairs |
| H3 | LF minus FUSED censored delay on slow drift (weeks) | -0.533 | -4.267 | 3.267 | False | final; checks: fused faster on slow: no; fused within cap on check seeds: yes; fused no more alarms than lf on benign shift: yes |
| H4 (themes) | share of step runs (rate >= 10%) whose family a theme recovers | 0.344 |  |  | False | final; target 0.8; 90 runs |
| H4 (budget) | novelty minus random recall recovered | -0.412 | -0.834 | -0.056 | False | final; 24 pairs |
| H4 (budget) | novelty minus uncertainty recall recovered | -0.199 | -0.570 | 0.183 | False | final; 24 pairs |
| H4 (budget) | pattern minus random recall recovered | -0.061 | -0.338 | 0.166 | False | final; 24 pairs |
| H4 (budget) | pattern minus uncertainty recall recovered | 0.153 | -0.162 | 0.559 | False | final; 24 pairs |
| H4 (budget, overall) | novelty or pattern beats random and uncertainty |  |  |  | False | final; recovery undefined in 210 of 1335 runs |
