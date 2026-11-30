# Step 12: explanation (H4, part 1)

Benign data: **provisional**. Provisional numbers are not findings.

At LF's first alarm on step injections at 10% or more, emerging patterns in the risky and novel slices (last 4 weeks vs the anchor) are FDR-filtered and merged into themes. A run recovers the family if a theme holds one of the family's top 3 signature items and at least 50% of the theme's URLs are injected.

Recovery: **53%** of 90 runs (target 80%): **not met**. Given an LF alarm: 71% of 68 runs.

| rate | runs | lf_alarm | recovered |
|---|---|---|---|
| 0.10 | 30 | 0.57 | 0.30 |
| 0.20 | 30 | 0.77 | 0.57 |
| 0.40 | 30 | 0.93 | 0.73 |

Per family (signature items, recovery share):

| family_id | recovered | signature |
|---|---|---|
| 1 | 0.44 | TLD=dev & HOST_TOK=dev & PATH_TOK=form |
| 2 | 0.44 | TLD=cfd & TLD=club & TLD=cyou |
| 3 | 0.89 | TLD=au & SUBDOMAINS=3+ & SUBDOMAINS=2 |
| 4 | 0.89 | TLD=app & HOST_TOK=app & SHARED_HOST |
| 5 | 0.33 | HOST_TOK=github & SHARED_HOST & TLD=io |
| 7 | 0.89 | PATH_TOK=login & KW=login & TLD=net |
| 9 | 0.00 | TLD=sbs & TLD=qpon & TLD=pictures |
| 10 | 0.56 | HOST_TOK=top & TLD=top & TLD=vip |
| 11 | 0.11 | TLD=ml & TLD=ge & TLD=py |
| 12 | 0.78 | TLD=icu & TLD=top & HOST_TOK=top |

Best themes found (items only; example URLs stay out of the repository):

| family_id | rate | seed | alarm_week | significant | themes | best_theme_items | best_theme_precision | recovered |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.40 | 0 | 26.00 | 121.00 | 7.00 | HOST_TOK=dev & LEN=short & SHARED_HOST & SUBDOMAINS=1 & TLD=dev | 1.00 | True |
| 3 | 0.20 | 0 | 25.00 | 4.00 | 1.00 | ENTROPY=low & HOST_TOK=com & TLD=au | 1.00 | True |
| 11 | 0.10 | 0 | 27.00 | 7.00 | 1.00 | HOST_TOK=com & HOST_TOK=roblox & LEN=mid & SUBDOMAINS=1 | 1.00 | False |
| 11 | 0.20 | 2 | 28.00 | 31.00 | 2.00 | HOST_TOK=com & HOST_TOK=roblox & LEN=mid & SUBDOMAINS=1 & TLD=ml | 1.00 | True |
| 3 | 0.40 | 2 | 25.00 | 42.00 | 5.00 | HOST_TOK=com & LEN=mid & TLD=au | 1.00 | True |
| 3 | 0.20 | 2 | 25.00 | 8.00 | 2.00 | ENTROPY=low & HOST_TOK=com & SUBDOMAINS=3+ & TLD=au | 1.00 | True |
| 3 | 0.20 | 1 | 25.00 | 4.00 | 1.00 | ENTROPY=low & HOST_TOK=com & TLD=au | 1.00 | True |
| 3 | 0.10 | 1 | 26.00 | 4.00 | 1.00 | ENTROPY=low & HOST_TOK=com & TLD=au | 1.00 | True |
