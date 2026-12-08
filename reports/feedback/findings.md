# Feedback add-on: base model on the test weeks, and brand-similarity features

Benign data: **final** (source `panel`, 9 crawls). Add-on run: it reads the final run's data and changes none of its results.

**Catch rate = recall** at the model's fixed threshold: the threshold is set once,
on the validation weeks, so that 1% of validation benign URLs are flagged; it then stays fixed.
Test = every week after the 8 training weeks (rows seen in training dropped). Traffic is
1 phishing : 100 benign (realistic) or 1 : 5 (dev), so precision depends on the mode.

## 1. Base classifier: validation and held-out test weeks

| run | part | n_phish | n_benign | recall | precision | fpr | roc_auc | pr_auc |
|---|---|---|---|---|---|---|---|---|
| realistic logreg | validation | 156 | 14805 | 0.7949 | 0.4559 | 0.0100 | 0.9777 | 0.7507 |
| realistic logreg | test (all weeks) | 8910 | 891000 | 0.4982 | 0.3124 | 0.0110 | 0.9243 | 0.3108 |
| realistic logreg | test (last 13 weeks) | 1170 | 117000 | 0.4590 | 0.3088 | 0.0103 | 0.8847 | 0.3409 |
| realistic hgb | validation | 156 | 14805 | 0.5705 | 0.3771 | 0.0099 | 0.9446 | 0.4633 |
| realistic hgb | test (all weeks) | 8910 | 891000 | 0.3294 | 0.3216 | 0.0069 | 0.9130 | 0.2692 |
| realistic hgb | test (last 13 weeks) | 1170 | 117000 | 0.3103 | 0.2949 | 0.0074 | 0.8889 | 0.2433 |
| dev logreg | validation | 2405 | 11101 | 0.9044 | 0.9519 | 0.0099 | 0.9917 | 0.9760 |
| dev logreg | test (all weeks) | 142540 | 712700 | 0.6673 | 0.8779 | 0.0186 | 0.9400 | 0.8428 |
| dev logreg | test (last 13 weeks) | 17526 | 87630 | 0.5659 | 0.8680 | 0.0172 | 0.9029 | 0.7916 |


## 2. Brand-similarity features (add-on)

Two brand lists. `tranco_top100`: first labels of the Tranco top 100 domains with at least 4 letters (89 names; mostly infrastructure such as akadns or msedge, and no PayPal). `phished_brands`: 37 commonly impersonated brands, fixed in config_feedback.yaml before the run. Features use only the URL and its registered domain:

- `brand_outside`: a brand appears in the subdomain, path or query, and the registered domain
  is not that brand (apple.com.login-verify.example).
- `brand_combo`: the registered name contains a brand but is not it (paypal-secure.com).
- `brand_lookalike`: the registered name imitates a brand after undoing look-alike swaps
  (0 to o, 1 to l, rn to m) or within 1 to 2 edits (paypa1, app1e).

An exact match to a top domain is deliberately not a feature: our benign panel is drawn from
Tranco, so that feature would leak the label (and CLAUDE.md forbids Tranco rank as a feature).

Share of URLs with each feature (realistic stream, training + test rows):

| feature | tranco_top100: benign | tranco_top100: phishing | phished_brands: benign | phished_brands: phishing |
|---|---|---|---|---|
| brand_outside | 0.0436 | 0.1549 | 0.0121 | 0.1421 |
| brand_combo | 0.0088 | 0.0447 | 0.0026 | 0.0251 |
| brand_lookalike | 0.0043 | 0.0160 | 0.0031 | 0.0160 |


Model retrained with the three features added (same rows, split, seed, threshold):

| run | brands | part | n_phish | n_benign | recall | precision | fpr | roc_auc | pr_auc |
|---|---|---|---|---|---|---|---|---|---|
| realistic logreg | tranco_top100 | validation | 156 | 14805 | 0.7885 | 0.4572 | 0.0099 | 0.9776 | 0.6975 |
| realistic logreg | tranco_top100 | test (all weeks) | 8910 | 891000 | 0.4973 | 0.3113 | 0.0110 | 0.9312 | 0.3208 |
| realistic logreg | tranco_top100 | test (last 13 weeks) | 1170 | 117000 | 0.4667 | 0.3127 | 0.0103 | 0.9000 | 0.3496 |
| realistic logreg | phished_brands | validation | 156 | 14805 | 0.7564 | 0.4453 | 0.0099 | 0.9770 | 0.7319 |
| realistic logreg | phished_brands | test (all weeks) | 8910 | 891000 | 0.4559 | 0.3310 | 0.0092 | 0.9187 | 0.2665 |
| realistic logreg | phished_brands | test (last 13 weeks) | 1170 | 117000 | 0.4530 | 0.3605 | 0.0080 | 0.8841 | 0.2810 |
| realistic hgb | tranco_top100 | validation | 156 | 14805 | 0.6026 | 0.3884 | 0.0100 | 0.9517 | 0.5334 |
| realistic hgb | tranco_top100 | test (all weeks) | 8910 | 891000 | 0.3095 | 0.3674 | 0.0053 | 0.9126 | 0.2897 |
| realistic hgb | tranco_top100 | test (last 13 weeks) | 1170 | 117000 | 0.3077 | 0.3346 | 0.0061 | 0.8880 | 0.2620 |
| realistic hgb | phished_brands | validation | 156 | 14805 | 0.5897 | 0.3849 | 0.0099 | 0.9501 | 0.5055 |
| realistic hgb | phished_brands | test (all weeks) | 8910 | 891000 | 0.3191 | 0.3822 | 0.0052 | 0.9178 | 0.3105 |
| realistic hgb | phished_brands | test (last 13 weeks) | 1170 | 117000 | 0.3009 | 0.3538 | 0.0055 | 0.8984 | 0.2780 |


Brand minus base on the same test rows (95% CI from resampling test weeks):

| run | brands | recall_diff | recall_ci_lo | recall_ci_hi | precision_diff | precision_ci_lo | precision_ci_hi | weeks |
|---|---|---|---|---|---|---|---|
| realistic logreg | tranco_top100 | -0.0009 | -0.0051 | 0.0029 | -0.0012 | -0.0038 | 0.0014 | 99.0000 |
| realistic logreg | phished_brands | -0.0423 | -0.0549 | -0.0318 | 0.0186 | 0.0111 | 0.0249 | 99.0000 |
| realistic hgb | tranco_top100 | -0.0199 | -0.0265 | -0.0132 | 0.0458 | 0.0390 | 0.0520 | 99.0000 |
| realistic hgb | phished_brands | -0.0103 | -0.0153 | -0.0056 | 0.0606 | 0.0533 | 0.0674 | 99.0000 |


## 3. Families (K-means) and FP-Growth rules

Signature items of the 10 phishing families used as planted attacks (example URLs are in the git-ignored `examples.md`):

| family_id | signature | urls |
|---|---|---|
| 1 | HOST_TOK=meta & HOST_TOK=pages & PATH_TOK=gp | 7923 |
| 2 | TLD=cfd & TLD=club & TLD=cyou | 2735 |
| 3 | HOST_TOK=insight & PATH_TOK=front & HOST_TOK=dash | 3614 |
| 4 | HOST_TOK=local & PATH_TOK=ep & TLD=app | 14915 |
| 5 | HOST_TOK=github & HOST_TOK=ipfs & PATH_TOK=clone | 11967 |
| 7 | HOST_TOK=star & PATH_TOK=main & PATH_TOK=login | 3757 |
| 9 | HOST_TOK=wixsite & PATH_TOK=sharedfiles & PATH_TOK=filedetails | 11243 |
| 10 | TLD=top & HOST_TOK=top & TLD=xin | 3617 |
| 11 | TLD=py & TLD=ml & TLD=mu | 9843 |
| 12 | HOST_TOK=t & TLD=icu & TLD=top | 3580 |


Strongest class rules (FP-Growth on the training weeks, ranked by G2):

| cls | antecedent | n_a | confidence | g2 |
|---|---|---|---|---|
| phishing | HOST_TOK=dev & SUBDOMAINS=1 & TLD=dev | 90 | 1.0000 | 842.3607 |
| phishing | SUBDOMAINS=1 & TLD=dev | 90 | 1.0000 | 842.3607 |
| phishing | HOST_TOK=dev & SUBDOMAINS=1 | 91 | 0.9890 | 831.3674 |
| phishing | PATH_TOK=html & TLD=dev | 85 | 1.0000 | 794.9258 |
| phishing | HOST_TOK=dev & PATH_TOK=html & SUBDOMAINS=1 | 85 | 1.0000 | 794.9258 |
| phishing | HOST_TOK=dev & PATH_TOK=html | 85 | 1.0000 | 794.9258 |
| phishing | HOST_TOK=dev & PATH_TOK=html & SUBDOMAINS=1 & TLD=dev | 85 | 1.0000 | 794.9258 |
| phishing | HOST_TOK=dev & PATH_TOK=html & TLD=dev | 85 | 1.0000 | 794.9258 |
| phishing | PATH_TOK=html & SUBDOMAINS=1 & TLD=dev | 85 | 1.0000 | 794.9258 |
| phishing | LEN=mid & SUBDOMAINS=1 & TLD=dev | 84 | 1.0000 | 785.4482 |
| benign | LEN=short & SUBDOMAINS=1 | 9909 | 0.9734 | 242.9467 |
| benign | PATH_TOK=html & SUBDOMAINS=1 | 3321 | 0.9572 | 219.3953 |
| benign | TLD=com | 35678 | 0.9955 | 217.8047 |
| benign | HOST_TOK=com & TLD=com | 35678 | 0.9955 | 217.8047 |
| benign | LEN=short | 25116 | 0.9826 | 204.0524 |
| benign | HOST_TOK=com | 38829 | 0.9949 | 200.5069 |
| benign | LEN=long | 24032 | 0.9961 | 153.8250 |
| benign | LEN=mid & PATH_TOK=html | 2606 | 0.9597 | 148.2874 |
| benign | ENTROPY=high & PATH_TOK=html | 2976 | 0.9627 | 143.7764 |
| benign | ENTROPY=low & LEN=short & SUBDOMAINS=1 | 5151 | 0.9709 | 143.1553 |


Note: `reports/rules_families.md` says "benign side provisional". That sentence is
fixed text in `scripts/run_07_rules_families.py`; the rules were mined from the final warehouse.
It is left as is so the final run's make targets stay current; fix it in the reproducibility
pass.
