# Step 4: benign pool and static-set labels

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls; planned crawls still missing: 8). Provisional numbers are not findings.

## Pool

| crawl_id | crawl_midpoint | urls | domains |
|---|---|---|---|
| CC-MAIN-2024-42 | 2024-10-09 | 1896 | 101 |
| CC-MAIN-2024-46 | 2024-11-08 | 1909 | 105 |

| bucket | urls | domains |
|---|---|---|
| 1-1000 | 1047 | 29 |
| 100001-1000000 | 902 | 25 |
| 10001-100000 | 942 | 28 |
| 1001-10000 | 914 | 25 |

| benign_group | urls | domains |
|---|---|---|
| eval | 2365 | 67 |
| train | 1440 | 40 |

## Projected reuse (cap 3.0)

| mode | background | phish_per_week | benign_per_week | reuse |
|---|---|---|---|---|
| realistic | stationary | 200 | 20000 | 321.35 |
| realistic | chronological | 100 | 10000 | 829.15 |
| dev | stationary | 1500 | 7500 | 120.51 |
| dev | chronological | 1500 | 7500 | 621.86 |

Reuse = benign draws / distinct eval-group URLs available (design 2.4). The measured values come with the streams in step 5.

## Static sets (sensitivity only): label meaning decided from the data

Phishing = the label whose URLs most often sit on known phishing domains (registered domains seen in OpenPhish, excluding shared-hosting platforms). Tranco shares are shown as support; they alone mislead, because phishing on popular platforms looks legitimate.

- **huggingface**: 886,181 rows (886,161 without a scheme). label 0: 610,832 rows, 0.5% on known phishing domains, 70.6% in Tranco, 19.8% in its top 1,000, 1.7% on hosting platforms, label 1: 275,349 rows, 9.8% on known phishing domains, 20.3% in Tranco, 6.3% in its top 1,000, 4.2% on hosting platforms. Phishing = **1**; stored as 1 = phishing: 840,753 unique URLs, 251,016 phishing.
- **uci**: 235,795 rows (0 without a scheme). label 0: 100,945 rows, 25.1% on known phishing domains, 46.3% in Tranco, 5.5% in its top 1,000, 14.1% on hosting platforms, label 1: 134,850 rows, 0.1% on known phishing domains, 33.8% in Tranco, 0.3% in its top 1,000, 0.0% on hosting platforms. Phishing = **0**; stored as 1 = phishing: 234,432 unique URLs, 99,583 phishing.

The UCI page states both conventions (its current text says 1 = legitimate, its edit history says the opposite); the data agrees with the current text. The HuggingFace card has no description.
