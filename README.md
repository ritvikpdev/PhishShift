# PhishShift: build branch

A drift monitor for a phishing URL classifier. Each week it reads unlabeled URL traffic, detects that
the model is going stale, explains what changed, and chooses what to label to fix it. The headline
question: at 1 phishing : 100 benign, does the label-free detector catch injected drift earlier than
standard baselines at the same false-alarm rate?

- Design and build order: [docs/2026-11-30-phishshift-design.md](docs/2026-11-30-phishshift-design.md)
- Rules for building (workflow, leakage, safety): [CLAUDE.md](CLAUDE.md)

## Setup

Python 3.15 and git. Everything runs through `make`:

| Command | What it does |
|---|---|
| `make venv` | Create `.venv` and install pinned `requirements.txt` |
| `make test` / `make lint` | pytest (offline, synthetic data) / ruff check + format check |
| `make check-env` | Create data folders, record versions in `reports/env_check.json` |
| `make acquire` | Download sources, run the benign feasibility test, write `reports/verification_report.md` |

`config.yaml` holds every tunable number and must match section 6 of the design doc (a test checks).

## Ground rules

- `data/` is git-ignored: URL lists are never committed. `data/raw/` is immutable, and every download
  is logged by name and sha256 in `data/raw/data_log.csv`.
- No request ever goes to a phishing host. All HTTP goes through `src/net.py`, which refuses hosts
  outside `network.allowed_hosts`, redirects included. Phishing data comes only from git history and
  archive files.
- Wall time and peak memory per step go to `reports/runtime.csv`.

## Progress

| # | Step | Status | Result |
|---|---|---|---|
| 0 | Scaffold | Done | Tree, config, Makefile, base modules (config, log, datalog, net, gitrepo, runtime) |
| 1 | Acquire and verify sources | In progress | Sources downloaded and checked; benign feasibility test running |
| 2 | Walking skeleton | | |
| 3 | Phishing timelines and campaigns | | |
| 4 | Benign domain panel, label checks | | |
| 5 | Warehouse, streams, shortcut audit | | |
| 6 | Models and decay curve (H1) | | |
| 7 | Rules and attack families | | |
| 8 | Signals | | |
| 9 | Detection, threshold calibration | | |
| 10 | Core injection grid (H2, headline) | | |
| 11 | Canary and FUSED tier (H3) | | |
| 12 | Explanation (H4) | | |
| 13 | Labeling budget and policies (H4) | | |
| 14 | Confirmation, replication, sensitivity | | |
| 15 | Optional registry enrichment | | |
| 16 | Results freeze and demo | | |
| 17 | Reproducibility pass | | |

Tests: 58 passing (about 3 s).

## Facts verified so far (2026-11-30)

| Source | Measured |
|---|---|
| OpenPhish feed (git) | 15 MB clone; 12,170 commits to `feed.txt`, 2024-10-12 to 2026-11-30 |
| Phishing.Database (blobless git) | 1.3 MB clone, 2,775 commits; link files move from a top-level file to a split folder on 2025-12-23 |
| Common Crawl | 26 crawls (2024-42 to 2026-47, one neighbour each side of the window); `cluster.idx` about 121 MB per crawl |
| Tranco 2024-10-14 | 1,000,000 domains |
| HuggingFace / UCI | 886,181 / 235,795 rows, as in the design |

## Deviations from the design

- Python 3.15 instead of 3.11; the only interpreter installed (approved).
- `net.get` gained a host allowlist, a redirect limit, and an adaptive per-host slowdown on 429/503
  (Common Crawl throttles steadily). `max_retries` raised from 5 to 8.
- 26 crawls instead of 25: CC-MAIN-2026-47 was published after the design was written.
