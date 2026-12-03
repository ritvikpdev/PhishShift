# Step 7: rules and attack families

Rules come from the chronological training weeks (benign side provisional); families use phishing URLs only (final).

## Strong rules (class support >= 2%, confidence >= 0.80, G2 >= 50)

1,508 candidate rules on 72,720 training URLs. Strong rules per label: {0: 53, 1: 735} (0 = benign, 1 = phishing).

| consequent | antecedent | n_a | confidence | g2 |
|---|---|---|---|---|
| phishing | HOST_TOK=dev & SUBDOMAINS=1 & TLD=dev | 90 | 1.00 | 842.36 |
| phishing | SUBDOMAINS=1 & TLD=dev | 90 | 1.00 | 842.36 |
| phishing | HOST_TOK=dev & SUBDOMAINS=1 | 91 | 0.99 | 831.37 |
| phishing | PATH_TOK=html & TLD=dev | 85 | 1.00 | 794.93 |
| phishing | HOST_TOK=dev & PATH_TOK=html & SUBDOMAINS=1 | 85 | 1.00 | 794.93 |
| benign | LEN=short & SUBDOMAINS=1 | 9909 | 0.97 | 242.95 |
| benign | PATH_TOK=html & SUBDOMAINS=1 | 3321 | 0.96 | 219.40 |
| benign | TLD=com | 35678 | 1.00 | 217.80 |
| benign | HOST_TOK=com & TLD=com | 35678 | 1.00 | 217.80 |
| benign | LEN=short | 25116 | 0.98 | 204.05 |

## Families per 4-week block

27 blocks; k chosen by silhouette: {15: 18, 10: 4, 8: 2, 12: 2, 5: 1}; silhouette median 0.080 (range 0.042 to 0.164). Links between consecutive blocks (cosine >= 0.80): median 3 per step.

## Global families (for injection)

k = 15; bootstrap ARI 0.548 (sd 0.075). Eligible: >= 1000 URLs and <= 20% of phishing. Picked: **[1, 2, 3, 4, 5, 7, 9, 10, 11, 12]**. 178,648 campaigns carry a family id in the warehouse.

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
