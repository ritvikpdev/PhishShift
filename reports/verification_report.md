# Step 1 verification report

Generated 2026-11-30 11:48 UTC, wall time 5 s.
Counts only; no URLs. Machine-readable copy: `reports/verification.json`.

## Phishing sources

| Fact | Design (Nov 5) | Measured |
|---|---|---|
| OpenPhish clone | ~15 MB | 15.0 MB (existing clone reused) |
| OpenPhish `feed.txt` commits | 12,123, 2024-10-12 to 2026-11-05 | 12,170, 2024-10-12 to 2026-11-30 (12,083 in the study window) |
| OpenPhish commit cadence | about every 2 h | **median gap 0.02 h until 2025-06-03, then 12.0 h (overall 0.03 h)** |
| Phishing.Database blobless clone | avoid 4.4 GB history | 32.8 MB (existing clone reused), 2,775 commits |
| Phishing.Database links, folder | switch on 2025-12-23 | 246 commits, 2025-12-23 to 2026-10-02 |
| Phishing.Database links, top-level file | switch on 2025-12-23 | 1,504 commits, 2024-12-18 to 2025-12-23 |
| Phishing.Database weeks with link commits | usable weeks counted in step 3 | 72 |

Folder layout files: `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour1.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour10.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour11.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour12.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour2.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour3.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour4.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour5.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour6.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour7.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour8.txt`, `phishing-links-NEW-last-hour/phishing-links-NEW-last-hour9.txt`.

## Benign and sensitivity sources

- collinfo lists 130 crawls. 24 have midpoints in the window; with one neighbour each side, **26 crawls**: CC-MAIN-2024-42 to CC-MAIN-2026-47 (design: 25, before CC-MAIN-2026-47 was published).
- Tranco panel list 2024-10-14: 1,000,000 domains. End-of-window list: {'list_id': 'V354N', 'available': True, 'created_on': '2026-11-01T22:00:01.688715'}.
- HuggingFace: 40.9 MB, 886,181 rows, 2 columns (design: 886,181 rows; label meaning unconfirmed). Label-like columns: {'label': {'0': 610832, '1': 275349}}. Label meaning is checked in step 4.
- UCI PhiUSIIL: 14.7 MB, 235,795 rows, 56 columns (design: 235,795 rows; likely 1 = legitimate). Label-like columns: {'label': {'1': 134850, '0': 100945}}. Label meaning is checked in step 4.

## Feasibility: 200 panel domains x 2 crawls

Crawls CC-MAIN-2024-42, CC-MAIN-2024-46. Panel per bucket {'1-1000': 50, '1001-10000': 50, '10001-100000': 50, '100001-1000000': 50}, 60 in the train group.

| Crawl | cluster.idx | Blocks planned (fetched in timed run) | Wall (s) | s/block | MB | Retries (429/5xx) | URLs kept | Domains with URLs | Non-root share |
|---|---|---|---|---|---|---|---|---|---|
| CC-MAIN-2024-42 | 115.8 MB, 993,578 blocks | 249 (11) | 471.3 | 42.85 | 2.2 | 12 | 1,896 | 101 | 0.996 |
| CC-MAIN-2024-46 | 122.6 MB, 1,057,984 blocks | 251 (166) | 1125.9 | 6.78 | 33.2 | 94 | 1,909 | 105 | 0.995 |

The timed run is the first run in which a crawl's blocks were not all cached; blocks fetched by earlier, interrupted runs are not in its timing. s/block is wall time per block fetched, so throttling waits and retries are included; it depends on how hard Common Crawl throttles at the time.

URLs per domain by rank bucket (cap 20):

| Crawl | Bucket | Domains | Found share | Mean kept | Median candidates | At cap |
|---|---|---|---|---|---|---|
| CC-MAIN-2024-42 | 1-1000 | 50 | 0.56 | 10.68 | 102 | 0.52 |
| CC-MAIN-2024-42 | 1001-10000 | 50 | 0.48 | 9.34 | 0 | 0.46 |
| CC-MAIN-2024-42 | 10001-100000 | 50 | 0.52 | 9.28 | 3 | 0.44 |
| CC-MAIN-2024-42 | 100001-1000000 | 50 | 0.46 | 8.62 | 0 | 0.4 |
| CC-MAIN-2024-46 | 1-1000 | 50 | 0.56 | 10.26 | 36 | 0.5 |
| CC-MAIN-2024-46 | 1001-10000 | 50 | 0.48 | 8.94 | 0 | 0.44 |
| CC-MAIN-2024-46 | 10001-100000 | 50 | 0.56 | 9.56 | 2 | 0.44 |
| CC-MAIN-2024-46 | 100001-1000000 | 50 | 0.5 | 9.42 | 0 | 0.44 |

Second crawl vs first (same domains): 1.5% of kept URLs repeat, so **98.5% are new** under earliest-crawl assignment.

## Full-run projection

- 26 crawls, 107 weeks, 4.46 weeks per crawl.
- Panel of 8,000 domains: {'1-1000': 1000, '1001-10000': 2334, '10001-100000': 2333, '100001-1000000': 2333} (equal split; the top-1k bucket holds only 1,000 domains, its remainder goes to the others).
- Index requests: 1.25 per domain per crawl -> **260,000 requests**, **651.7 h** sequential at 9.02 s each, 50.8 GB of blocks + 3.0 GB of cluster.idx.
- Benign URLs: 74,823 per crawl; eval group 52,376 in the first crawl, 51,591 new per later crawl, 1,342,143 over all crawls; train group 575,204.

| Mode | Benign/week | Reuse, chronological | Reuse, stationary | Train ratio chrono | Train ratio stationary | Target ratio |
|---|---|---|---|---|---|---|
| realistic | 20,000 | 1.73 | 1.0 | 1:38.8 | 1:100.0 | 1:100 |
| dev | 7,500 | 1.0 | 1.0 | 1:5.0 | 1:5.0 | 1:5 |

Reuse = benign draws / unique URLs available. Chronological: per crawl period, demand vs the new eval-group URLs a crawl adds. Stationary: reference + monitored weeks vs the eval-group pool over all crawls. Train ratio: benign per phishing achievable in the training weeks without duplicates.
