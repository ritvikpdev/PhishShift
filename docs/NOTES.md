# PhishShift notes: what we did, why, and how

Plain-language notes for every build step. Each step has: **What** we did, **Why**, **How**, a few
**Terms** explained, and one **Key note** to remember. Updated after every step.

> **Results are provisional.** Until the full set of normal (benign) web addresses finishes
> downloading, every number below comes from a small stand-in sample. Provisional numbers show
> that the pipeline works; they are not findings. The final numbers come from one rerun at the end.

## The project in one paragraph

Companies stop phishing links with a filter that learned from past examples. Attackers keep
changing tricks, so a filter trained once slowly misses more, and nobody notices until damage is
done. PhishShift is a watchdog for such a filter. Every week it looks at the links passing through,
**without anyone labeling them**, and asks: is the filter going stale, what changed, and which few
links should a person check to fix it? We test four claims:

- **H1:** a filter trained once gets worse over time.
- **H2 (the headline):** our label-free detector (**LF**) notices a new attack sooner than standard
  detectors, when all of them are allowed the same number of false alarms.
- **H3:** a small weekly sample of labeled links (a "canary") helps on slow changes.
- **H4:** the watchdog's explanations are right, and choosing smart links to label beats random ones.

We test in realistic traffic: **1 phishing link per 100 normal ones**.

---

## Step 0: Set up the project

**What.** We created the project's folders, one settings file (`config.yaml`), a list of software
versions, shortcut commands (`make test`, `make lint`, ...), and the basic tools every later step
uses: reading settings, logging messages, recording downloads, downloading safely from the web, and
reading git history.

**Why.** Results must be reproducible: anyone should get the same numbers from the same data. Every
tunable number lives in one settings file, so nothing is hidden in the code. Safety comes first:
the project handles real phishing links, and must never visit one by accident.

**How.** The download tool has an **allowlist**: it refuses to contact any website that is not on a
short list (Common Crawl, Tranco, HuggingFace, UCI), even if a download is redirected. Every
downloaded file is recorded with a fingerprint, so we can prove later that it never changed. Data
files are never committed to git. *Decision:* we use Python 3.15 (the only version installed) instead
of the planned 3.11; every needed library supports it.

> **Terms.** *Settings file*: one place holding every number the project uses (e.g. the 1:100
> ratio). *Allowlist*: the only websites the code may contact. *Fingerprint (sha256)*: a code computed
> from a file's contents; if one byte changes, the code changes. *Test*: a small automatic check that
> a piece of code does what it should.

**Key note:** the code cannot contact a phishing website. It is blocked in code, not by promise.

---

## Step 1: Collect the data and check it

**What.** We downloaded all raw data: the history of two public phishing feeds (OpenPhish and
Phishing.Database), Common Crawl's index of normal web pages, the Tranco list of popular websites,
and two ready-made datasets (HuggingFace and UCI). Then we checked the facts the plan relied on and
tested whether collecting normal web addresses was practical.

**Why.** We need phishing links *with dates* (to see change over time) and normal links from the
same period. Before building on any of it, we check that the data says what we assumed.

**How.** The phishing feeds are stored in git, so their history gives us snapshots over time. For
normal links we never visit websites: Common Crawl (a free archive that photographs the web about
once a month) publishes an index of the pages it saved, and we read only that index. A test on 200
websites over 2 monthly crawls showed it works, but at Common Crawl's speed the full plan would
take about 650 hours.

Decisions made here:
- **OpenPhish changed how often it publishes** on 2025-06-03: about every minute before, every
  12 hours after. Short-lived phishing links were caught before and missed after, which would look
  like an attack change. *Decision:* keep only the snapshots at 00:00 and 12:00 for the whole period.
- **Common Crawl is slow** (it throttles requests). *Decision:* a fixed set of 2,900 websites, up to
  50 pages each, and later crawls only check websites that had pages before; then (for the 3-day
  deadline) 9 crawls spread across the two years, fetched ends-first so any partial download still
  covers the whole period.

> **Terms.** *Crawl*: one monthly snapshot of the web by Common Crawl. *Index*: the catalogue of
> what a crawl saved. *Throttling*: a server answering "slow down" (HTTP 503). *Tranco*: a research
> list of the most popular websites.

**Key note:** the normal-link download is the slowest part of the project; it runs in the
background for about two days, and the final results wait for it.

---

## Step 2: A tiny end-to-end run (the "walking skeleton")

**What.** We built the smallest possible version of every stage and ran them all together on the
first 16 weeks: clean the links, store them, build weekly traffic, train a filter, compute a drift
signal, raise alarms, find new patterns, and retrain with 200 labeled links.

**Why.** It is much cheaper to find plumbing problems (a column with the wrong name, a step that
cannot read the previous one's output) on a toy run than at the end. It also fixed the "shape" of
every part, so later steps only make the insides better.

**How.** Each week had 11 phishing and 1,100 normal links (still 1:100). The filter trained on 4
weeks; 4 weeks set the normal level; 8 weeks were watched. Example of what it showed: 200 randomly
chosen links contained exactly 1 phishing link, which is what 1:100 traffic predicts and why
choosing links smartly matters (H4). *Decision:* the skeleton reuses the step 1 sample, so it never
downloads anything.

> **Terms.** *Pipeline*: the chain of stages from raw data to results. *Integration test*: a test
> that runs the whole chain, not one piece.

**Key note:** `make skeleton` must keep working; it is the check that the whole chain still runs.

---

## Step 3: When each phishing link appeared, and which links belong together

**What.** For every phishing link we found when it was first and last seen. Then we grouped
near-copies of the same attack into **campaigns** and placed each campaign in the week it first
appeared.

**Why.** If a filter trains on one link of an attack and is tested on its near-twin, it looks
smarter than it is (**leakage**). Grouping campaigns keeps a whole attack on one side. We also need
dates to measure change.

**How.** Near-copies were found by comparing short chunks of letters between links (for example,
`login-secure1.xyz/acct` and `login-secure2.xyz/acct` share most chunks), using a fast method
(MinHash) that estimates overlap without comparing every pair. Results: 375,476 distinct phishing
links in 343,272 campaigns; the biggest campaign holds only 0.09% of links, so no runaway merging.
We also found that OpenPhish's snapshot size dropped from 500 to 300 links on 2025-04-22, with a
two-week outage around then. The second feed (Phishing.Database) has 42 usable weeks; four weeks
holding huge backlog dumps (up to 522,000 links) were excluded.

> **Terms.** *Campaign*: a group of near-identical phishing links from one attack. *Leakage*: when
> test data secretly overlaps training data, making results look too good. *MinHash*: a fast way to
> estimate how similar two texts are.

**Key note:** because we keep only two snapshots a day, phishing links that live less than about
12 hours are under-represented, equally across the whole period.

---

## Step 4: The normal-link pool and the labels of the ready-made datasets

**What.** We summarised the pool of normal links and checked what the labels mean in the two
ready-made datasets (which number means phishing).

**Why.** Getting a label backwards would silently flip every result that uses those datasets.

**How.** The documentation could not settle it: the UCI page states both conventions, and the
HuggingFace page says nothing. So we let the data decide: the label whose links sit on websites
already known to host phishing (from OpenPhish) is the phishing label. Result: HuggingFace uses
1 = phishing; UCI uses 0 = phishing. Both are stored as 1 = phishing. A first check based on
website popularity pointed the wrong way for UCI, because a lot of phishing is hosted on popular
platforms (Google Sites, Firebase, Weebly).

> **Terms.** *Label*: the answer attached to each link (phishing or normal). *Reuse factor*: how
> many times on average each normal link is reused across weeks (we keep it at 3 or less).

**Key note:** these two datasets are used only for side checks, never for the main results.

---

## Step 5: Storing everything, building weekly traffic, and checking for shortcuts

**What.** We put all links into one database, built weekly "traffic" in two flavours, and ran a
**shortcut audit**.

**Why.** The two flavours answer different questions. The **real timeline** shows real change over
two years (for H1). The **no-change background** shuffles whole campaigns into made-up weeks, so
nothing changes over time; any alarm on it is a false alarm, which lets us measure false alarms
fairly and plant attacks at a known moment (for H2). The audit checks whether the two classes can be
told apart by trivial features of how we collected them rather than by what they are.

**How.** Normal websites are split once into a training group and a test group, so the filter is
never tested on a website it trained on. The audit trains a model on four trivial features (https,
bare-domain link, trailing slash, has a query). It scored 0.795 (0.5 means a coin flip), far too high:
bare-domain links like `evil-login.xyz/` were 43% of phishing but 0.2% of normal links, because our
normal-link collection preferred pages with a path. *Decision:* keep only links with a path or a
query, in both classes. The audit then scored 0.642, within the allowed range; 54% of phishing links
remain, at least 298 every week.

> **Terms.** *Database (warehouse)*: one store of all links with their facts. *No-change
> (stationary) background*: traffic made to have no change over time. *Shortcut*: a cheap clue that
> separates the classes because of how the data was collected. *ROC-AUC*: a 0-to-1 score of how well
> something separates two groups; 0.5 is guessing.

**Key note:** results cover links with a path; bare-domain phishing is out of scope.

---

## Step 6: Training the filter and measuring how it decays (H1)

**What.** We trained a phishing filter once on the first 8 weeks and measured, for every later
week, what share of phishing it still catches.

**Why.** This is H1: if a filter does not get worse over time, there is nothing for a watchdog to
watch.

**How.** The filter (logistic regression) reads 29 features of each link (length, digits, dots,
how random it looks, and so on) and the link's text in chunks. A second model type (gradient
boosting) is a cross-check. The filter's cut-off is set so it flags 1% of normal links on held-out
data, then kept fixed. Uncertainty ranges come from resampling whole campaigns. *Provisional
result:* the filter catches 0.088 less phishing in the last 13 weeks than at the start (range
0.045 to 0.129). But the stand-in data is too small: on normal websites it never saw, the filter
flags about 21% of them instead of 1%, so this number is not a finding yet.

> **Terms.** *Recall*: share of phishing links the filter catches. *False positive rate*: share of
> normal links it wrongly flags. *Threshold*: the score above which a link is flagged.
> *Confidence interval (CI)*: the range the true value probably lies in.

**Key note:** check the false positive rate on the real data at the final run before trusting H1.

---

## Step 7: Simple patterns and attack families

**What.** We found simple rules (for example, "a link with one subdomain is phishing") and grouped
phishing links into **attack families** by how they look.

**Why.** Rules feed one of the drift signals (links matching no known rule are suspicious).
Families are what we plant into the no-change traffic later, to test whether detectors notice a
new attack (H2).

**How.** Rules are mined with "support" measured within each class; at 1:100, a phishing rule could
never reach a high share of *all* links. Families come from k-means clustering of the link text; one
"family" turned out to be a catch-all holding 47% of phishing, so it is excluded, and 10 families
(2,700 to 15,000 links each) were picked. The top rules exposed another collection shortcut: normal
links almost never had a subdomain (0.1% against 60.4% of phishing), because the index lookup only
matched each website's exact name. *Decision:* collect normal links from subdomains too
(`blog.example.com`, `docs.example.com`); this costs about 10% more downloading, and the download was
restarted.

> **Terms.** *Rule*: "if a link has X, it is usually phishing (or normal)". *Support*: how often a
> pattern occurs. *Cluster / family*: a group of similar-looking phishing links.

**Key note:** the shortcut audit now also checks subdomains; on the stand-in data it reads 0.851,
because the stand-in sample was collected before the subdomain fix. It must pass on the real data.

---

## Step 8: Weekly drift signals

**What.** Every week we measure how different the week's unlabeled traffic is from normal, with
several **signals**, each looking at a different kind of change.

**Why.** The whole point is to notice a stale filter without waiting for labels.

**How.** The signals: S1, have the letter patterns shifted; S2, what share of links matches no known
rule; S3, how new-looking the links are; S4, how big the "suspicious" groups are; D1, have the
features the filter relies on most shifted; E1, the filter's own estimate of how much it catches;
plus the standard baselines B1 to B3. They are computed on three groups of links (the highest-scored
5%, the newest-looking 2%, and everything) and against two references (the training weeks, and the
last 5 weeks). To keep this fast, each link's inputs are computed once and reused. Signals are only
ever given the link text and the week, never the answer; tests check this.

> **Terms.** *Signal*: one weekly number describing the traffic. *Slice*: a subgroup of links
> (risky, novel, whole). *Anchor*: the traffic during the training weeks. *Reference*: what a
> signal compares against.

**Key note:** signals never see labels; that is what makes LF "label-free".

---

## Step 9: Turning signals into alarms, fairly

**What.** We turned signals into alarms and tuned every detector so it raises at most **1 false
alarm per 26 weeks** on traffic where nothing changes.

**Why.** Comparing detectors is only fair at the same false-alarm rate: any detector can look fast
if it is allowed to cry wolf.

**How.** Each signal is turned into a "how unusual is this week" score against the 12 reference
weeks. A **CUSUM** adds up small unusual weeks until the total passes a threshold. Thresholds are
tuned on 10 no-change runs and checked on 10 others. On the real timeline we count real-drift alarms
and test whether a signal moves before the filter's catch-rate drops (lead time). *Provisional
results:* LF raised 14 alarms on the real timeline; baseline B1 tracks the catch-rate drop closely.
LF's check on the second set of no-change runs gave 1.8 false alarms per 26 weeks instead of 1,
because 10 runs are few.

> **Terms.** *z-score*: how many "normal wobbles" a value is away from normal. *CUSUM*: a running
> sum that alarms when small unusual changes keep piling up. *Null run*: a no-change run. *Lead
> time*: how early a signal moves before the problem shows.

**Key note:** consider more no-change runs at the final run if LF's false-alarm check stays above 1.

---

## Step 10: Planting attacks to test the headline claim (H2)

**What.** We planted a known attack family into no-change traffic and recorded which detector
noticed first. This is the headline test.

**Why.** On real data we never know exactly when an attack started; with a planted attack we do,
so we can measure delay precisely.

**How.** For each of the 10 families: remove it from training (so it is truly new to the filter),
then from week 5 of watching replace 5%, 10%, 20% or 40% of weekly phishing with that family, either
all at once ("step") or growing over 8 weeks ("ramp"). With 3 random repeats that is 240 runs. Each
detector's delay is counted, and a miss counts as the longest delay plus one week. LF is compared
with each baseline, with a correction for making several comparisons. A bug found here: rebuilding
the database erased the family labels, which would also have left the planted family in the
background. Fixed, with a guard. A speed-up cut this step from 12 to 5.5 minutes with identical
results. *Provisional result:* **H2 not supported**. LF beats 4 of 6 baselines clearly (2.0 to 2.6
weeks faster), but baseline B3 is slightly better and S3 is level.

> **Terms.** *Injection*: planting a known change. *Censored delay*: the delay, with a miss counted
> as horizon + 1 weeks. *Holm correction*: a stricter test used when making several comparisons.

**Key note:** do not change LF because of the provisional H2 result; the test was fixed in advance.

---

## Step 11: A small labeled sample, the combined alarm, and harder tests (H3)

**What.** We added a **canary**: every week, 100 links are labeled. We also added **FUSED**, an
alarm that fires when either LF or the canary fires, and ran harder tests (a slow 16-week change,
two families at once, and a change in normal traffic only).

**Why.** H3 asks whether a few labels help where LF alone is weak, especially on slow changes.

**How.** Half the canary is spread across all score levels (to estimate how much the filter
catches); the other half comes from the "blind spot": new-looking links the filter lets through.
FUSED gives LF and the canary half the false-alarm allowance each, so it is held to the same limit
as everyone else. *Provisional result:* **H3 not supported**. FUSED is not faster than LF on slow
change, and it is slightly over its false-alarm allowance. *Finding:* the canary's estimate of
how much the filter catches is right on average, but its uncertainty range is far too narrow: it
contains the truth in only 6% of test runs at 1:100 (15% at 1:5). With only 50 labels, the missed
phishing links are almost never in the sample. It is kept for monitoring only.

> **Terms.** *Canary*: a small sample of labeled links used as an early warning. *Blind spot*:
> links that look new but the filter passes. *FUSED*: an alarm from LF or the canary.

**Key note:** at 1:100, 50 labels a week cannot measure the catch rate; even 2,000 are not enough.

---

## Step 12: Explaining an alarm in plain patterns (H4, part 1)

**What.** When LF raises an alarm, the watchdog now says *what changed*, as short plain patterns
such as "many new links ending in `.dev`, on a shared hosting platform, with one subdomain".

**Why.** An alarm alone is not useful: a person needs to know what to look at. H4 asks whether these
explanations actually point at the real change.

**How.** At the alarm, we take the suspicious links of the last 4 weeks (the highest-scored and the
newest-looking ones) and look for combinations of simple features (ending, words in the address,
length, number of subdomains, ...) that became at least 5 times more common than in the training
weeks. A statistics check keeps only patterns unlikely to be chance, and overlapping patterns are
merged into **themes**. To test it, we use the planted attacks of step 10: a theme "recovers" the
attack if it contains one of the attack's most typical features and at least half of the links it
describes are the planted ones. For speed, this runs inside step 10, while the planted traffic is
still in memory. *Provisional result:* themes recover the planted attack in 53% of runs (target 80%;
not met), 71% when LF actually alarmed, and more often for bigger attacks (73% at 40%).
*Finding:* the "most typical features" are chosen by how much they grew, which favours rare
country endings; so a theme can isolate the attack perfectly and still not count. One attack of
fake "roblox" links was isolated with 100% precision but its typical features were `.ml`, `.ge`,
`.py`. We record this; we do not change the rule after seeing results.

> **Terms.** *Emerging pattern*: a feature combination that became much more common. *Theme*:
> merged overlapping patterns describing one change. *Precision*: share of a theme's links that are
> really the planted ones. *Signature*: an attack's most typical features.

**Key note:** example links for each theme are kept only in `data/` (defanged), never in reports.

---

## Step 13: Choosing what to label, and when to retrain (H4, part 2)

**What.** After an alarm, the watchdog picks a small number of links (200) for a person to check,
and the filter is retrained with those answers. We compare five ways of picking: at random, the
links the filter is least sure about ("uncertainty"), the newest-looking links ("novelty"), links
matching the alarm's themes ("pattern"), and a mix. We also compare four retraining schedules:
never, every week, every 4 weeks, and only after an alarm.

**Why.** Labels cost people's time. H4 says smart picking should fix the filter faster than random
picking for the same number of labels.

**How.** We plant an attack (40% of the week's phishing from one family), pick 200 links two weeks
after it starts, and the answers arrive a week later. The filter is retrained on the last 8 weeks
whose labels have arrived (labels come 4 weeks late), plus the weekly sample of step 11, plus the
200 new answers; links that match the alarm's theme count double. We then measure how much of the
lost recall comes back, compared with an "everything labeled" best case. We also test fewer or
more labels (100, 500), a careless checker who gets 1 in 10 answers wrong, and labels arriving 2
or 6 weeks late. The same is done at each real alarm on the real timeline.

*Provisional result:* the test could not answer the question on the stand-in data. In 90% of runs
the best case was not better than doing nothing, so "how much came back" is undefined. Two
reasons: the filter already caught 94% of the planted attack, and every retrain ends up stricter
(it catches fewer phishing links at its own threshold). The schedules agree: never retraining keeps
recall at 0.90 (with 21% false alarms), retraining weekly gives 0.75. We cannot yet say what the
retrained filters' false-alarm rate is: the stand-in data has only 66 normal websites for testing,
and the weekly sample and the bought labels soon cover nearly all of them, so almost no unseen
normal links are left to test on. We also report recall at a fixed 1% false-alarm rate next to the
design's measure (your decision); for the same reason it can only be computed on the full data,
which has about 1,400 test websites. One clear pattern: a careless checker hurts the smart strategies
much more than random picking (recall 0.61 for novelty vs 0.87 for random), because the smart
strategies pick many normal-looking-but-new links, and wrong answers on those mislead the filter.

> **Terms.** *Budget*: number of links a person checks. *Strategy*: how they are picked. *Oracle*
> (best case): every link of that week labeled. *Recall recovered*: share of the gap between doing
> nothing and the best case that a strategy closes. *Label delay*: weeks before an answer arrives.

**Decisions.** Retraining schedules buy 200 random labels at each retrain. "Retrain after an alarm"
uses the alarms of step 9 (we do not re-run the detector after each retrain). We record the
undefined result instead of changing the rule after seeing it.

**Key note:** with recall alone, a filter that raises many false alarms looks better than one that
does not; compare strategies at the same false-alarm rate, and check how many normal links that
rate rests on.

---

## Step 14: Checking the results hold up, on other settings and another feed

**What.** Three kinds of checks, then one table with every hypothesis:
1. **Confirm runs:** the headline test (H2) again, but in other settings: a busier stream with more
   phishing (1 in 6 instead of 1 in 101), a different kind of model (gradient-boosted trees instead
   of logistic regression), and the real timeline instead of the shuffled background.
2. **Replication:** H1 (does the filter decay?) and the lead-time test (does the watchdog's signal
   move before recall drops?) on a second, independent phishing feed, Phishing.Database.
3. **Sensitivity:** H1 again with normal links from the ready-made datasets (HuggingFace, UCI)
   instead of Common Crawl.

**Why.** A result that appears only in one setting may be luck or a quirk of that setting. If it
shows up again with another model, mix and feed, it is more believable.

**How.** Each confirm run plants 5 attack families, in steps and in slow ramps, 3 times each, and
compares LF with the best ordinary detector from step 10 (B3, a model-aware feature drift check).
Every detector again gets the same false-alarm budget, calibrated on that setting's own quiet runs.
In the real timeline, the planted family is first removed from the real traffic. For the
replication, we take 100 links a week from Phishing.Database's 41 usable weeks and train a fresh
filter on its first 8 weeks.

*Provisional results:* LF was not faster than B3 in any confirm run (dev mode +1.0 weeks, CI just
below 0; trees: B3 faster by 1.4 weeks; real timeline +0.6 weeks, wide CI), matching step 10, where
B3 was the one baseline LF did not beat. On Phishing.Database the filter's recall fell by 0.05,
but the interval includes 0, so H1 does not replicate there yet; the simple baselines B1 to B3 moved
together with the recall drop (in the same week), while LF did not. With HuggingFace normal links,
H1 shows no decay (0.007). UCI could not be used at all: every one of its normal links is a bare
website address with no page, which our scope excludes.

> **Terms.** *Confirm run*: the headline test repeated in another setting. *Replication*: the same
> test on independent data. *Sensitivity*: the same test with one ingredient swapped. *Hypothesis
> report*: one table with each hypothesis, its number, interval and verdict.

**Decisions.** Settings with their own null runs get their own thresholds; the real-timeline run
uses the thresholds of step 9 (on which LF's quiet-run false-alarm rate is 1.8 per 26 weeks, above
the limit of 1; to re-check on the full data). UCI is reported as skipped, not forced in.

**Key note:** on the stand-in data, B3 is the detector to beat; the final rerun decides whether that
holds.

---

## Step 16: Freezing the figures and building the demo

**What.** The final pictures of the project, a record of exactly where each one came from, and a
small app that shows the results to anyone, without the data.

**Why.** A figure is only trustworthy if you can tell which results it was drawn from. And people
reviewing the project should be able to click through the findings without downloading gigabytes
of phishing links (which we never share).

**How.** Three new figures join the two from earlier steps: the real timeline (the filter's recall
week by week, with the watchdog's alarm score and its alarms underneath), how much sooner LF alarms
than each ordinary detector (with uncertainty bars), and the four retraining schedules. A
**manifest** file lists every figure with a fingerprint (a checksum) of the figure and of each result
file it was drawn from, plus the code version; if any result changes, its fingerprint no longer
matches. The **demo** is a small folder of tables and pictures (700 KB, no web addresses at all) and
a Streamlit app with five tabs: overview of the hypotheses, the real timeline, planted attacks,
explanations, and labeling. It works offline. Run it with `make demo`.

*Provisional:* everything is marked PROVISIONAL (in figure titles, a banner in the app, and
`frozen: false` in the manifest) until the final rerun on the full data; then `make freeze` redraws
and freezes it.

> **Terms.** *Manifest*: a list of files with their fingerprints. *Checksum (sha256)*: a fingerprint
> that changes if even one byte of a file changes. *Demo bundle*: the small folder the app reads.

*Review fixes (same day):* the demo now shows the filter's real false-alarm rate on unseen
websites next to its recall (about 21%, not the 1% it was set for), hides false-alarm rates that
rest on only a handful of normal links, puts each verdict's caveat on the overview card (for
example, H1 holds in the main run but not on the second feed), explains the detector names, says in
words why a planted-attack theme did or did not count, and, for each real alarm, lists the themes
found that week, so the demo now also explains real alarms, not only planted ones.

**Key note:** the demo never contains web addresses, only counts, rates and pattern words, so it is
safe to share.

---

## Side task: splitting the download over three computers

**What.** The remaining Common Crawl download is split into three parts, each run by a different
person on a different internet connection: this Mac (part 1) and two helpers (parts 2 and 3).

**Why.** Common Crawl slows down each internet connection separately. One connection would need
until about midday on Dec 2; three connections can finish in roughly half a day after the first
crawl is done.

**How.** The 9 planned crawls are dealt out by date, so every part covers the whole two years and no
part is stuck with one period. This Mac first finishes crawl 1 (October 2024), which tells everyone
which websites have pages worth looking up; the helpers start from that small file. Each person runs
one command (`make fetch-part PART=2`), and finished files (a few MB each) come back through a
private shared folder. The split gives exactly the same data as one computer doing everything,
because later crawls only ever look up websites found in crawl 1. A plain-language guide for the
helpers is in `docs/DOWNLOAD_HELPERS.md`.

> **Terms.** *Part*: one person's share of the crawls. *Starter file*: crawl 1's finished file,
> which the other parts need before they begin.

**Key note:** helpers must be on a different internet connection than this Mac, or there is no
speed-up.

---

## Coming next

- **Step 15** (optional extra data from domain registries) is switched off. **Step 17:** a clean
  full rerun from the raw data, checking every test and output.
- **Final run:** once the 9 planned crawls are in, switch to the real normal-link data and rerun
  steps 4 to 14 (about 2 to 3.5 hours; step 13 trains on far more normal links then), then
  report final numbers.
