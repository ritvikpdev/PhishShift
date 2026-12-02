# Q&A cheat sheet

Short answers for likely questions, grouped by speaker. Numbers are from the 6-of-9-snapshot test
run (provisional); update them with the final run. Deeper detail: `docs/NOTES.md` and the design
doc.

## Speaker A: problem and data

**Why URLs only, not page content or email?** Fetching phishing pages is unsafe and unethical
without a sandbox, and URL-only filters are common as a first, fast layer. It is a stated limit.

**Where do "normal" URLs come from?** 2,900 domains sampled from the Tranco top-1M list (equal
numbers from each popularity band), with their real page URLs taken from Common Crawl's index files
at 9 dates across the two years. Only index files are downloaded; no website is visited.

**Why 1 phishing per 100 normal URLs?** Real traffic is overwhelmingly benign; 1:100 is a
conservative, realistic mix, and it makes false alarms matter. We also ran a 1:5 "dev" mix to
compare.

**How do you avoid leakage?** Train only on earlier weeks and test on later ones. Near-duplicate
phishing (MinHash on character 4-grams) is grouped into campaigns locked to their first week, and
benign domains are split once into train and eval groups, so no campaign or website appears on
both sides. The shortcut audit checks that surface traits alone (https, query, trailing slash)
cannot separate the classes: ROC-AUC 0.675, inside the 0.5 to 0.7 bound.

**What was the "collection artifact"?** At first, benign pages were mostly home pages without
subdomains while phishing had paths and subdomains, so a model could cheat. We restricted both
classes to URLs with a path and looked up each website's subdomains too.

## Speaker B: model, monitor, results

**Which classifier, and why?** Logistic regression on character 3-to-5-gram and token TF-IDF plus
29 engineered features (length, entropy, digits, shared hosting and so on). It is fast, strong on
URL text and interpretable; a gradient-boosted tree model (HistGradientBoosting) is the check.

**What is "recall at a fixed 1% FPR threshold"?** The threshold is set once on validation data so
that 1% of benign URLs are flagged; recall is the share of phishing flagged at that same
threshold every later week. Holding it fixed is what reveals decay.

**How does the label-free detector (LF) work?** Each week it compares the risky slice (high model
score) and the novel slice (far from the training URLs' centroids) with the training weeks and with
the last 5 weeks. Signals: character n-gram distribution shift (Jensen-Shannon), share of URLs no
learned rule explains, novelty, slice size, and model-weighted feature drift (PSI). Each becomes a
z-score against calm reference weeks; their mean, maxed over slices and references, feeds a CUSUM.

**What is CUSUM?** A running sum C = max(0, C + z - k): small shifts that persist add up, noise
cancels out. An alarm fires when C passes a threshold h, then C resets.

**How is "same false-alarm rate" enforced?** Each detector's h is the smallest value giving at most
1 alarm per 26 weeks on 10 drift-free "stationary" runs (synthetic weeks drawn with no time order),
checked on 10 other seeds. Baselines get the same treatment.

**What are the baselines?** B1 share of uncertain scores, B2 change in mean score, B3 mean PSI of
the top 10 features, and single signals S1 (n-gram shift), S2 (unexplained share), S3 (novelty),
each on the whole stream.

**How were attacks planted?** K-means on URL text finds attack families. A family is removed from
training and injected into a stationary stream at 5 to 40% of weekly phishing, as a step or a
ramp, 3 seeds each: 240 runs per detector. Score: weeks from onset to first alarm, missed runs
counted as the horizon plus one (censored delay).

**How do you know a difference is real?** Paired differences per run, 95% confidence intervals by
resampling whole families (so related runs are not counted as independent), and Holm correction
across the six baseline comparisons.

**Why did LF lose to B2 and B3?** Not proven. Our best guess: LF watches small slices, which keeps
it quiet on calm weeks but slows it when a new family arrives in the bulk of traffic; B2 and B3
watch the whole stream.

**Why is S2 excluded?** At 1:100, rules like "no subdomain means benign" are 99% right from the
class ratio alone, pass the rule filter and explain every URL, so S2 is always 0. It can never
alarm, so beating it means nothing.

**Why do most detectors alarm on real traffic?** The real stream drifts steadily (normal websites
change between snapshots, phishing moves platforms), so once drift persists the CUSUM keeps
firing. Drift alarms say the data moved, not that the model failed.

## Speaker C: explanation, demo, takeaways

**What is a theme?** At an alarm, frequent-pattern mining on URL items (TLD, host and path tokens,
length and entropy bins, shared hosting) finds itemsets that grew since training. A statistical
test with false-discovery-rate control keeps the real ones, and similar ones are merged.

**What does "recovered" mean?** A theme contains one of the planted family's top 3 signature items
and at least half of the theme's URLs are from the planted family.

**What is the canary (H3)?** About 50 labeled URLs a week, sampled by score band, give a direct
recall estimate; its own CUSUM was combined with LF ("FUSED"). It did not alarm earlier on slow
drift (15 pairs, confidence interval spans zero).

**What does targeted labeling (H4) test?** After an alarm, buy 200 labels chosen by uncertainty,
novelty, theme match or a mix, versus random, retrain, and measure how much of the gap to an oracle
retrain is recovered. [Fill in from `reports/action.md` after the final run.]

**Is this deployable?** The monitor is cheap (weekly aggregates, no labels) and the demo runs
offline. A real deployment would add the simple checks (B2, B3), keep themes for explanation, and
confirm alarms with a small labeled sample.
