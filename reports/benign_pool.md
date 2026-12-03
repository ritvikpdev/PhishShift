# Step 4: benign pool and static-set labels

Benign data: **final** (source `panel`, 9 of 26 crawls; planned crawls still missing: 0). Provisional numbers are not findings.

## Pool

| crawl_id | crawl_midpoint | urls | domains |
|---|---|---|---|
| CC-MAIN-2024-42 | 2024-10-09 | 77844 | 1978 |
| CC-MAIN-2025-05 | 2025-01-19 | 76785 | 1869 |
| CC-MAIN-2025-18 | 2025-04-24 | 74484 | 1822 |
| CC-MAIN-2025-30 | 2025-07-14 | 71557 | 1769 |
| CC-MAIN-2025-43 | 2025-10-12 | 71028 | 1760 |
| CC-MAIN-2026-08 | 2026-02-13 | 66652 | 1679 |
| CC-MAIN-2026-21 | 2026-05-15 | 64039 | 1607 |
| CC-MAIN-2026-34 | 2026-08-13 | 63235 | 1580 |
| CC-MAIN-2026-47 | 2026-11-12 | 62679 | 1560 |

| bucket | urls | domains |
|---|---|---|
| 1-1000 | 188885 | 528 |
| 100001-1000000 | 108326 | 426 |
| 10001-100000 | 153010 | 497 |
| 1001-10000 | 178082 | 527 |

| benign_group | urls | domains |
|---|---|---|
| eval | 438288 | 1380 |
| train | 190015 | 598 |

## Projected reuse (cap 3.0)

| mode | background | phish_per_week | benign_per_week | reuse |
|---|---|---|---|---|
| realistic | stationary | 200 | 20000 | 1.73 |
| realistic | chronological | 90 | 9000 | 2.98 |
| dev | stationary | 1500 | 7500 | 1.00 |
| dev | chronological | 1500 | 7500 | 2.48 |

Reuse = benign draws / distinct eval-group URLs available (design 2.4). The measured values come with the streams in step 5.

## Static sets (sensitivity only): label meaning decided from the data

Phishing = the label whose URLs most often sit on known phishing domains (registered domains seen in OpenPhish, excluding shared-hosting platforms). Tranco shares are shown as support; they alone mislead, because phishing on popular platforms looks legitimate.

- **huggingface**: 886,181 rows (886,161 without a scheme). label 0: 610,832 rows, 0.5% on known phishing domains, 70.6% in Tranco, 19.8% in its top 1,000, 1.7% on hosting platforms, label 1: 275,349 rows, 9.8% on known phishing domains, 20.3% in Tranco, 6.3% in its top 1,000, 4.2% on hosting platforms. Phishing = **1**; stored as 1 = phishing: 840,753 unique URLs, 251,016 phishing.
- **uci**: 235,795 rows (0 without a scheme). label 0: 100,945 rows, 25.1% on known phishing domains, 46.3% in Tranco, 5.5% in its top 1,000, 14.1% on hosting platforms, label 1: 134,850 rows, 0.1% on known phishing domains, 33.8% in Tranco, 0.3% in its top 1,000, 0.0% on hosting platforms. Phishing = **0**; stored as 1 = phishing: 234,432 unique URLs, 99,583 phishing.

The UCI page states both conventions (its current text says 1 = legitimate, its edit history says the opposite); the data agrees with the current text. The HuggingFace card has no description.
