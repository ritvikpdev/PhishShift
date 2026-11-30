# Step 5: warehouse, streams, shortcut audit

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

Warehouse: 201,845 phishing and 3,769 benign observations.

## Streams

| run | weeks | phish_min | phish_median | benign_min | benign_median | ratio_median | phish_per_week_target | reuse | shared_campaigns | shared_benign_domains |
|---|---|---|---|---|---|---|---|---|---|---|
| chronological realistic | 107.00 | 100.00 | 100.00 | 1174.00 | 1174.00 | 11.74 | 100.00 | 99.00 | 0.00 | 0.00 |
| stationary realistic | 46.00 | 200.00 | 200.00 | 2340.00 | 2340.00 | 11.70 | 200.00 | 38.00 | 0.00 | 0.00 |
| chronological dev | 107.00 | 298.00 | 1500.00 | 1174.00 | 1174.00 | 0.78 | 1500.00 | 99.00 | 0.00 | 0.00 |
| stationary dev | 46.00 | 1500.00 | 1500.00 | 2340.00 | 2340.00 | 1.56 | 1500.00 | 38.00 | 0.00 | 0.00 |

Reuse is measured over the reference and monitored weeks (cap 3.0). Shared campaigns and benign domains are counted between the training rows and the evaluation rows; both must be 0.

## Shortcut audit

ROC-AUC of form features alone (https, root path, trailing slash, query), trained on the training weeks and tested on the monitored weeks: **0.851**, **outside** the accepted range [0.5, 0.7].

| class | https | root_path | trailing_slash | has_query | has_subdomain |
|---|---|---|---|---|---|
| benign | 0.959 | 0.000 | 0.295 | 0.279 | 0.002 |
| phishing | 0.777 | 0.000 | 0.293 | 0.129 | 0.574 |
