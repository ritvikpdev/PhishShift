# Step 12: explanation (H4, part 1)

Benign data: **final**. Provisional numbers are not findings.

At LF's first alarm on step injections at 10% or more, emerging patterns in the risky and novel slices (last 4 weeks vs the anchor) are FDR-filtered and merged into themes. A run recovers the family if a theme holds one of the family's top 3 signature items and at least 50% of the theme's URLs are injected.

Recovery: **34%** of 90 runs (target 80%): **not met**. Given an LF alarm: 58% of 53 runs.

| rate | runs | lf_alarm | recovered |
|---|---|---|---|
| 0.10 | 30 | 0.40 | 0.20 |
| 0.20 | 30 | 0.53 | 0.27 |
| 0.40 | 30 | 0.83 | 0.57 |

Per family (signature items, recovery share):

| family_id | recovered | signature |
|---|---|---|
| 1 | 0.67 | HOST_TOK=meta & HOST_TOK=pages & PATH_TOK=gp |
| 2 | 0.33 | TLD=cfd & TLD=club & TLD=cyou |
| 3 | 0.00 | HOST_TOK=insight & PATH_TOK=front & HOST_TOK=dash |
| 4 | 0.44 | HOST_TOK=local & PATH_TOK=ep & TLD=app |
| 5 | 0.11 | HOST_TOK=github & HOST_TOK=ipfs & PATH_TOK=clone |
| 7 | 0.89 | HOST_TOK=star & PATH_TOK=main & PATH_TOK=login |
| 9 | 0.00 | HOST_TOK=wixsite & PATH_TOK=sharedfiles & PATH_TOK=filedetails |
| 10 | 0.33 | TLD=top & HOST_TOK=top & TLD=xin |
| 11 | 0.00 | TLD=py & TLD=ml & TLD=mu |
| 12 | 0.67 | HOST_TOK=t & TLD=icu & TLD=top |

Best themes found (items only; example URLs stay out of the repository):

| family_id | rate | seed | alarm_week | significant | themes | best_theme_items | best_theme_precision | recovered |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.20 | 2 | 28.00 | 149.00 | 5.00 | ENTROPY=mid & HOST_TOK=dev & HOST_TOK=pages & LEN=mid & SHARED_HOST & SUBDOMAINS=1 & TLD=dev | 1.00 | True |
| 4 | 0.20 | 2 | 28.00 | 37.00 | 5.00 | ENTROPY=high & HOST_TOK=app & PATH_TOK=html & SHARED_HOST & SUBDOMAINS=1 & TLD=app | 1.00 | True |
| 5 | 0.40 | 2 | 28.00 | 52.00 | 3.00 | ENTROPY=low & HOST_TOK=io & LEN=short & PATH_TOK=us & SUBDOMAINS=1 & TLD=io | 1.00 | True |
| 12 | 0.20 | 1 | 27.00 | 225.00 | 2.00 | ENTROPY=low & HOST_TOK=cc & HOST_TOK=mobile & HOST_TOK=t & LEN=short & PATH_TOK=pay & SUBDOMAINS=1 & TLD=cc | 1.00 | True |
| 12 | 0.40 | 0 | 25.00 | 203.00 | 2.00 | ENTROPY=low & HOST_TOK=cc & HOST_TOK=mobile & HOST_TOK=t & LEN=short & PATH_TOK=pay & SUBDOMAINS=1 & TLD=cc | 0.97 | True |
| 12 | 0.20 | 2 | 28.00 | 231.00 | 2.00 | ENTROPY=low & HOST_TOK=cc & HOST_TOK=mobile & HOST_TOK=t & LEN=short & PATH_TOK=pay & SUBDOMAINS=1 & TLD=cc | 0.96 | True |
| 4 | 0.40 | 2 | 25.00 | 10.00 | 1.00 | HOST_TOK=app & PATH_TOK=html & SHARED_HOST & SUBDOMAINS=1 & TLD=app | 0.96 | True |
| 4 | 0.40 | 1 | 25.00 | 10.00 | 1.00 | HOST_TOK=app & PATH_TOK=html & SHARED_HOST & SUBDOMAINS=1 & TLD=app | 0.96 | True |
