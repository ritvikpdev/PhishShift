# Step 7: rules and attack families

Rules come from the chronological training weeks (benign side provisional); families use phishing URLs only (final).

## Strong rules (class support >= 2%, confidence >= 0.80, G2 >= 50)

4,423 candidate rules on 8,955 training URLs. Strong rules per label: {0: 220, 1: 1295} (0 = benign, 1 = phishing).

| consequent | antecedent | n_a | confidence | g2 |
|---|---|---|---|---|
| benign | SUBDOMAINS=0 | 8409 | 0.97 | 3112.76 |
| phishing | SUBDOMAINS=1 | 489 | 1.00 | 2725.34 |
| phishing | LEN=short & SUBDOMAINS=1 | 252 | 1.00 | 1299.52 |
| phishing | ENTROPY=high & SUBDOMAINS=1 | 229 | 1.00 | 1173.22 |
| phishing | SHARED_HOST | 199 | 1.00 | 1011.06 |
| phishing | SHARED_HOST & SUBDOMAINS=1 | 199 | 1.00 | 1011.06 |
| benign | HOST_TOK=com & SUBDOMAINS=0 | 4679 | 0.98 | 625.00 |
| benign | SUBDOMAINS=0 & TLD=com | 4679 | 0.98 | 625.00 |
| benign | HOST_TOK=com & SUBDOMAINS=0 & TLD=com | 4679 | 0.98 | 625.00 |
| benign | LEN=long & SUBDOMAINS=0 | 2836 | 0.98 | 365.11 |

## Families per 4-week block

27 blocks; k chosen by silhouette: {15: 18, 10: 4, 8: 2, 12: 2, 5: 1}; silhouette median 0.080 (range 0.042 to 0.164). Links between consecutive blocks (cosine >= 0.80): median 3 per step.

## Global families (for injection)

k = 15; bootstrap ARI 0.545 (sd 0.075). Eligible: >= 1000 URLs and <= 20% of phishing. Picked: **[1, 2, 3, 4, 5, 7, 9, 10, 11, 12]**. 178,648 campaigns carry a family id in the warehouse.

| family | urls | picked |
|---|---|---|
| 0 | 95342 | False |
| 1 | 7923 | True |
| 2 | 2735 | True |
| 3 | 3614 | True |
| 4 | 14915 | True |
| 5 | 11967 | True |
| 6 | 9008 | False |
| 7 | 3757 | True |
| 8 | 3908 | False |
| 9 | 11243 | True |
| 10 | 3617 | True |
| 11 | 9843 | True |
| 12 | 3580 | True |
| 13 | 7611 | False |
| 14 | 12782 | False |
