# Step 3: phishing timelines and campaigns

Counts only; no URLs. Machine-readable copy: `reports/phishing_timelines.json`.

## OpenPhish (thinned to the snapshots nearest 00:00 and 12:00 UTC)

- 12,170 commits; 1,478 snapshots kept; 21 empty slots in 2 weeks.
- **Snapshot cap:** about 500 URLs before, 300 after; change day **2025-04-22**.
- 375,476 distinct canonical URLs first seen in the study window, in 343,272 campaigns (22,294 with more than one URL, holding 54,498 URLs). Locking moved 19,382 URLs to an earlier week. No campaign spans two weeks.

Largest campaigns (share of all URLs; limit 1%):

| size | share | weeks_spanned |
|---|---|---|
| 337 | 0.0009 | 5 |
| 312 | 0.0008 | 5 |
| 235 | 0.0006 | 7 |
| 157 | 0.0004 | 7 |
| 153 | 0.0004 | 5 |
| 97 | 0.0003 | 2 |
| 95 | 0.0003 | 2 |
| 84 | 0.0002 | 2 |
| 83 | 0.0002 | 2 |
| 83 | 0.0002 | 23 |

## URLs per week vs need

Per study week: min 617, 10th percentile 2552, median 3198, 90th percentile 5126, max 6990.

| Mode | Phishing per week | Weeks short |
|---|---|---|
| realistic (stationary H2) | 200 | 0 of 107 |
| realistic chronological | 100 | 0 of 107 |
| dev | 1500 | 2 of 107 |

Median URLs per week by year: 2024: 5,422, 2025: 3,134, 2026: 2,904.

## Phishing.Database (replication; not thinned)

- 1,891 link-file versions, 1,651,514 distinct canonical URLs, 70 weeks with URLs, median 2,807 per week.
- **Usable weeks: 42** (at least 300 URLs and at most 10x the median). Backlog-dump weeks excluded: 202517 (320,878), 202524 (146,219), 202550 (522,225), 202552 (501,203).
