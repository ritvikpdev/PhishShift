# Step 5: warehouse, streams, shortcut audit

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

Warehouse: 201,845 phishing and 575,743 benign observations.

## Streams

| run | weeks | phish_min | phish_median | benign_min | benign_median | ratio_median | phish_per_week_target | reuse | shared_campaigns | shared_benign_domains |
|---|---|---|---|---|---|---|---|---|---|---|
| chronological realistic | 107.00 | 90.00 | 90.00 | 9000.00 | 9000.00 | 100.00 | 90.00 | 2.49 | 0.00 | 0.00 |
| stationary realistic | 46.00 | 200.00 | 200.00 | 20000.00 | 20000.00 | 100.00 | 200.00 | 1.90 | 0.00 | 0.00 |
| chronological dev | 107.00 | 298.00 | 1500.00 | 1490.00 | 7500.00 | 5.00 | 1500.00 | 2.03 | 0.00 | 0.00 |
| stationary dev | 46.00 | 1500.00 | 1500.00 | 7500.00 | 7500.00 | 5.00 | 1500.00 | 1.00 | 0.00 | 0.00 |

Reuse is measured over the reference and monitored weeks (cap 3.0). Shared campaigns and benign domains are counted between the training rows and the evaluation rows; both must be 0.

## Shortcut audit

ROC-AUC of form features alone (https, root path, trailing slash, query), trained on the training weeks and tested on the monitored weeks: **0.683**, within the accepted range [0.5, 0.7].

| class | https | root_path | trailing_slash | has_query | has_subdomain |
|---|---|---|---|---|---|
| benign | 0.971 | 0.000 | 0.316 | 0.244 | 0.468 |
| phishing | 0.776 | 0.000 | 0.297 | 0.123 | 0.586 |
