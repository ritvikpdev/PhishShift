# PhishShift: build branch

A drift monitor for a phishing URL classifier. Each week it reads unlabeled URL traffic, detects that
the model is going stale, explains what changed, and chooses what to label to fix it. The headline
question: at 1 phishing : 100 benign, does the label-free detector catch injected drift earlier than
standard baselines at the same false-alarm rate?

- Design and build order: [docs/2026-11-30-phishshift-design.md](docs/2026-11-30-phishshift-design.md)
- Rules for building (workflow, leakage, safety): [CLAUDE.md](CLAUDE.md)
- Plain-language notes for every step (what, why, how, key notes): [docs/NOTES.md](docs/NOTES.md)
- **Presenters start here:** [docs/HANDOFF.md](docs/HANDOFF.md) (setup, final run, deck, what is left); deck draft in [docs/presentation/](docs/presentation/README.md)

## Setup

Python 3.15 and git. Everything runs through `make`. On Windows (no WSL needed):
`winget install Python.Python.3.15` and `winget install ezwinports.make`, then run `make` from Git
Bash; the Makefile finds the venv's programs in `.venv/Scripts/`.

| Command | What it does |
|---|---|
| `make venv` | Create `.venv` and install pinned `requirements.txt` |
| `make test` / `make lint` | pytest (offline, synthetic data) / ruff check + format check |
| `make check-env` | Create data folders, record versions in `reports/env_check.json` |
| `make acquire` | Download sources, run the benign feasibility test, write `reports/verification_report.md` |
| `make skeleton` | Run every stage once on the first 16 weeks (no network); `reports/skeleton/` |
| `make timelines` | OpenPhish + Phishing.Database timelines and campaigns; `reports/phishing_timelines.md` |
| `make benign` | Benign pool tables, projected reuse, HF/UCI label checks; `reports/benign_pool.md` |
| `make warehouse` | DuckDB warehouse, streams for both backgrounds and modes, leakage checks, shortcut audit |
| `make models` | Train once on 8 weeks, weekly decay with CIs, H1 statistic, decay figure |
| `make families` | Strong rules, families per block and global families (writes family ids to the warehouse) |
| `make signals` | Signal table for every week, 3 slices x 2 references |
| `make detection` | Calibrate thresholds on null runs, real-drift alarms, lead time |
| `make grid` | Core injection grid: inject 10 families, compare detectors (H2) |
| `make stress` | Canary + FUSED tier, stress grid: slow, mixed, benign shift (H3) |
| `make explain` | Theme recovery summary (themes are mined inside `make grid`) |
| `make freeze` / `make demo` | Step 16: figures with a checksummed manifest, the offline demo bundle; open the Streamlit demo |
| `make confirm` | Step 14: confirm grid (3 runs), replication on Phishing.Database, static-set sensitivity, hypothesis report |
| `make action-cost` / `make action` | Step 13: time one unit and project the run; then budget experiments and retraining policies (H4) |
| `make fetch-benign` | Fetch the benign panel's URLs for every crawl (days; rerun to resume) |
| `make fetch-part PART=n` | One machine's share of the 9 planned crawls (3 machines on different networks) |
| `make fetch-crawls CRAWLS="..."` | Named planned crawls only (a crawl moved to another machine) |
| `make fetch-status` | Which planned crawls are finished, and which part each belongs to |
| `make deck-pptx` / `make deck-figures` | Rebuild `docs/presentation/PhishShift_draft.pptx` from the results (needs Node.js) / the same charts as PNG in `docs/presentation/figures/` |

`config.yaml` holds every tunable number and must match section 6 of the design doc (a test checks).

## Splitting the download over three machines

The 9 planned Common Crawl crawls are split into three parts (`benign.fetch_parts`), each run on a
machine with its own internet connection, because Common Crawl throttles per connection. Part 1
(this Mac) fetches the first crawl; parts 2 and 3 start from its finished file
(`data/interim/benign/urls/CC-MAIN-2024-42.parquet`) and the panel (`data/interim/benign/panel.parquet`,
checked against the one they rebuild), shared through a private folder. Splitting changes
nothing in the results: later crawls only look up domains found in the first one. Plain-language
guide for the helpers: [docs/DOWNLOAD_HELPERS.md](docs/DOWNLOAD_HELPERS.md).

## Running on another machine

Code comes from GitHub; data does not. `data/` is git-ignored on purpose: it holds real phishing URL
lists (never committed, especially to a public repository) and grows to several GB.

1. Get the code and environment (Python 3.15 and git required):
   ```bash
   git clone https://github.com/ritvikpdev/PhishShift.git && cd PhishShift
   git checkout build
   make venv && make test
   ```
2. Bring the data, by one of three routes:

   | Goal | What to copy from the old machine | Size |
   |---|---|---|
   | **Rerun the analysis** (recommended, after the benign download finishes) | `data/raw/git`, `data/raw/tranco`, `data/raw/huggingface`, `data/raw/uci`, `data/raw/commoncrawl/collinfo.json`, `data/raw/data_log.csv`, `data/interim/benign/`; everything else is rebuilt from these | ~300-400 MB |
   | Continue the Common Crawl download there | the above plus `data/interim/http_cache/` and `data/raw/commoncrawl/` (the fetch resumes where it stopped) | ~1-8 GB |
   | Start from zero | nothing: `make acquire` (~30 min), then `make fetch-benign` (~2 days) | - |

   Pack on the old machine, copy the file by external drive, AirDrop or a private cloud folder (not
   GitHub), and unpack inside the cloned folder:
   ```bash
   # old machine, in the project folder
   tar -czf phishshift-data.tgz data/raw/git data/raw/tranco data/raw/huggingface data/raw/uci \
       data/raw/commoncrawl/collinfo.json data/raw/data_log.csv data/interim/benign
   # new machine, in the cloned project folder
   tar -xzf phishshift-data.tgz
   ```
3. Rebuild and run: `make check-env`, then the step targets in order (`make timelines`, `make benign`,
   `make warehouse`, `make models`, `make families`, `make signals`, `make detection`, `make grid`,
   `make stress`). `data/raw/data_log.csv` records a sha256 fingerprint of every raw file, so a copied
   file can be checked against it.

## Ground rules

- `data/` is git-ignored: URL lists are never committed. `data/raw/` is immutable, and every download
  is logged by name and sha256 in `data/raw/data_log.csv`.
- No request ever goes to a phishing host. All HTTP goes through `src/net.py`, which refuses hosts
  outside `network.allowed_hosts`, redirects included. Phishing data comes only from git history and
  archive files.
- Wall time and peak memory per step go to `reports/runtime.csv`.
- **Benign source switch:** `benign.source` in `config.yaml` picks the real Common Crawl URLs in use:
  `feasibility` (step 1 sample) or `panel` (crawls the fetch has finished; set since 2026-12-02). Every
  result records its provenance and is **provisional** until the full panel (all 26 crawls) is in;
  final numbers come from rerunning with `benign.source: panel`.

## Progress

| # | Step | Status | Result |
|---|---|---|---|
| 0 | Scaffold | Done | Tree, config, Makefile, base modules (config, log, datalog, net, gitrepo, runtime) |
| 1 | Acquire and verify sources | Done | All sources downloaded; feasibility test: [report](reports/verification_report.md) |
| 2 | Walking skeleton | Done | `make skeleton`: every stage once on 16 weeks; [weekly table](reports/skeleton/weekly_table.md) |
| 3 | Phishing timelines and campaigns | Done | `make timelines`: [report](reports/phishing_timelines.md) |
| 4 | Benign domain panel, label checks | Done (provisional numbers) | `make benign`: [report](reports/benign_pool.md); rerun on the full panel |
| 5 | Warehouse, streams, shortcut audit | Done (provisional numbers) | `make warehouse`: [report](reports/warehouse_streams.md); audit ROC-AUC 0.642 after scoping to URLs with a path |
| 6 | Models and decay curve (H1) | Done (provisional numbers) | `make models`: [report](reports/decay.md); FPR on unseen benign is about 21% until the panel arrives |
| 7 | Rules and attack families | Done | `make families`: [report](reports/rules_families.md); 10 families picked for injection |
| 8 | Signals | Done (provisional numbers) | `make signals`: [report](reports/signals.md); S1-S4, D1, E1, B1-B3 per slice and reference |
| 9 | Detection, threshold calibration | Done (provisional numbers) | `make detection`: [report](reports/detection.md); thresholds matched to 1 false alarm per 26 weeks |
| 10 | Core injection grid (H2, headline) | Done (provisional numbers) | `make grid`: [report](reports/injection_core.md); 240 injected runs |
| 11 | Canary and FUSED tier (H3) | Done (provisional numbers) | `make stress`: [report](reports/stress.md); stratified canary CI undercovers at 50 labels |
| 12 | Explanation (H4) | Done (provisional numbers) | `make explain`: [report](reports/explain.md); theme recovery 53% (target 80%) |
| 13 | Labeling budget and policies (H4) | Done (provisional numbers) | `make action`: [report](reports/action.md); recovery undefined in most runs (see deviations) |
| 14 | Confirmation, replication, sensitivity | Done (provisional numbers) | `make confirm`: [report](reports/confirm.md), [all hypotheses](reports/hypotheses.md) |
| 15 | Optional registry enrichment | | |
| 16 | Results freeze and demo | Done (provisional; refreeze after the final run) | `make freeze`, `make demo`: [figures manifest](reports/figures/manifest.json), app reads `reports/demo/` only |
| 17 | Reproducibility pass | | |

Tests: 374 passing (about 27 s; the demo app tests take 10 s), including a contract test that every function in design section 5
exists with its documented parameters, and the skeleton on a synthetic fixture.

## Facts verified so far (2026-11-30)

| Source | Measured |
|---|---|
| OpenPhish feed (git) | 12,170 commits, 2024-10-12 to 2026-11-30. Cadence: about every minute until 2025-06-03, every 12 h after. Snapshot cap 500 -> 300 on 2025-04-22; outage in 2025-W17/W18 |
| OpenPhish timeline (thinned to 00:00/12:00 UTC) | 1,478 snapshots; 375,476 URLs; 343,272 campaigns (largest 0.09%); 617 to 6,990 URLs a week (median 3,198) |
| Phishing.Database (blobless git) | 2,775 commits; link files move to a split folder on 2025-12-23; 1.65 M URLs; 42 usable weeks (4 backlog-dump weeks excluded) |
| Common Crawl | 26 crawls (2024-42 to 2026-47, one neighbour each side of the window); `cluster.idx` 116-123 MB per crawl; throttles with frequent 503s |
| Tranco 2024-10-14 | 1,000,000 domains |
| HuggingFace / UCI | 886,181 / 235,795 rows. Labels decided from overlap with known phishing domains: HuggingFace 1 = phishing (no URL schemes); UCI 0 = phishing. Stored as 1 = phishing |
| Benign feasibility (200 domains x 2 crawls) | About 50% of panel domains have HTML pages; about 9.5 URLs kept per domain (cap 20); 98.5% of URLs new between adjacent crawls |
| Full benign projection | 260,000 index requests, about 650 h at today's throttled rate; reuse 1.73 (chronological), 1.0 (stationary), both within the cap of 3 |

**Decided 2026-11-30:** OpenPhish is thinned to the snapshots nearest 00:00 and 12:00 UTC for the
whole window. The benign panel is 2,900 domains x 50 URLs, and later crawls query only domains found
earlier. That fetch runs in the background: `make fetch-benign` (resumable; log in
`data/interim/benign/fetch.log`). For the 3-day deadline, 9 evenly spaced crawls are fetched first,
coarse to fine (Oct 2024, Nov 2026, Oct 2025, Apr 2025, May 2026, Jan 2025, Jul 2025, Feb 2026,
Aug 2026); results become final once all 9 are in. Priority: H1 + H2 final; then H4, then H3.

## Deviations from the design

- Python 3.15 instead of 3.11; the only interpreter installed (approved).
- `net.get` gained a host allowlist, a redirect limit, and an adaptive per-host slowdown on 429/503
  (gap doubles per 503, capped at 5 s). `max_retries` raised from 5 to 8.
- `data_log.csv` keys files by path under `data/raw` (every crawl has a file named `cluster.idx`).
- 26 crawls instead of 25: CC-MAIN-2026-47 was published after the design was written.
- **Scope: URLs with a path or query only, both classes** (`scope.path_bearing_only`). Root-only URLs
  were 0.2% of benign but 43% of phishing (a collection artifact); with them the shortcut audit
  failed (0.795), without them it passes (0.642). Bare-domain phishing is out of scope.
- **Subdomains:** the Common Crawl lookup first matched exact hosts only, so benign URLs almost never
  had a subdomain (0.1% vs 60.4% of phishing). Lookups now cover each domain's subdomains too
  (`benign.include_subdomains`, about 10% more requests); the audit checks `has_subdomain`.
- Skeleton scaled down: step 1 benign sample (200 domains), 11 phishing a week at 1:100, layout
  4 train / 4 reference / 8 monitored weeks.
- **Step 13 (provisional):** recall recovered is undefined in 90% of injection runs and 98% of
  real-alarm runs: the oracle retrain has *lower* recall than no retrain at its own threshold. The
  retrained models' FPR, and recall at a matched 1% FPR (reported alongside), cannot be measured on
  the stand-in pool: its 66 eval domains are nearly all seen through canary and budget labels.
  Recorded, not tuned; revisit on the panel (about 1,400 eval domains). Policy retrains buy 200
  random labels; alarm retrains use the step 9 alarm weeks (detection is not re-simulated after a
  retrain).
- **Step 14:** UCI's benign URLs are all root-only, so the UCI sensitivity run is skipped (out of
  scope). Replication takes Phishing.Database's usable weeks in order (gaps skipped) and groups
  campaigns within its 100-a-week sample. The chronological confirm run uses the step 9 thresholds,
  whose LF null rate on check seeds is 1.8 per 26 weeks (above the cap; re-check on the panel).
- **S2 is constant at 1:100 (6-crawl panel test, provisional):** rules such as `SUBDOMAINS=0 ->
  benign` pass the 0.80 confidence bar from the class prior alone and explain every URL, so S2 is 0
  on every stationary week. A detector with no finite null z gets no threshold (NaN, never alarms)
  and is listed but excluded from H2's "every baseline" verdict; LF averages its finite signals
  (S1, S3, S4, D1). Decided 2026-12-02 (user): report, do not redesign S2.
- **Real-timeline alarms (6-crawl test):** LF alarms in 72 of 87 weeks, the baselines in 76 to 86
  (B1: 0). The benign web drifts across crawls and the CUSUM re-fires every week once z stays above
  k + h. Kept as designed (user, 2026-12-02); step 13 runs its alarm experiments in parallel
  (`compute.alarm_jobs`).
- **CC-MAIN-2026-08 was fetched without pruning** (part 3 machine): it holds 111 domains (1,552
  URLs) not found in the first crawl, and in no other crawl. `load_benign_pool` now applies
  `prune_unfound` on load (domains found in the first crawl only), so every machine gets the same
  1,978-domain panel. Decided 2026-12-03 (user).
- **Chronological runs use 90 phishing a week** (9,000 benign, 1:100), not 100: on the 9-crawl
  panel 100 a week projects a benign reuse of 3.31, above `max_reuse` 3.0; 90 gives 2.98.
  Stationary runs (H2) keep 200 a week (reuse 1.73). Decided 2026-12-03 (user).
- Signatures: `build_stream` and `build_stationary_run` take `cfg`; `emerging_patterns` takes
  `max_len`; `engineered` takes `keywords`. Registered domains use `tldextract` with its bundled,
  offline suffix list.
