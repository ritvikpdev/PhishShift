# PhishShift Design

Self-contained design for a new repository. Read with `CLAUDE.md`. Section 10 lists what changed from
the earlier draft and why.

## Progress

- [x] 0 Scaffold
- [x] 1 Acquire and verify sources
- [x] 2 Walking skeleton: 16 weeks end to end
- [x] 3 Full phishing timelines and campaigns
- [x] 4 Full benign domain panel and static-set label checks
- [x] 5 Warehouse, both backgrounds and modes, shortcut audit
- [x] 6 Features, models, calibration, decay curve (H1)
- [x] 7 Rules and attack families
- [x] 8 All signals on slices and references
- [x] 9 Null, threshold calibration, tiers, real drift, lead time
- [x] 10 Core injection grid (headline, H2)
- [x] 11 Canary and FUSED tier, stress grid (H3)
- [x] 12 Explanation (H4 part 1)
- [x] 13 Action: labeling budget, policies (H4 part 2)
- [x] 14 Confirmation, replication, sensitivity
- [ ] 15 Optional registry enrichment
- [x] 16 Results freeze and demo
- [ ] 17 Reproducibility pass

## Build log

`YYYY-MM-DD step N: what was done; open issues.`

- 2026-11-30 step 0: tree, config.yaml (mirrors section 6, sync-tested), Makefile, pinned requirements on
  Python 3.15 (only interpreter installed; user approved), config/log/datalog/net/gitrepo/runtime + 34
  tests (1.8 s). Signature change: `net.get` adds `backoff_base`, `allowed_hosts`, `max_redirects`
  (host allowlist enforces the no-phishing-host rule). Added `src/runtime.py`, `paths.runtime`,
  `network.max_redirects`, `network.allowed_hosts`. Open: none.
- 2026-11-30 step 1: all sources acquired and logged; `reports/verification_report.md`. New:
  `src/benign.py`, `net.fetch`/`download_file`, adaptive per-host slowdown (Common Crawl throttles
  with 503s), `gitrepo.path_history`; data_log keyed by path under data/raw. 26 crawls (2026-47 now
  published). Open: (1) full benign pool = 260,000 index requests, about 650 h at the measured
  throttled rate: decide panel/crawl strategy before step 4; (2) OpenPhish cadence changes on
  2025-06-03 from about 1 min to 12 h: decide snapshot harmonisation in step 3; (3) chronological
  training benign ratio reaches 1:38.8, not 1:100 (design allows; prior correction applies).
- 2026-11-30 decisions (user-approved): OpenPhish harmonised to the snapshots nearest 00:00 and 12:00
  UTC; benign panel 2,900 domains, 50 URLs per domain, later crawls query only domains found earlier
  (about 50,000 requests); benign fetch starts in the background before step 4.
- 2026-11-30 step 2: `make skeleton` (3.6 s; `reports/skeleton/`). Every module in section 5 exists
  with its documented signature (tests/test_contract.py parses section 5); skeleton-path bodies are
  real, others raise NotImplementedError naming their step. Real run: 224 harmonised snapshots (none
  empty), 82,799 phishing URLs in 16 weeks, 3,780 benign (step 1 sample), 1:100 at 11 phishing a week,
  4 train / 4 reference / 8 monitored weeks; S1 and B1 CUSUM: no alarms; 0 emerging patterns; random
  200-label retrain labeled 1 phishing URL, recovery undefined (oracle gap < 0.02). Signature changes:
  build_stream and build_stationary_run take cfg, emerging_patterns takes max_len, engineered takes
  keywords, allocate's parameter is bucket_sizes. Added tldextract (offline suffix list). 233 tests
  in 5 s. Open: engineered has 22 of 29 features (entropies, digit run, token stats, shared host come
  in step 6); the skeleton's fixed-threshold FPR is about 6.5% because its validation set holds only
  about 300 benign URLs.
- 2026-11-30 step 3: `make timelines` (21 s; peak 6.6 GB, from Phishing.Database's 15 M lines;
  `reports/phishing_timelines.md`). OpenPhish: 12,170 commits thinned to 1,478 snapshots; 21 empty
  slots, all in 2025-W17/W18 (an outage around the cap change); cap 500 -> 300 on 2025-04-22;
  375,476 URLs in the window. MinHash + LSH (8 bands x 16 rows, pairs verified at Jaccard >= 0.85):
  343,272 campaigns, largest 0.09% of URLs (limit 1%); locking moved 19,382 URLs; no campaign spans
  two weeks. URLs per week: min 617, median 3,198; realistic (200) and chronological (100) never
  short; dev (1,500) short only in 2025-W17/W18, which affects only dev chronological runs (outside
  the sprint scope). Phishing.Database: link-file contents backfilled (sparse paths only, 110 MB);
  1,651,514 URLs; 42 usable weeks; 4 backlog-dump weeks excluded. Open: Phishing.Database campaigns
  are built with the replication (step 14).
- 2026-11-30 step 4: `make benign` (12 s; `reports/benign_pool.md`). Pool tables per crawl, bucket and
  group, and projected reuse per mode and background, from `benign.source` with provenance: currently
  provisional (step 1 sample, reuse far above the cap); the script stops if a final pool exceeds
  `max_reuse`. Static sets: label meaning decided by overlap with known OpenPhish phishing domains
  (shared-hosting platforms excluded), because Tranco popularity alone pointed the wrong way for UCI
  (its phishing sits on popular platforms). HuggingFace: 1 = phishing (9.8% vs 0.5% on known phishing
  domains); its URLs have no scheme, so http:// is added and `is_https` is meaningless there. UCI:
  0 = phishing (25.1% vs 0.1%), matching the UCI page's current text (its edit history says the
  opposite). Both stored as 1 = phishing in data/interim/static/. Open: rerun when the planned crawls
  are in (`benign.source: panel`).
- 2026-11-30 step 5: `make warehouse` (5 s; `reports/warehouse_streams.md`; DuckDB in
  data/processed/phishshift.duckdb; streams in data/processed/streams/, partitioned by week).
  `build_stationary_run` and the run-level `build_chronological_run` (benign drawn without
  replacement across weeks, then cycled) are built; every chronological week builds for both modes
  and views, and one stationary run per mode. No campaign and no benign domain is shared between
  training and evaluation rows in any run. Shortcut audit failed first (ROC-AUC 0.795: root-only
  URLs were 0.2% of benign, 43% of phishing, an artifact of the benign selection); user decided
  option A: both classes restricted to URLs with a path or query (`scope.path_bearing_only`), audit
  0.642, within [0.50, 0.70]; 201,845 phishing URLs remain. Reuse and ratios are provisional (step 1
  benign sample only). Open: measured reuse and ratios on the panel at the final rerun.
- 2026-11-30 step 6: `make models` (51 s; `reports/decay.md`, `reports/figures/decay_curve.png`,
  data/processed/results/weekly_metrics.parquet). All 29 engineered features; FeaturePipe (logreg:
  scaled engineered + TF-IDF; hgb: engineered + 100-component SVD); isotonic calibration with prior
  correction; `src/decay.py` (weekly recall with campaign-block CIs, H1 statistic over the last 13
  weeks). Provisional run: realistic logreg H1 = 0.088 [0.045, 0.129]. Not a finding: with the step 1
  benign sample (about 40 training domains) the fixed threshold gives about 21% FPR on unseen benign
  domains instead of 1%, and hgb is badly calibrated (threshold near 1.0, validation recall 0.48).
  Open: both must be re-read on the panel at the final rerun.
- 2026-11-30 step 7: `make families` (292 s; `reports/rules_families.md`). Focused rules with
  class-conditional support: 4,423 candidates, strong rules 1,295 phishing / 220 benign. Families
  per 4-week block: 27 blocks, k mostly 15, silhouette median 0.080 (URL text clusters weakly),
  median 3 links per step. Global k-means (k = 15): one catch-all cluster holds 47% of phishing, so
  `inject.max_family_share` (20%) excludes it; picked families 1, 2, 3, 4, 5, 7, 9, 10, 11, 12
  (2,735 to 14,915 URLs); bootstrap ARI 0.545; family ids written to dim_campaign. Finding: the top
  rules split the classes on SUBDOMAINS (canonical benign URLs with a subdomain 0.1%, phishing
  60.4%), because the index lookup matched each panel domain's exact host only. User decided option
  A: collect benign URLs from subdomains too (next commit). Open: rules rerun on the new pool.
- 2026-11-30 step 8: `make signals` (85 s; `reports/signals.md`;
  data/processed/results/radar_signals.parquet). Radar rebuilt as per-row caches (score, calibrated
  p, novelty, rule-orphan flag, D1/B3 features, n-grams, TF-IDF) plus cheap weekly aggregation, and
  `UrlCache` (per-URL inputs reused across runs). S3 against the recent reference uses one k-means
  update from the anchor centroids instead of a refit per week (a refit made the step take over
  10 minutes and would not scale to the injection grid). Signal table: every week after the anchor,
  3 slices x 2 references, chronological (99 weeks) and stationary (38 weeks); stationary reference
  and monitored medians agree. Tests prove no label access and that the reference is fitted on the
  anchor only. Make targets now depend on their own modules, not all of src/. Open: S2 is 0 on the
  provisional chronological data (rules such as SUBDOMAINS=0 -> benign cover every URL before the
  subdomain fix); re-read on the panel.
- 2026-11-30 step 9: `make detection` (156 s; `reports/detection.md`; thresholds, real-drift alarms
  and lead time in data/processed/results/). `src/experiment.py` (train once per base seed, fit the
  reference, signal tables via UrlCache). Thresholds for (realistic, logreg) calibrated on 10
  stationary null seeds to 1 alarm per 26 weeks: LF h = 1.51; baselines 2.05 to 4.41. Check seeds:
  0.1 to 1.8 alarms per 26 weeks (LF 1.8 is above the cap: 10 x 26 null weeks give a noisy
  threshold). Real drift (chronological): LF 14 alarms (first 2025-W15), B1 38, LF+E1 0 (E1 hardly
  moves, as stated in 4.3). Lead time: B1 tracks the recall drop (rho 0.80 at lag 0, p 0.001); LF
  does not. All provisional. Open: consider more null seeds for the final run if LF's check rate
  stays above the cap.
- 2026-11-30 step 10: `make grid` (728 s, 3 families in parallel; `reports/injection_core.md`,
  data/processed/results/injection_results.parquet, hypothesis_h2.json). Injection (schedule,
  inject, detection), paired censored delay with family-cluster bootstrap and Holm, LF ablations.
  Bug found and fixed: a warehouse rebuild wiped the family ids written by step 7 (donor pools were
  empty and the background would have kept the injected family); the loader now re-applies them from
  families.parquet, and step 10 refuses to run on families with too few donors. Provisional result,
  240 runs: H2 not supported. LF beats B1, B2, S1, S2 (Holm p 0.012) but not B3 (-0.68 weeks,
  CI -1.56 to 0.10) or S3 (+1.04, CI -0.35 to 2.29); LF power 0.64, B3 0.77; LF+E1 never alarms.
  Audit reads 0.851 on the provisional sample because it now checks subdomains, which the old
  exact-host sample lacks. Open: final rerun on the panel.
- 2026-11-30 step 11: `src/canary.py` (stratified + blind-spot canary, C1), FUSED tier (LF or a
  canary CUSUM, each half the false-alarm budget), `make stress` (246 s; `reports/stress.md`). Step 9
  now calibrates FUSED: check-seed rate 1.50 per 26 weeks (cap 1; noisy null, as for LF). Provisional
  H3: not supported (FUSED vs LF on slow drift -0.87 weeks, CI -2.13 to 1.40; every detector alarms
  on the HuggingFace benign shift). Acceptance not met: the stratified recall estimate is unbiased
  but its 95% CI covers the truth in only 6% (1:100) and 15% (1:5) of 200 synthetic runs with 50
  labels; coverage reaches about 93% at 500 labels in dev mode and 69% at 2,000 in realistic mode.
  It stays monitoring only. Speed-ups for the final rerun (results unchanged: 4,320 grid rows
  identical): score each URL once (calibrate_scores), grid recomputes only weeks up to onset +
  horizon (step 10: 728 s -> 325 s), families reused when the phishing data is unchanged.
- 2026-11-30 step 12: explanation computed inside the core grid at LF's first alarm on step
  injections at `explain.min_rate` (10%) or more (no second pass over the data); `make explain`
  summarises (`reports/explain.md`; defanged examples stay in data/). Themes: emerging patterns in
  the risky and novel slices over the last 4 weeks vs the anchor's slices, BH-filtered, merged at
  Jaccard 0.5. Provisional: recovery 53% of 90 runs (target 80%, not met); 71% given an LF alarm;
  30% / 57% / 73% at 10% / 20% / 40%. Finding: the signature (top items by growth) favours rare
  TLDs, so a theme can isolate the family perfectly yet miss it (family 11: precision 1.0 on
  roblox look-alikes, signature .ml/.ge/.py); recorded, not tuned.
- 2026-11-30 download split (user decision): the 9 planned crawls are split over 3 machines on
  different networks (`benign.fetch_parts`; `make fetch-part PART=n`, `make fetch-status`). Part 1
  (this Mac) fetches the first crawl; parts 2 and 3 start from its finished file. Results are the
  same as one sequential fetch: later crawls only query domains found in the first crawl. Helper
  guide: docs/DOWNLOAD_HELPERS.md; results return through a private shared folder. runtime.py now
  runs on Windows (no `resource` module there).
- 2026-12-01 step 13: `make action-cost` (64 s; projected 0.1 h on the stand-in pool, limit 24 h;
  reproject on the panel) then `make action` (361 s; `reports/action.md`). Injection runs: 10
  families x 3 seeds, step 40%, labels chosen at onset + 2, arrive 1 week later; retrain = last 8
  labeled weeks of supply (delay-aware; stationary benign from the train group via
  `streams.stationary_benign`) + canary labels (`canary.canary_labels`) + budget labels, theme
  matches weighted 2.0 (`sample_weight` column in `models.train`). Sensitivity on 5 families;
  chronological: every step 9 LF alarm (14) x 3 seeds; policies static / weekly / every 4 weeks /
  alarm (alarm retrains at the step 9 alarm weeks; detection is not re-simulated after a retrain).
  Decisions: policy retrains buy 200 random labels (`action.policy`); oracle = every candidate of
  the selection week labeled; `recall_supply` (retrain without budget labels) reported alongside.
  Provisional: H4 budget not supported, and not informative: recovery is undefined in 90% of
  stationary and 98% of chronological main runs (735 runs). Finding: the oracle gap is negative
  (oracle recall 0.79 vs no retrain 0.87): (a) the deployed model already catches 94% of the
  injected family, and (b) every retrain has lower recall at its own threshold (its validation now
  holds eval-domain benign from the canary). Policies: static recall 0.90 (FPR 0.21), weekly 0.75,
  every 4 weeks 0.75, alarm 0.69. The retrained models' FPR cannot be measured on the stand-in pool:
  it has 66 eval domains, and canary and budget labels cover nearly all of them, leaving 0 to 4
  unseen benign rows a week (corrected 2026-12-01; an earlier entry read those as an FPR drop).
  10% analyst noise hurts targeted strategies most (novelty recall 0.61, random 0.87). Bug fixed:
  validation groups of rows flipped to phishing (no campaign) are now the row itself. Recorded, not
  tuned; revisit on the panel.
- 2026-12-01 step 13 addition (user decision): recall at a matched 1% FPR reported alongside the
  design's recall at each model's own threshold (budget runs: `recall_1fpr_*`,
  `recall_recovered_1fpr`; policies: `recall_at_1fpr`). Evaluation rows are shared by all compared
  models: URLs unseen by any, benign domains unseen by any non-oracle model (the oracle labels a
  whole week, nearly every eval domain, so it stays an upper bound). Helpers receive two starter
  files: crawl 1's URLs and panel.parquet (so the panel check compares against this Mac's).
- 2026-12-01 step 14: `make confirm` (confirm grid 10 min; replication and sensitivity 30 s;
  `reports/confirm.md`, `reports/hypotheses.md`). Best core baseline: B3. Confirm (provisional;
  baseline minus LF censored delay, family-cluster CI): stationary dev logreg 5% +1.00 (-0.03 to
  2.37); stationary realistic HGB 10% -1.43 (-2.89 to -0.20, B3 faster); chronological realistic
  logreg 10% +0.57 (-0.70 to 2.48); none supports H2 against B3, as in the core grid. Stationary
  runs calibrate their own thresholds on null runs (`experiment.null_thresholds`); the chronological
  run injects into the real stream with the family removed, on positional weeks
  (`experiment.setup_from_streams`, `positional_weeks`), with step 9 thresholds (LF null check rate
  1.8 per 26 weeks, above the cap of 1). Replication on Phishing.Database: 41 usable weeks (202451
  to 202634), 100 URLs a week (campaigns from the sample; usable weeks taken in order, gaps
  skipped): H1 0.049 (-0.034 to 0.127), not supported; lead time: B1 to B3 correlate with the
  recall drop at lag 0 (rho 0.56 to 0.63, p < 0.02), LF does not (best rho 0.11). Sensitivity: H1
  with HuggingFace benign 0.007 (-0.034 to 0.049), not supported; UCI skipped: all 134,849 UCI
  benign URLs are root-only, outside the path-bearing scope. `evaluate.hypothesis_report` assembles
  H1 to H4 from the hypothesis files (steps 6 and 12 now write hypothesis_h1 and
  hypothesis_h4_themes). `--reuse-confirm` reruns replication and sensitivity only.
- 2026-12-01 fetch fix: a block that fails after `max_retries` stopped the whole fetch (twice on
  part 1). `run_04_fetch_benign` now pauses `benign.fetch_cooldown_sec` (300 s) and resumes from
  the cache, up to `benign.fetch_restarts` (100) times. Part 1 also lost about 3 h to the laptop
  sleeping with the lid closed; a helper's run had `backoff_base_sec` and `max_gap_sec` edited to
  30 and 60 (about 10x slower); the helper guide now says to keep both and the lid open.
- 2026-12-01 step 16: `make freeze` (0.5 s): three new figures (real-drift timeline with LF CUSUM
  and alarms, H2 delays for the core grid and confirm runs, retraining policies) next to the decay
  and power figures; `reports/figures/manifest.json` records each figure's sha256 and the sha256 of
  the result files it was drawn from, the benign provenance and the commit (`src/freeze.py`;
  `check_manifest` re-hashes). `frozen` is false until the benign data is final; figure titles say
  PROVISIONAL. Demo bundle `reports/demo/` (700 KB: hypotheses, timeline, H2, power, themes items,
  policies, figure copies, meta, its own manifest; no URLs). `app/streamlit_app.py` (`make demo`)
  reads only that folder (or `PHISHSHIFT_DEMO_DIR`); five tabs; tested with Streamlit's AppTest on
  a synthetic bundle. Added streamlit 1.67.0. Palette: the reference categorical order (LF blue,
  best baseline orange, other baselines gray, fixed per entity).
- 2026-12-01 demo review (user-approved fixes): the timeline tab shows the weekly FPR on unseen
  domains next to recall (median 21% vs the 1% target); policy FPRs resting on fewer than 1 / fpr
  (100) unseen benign rows a week are blanked (`freeze.reliable_rates`) and the tab says the
  comparison waits for the panel; overview cards carry their caveats (`freeze.headline`: H1 not
  replicated; H2 lost to B3 and S3; H4 labels "too few runs to judge" below `demo.min_pairs`, 10);
  plain hypothesis table and glossary (`freeze.readable_hypotheses`, `GLOSSARY`); planted-attack
  themes get an outcome in words (`freeze.theme_outcomes`); the timeline explains its first 20
  weeks and that LF's alarms do not track the recall drop (step 9 lead time). Step 13 now saves the
  themes at each real LF alarm (`real_alarm_themes.parquet`: items, size, share, and from labels
  the phishing and missed-phishing share; no URLs); the timeline tab shows them per alarm.
  hypothesis_report notes for H3 and H4 are now readable sentences.
- 2026-12-01 crawl hand-off: part 1 finished (3 crawls, 213,440 URLs, 13.3 h); part 2's first
  crawl checked and copied in (CC-MAIN-2025-43, 71,028 URLs). `--crawls` / `make fetch-crawls`
  (`benign.chosen_crawls`) fetches named planned crawls, after the first crawl as in every part, so
  results do not depend on the machine; CC-MAIN-2025-18 moved from part 3 to this machine.
- 2026-12-02 6-crawl test run (panel, provisional; steps 3 to 12, stopped in step 13): steps
  8/6/9/10/11 took 9/5/14/52/34 min. LF null rate on check seeds 1.1 per 26 weeks (was 1.8).
  S2 is 0 on every stationary week (benign rules pass the confidence bar from the 1:100 prior),
  so `detect.calibrate_h` now returns NaN for a detector with no finite null z (never alarms) and
  `evaluate.h2_verdict` excludes it from the H2 verdict, listed with the reason. Real timeline:
  LF alarms in 72 of 87 weeks (benign drift across crawls; CUSUM re-fires weekly); kept as
  designed. Step 13's cost check projected 10 h, 7 h of it the 72 alarm experiments run one by
  one: they now run in `compute.alarm_jobs` (4) workers (2 measured: 2 alarms in 260 s, 9.1 GB);
  `grid_jobs` 3 -> 4.
- 2026-12-02 hand-off: `benign.source` set to `panel` for the remaining runs (results stay
  provisional until all 9 planned crawls are in). Presentation draft `docs/presentation/PhishShift_draft.pptx`
  (`make deck-pptx`, `make deck-figures`); presenters' guide `docs/HANDOFF.md`.
- 2026-12-03 Windows: the pipeline runs natively on Windows 11 (Python 3.15.2 and GNU make 4.4.1
  from winget, make run from Git Bash). The Makefile picks `.venv/Scripts` or `.venv/bin`; the venv
  stamp no longer needs `touch`; `runtime.peak_rss_mb` reads the peak working set on Windows (was
  NaN). 389 tests pass on Windows.
- 2026-12-03 all 9 planned crawls in (part 3 delivered CC-MAIN-2026-08, -34, -47; 0 nulls, 0
  duplicates, at most 50 URLs per domain). CC-MAIN-2026-08 was fetched without pruning: 111
  domains (1,552 URLs) not in the first crawl. `load_benign_pool` applies `prune_unfound` on load
  (user decision): panel 628,303 URLs, 1,978 domains, provenance final. 390 tests.
- 2026-12-03 final run on Windows (Ryzen 5 9600X, 6 cores, 31 GB): `grid_jobs` 4 -> 6 (one per core),
  `alarm_jobs` 4 -> 5 (about 4.5 GB per alarm worker). Speed only, not results.
- 2026-12-03 step 4 on 9 crawls stopped: realistic chronological reuse 3.31 at 100 phishing a week
  (cap 3.0; 3.24 without pruning; stationary 1.73). Fix from 2.4 (fewer benign per week, user
  decision): `chronological_phish_per_week` 100 -> 90 (9,000 benign, still 1:100), reuse 2.98.
- 2026-12-03 final results on all 9 crawls (benign final; `make timelines warehouse families benign
  freeze`, 6 h 47 min, exit 0). H1 supported (0.336, CI 0.273 to 0.403; replication 0.290). H2 not
  supported: LF faster than B2 and S3 only (B1, B3, S1 CIs cross 0; S2 excluded). H3 not supported
  (-0.53 weeks). H4 not supported: theme recovery 34% (target 80%); novelty minus random -0.41
  (CI -0.83 to -0.06). Retraining policies lift recall from 0.48 (static) to 0.66 at FPR 0.013.
- 2026-12-08 feedback add-on, kept apart from the final run (`config_feedback.yaml`,
  `src/brand.py`, `scripts/run_feedback.py`, `reports/feedback/`; no final result or make target
  changes). Base logreg on the 99 test weeks: recall 0.498, precision 0.312, FPR 0.011, ROC-AUC
  0.924, PR-AUC 0.311. Brand features (brand outside the registered domain, combo, look-alike)
  fire on 14% of phishing vs 1% of benign, but add no recall: Tranco top-100 names -0.1 pts
  (CI -0.5 to +0.3); 37 commonly phished brands -4.2 pts (CI -5.5 to -3.2), precision +1.9.

---

## 0. Headline question and hypotheses (fixed before running experiments)

**Headline:** in realistic traffic (1 phishing : 100 benign), does the label-free detector (LF) catch
injected phishing drift earlier than standard baselines, at the same false-alarm rate?

| Id | Hypothesis | Test | Supported if |
|---|---|---|---|
| H1 | A classifier trained once decays measurably | Chronological stream. Recall at the model's fixed threshold (set on validation at 1% FPR) vs weeks since training. Recall at 1% FPR with a per-week threshold is reported alongside as the ranking view | The 95% block-bootstrap CI of (validation recall minus last-quarter recall) is above 0 |
| H2 (headline) | LF detects injected drift sooner than each baseline at a matched false-alarm rate | Core grid on the stationary background, paired by (family, type, rate, seed). Statistic: mean **censored delay** (section 4.8), baseline minus LF | For every baseline, the family-cluster bootstrap 95% CI of the difference is above 0 after Holm adjustment across baselines |
| H3 | Canary labels add detection beyond LF on slow drift | Stress grid: FUSED vs LF, both at the matched false-alarm rate | FUSED mean censored delay on `slow` is lower than LF's (family-cluster CI above 0), FUSED meets the false-alarm cap on held-out null seeds, and FUSED alarms no more often than LF on the `benign` shift |
| H4 | Explanations and targeted labels are useful | Theme recovery (section 4.6) on step injections; recall recovered per label (section 4.7) | A theme recovers the injected family in at least 80% of step runs at rates of 10% and above; novelty or pattern strategy beats both random and uncertainty at a 200-label budget (paired bootstrap CI above 0) |

All four are reported whatever the outcome. A failed hypothesis is a result, not a bug.

**Fair comparison rule (matched false-alarm rate):**
1. For each (mode, model), build `calib_seeds` stationary null runs (section 2.5): real URLs, real
   week-to-week sampling noise, no drift and no injection.
2. For every detector, set its threshold (CUSUM `h`, or `tau` for plain-threshold variants) to the smallest
   value whose mean alarm count over those runs is at most 1 per 26 monitored weeks.
3. Check the cap on `check_seeds`, a second set of null runs not used for calibration. Report both counts.
4. Only then inject and compare, on injection seeds disjoint from both sets.

No labels are used to set LF or baseline thresholds. Alarms on the real chronological stream are reported
as **real-drift alarms**, not false alarms, because that stream contains real drift (H1).

## 1. Weekly loop and detector tiers

```
stream(w) -> model scores -> slices: risky (top q_r by score) | novel (top q_n by novelty) | whole
  -> label-free signals per slice: S1 JS, S2 orphan, S3 novelty, S4 slice share, D1 model-aware drift,
     E1 est. recall
  -> baselines on the whole stream: B1 uncertainty, B2 score shift, B3 PSI, single-signal S1/S2/S3
  -> drift score per (slice, reference); LF drift = max over risky/novel x anchor/recent -> CUSUM
  -> canary: 50 stratified labels (recall estimate) + 50 blind-spot labels (C1) -> canary CUSUM
  -> alarm (tier below) -> explain (emerging patterns on slices, FDR, themes) -> act (budget) -> retrain
  -> labels for week w arrive at w + delay (canary labels arrive in week w)
```

| Tier | Uses labels? | Alarm rule | Role |
|---|---|---|---|
| **LF** | No | CUSUM on the LF drift score | Headline detector |
| **LF+E1** | No | LF AND (E1 drop > d) | Specificity variant; expected to lose power at low rates (section 4.3, E1) |
| **FUSED** | Canary only | LF alarm OR canary alarm, thresholds calibrated jointly (section 4.5) | Production-style; tests H3 |
| **Baselines** | No | B1, B2, B3, and S1, S2, S3 on the whole stream against the anchor only, each with its own CUSUM | Comparison (6 baselines) |

Results always report LF on its own first, so the label-free claim never depends on canary labels.

## 2. Data

### 2.1 Sources (facts below were verified on Nov 5, 2026)
| Source | Use | Facts |
|---|---|---|
| OpenPhish `github.com/openphish/public_feed`, file `feed.txt` | Main phishing stream | 12,123 commits, 2024-10-12 to 2026-11-05, about every 2 h; snapshot cap changed from 500 to 300 URLs (find the date); about 2,000 unique URLs per week; full clone is about 15 MB |
| Phishing.Database `github.com/Phishing-Database/Phishing.Database` | Replication stream only | 2024-12-18 to 2026-10-02 with gaps. Use only the files listing newly added links within the last hour (a top-level `NEW-last-hour` file until 2025-12-23, then a file inside a `NEW-last-hour` folder; locate both). Avoid the `NEW-today` history (up to 4.4 GB) |
| Common Crawl index files on `data.commoncrawl.org` | Benign URLs | 25 crawls from CC-MAIN-2024-42 to 2026-43; with one neighbour each side for blending, 26 (2026-47 appeared after Nov 5; checked Nov 30). Do **not** use the `index.commoncrawl.org` query API: it is overloaded (8 s median, frequent 504 errors). The static `collinfo.json` on that host is fetched once and cached |
| Tranco top-1M list (`tranco-list.eu/api/lists/date/YYYYMMDD`) | Benign domain panel (sampled once) | Lists exist for both window ends |
| HuggingFace `Mitake/PhishingURLsANDBenignURLs` (`PhishBenignDataset.csv`) | Sensitivity and the `benign` shift injection | 886,181 rows; label meaning unconfirmed |
| UCI PhiUSIIL (dataset 967) | Sensitivity only | 235,795 rows; likely 1 = legitimate (opposite of ours); confirm |

**Why Phishing.Database is not merged into the main stream:** it covers only part of the window and has
gaps. Merging it would change the stream's composition over time, which looks like drift. It is used only
as an independent replication, on weeks with at least 300 unique new URLs, with its own 8-week training
window.

### 2.2 Phishing timeline
- Walk `git log --reverse` of the feed file. Read each version with one `git cat-file --batch` process.
  Record `first_seen`, `last_seen`, `n_snapshots` per URL.
- **Snapshot harmonisation (decided 2026-11-30):** OpenPhish published a snapshot about every minute
  until 2025-06-03 and every 12 h after. Short-lived URLs were captured before that date and mostly
  missed after it, a change in collection that would look like drift. For the whole window, keep only
  the commit nearest each `snapshot_hours_utc` mark (00:00 and 12:00 UTC) within
  `snapshot_tolerance_min`; log empty slots. Timelines use these snapshots only. Phishing.Database is
  not thinned.
- Canonicalize: strip; reject unparsable input or missing host; lowercase scheme and host; drop `www.`;
  drop `:80` for http and `:443` for https; percent-decode unreserved characters only.
- Exact dedupe on the canonical form. Near-duplicates: MinHash (char 4-gram shingles, 128 permutations)
  + LSH. An LSH candidate pair becomes an edge only if its MinHash-estimated Jaccard is at least 0.85
  (banding alone admits false candidates). Connected components form campaigns. Lock each campaign to its
  earliest week.
- **Chaining guard:** connected components can chain into giant campaigns, which would backdate months of
  URLs to one week. Report the largest campaigns (size, share of all phishing, weeks spanned before
  locking). If any campaign holds more than `max_campaign_share` of all phishing URLs, stop and ask.
- **Phishing.Database backlog dumps:** the split-folder layout starts on 2025-12-24 with files holding
  over 100,000 links, a backlog rather than the last hour. Weeks with more than `max_week_factor` times
  the median weekly count are unusable for replication.
- Weeks are ISO, Monday start, UTC. The study window runs 2024-10-14 to 2026-11-01 (about 107 weeks).
- Per-week fixed subsample, so the feed's cap change cannot look like drift.

### 2.3 Benign domain panel (Common Crawl index files)
- **Fixed panel:** sample `panel_domains` once, from the Tranco list dated `panel_tranco_date`, stratified
  across rank buckets (top 1k, 1k-10k, 10k-100k, 100k-1M). The same panel is used for every crawl.
  (Re-sampling domains per crawl would replace the benign domain set every ~4 weeks, a pure sampling
  artifact that every detector would see as drift.) Domains that vanish from later crawls simply yield
  fewer URLs; log the yield per crawl and bucket.
- **Domain groups:** each panel domain is assigned once, by a seeded hash stratified by rank bucket, to
  the `train` group (`train_domain_share`) or the `eval` group. This is the benign counterpart of phishing
  campaigns: models never train on a benign domain they are evaluated on.
- For each crawl, download `cc-index/collections/{crawl}/indexes/cluster.idx`. For each panel domain,
  binary-search its SURT prefix (for example `com,example)/`) to find the index block(s). Fetch each
  block with an HTTP Range request on `cdx-NNNNN.gz` (offset and length come from `cluster.idx`),
  decompress, and keep lines matching the prefix with status 200 and mime `text/html`. Prefer URLs with a
  non-root path or a query. Keep up to `urls_per_domain` per domain per crawl. Cache blocks; make the
  process resumable.
- **Pruning and sizing (decided 2026-11-30):** the first crawl queries every panel domain; later crawls
  query only domains that had HTML pages in an earlier crawl (about half do). With `urls_per_domain`
  50 and about 2,900 domains this needs about 50,000 index requests instead of 260,000, and keeps
  chronological reuse near 2 (step 1 feasibility). The fetch runs in the background
  (`make fetch-benign`) while steps 2 and 3 are built.
- **Benign source switch (decided 2026-11-30):** while the full panel downloads, steps are built on
  the real Common Crawl URLs already held (`benign.source: feasibility`, later `panel` with the crawls
  finished so far). Every result records its benign provenance (`benign.benign_provenance`): it is
  `final` only when the source is the panel with all `planned_crawls` evenly spaced crawls present
  (decided 2026-11-30, for a 3-day deadline: 9 of 26 crawls, fetched coarse to fine so any prefix
  spans the window; remaining crawls are added when time allows), otherwise `provisional`. Final numbers come from rerunning on the complete panel; provisional numbers are
  never reported as findings.
- **Subdomains (decided 2026-11-30 after step 7):** the lookup first matched each panel domain's exact
  host only, so canonical benign URLs had a subdomain 0.1% of the time against 60.4% for phishing, a
  collection artifact the top rules picked up. Each lookup now covers the host and all its subdomains
  (`include_subdomains`), still capped at `max_blocks_per_domain` random blocks (about 10% more
  requests). The shortcut audit gained `has_subdomain`.
- Each benign URL is assigned to its earliest crawl only. Drop benign domains whose identity ever appears
  as a phishing identity (shared-hosting platforms are keyed by full host).

**Scope: path-bearing URLs only (decided 2026-11-30 after the step 5 shortcut audit).** Benign URLs
were selected preferring a non-root path (2.3), so root-only URLs (`host/`) were 0.2% of benign but
43% of phishing: a collection artifact the models could learn (audit ROC-AUC 0.795 with all URLs,
0.642 with path-bearing URLs only). Both classes are therefore restricted to URLs with a non-root
path or a query, at warehouse load. 54% of phishing remains (at least 298 a week).

### 2.4 Weekly streams (chronological background)
- **Two modes:**
  `realistic` = 200 phishing per week at 100 benign : 1 phishing (20,000 benign). This is the headline mode.
  `dev` = 1,500 phishing per week at 5 : 1. Used for fast iteration and as a confirmation run.
- Realistic mode uses 200 phishing per week (not 100) so weekly recall has usable confidence intervals.
- **Two views per week, same phishing URLs:**
  - **Monitored stream:** benign from `eval`-group domains. Detectors read it; models are evaluated on it.
  - **Training supply:** benign from `train`-group domains. Models train on it.
- **Benign blend:** each week's benign URLs are drawn from the two nearest crawls, weighted by date
  distance. Within a run, draw without replacement across weeks until the crawl-pair pool is exhausted,
  then cycle so every URL's use count differs by at most 1.
- **Reuse factor** = benign draws in a run's reference and monitored weeks / unique benign URLs drawn.
  Report it per mode and background. If it exceeds `max_reuse`, stop and ask (options: larger panel,
  more URLs per domain, fewer benign per week).
- **Training set size:** training-supply benign is sampled without duplicates. If the `train`-group pool
  is smaller than the mode's ratio requires, use all of it and log the achieved ratio (models use
  `class_weight: balanced`; calibrated probabilities are prior-corrected, section 4.1).
- **Run layout:** weeks 1-8 train (their monitored stream, unlabeled, is the **anchor**), weeks 9-20 are
  the **reference** (null estimation only), weeks 21 onward are monitored.

### 2.5 Stationary background (controlled injection experiments only)
Purpose: a stream with real URLs and real week-to-week sampling noise but no temporal drift, so false
alarms are well defined and the injection is the only change. Used for threshold calibration and the core,
stress and two of the three confirm runs. Real drift is studied on the chronological stream (H1, lead
time, policies, the chronological confirm run).

- Layout: `train_weeks` + `ref_weeks` + `monitor_weeks` synthetic weeks (8 + 12 + 26 = 46).
- **Phishing:** every campaign in the study window (minus excluded families) is assigned whole to one
  synthetic week, uniformly at random with `seed`. Each week is then subsampled to the mode's count.
  No campaign appears in two weeks.
- **Benign:** both views as in 2.4 (`train` group for the training supply, `eval` group for the
  monitored stream), pooled over all crawls, drawn without replacement until exhausted.
- **Seeds:** the training weeks are fixed by a base seed per (mode, model, excluded family), so each
  family still needs one retrain. Calibration, check and injection seeds re-sample only the reference and
  monitored weeks from the remaining pool.
- **Excluded families:** for an injection run, the family is removed from the whole pool (training,
  anchor, reference and monitored weeks) and appears only through injection.

## 3. Data model (DuckDB star schema)

```sql
CREATE TABLE dim_source (source_key SMALLINT PRIMARY KEY, source_name VARCHAR, class_kind VARCHAR,
  collection_method VARCHAR);
CREATE TABLE dim_week (week_key INTEGER PRIMARY KEY, week_start DATE, study_week INTEGER,
  quarter VARCHAR, crawl_a VARCHAR, crawl_b VARCHAR, blend_weight_a DOUBLE);
CREATE TABLE dim_domain (domain_key BIGINT PRIMARY KEY, registered_domain VARCHAR, tld VARCHAR,
  domain_identity VARCHAR, is_shared_host BOOLEAN, tranco_rank_bucket VARCHAR, benign_group VARCHAR,
  creation_date DATE, first_cert_date DATE, enrichment_status VARCHAR);
CREATE TABLE dim_url (url_key BIGINT PRIMARY KEY, url_canonical VARCHAR UNIQUE, scheme VARCHAR,
  subdomain VARCHAR, path VARCHAR, query VARCHAR, fragment VARCHAR, port INTEGER, url_length INTEGER);
CREATE TABLE dim_campaign (campaign_key BIGINT PRIMARY KEY, n_urls INTEGER, earliest_week_key INTEGER,
  weeks_spanned INTEGER, family_id INTEGER);
CREATE TABLE fact_url_observation (obs_id BIGINT PRIMARY KEY, url_key BIGINT, domain_key BIGINT,
  week_key INTEGER, source_key SMALLINT, campaign_key BIGINT, label TINYINT, first_seen TIMESTAMP,
  last_seen TIMESTAMP, n_snapshots INTEGER, crawl_id VARCHAR);
CREATE TABLE canary_labels (run_id VARCHAR, week_key INTEGER, url_key BIGINT, canary_kind VARCHAR,
  score_band INTEGER, label_observed TINYINT, label_true TINYINT);   -- canary_kind: stratified | blind_spot
```

`benign_group` is `train`, `eval`, or NULL (phishing and non-panel domains). `tranco_rank_bucket` and
`benign_group` are bookkeeping only, never features.

Result tables (parquet in `data/processed/results/`, registered as DuckDB views):

| Table | Columns |
|---|---|
| weekly_metrics | run_id, background, mode, model, policy, week_key, recall_fixed, recall_at_1fpr, pr_auc, fpr_fixed, ci_lo, ci_hi, n_phish, n_benign |
| radar_signals | run_id, background, mode, week_key, slice, reference, s1, s2, s3, s4, d1, e1, b1, b2, b3, z_*, drift_score, cusum, canary_recall, canary_lo, canary_hi, c1, canary_cusum, alarms_* |
| thresholds | mode, model, detector, rule, threshold, null_alarms_per_26w_calib, null_alarms_per_26w_check |
| rules / families / family_links | v1 rule metrics; k-means families per 4-week block; cosine links |
| themes | run_id, alarm_week_key, theme_id, items, share, fn_share, cluster_id, injected_precision, examples_defanged |
| injection_results | run_id, grid, background, mode, model, injection_type, family_id, rate, seed, detector, threshold, detected, delay_weeks, censored_delay, pre_onset_alarms |
| hypothesis_report | hypothesis, statistic, value, ci_lo, ci_hi, supported, notes |
| budget_results | run_id, mode, alarm_week_key, strategy, budget, random_share, flip_rate, delay_weeks, seed, labels_total, recall_recovered, recovery_defined |
| ablation_results | run_id, variant, mode, injection_type, metric, value, ci_lo, ci_hi |
| lead_time | run_id, mode, signal, lag, rho, p_perm |

Scores are cached per model and week at `data/processed/scores/{run_id}/{week_key}.parquet`.

## 4. Methods

### 4.1 Features and models
- **Engineered (29, scaled):**
  - lengths of URL, host, path and query
  - number of subdomains, path depth, number of query parameters
  - digit ratio and letter ratio
  - counts of `- _ @ = % ~ .`
  - longest digit run, token count, mean token length
  - Shannon entropy of the URL, host and path
  - IP host, punycode, explicit port, https
  - sensitive-keyword count
  - TLD frequency (from the training window)
  - shared host
- **Text:** token TF-IDF (split on `/ . - _ ? = &`, URL stopwords removed) plus char 3-5 TF-IDF with a
  vocabulary refit at every retrain.
- **Hashed char 3-5 + anchor IDF** for signals, so unseen n-grams still count.
- **Models:**
  - Logistic Regression on engineered + text features (primary).
  - HistGradientBoosting on engineered features + a 100-component SVD of the char TF-IDF, fit on the
    training window.
  - Validation: 20% of training campaigns and 20% of training benign domains, held out by group.
  - Isotonic calibration on validation, then prior correction from the training ratio to the mode's
    prevalence (`p' = p*r / (p*r + (1-p))`, with `r` = mode odds / training odds).
  - **Fixed threshold** `t`: the score at 1% FPR on validation benign.
- **Metrics:**
  - Recall at the fixed threshold `t` (primary for H1: what a deployed model actually catches), with FPR
    at `t`.
  - Recall at 1% FPR with the threshold set on the week's benign URLs (ranking view; uses that week's
    labels, so evaluation only).
  - PR-AUC.
  - Prevalence-adjusted precision: `TPR*pi / (TPR*pi + FPR*(1-pi))`.
  - Block bootstrap CIs: phishing resampled by campaign, benign by domain.

### 4.2 Rules and families
- **Transactions:** items `TLD=`, `HOST_TOK=`, `PATH_TOK=`, `KW=`, `ENTROPY=` and `LEN=` (tertiles from
  the training window), `SUBDOMAINS=0|1|2|3+`, `SHARED_HOST`, `HAS_QUERY`, `HAS_IP`. Tokens must appear
  in at least 20 training URLs.
- **Rules:** FP-Growth with max length 4. Focused rules `A => LABEL`. **Support is measured within the
  consequent's class** (`A` in at least `min_class_support` of that class's training URLs): at 1:100 a
  whole-set support of 0.5% would require a phishing rule to cover half of all phishing. Rules are scored
  by class support, confidence, PMI and G2 on the full training set. A rule is strong when confidence >=
  0.80 and G2 >= 50.
- **Families:** MiniBatchKMeans on L2-normalized hashed TF-IDF of phishing URLs per 4-week block. Choose
  k from {5, 8, 10, 12, 15} by silhouette. Link blocks by `C_t C_{t+1}^T >= 0.80`. Report bootstrap ARI.

### 4.3 Signals (per slice; never read `label`)

**Fitted on the anchor only** (the unlabeled monitored stream of the training weeks): n-gram reference
distribution, k-means centroids, PSI bins, score reference mean, and the risky and novel cutoffs. Strong
rules come from the labeled training set. The reference weeks are never used to fit anything, only to
estimate the null (4.5), so null values are out of sample.

**Slices** (cutoffs fixed on the anchor):
- `risky`: top `risky_top_q` (5%) by model score.
- `novel`: top `novel_top_q` (2%) by novelty `1 - max cos(x, C)`, `C` = anchor centroids (k = 20).
  A family the model misses scores low and never enters `risky`. If it is new, it lands in `novel`.
- `whole`: the whole stream (baselines and the `no_slice` ablation).

| Id | Definition |
|---|---|
| S1 | `jensenshannon(P_ref, P_now, base=2)**2` over summed char 4-gram counts (hashing, no sign flip) |
| S2 | Share of URLs matching no strong-rule antecedent of either label |
| S3 | Mean novelty `1 - max cos(x, C)`. Against the recent reference, C = the recent rows' group means after assigning them to the nearest anchor centroid (one k-means update; no refit per week) |
| S4 | Slice share: fraction of the week's whole stream above the slice's anchor cutoff (undefined for `whole`) |
| D1 | `sum_j |w_j| * PSI_j / sum_j |w_j|` over the top 15 engineered features by `|w|` (LR coefficients) |
| E1 | Estimated recall at the fixed threshold t: `sum_{s_i > t} p_i / sum_i p_i`, with p = calibrated, prior-corrected scores |
| B1 | Share of scores in [0.3, 0.7] (whole stream) |
| B2 | `|mean score - anchor mean|` (whole stream) |
| B3 | Mean PSI over the top 10 engineered features (whole stream) |

**E1 limitation, stated in advance:** a missed phishing URL has p close to 0, so it adds almost nothing to
E1's denominator. E1 therefore understates recall drops and moves only when previously caught phishing is
displaced. E1 is reported as a signal and used in LF+E1, but no headline claim depends on it.

### 4.4 Canary labels
Each week, `n_per_week = 100` URLs from the monitored stream are labeled. They arrive in the same week (a
small priority queue). All other labels arrive after `label_delay_weeks`.
- **Stratified half (50):** stratified by anchor-score decile, top band oversampled 3x. Recall estimate:
  per band, estimated phishing = `band_size * phish_share_in_sample`; recall = estimated phishing above t /
  total estimated phishing. Bootstrap CI. Reported for monitoring. At 1:100 the CI is wide, because
  missed phishing is about 0.2% of URLs below t.
- **Blind-spot half (50):** uniform from the `novel` slice with score below t (new-looking traffic the
  model passes). Signal **C1** = phishing share in this sample. This is where a missed new family
  concentrates. FUSED uses C1.
- Canary labels count toward labeling cost and join the next retrain.

### 4.5 Detection
- **Null:** for each signal, slice and reference, the mean and sd of its 12 weekly values in the reference
  window. (No block bootstrap: 12 weeks hold only 3 four-week blocks.) Uncertainty in the sd is absorbed
  by calibrating thresholds on null runs that estimate their own null the same way.
- **References:** anchor (training weeks) and recent (weeks w-5 to w-1).
- **Drift score** per (slice, reference) = `mean(z_S1, z_S2, z_S3, z_S4, z_D1)`.
  **LF drift** = max over {risky, novel} x {anchor, recent}.
- **CUSUM:** `C_w = max(0, C_{w-1} + Z_w - k)`, alarm when `C_w > h`, with k = 0.5. `C` resets to 0 after
  every alarm (so alarms can be counted) and after every retrain.
- **Threshold calibration:** `h` per detector by the matched false-alarm rule (section 0), by bisection
  to `h_tol`. Plain-threshold variants (`no_cusum` ablation) calibrate `tau` the same way.
- **Tiers:** LF and LF+E1 as in section 1. E1 drop = reference-window mean E1 minus E1(w); d = 0.05.
  **FUSED:** a second CUSUM on `z_C1` (null from reference-window canary labels). FUSED alarms when the
  LF CUSUM or the canary CUSUM alarms. Each threshold is calibrated to `fused_split` (half) of the
  false-alarm cap, so FUSED as a whole meets the same cap as every other detector.
- **Baselines:** B1, B2, B3 and single-signal S1, S2, S3 (whole stream, anchor reference), each with its own
  calibrated CUSUM, so the comparison is detector against detector.
- **Lead time:** Spearman between each signal at week w and the recall drop at w+0 to w+4, tested with
  4-week block permutation (1,000 runs). Chronological stream only.

### 4.6 Explanation
- **Where:** emerging patterns are mined on the union of the `risky` and `novel` slices (the URLs that
  can raise an LF alarm), trailing 4 weeks vs the anchor's same slices. On the whole stream, 0.5% support
  is 101 URLs per week, more than even a 40% injection (80 URLs per week) provides.
- `growth = supp_now / max(supp_ref, 1/N_ref)`; keep growth >= 5, supp_now >= 0.5% of the slice URLs and
  at least `min_count` URLs.
- **G2 p-value:** chi-square with df 1. Apply Benjamini-Hochberg with q = 0.05.
- **Themes:** merge patterns whose supporting URL sets overlap (Jaccard >= 0.5). Each theme reports its
  items, share of the week, false-negative share (once labels exist), matching cluster, and 3 defanged
  examples.
- **Theme recovery (H4, evaluation only):** the family **signature** is its top `signature_items` items
  ranked by growth of support in the donor URLs vs the anchor. A run recovers the family if, at the first
  alarm week, some significant theme (a) contains at least one signature item and (b) has
  `injected_precision >= min_theme_precision` (share of the theme's URLs that are injected).

### 4.7 Action
- **Strategies:** random, uncertainty, novelty, pattern, mixed. `random_share = 0.2` of every targeted
  budget is uniform random.
- **Main H4 runs:** realistic mode, LR, budget 200, flip rate 0, 3 seeds, at (a) every LF alarm on the
  chronological stream and (b) onset + 2 weeks of step injections at 40% for 10 families.
- **Sensitivity runs:** 5 families, budgets 100 and 500, flip rate 0.10 at budget 200, label delay 2 and 6.
- **Timing:** budget labels arrive `budget_label_weeks` (1) after selection; the retrain happens then.
- **Retraining:** the training supply of the last 8 labeled weeks (delay-aware) + budget labels + canary
  labels. Samples matching an active theme get weight 2.0.
- **Recall recovered:** `(R_policy - R_no_retrain) / (R_oracle - R_no_retrain)` over the next 4 weeks.
  If `R_oracle - R_no_retrain < min_recovery_gap`, the run is marked `recovery_defined = false` and
  excluded; report how many.
- **Alongside (added 2026-12-01, user decision):** the same recovery with recall at a matched 1% FPR
  (threshold set on the shared evaluation benign rows), because a retrain also changes the FPR. The
  H4 test above stays the design's test; the matched view is reported next to it.
- **Policies (chronological):** static, weekly, every 4 weeks, alarm-triggered. Report recall vs labels and
  retrains.
- **Cost check:** after the skeleton run of step 13, project the full wall time. If it exceeds
  `max_projected_hours`, stop and ask.

### 4.8 Evaluation (three focused grids)

**Injection definitions.**
- **Rate** `r`: share of the week's phishing URLs replaced by donors from the injected family. Total
  phishing and benign counts are unchanged. For `benign`, `r` is the share of benign URLs replaced by
  HuggingFace benign URLs.
- **Donors:** drawn without replacement from the family's URLs (full window, not the subsample).
  A family is eligible only with at least `min_family_size` URLs, which covers the largest demand in
  any grid (40% x 200 x 8 weeks = 640).
- **Schedules** (onset at monitored week `onset_monitor_week`):

| Type | Shape | Horizon (weeks) |
|---|---|---|
| step | `r` for 8 weeks | 4 |
| ramp | 0 to `r` linearly over 8 weeks | 8 |
| slow | 0 to `r` linearly over 16 weeks | 16 |
| mixed | two families at `r/2` each, step, 8 weeks | 4 |
| benign | `r` of benign replaced, step, 8 weeks | 4 |

- **Detected:** the first alarm in [onset, onset + horizon]. Alarms before onset count as false alarms
  (`pre_onset_alarms`).
- **Censored delay:** delay in weeks if detected, otherwise horizon + 1. This combines power and speed in
  one paired number and avoids the degenerate median of integer delays.

**Families:** 10 families with at least `min_family_size` URLs (global k-means, k = 15). Each family is
removed from the whole background before it is injected (section 2.5). Retrain once per (family, mode,
model); background weeks are built and scored once per (family, seed), and each (type, rate) only swaps in
donor rows whose scores are cached per family.

| Grid | Background, mode, model | Injections | Rates | Families | Seeds | Detectors | Answers |
|---|---|---|---|---|---|---|---|
| **Core** | stationary, realistic, LR | step, ramp | 5, 10, 20, 40% | 10 | 3 | LF, LF+E1, 6 baselines, LF ablations | H2 (headline) |
| **Stress** | stationary, realistic, LR | mixed, slow, benign | 20% | 5 | 3 | LF, FUSED, best baseline | H3, robustness |
| **Confirm** | (1) stationary, dev, LR, 5%; (2) stationary, realistic, HGB, 10%; (3) chronological, realistic, LR, 10% | step, ramp | per run | 5 | 3 | LF, best baseline | Results hold across mode, model, and real background |

- **Best baseline** (for stress and confirm): the baseline with the lowest mean censored delay in the
  core grid. It is fixed before the stress and confirm grids run.
- **LF ablations (core grid only):** `no_slice` (whole stream), `risky_only`, `novel_only`, `no_s4`,
  `no_d1`, `no_cusum` (calibrated plain threshold), `anchor_only`, `s1_only`, `s2_only`, `s3_only`. All
  are calibrated by the same rule.
- **Metrics:** censored delay (primary), detection power, delay among detected runs, minimum detectable
  rate per (family, type), pre-onset alarms, and null false alarms per 26 weeks (calib and check seeds).
- **H2 statistic:** per baseline, the paired difference of censored delay (baseline minus LF) over
  (family, type, rate, seed); 95% CI by bootstrap resampling families (cluster = family). Holm across the
  6 baselines.
- **Chronological confirm run:** thresholds come from the stationary calibration for (realistic, LR).
  Real-drift alarms are reported separately from injection detection.

**Real drift (no injection):** alarms per tier and lead-time test against the observed recall drop.

**Replication:** H1 and the real-drift lead-time test rerun on Phishing.Database usable weeks.
**Sensitivity:** HuggingFace/UCI benign (after label checks), and label delay 2 and 6 weeks.

**Approximate cost:**
- Retrains: core 10; stress `mixed` 5 (pairs of families); confirm 5 + 5 + 5; calibration 1 per
  (mode, model) = 3. About 33 in total.
- Budget experiments add about 150 main and about 225 sensitivity retrains (covered by the step 13 cost
  check).
- Everything else is cached scoring.

## 5. Modules

```python
# src/config.py      load_config(path="config.yaml") -> dict
# src/log.py         get_logger(name) -> Logger
# src/datalog.py     log_file(path, source_url, rows, log_csv) -> sha256   # key: path under data/raw + sha256
# src/net.py         get(url, *, rate, retries, backoff_base, timeout, total_limit, cache, allowed_hosts,
#                        max_redirects, headers=None, slowdown=1.0, recovery=1.0, max_gap=inf) -> bytes
#                        # refuses hosts outside allowed_hosts; per-host gap grows on 429/503
# src/net.py         fetch(url, cfg, *, cache=None, headers=None) -> bytes;  download_file(url, dest, cfg) -> Path
# src/gitrepo.py     clone(url, dest, blobless=False) -> dict   # blobless = commits + trees, no checkout
#                    commits(repo, path) -> DataFrame;  path_history(repo, pathspecs) -> DataFrame
# src/runtime.py     track(step, csv_path) -> ContextManager       # wall time + peak RSS to reports/runtime.csv

# src/url_parser.py
canonicalize(url) -> str | None;  componentize(url) -> dict;  defang(url) -> str
domain_identity(components, shared_hosts) -> tuple[str, bool]
# src/timeline.py
select_snapshots(commits, hours_utc, tolerance_min) -> DataFrame   # nearest commit per 12 h slot
build_timeline(repo, path, snapshots) -> DataFrame   # url_raw, first_seen, last_seen, n_snapshots
build_file_timeline(repo, history) -> DataFrame       # same, over (commit, path) rows (split feeds)
iter_blobs(repo, specs) -> Iterator[bytes | None]     # one git cat-file --batch process, streamed
snapshot_sizes(repo, path) -> DataFrame;  detect_cap_change(sizes, window_days) -> Timestamp | None
assign_week(ts) -> Series;  weekly_subsample(df, n, seed) -> DataFrame
# src/campaigns.py
campaign_groups(urls, shingle, threshold, num_perm, seed) -> Series     # LSH candidates verified by MinHash Jaccard
shingle_ids(urls, k) -> tuple[ndarray, ndarray];  minhash_signatures(urls, k, num_perm, seed) -> ndarray
lsh_params(threshold, num_perm) -> tuple[int, int]    # bands, rows
lock_to_earliest(df) -> DataFrame;  campaign_report(df, top_n) -> DataFrame   # size, share, weeks_spanned
# src/benign.py
load_collinfo(cfg) -> list[dict]
crawls_in_window(collinfo, start, end) -> DataFrame  # crawl_id, midpoint; plus one neighbour each side
tranco_for_date(d, cfg) -> DataFrame;  sample_panel(tranco, n, buckets, seed) -> DataFrame
allocate(n, bucket_sizes) -> Series   # equal split; a bucket that runs out passes its share on
assign_groups(panel, train_share, seed) -> Series    # train | eval, stratified by bucket
load_cluster_idx(crawl, cfg) -> DataFrame;  surt_prefix(domain) -> str
blocks_for_prefix(surts, prefix) -> range;  blocks_for_range(surts, lo, hi) -> range
surt_root(domain) -> str;  host_range(domain, include_subdomains) -> tuple[str, str]
plan_blocks(domains, cluster_idx, max_blocks, seed, include_subdomains=False) -> DataFrame
host_matches(host, root, include_subdomains) -> ndarray
cc_urls_from_index(crawl, domains, cluster_idx, cfg, seed) -> DataFrame     # range requests, cached
fetch_pool(crawl_ids, panel, cfg, seed, out_dir) -> DataFrame   # per-crawl parquet, resumable, pruned
part_crawls(cfg, part) -> list[str]   # crawls one machine fetches (first crawl + its part)
load_benign_pool(cfg) -> DataFrame;  benign_provenance(pool, cfg) -> dict   # source switch; final|provisional
spread_order(n_crawls, n_planned) -> list[int]   # evenly spaced crawls, coarse to fine, then the rest
reuse_projection(pool, cfg) -> DataFrame         # projected benign reuse per mode and background
# src/static_sets.py (HuggingFace, UCI; sensitivity only)
load_static_set(name, cfg) -> DataFrame;  label_check(df, tranco, top, known_phish, platforms) -> DataFrame
phishing_value(check) -> object;  normalise(df, phish_value) -> DataFrame;  save_static_set(name, df, cfg)
# src/warehouse.py
create_schema(con);  load_star_schema(con, phish, benign, cfg);  week_blend(cfg, crawls) -> DataFrame
path_bearing(df, what) -> DataFrame   # scope filter applied by load_star_schema
# src/streams.py
build_stream(con, week_key, mode, cfg, seed, view="monitored", phish_source="OpenPhish",
             benign_source="CommonCrawl") -> DataFrame                      # view: monitored | training
build_stationary_run(con, mode, cfg, base_seed, seed, exclude_families=()) -> dict[str, DataFrame]
    # keys: training, monitored; column synthetic_week; layout from config
stationary_benign(con, mode, cfg, seed, weeks, group="train") -> DataFrame   # retrain benign supply
reuse_factor(stream) -> float
risky_slice(df, scores, cutoff) -> tuple[DataFrame, DataFrame]
novel_slice(df, novelty, cutoff) -> tuple[DataFrame, DataFrame];  drop_labels(df) -> DataFrame
# src/features.py
fit_bins(ref) -> dict;  engineered(df, bins, keywords=None, shared_hosts=None) -> DataFrame  # 29 columns
UrlVectorizer.fit/transform;  HashedNgrams.fit/transform
transactions(df, bins, vocab, keywords=(), shared_hosts=()) -> list[frozenset];  token_vocab(urls, min_count) -> dict
# src/models.py
FeaturePipe(kind, cfg, seed).fit/transform     # logreg: scaled engineered + TF-IDF; hgb: engineered + SVD
train(df, kind, cfg, seed) -> TrainedModel
    # model, pipe, calibrator, prior_odds, threshold, r_val, train_url_keys, train_benign_domain_keys
score(m, df) -> ndarray;  calibrated(m, df, mode) -> ndarray     # prior-corrected
calibrate_scores(m, s, mode) -> ndarray   # same, from raw scores (no re-scoring)
exclude_seen(df, m) -> DataFrame     # drops seen URLs and benign URLs from the model's training domains
# src/decay.py (H1)
weekly_metrics(model, stream, week_col, fpr, n_boot, seed) -> DataFrame   # recall at t with block CI
h1_statistic(model, last, n_boot, seed) -> dict   # r_val minus last-weeks recall, CI, supported
# src/metrics.py
recall_at_fpr(y, s, fpr);  recall_at_threshold(y, s, t);  calibrate_threshold(benign_scores, fpr)
prevalence_precision(tpr, fpr, pi);  block_bootstrap(fn, y, s, groups, n, seed);  psi(ref, now, bins, eps)
# src/patterns.py
mine_itemsets(tx, min_support, max_len);  focused_rules(tx, labels, min_class_support, max_len)
strong_rules(rules, conf, g2);  matches_any(tx, antecedents) -> ndarray
emerging_patterns(tx_ref, tx_now, min_support, min_count, min_growth, max_len) -> DataFrame  # g2, p_value
# src/families.py
fit_families(X, k_grid, seed, sample) -> FamilyModel;  link_blocks(C_t, C_t1, thr);  bootstrap_ari(X, k, n, seed)
# src/estimate.py
estimated_recall(cal_scores, t) -> float;  model_aware_drift(ref_feats, now_feats, weights, bins) -> float
# src/radar.py
fit_rules(train, cfg) -> dict                   # strong-rule antecedents + the bins/vocab they need
Reference.fit(anchor, model, strong_rules, cfg, mode="realistic") -> Reference   # anchor unlabeled
novelty(ref, df) -> ndarray
row_cache(ref, df) -> tuple[DataFrame, csr_matrix]   # per-row inputs, computed once per row
encode(ref, urls) -> csr_matrix;  recent_centroids(ref, x) -> csr_matrix
run_signals(ref, rows, grams, urls, weeks, slices, references, x=None) -> DataFrame
UrlCache.build/take                              # per-URL signal inputs, reused across runs
week_signals(ref, rows, grams, slice_name, reference, recent=None) -> dict[str, float]
signals(ref, stream, slice_name, reference) -> dict[str, float]   # slice: risky | novel | whole
# src/canary.py
sample_canary(df, scores, novelty, ref, n, stratified_share, oversample, seed) -> DataFrame   # canary_kind
canary_recall(sample, band_sizes, t, n_boot, seed) -> tuple[float, float, float]
blind_spot_rate(sample) -> float                                   # C1
coverage_check(n_rows, prevalence, n, cfg_canary, runs, seed) -> dict   # step 11 acceptance
canary_labels(df, scores, novelty, ref, cfg_canary, seed, week_col) -> DataFrame   # labeled rows
# src/detect.py
fit_null(ref_signals: DataFrame) -> dict[str, tuple[float, float]]   # mean, sd of reference weeks
zscores(sig, null) -> dict;  drift_score(z, signals) -> float;  lf_drift(drift_by_slice_ref) -> float
cusum_step(c, z, k) -> float
cusum_series(z_series, k, h, reset_weeks=()) -> DataFrame           # cusum, alarm; resets after alarms
calibrate_h(z_series_list, k, max_alarms_per_26w, rule="cusum", tol=0.01) -> float   # rule: cusum | threshold
z_table(signal_table, ref_weeks, week_col) -> DataFrame   # wide z per slice/ref/signal, e1_drop
detector_series(z, detector) -> Series   # LF | baseline:<sig> (ablations lf:<variant> in step 10)
tier_alarms(signals_df, tier, thresholds, cfg) -> Series            # LF | LF+E1 | FUSED | baseline:<name>
lead_time(sig, drop, max_lag, block, n_perm, seed) -> DataFrame
# src/experiment.py (stationary experiments)
prepare(con, cfg, mode, kind, base_seed, exclude_families=()) -> Setup   # train once, fit reference
later_weeks(monitored, setup) -> DataFrame;  run_table(setup, cache, later, weeks=None) -> DataFrame
canary_table(setup, cache, later, cfg, seed, n_boot=0) -> DataFrame   # weekly C1, canary recall
z_of(setup, table, canary_weeks=None) -> DataFrame   # null from the reference weeks; adds z_c1
explain_context(setup, donors, cfg) -> dict   # anchor-slice transactions, family signature
explain_alarm(setup, cache, injected, alarm_week, ctx, cfg) -> tuple[dict, list[str]]   # themes, recovery
slice_context(setup, cfg) -> dict   # anchor-slice transactions (any background)
alarm_themes(setup, cache, stream, alarm_week, ctx, cfg) -> tuple   # slice rows, themes, patterns
setup_from_streams(training, monitored, cfg, mode, kind, seed) -> tuple[Setup, DataFrame]   # any stream
positional_weeks(df, weeks) -> DataFrame   # ISO week_key -> 1-based synthetic_week by position
null_thresholds(con, cfg, mode, kind, detectors) -> DataFrame   # step 9 calibration, any (mode, model)
# src/evaluate.py
censored_delay(results, horizons) -> Series
paired_delay_diff(results, detector_a, detector_b, cluster, n_boot, seed) -> dict   # mean, ci_lo, ci_hi, p
paired_diff(results, value, by, a, b, key, cluster, n_boot, seed) -> dict   # mean of b - a, cluster CI
holm(pvalues) -> Series;  hypothesis_report(results_dir) -> DataFrame   # H1 to H4: statistic, CI, supported
# src/explain.py
significant_patterns(ep, q) -> DataFrame;  group_themes(ep, tx_now, jaccard, examples) -> DataFrame
pattern_rows(ep, tx_now) -> list[ndarray]   # supporting rows per pattern
family_signature(tx_donors, tx_anchor, n_items) -> list[str]
theme_recovered(themes, signature, injected_mask, min_precision) -> bool
# src/freeze.py (step 16)
sha256(path) -> str;  git_commit(repo) -> str   # "-dirty" when tracked files changed
manifest(outputs, root, prov, commit) -> dict   # outputs {path: [inputs]}; frozen only if final
write_manifest(m, path);  check_manifest(path, root) -> DataFrame   # re-hash: ok per file
readable_hypotheses(report, min_pairs) -> DataFrame;  headline(report, min_pairs) -> DataFrame
theme_outcomes(themes, min_precision) -> DataFrame;  reliable_rates(policies, min_benign) -> DataFrame
plain(text) -> str   # 'baseline:b3' -> 'B3'; GLOSSARY: detector and term definitions
# src/policy.py
select(candidates, strategy, budget, random_share, model, ref, themes, seed) -> Index
simulate_labels(df, flip_rate, seed) -> DataFrame;  theme_match(tx, itemsets) -> ndarray
World.__init__   # model, kind, stream, supply, canary, theme_keys on a positional week axis t
retrain_set(world, select_t, delay, extra, cfg) -> DataFrame   # supply + canary + budget, weights
budget_experiment(world, select_t, settings, cfg, seed) -> DataFrame   # vs none, supply, oracle
recall_recovered(r_policy, r_none, r_oracle, min_gap) -> float | None
policy_schedule(name, weeks, alarm_weeks, every) -> list[int]   # selection weeks
run_policy(world, name, select_weeks, eval_weeks, cfg, seed) -> DataFrame   # weekly recall, FPR
# src/inject.py
family_matrix(urls, cfg_features) -> csr_matrix   # L2-normalised hashed char TF-IDF
global_families(phish, k, seed, cfg_features) -> Series
pick_families(fam, weeks, n, min_size, seed, max_share=1.0) -> list[int]
schedule(kind, rate, cfg) -> Series                                  # rate per monitored week
inject(stream, donors, kind, rate, onset, cfg, seed) -> DataFrame    # adds is_injected; donors without replacement
detection(alarms, onset, horizon) -> dict                            # detected, delay, censored_delay, pre_onset
# src/audit.py
form_features(df) -> DataFrame;  shortcut_audit(train, test, cfg) -> float     # ROC-AUC
# src/enrich.py (optional)
rdap_creation(domain, cache) -> date | None;  first_cert_date(domain, cache) -> date | None
```

## 6. config.yaml

```yaml
seed: 42
paths: {raw: data/raw, interim: data/interim, processed: data/processed, results: data/processed/results,
        duckdb: data/processed/phishshift.duckdb, data_log: data/raw/data_log.csv,
        figures: reports/figures, demo: reports/demo, runtime: reports/runtime.csv,
        http_cache: data/interim/http_cache}
sources:
  openphish_repo: https://github.com/openphish/public_feed.git
  openphish_file: feed.txt
  phishdb_repo: https://github.com/Phishing-Database/Phishing.Database.git
  cc_collinfo: https://index.commoncrawl.org/collinfo.json   # static file, fetched once and cached
  cc_data: https://data.commoncrawl.org
  tranco_date_api: https://tranco-list.eu/api/lists/date/{yyyymmdd}
  hf_benign_csv: https://huggingface.co/datasets/Mitake/PhishingURLsANDBenignURLs/resolve/main/PhishBenignDataset.csv
  uci_zip: https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip
study: {start: 2024-10-14, end: 2026-11-01, label_delay_weeks: 4}
layout: {train_weeks: 8, ref_weeks: 12, monitor_weeks: 26}   # chronological runs monitor to study end
modes:
  realistic: {phish_per_week: 200, benign_ratio: 100,     # headline
              chronological_phish_per_week: 90}   # keeps chronological benign reuse in cap (2.98 on 9 crawls)
  dev: {phish_per_week: 1500, benign_ratio: 5}
headline_mode: realistic
scope: {path_bearing_only: true}   # both classes: only URLs with a non-root path or a query
benign: {panel_domains: 2900, panel_tranco_date: 2024-10-14, urls_per_domain: 50,
         rank_buckets: [1000, 10000, 100000, 1000000], train_domain_share: 0.3,
         blend: two_nearest_crawls, max_reuse: 3.0,
         max_blocks_per_domain: 2,   # seeded random subset when a domain spans more index blocks
         prune_unfound: true,        # after the first crawl, query only domains found earlier
         source: panel,              # feasibility (step 1 sample) | panel (finished fetch_pool crawls)
         planned_crawls: 9,          # fetched first, evenly spaced, coarse to fine; then the rest
         include_subdomains: true,   # look up each panel domain's host and all its subdomains
         # The 9 planned crawls split over 3 machines on different networks (decided 2026-11-30).
         # Part 1 holds the first crawl; parts 2 and 3 start from its finished file. Dealt by date,
         # so every part spans the window; fetched in the global coarse-to-fine order.
         fetch_parts: {1: [CC-MAIN-2024-42, CC-MAIN-2026-21, CC-MAIN-2025-30],
                       2: [CC-MAIN-2025-43, CC-MAIN-2025-05, CC-MAIN-2026-34],
                       3: [CC-MAIN-2026-47, CC-MAIN-2025-18, CC-MAIN-2026-08]},
         # a block that still fails after max_retries pauses the fetch for fetch_cooldown_sec, then
         # it resumes from the cache, at most fetch_restarts times (unattended runs)
         fetch_cooldown_sec: 300, fetch_restarts: 100}
phishing: {snapshot_hours_utc: [0, 12], snapshot_tolerance_min: 60,   # OpenPhish harmonisation
           cap_window_days: 30}   # days at each end of the feed used to read the snapshot cap
replication: {min_urls_per_week: 300, train_weeks: 8,
              max_week_factor: 10}   # weeks above 10x the median are backlog dumps: unusable
verify: {feasibility_domains: 200, feasibility_crawls: 2,   # step 1: the first two crawls of the window
         label_check_top: 1000}   # static-set label check: share of URLs on Tranco's top 1,000
shared_hosts: [github.io, sites.google.com, weebly.com, blogspot.com, web.app, firebaseapp.com,
               docs.google.com, dropbox.com, wixsite.com, netlify.app, vercel.app, pages.dev]
network: {rate_per_sec: 1.0, max_retries: 8, backoff_base_sec: 2.0, timeout_sec: 60,
          total_limit_sec: 120, max_redirects: 5, user_agent: PhishShift-research,
          # adaptive politeness: each 429/503 multiplies the host's request gap by slowdown_factor
          # (up to max_gap_sec); each success multiplies it by recovery_factor (down to 1 / rate)
          slowdown_factor: 2.0, recovery_factor: 0.9, max_gap_sec: 5.0,
          # net.get refuses any other host, including on redirects (suffix match on a dot boundary).
          # Git clones use the git binary, not net.get. Add RDAP and crt.sh hosts in step 15.
          allowed_hosts: [commoncrawl.org, tranco-list.eu, huggingface.co, hf.co, archive.ics.uci.edu]}
campaigns: {shingle: 4, jaccard: 0.85, num_perm: 128, max_campaign_share: 0.01, report_top_n: 20}
features: {char_ngrams: [3, 5], char_min_df: 5, char_max_features: 300000, token_min_df: 20,
           hash_features: 1048576, svd_components: 100,
           url_stopwords: [http, https, www, html, htm, php, index, com],
           sensitive_keywords: [login, verify, update, secure, account, banking, confirm]}
model: {val_fraction: 0.2, fpr: 0.01, calibration: isotonic, prior_correction: true,
        h1_last_weeks: 13,   # H1 "last quarter" = the final 13 study weeks
        logreg: {C: 1.0, max_iter: 2000, class_weight: balanced}, hgb: {max_iter: 300},
        prevalence: ["1:10", "1:100", "1:1000"], bootstrap_n: 500}
audit: {features: [https, root_path, trailing_slash, has_query, has_subdomain], auc_min: 0.50,
        auc_max: 0.70}
patterns: {block_weeks: 4, min_class_support: 0.02, max_len: 4, strong_conf: 0.80, strong_g2: 50,
           token_min_count: 20}
families: {k_grid: [5, 8, 10, 12, 15], link_threshold: 0.80, ari_bootstrap: 50, silhouette_sample: 5000}
signals: {risky_top_q: 0.05, novel_top_q: 0.02, ngram_n: 4, ref_centroids_k: 20, d1_top_features: 15,
          uncertainty_band: [0.3, 0.7], psi_bins: 10, psi_top_features: 10}
canary: {n_per_week: 100, stratified_share: 0.5, bands: 10, top_band_oversample: 3, n_boot: 1000}
detect: {recent_weeks: 5, cusum_k: 0.5, cusum_h_default: 4.0, max_false_alarms_per_26w: 1,
         h_tol: 0.01, fused_split: 0.5, recall_drop_d: 0.05,
         calib_seeds: [100, 101, 102, 103, 104, 105, 106, 107, 108, 109],
         check_seeds: [200, 201, 202, 203, 204, 205, 206, 207, 208, 209],
         lead_max_lag: 4, perm_block: 4, n_perm: 1000}
explain: {window_weeks: 4, min_support: 0.005, min_count: 20, min_growth: 5, fdr_q: 0.05, min_rate: 0.10,
          theme_jaccard: 0.5, examples: 3, signature_items: 3, min_theme_precision: 0.5,
          recovery_target: 0.80}
action: {strategies: [random, uncertainty, novelty, pattern, mixed], random_share: 0.2, theme_weight: 2.0,
         budget_label_weeks: 1, retrain_weeks: 8, eval_weeks: 4, seeds: [0, 1, 2], min_recovery_gap: 0.02,
         main: {n_families: 10, type: step, rate: 0.40, budget: 200, flip_rate: 0.0},
         select_after_onset: 2,   # injection runs: labels chosen at onset + 2 weeks
         sensitivity: {n_families: 5, budgets: [100, 500], flip_rates: [0.10], label_delays: [2, 6]},
         policy: {strategy: random, budget: 200, every_weeks: 4},   # labels bought per policy retrain
         max_projected_hours: 24}
inject:
  global_k: 15
  min_family_size: 1000
  max_family_share: 0.2   # a cluster holding more of all phishing is a catch-all, not a family
  onset_monitor_week: 5
  seeds: [0, 1, 2]
  schedules:
    step:   {weeks: 8,  shape: step, horizon: 4}
    ramp:   {weeks: 8,  shape: ramp, horizon: 8}
    slow:   {weeks: 16, shape: ramp, horizon: 16}
    mixed:  {weeks: 8,  shape: step, horizon: 4, n_families: 2}
    benign: {weeks: 8,  shape: step, horizon: 4}
  grids:
    core:    {background: stationary, mode: realistic, models: [logreg], types: [step, ramp],
              rates: [0.05, 0.10, 0.20, 0.40], n_families: 10, detectors: [LF, LF+E1, baselines],
              ablations: [no_slice, risky_only, novel_only, no_s4, no_d1, no_cusum, anchor_only,
                          s1_only, s2_only, s3_only]}
    stress:  {background: stationary, mode: realistic, models: [logreg], types: [mixed, slow, benign],
              rates: [0.20], n_families: 5, detectors: [LF, FUSED, best_baseline]}
    confirm: {runs: [{background: stationary, mode: dev, model: logreg, rate: 0.05},
                     {background: stationary, mode: realistic, model: hgb, rate: 0.10},
                     {background: chronological, mode: realistic, model: logreg, rate: 0.10}],
              types: [step, ramp], n_families: 5, detectors: [LF, best_baseline]}
enrich: {enabled: false, rdap_rps: 1.0, crtsh_rps: 0.5, audit_max_auc: 0.80}
compute: {n_jobs: -1, grid_jobs: 6,   # grid_jobs: families run in parallel (memory-bound)
          alarm_jobs: 5}   # step 13: real LF alarms in parallel (~3 GB per worker; 2 measured 9 GB)
demo: {min_pairs: 10}   # a paired test on fewer pairs is shown as "too few runs to judge"
skeleton: {weeks: 16, train_weeks: 4, ref_weeks: 4, crawls: 2, domains: 200, phish_per_week: 11}
# skeleton benign = the step 1 feasibility sample (no new requests); realistic ratio, scaled volume
```

## 7. Build steps (stop after each)

| # | Build | Acceptance |
|---|---|---|
| 0 | Tree, config, Makefile, requirements, config/log/datalog/net/gitrepo + tests; runtime logging | `make test` green |
| 1 | Clone feeds; Tranco list; `collinfo`; one `cluster.idx`; HF/UCI downloads; feasibility test of 2 crawls x 200 panel domains via index files | `verification_report.md`: sizes, request count, wall time, URLs per domain per bucket, full-run projection of panel yield, request count and **projected reuse factor** for realistic mode in both backgrounds |
| 2 | **Walking skeleton:** the first 16 weeks of OpenPhish, 2 crawls x 200 domains (step 1 sample), 1:100 at 11 phishing per week, layout 4 train / 4 reference / 8 monitored, minimal versions of every stage (canonicalize, exact dedupe, warehouse, both stream views, realistic stream, LR, S1 + B1, CUSUM, one emerging-pattern run, one random-budget retrain), end to end with one `make skeleton` | One command produces a weekly table with recall, S1, B1, CUSUM and alarms for weeks 9 to 16; every module exists with its final signature (simple bodies allowed) |
| 3 | Full timelines (OpenPhish harmonised to 12 h snapshots, Phishing.Database), cap change, campaigns with chaining guard, subsample | Cap-change date; kept snapshots and empty slots per week; weekly unique URLs vs each mode's `phish_per_week` (stop and ask if `dev` cannot be met); weekly counts; no campaign spans two weeks; largest-campaign report (none above `max_campaign_share`); Phishing.Database usable-week count |
| 4 | Full benign panel from index files (fetched in the background since step 1), domain groups; HF/UCI label checks (dataset card + Tranco top-1k share) | URLs per crawl, per bucket and per group; measured reuse factor at or below `max_reuse` in both backgrounds (else stop and ask); both label conventions stored as 1 = phishing |
| 5 | Star schema, both views, both modes, both backgrounds; shortcut audit on `audit.features` | Every week builds in both modes; stationary runs build; tests show no campaign and no benign domain in both training and monitored views; audit ROC-AUC within [0.50, 0.70] |
| 6 | Features, LR + HGB, calibration with prior correction, metrics; decay curve | H1 statistic (fixed-threshold recall) with CI in realistic mode; ranking view and dev-mode curve as confirmation |
| 7 | Rules (class support), families, links, global families for injection | Strong-rule counts per label (phishing rules must exist); k per block; silhouette and ARI; 10 eligible families |
| 8 | All signals (S1 to S4, D1, E1, B1 to B3) per slice and reference; novelty | Signal table for every week; tests prove no label access and that anchor-fitted objects never see reference weeks |
| 9 | Null, CUSUM, `calibrate_h` on stationary calib seeds, tiers; real-drift alarms and lead time on the chronological stream | Threshold table: every detector at or below the cap on calib seeds, and the check-seed rate reported; real-drift alarms per tier; lead-time table |
| 10 | Core injection grid | H2 row: censored-delay difference vs each baseline with CI and Holm; power curves; minimum detectable rates; ablation table |
| 11 | Canary (both halves), FUSED tier with joint calibration, stress grid | H3 row; synthetic check: stratified estimate inside its 95% CI in at least 90% of 200 runs |
| 12 | Emerging patterns on slices, FDR, themes, theme recovery | H4 theme row: recovery rate on step injections at rates of 10% and above |
| 13 | Budget experiments, analyst noise, policies; cost projection first | H4 budget row; policy table; count of runs with undefined recovery |
| 14 | Confirm grid (three runs), replication, sensitivity | Confirmation and replication tables; full `hypothesis_report` |
| 15 | Optional RDAP and crt.sh enrichment + audit | If the enrichment-only audit AUC > 0.80, use it for explanation only |
| 16 | Freeze figures (with a manifest); Streamlit demo | Demo runs offline from `reports/demo/` |
| 17 | `make all` from raw; notebooks execute; README | Runtime recorded; all tests green |

After step 2, each later step replaces skeleton bodies with full implementations without changing
signatures. Never break `make skeleton`; it doubles as the integration test.

## 8. Tests

url_parser, timeline (tiny temp git repo), campaigns (verified edges; chaining report), net (time limit,
retry, cache), benign (mocked `cluster.idx` and blocks; panel fixed across crawls; group assignment
stable and stratified), warehouse (schema, FKs), streams (ratios, blend, seeds, reuse factor; stationary
runs: no campaign or benign domain in both views, excluded family absent), no_leakage (campaigns, URLs and
benign domains never in both train and eval), metrics (fixed-threshold recall, prior correction), features
(no forbidden columns; unseen n-grams counted), patterns (hand-computed 2x2; class-conditional support),
signals (JS bounds; no label access; S4 = q on the anchor), estimate (E1 exact when calibrated; D1 = 0
when nothing changes), canary (stratified estimate unbiased; blind-spot sample drawn only from novel
below t), detect (CUSUM fires on a sustained shift, not on noise; reset after alarm; `calibrate_h` meets
the cap on synthetic noise for both rules; FUSED joint calibration meets the cap; tier truth tables),
evaluate (censored delay; paired difference on synthetic delays; Holm), explain (BH on random patterns
rejects nothing; theme recovery on a planted family), inject (schedules and rates; counts unchanged;
donors never reused), policy (undefined recovery guard), skeleton (`make skeleton` on a tiny fixture
completes in under 2 minutes).

## 9. Known limits

- Label-free signals cannot prove harm; canary labels only reduce this risk.
- H2 is measured on a stationary background built from real URLs. It shows sensitivity to a controlled
  change, not behavior under real drift; the chronological confirm run and the real-drift lead-time test
  cover that, without matched false alarms.
- Thresholds are calibrated on models that include every family, then applied to models with one family
  held out. This applies to every detector equally.
- Drift that leaves URLs looking ordinary (missed and not novel) is in neither slice. LF cannot see it,
  and at 1:100 the stratified canary is too small to see it either.
- E1 understates recall drops (section 4.3) and assumes calibration holds under drift.
- The benign domain split makes evaluation stricter than a deployment that retrains on the same sites.
- Benign URLs are reused across weeks (reuse factor reported); the fixed domain panel limits benign
  variety to the panel's sites with pages (about half of `panel_domains`, so about 1,500).
- OpenPhish is thinned to two snapshots a day for the whole window, so phishing URLs that live less
  than about 12 h are under-represented throughout (but equally so before and after 2025-06-03).
- Results cover URLs with a path or query; bare-domain phishing (`host/`, 46% of OpenPhish URLs) is
  out of scope, because benign collection could not represent root URLs fairly.
- Inputs are URL strings plus optional registry data.
- Injected drift is simulated.
- The OpenPhish public feed is a capped sample and is itself the output of OpenPhish's own detector.
- Replication covers only part of the window.

## 10. Changes from the earlier draft

| Area | Earlier draft | Now | Why |
|---|---|---|---|
| Slices | Drift score on the top 5% by score only | Adds a `novel` slice (top 2% by novelty) and S4 slice share; LF = max over slices and references | A missed family scores low and never entered the risky slice, so LF was blind to harmful drift |
| Threshold calibration | `h` tuned on the real stream, then tested on the same stream | Tuned on stationary null seeds, checked on separate seeds, tested on injection seeds | The real stream drifts (H1), which penalized sensitive detectors; same-stream tuning made false-alarm numbers true by construction |
| H2 background | Real chronological stream | Stationary background (2.5); chronological run kept in confirm grid | Clean definition of false alarms and onset |
| Benign domains | Re-sampled per crawl from a new Tranco list | One fixed panel | Re-sampling changed every benign domain every ~4 weeks: artificial drift |
| Benign leakage | Exact-URL exclusion only | Train/eval domain groups; domain-level exclusion | Phishing was grouped by campaign, benign was not |
| Benign reuse | Unstated | Without replacement, reuse factor reported and capped | Reuse made reference weeks look more alike than later weeks |
| H2 statistic | Median delay difference | Mean censored delay, family-cluster bootstrap, Holm vs each baseline | Integer delays in a 4-week horizon give a degenerate median; pairs share families |
| Rates | 10%, 40% | 5, 10, 20, 40%; rate defined; donors without replacement; min family size 1000 | Low rates separate detectors; the earlier dev confirm run needed 4,800 donors from families of 500 |
| Horizons | 4 weeks for every type | Per type (ramp 8, slow 16) | An 8-week ramp is at half strength at week 4 |
| Slow injection | Sized by "per-week Z < 1" | Fixed 16-week ramp | Z is LF's own statistic, so it was tuned to LF |
| Null | 4-week block bootstrap over 12 weeks | Mean and sd of the 12 weeks; all fitted objects on the anchor | 12 weeks hold 3 blocks; fitting on reference weeks made the null in-sample |
| Canary | 100 stratified labels | 50 stratified + 50 blind-spot (novel, below t) with its own CUSUM; FUSED = LF OR canary, jointly calibrated | At 1:100, 100 stratified labels contain about 0 to 2 missed phishing URLs |
| E1 | Gate in FUSED; drop vs validation recall | Only in LF+E1; drop vs reference E1; limitation stated | E1 barely moves when phishing is missed |
| Rules | Whole-set support 0.5% | Class-conditional support | At 1:100 almost no phishing rule could reach 0.5% whole-set support |
| Explanation | Patterns on the whole stream | Patterns on risky + novel slices; recovery defined | Whole-stream support needs 101 URLs/week; a 40% injection gives 80 |
| H1 metric | Recall at 1% FPR with per-week threshold | Recall at the fixed validation threshold | The per-week threshold uses that week's labels and hides operational decay |
| Budget runs | All core injections x 5 strategies x 3 budgets x 2 flips x 5 seeds | Main + sensitivity subsets, cost check | The earlier draft implied about 6,000 retrains |
| Config | Label delay in two places; fixed `plain_tau` | Single `label_delay_weeks`; `tau` calibrated | One source of truth; fair ablation |
