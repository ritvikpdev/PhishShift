# PhishShift: Claude Code Instructions

Loaded automatically every session. The full design and build order are in
`docs/2026-11-30-phishshift-design.md`. Build only from that document.

**Headline question (everything serves this):** in realistic traffic (1 phishing : 100 benign), does the
label-free detector catch injected drift earlier than standard baselines at the same false-alarm rate?

## Project

A drift monitor for a phishing URL classifier. Each week it reads **unlabeled** URL traffic and:
detects that the model is going stale, explains what changed, and chooses what to label to fix it.
Hypotheses (defined in design section 0; report all, whatever the outcome):
- **H1 Decay:** a classifier trained once loses recall at its fixed 1%-FPR threshold.
- **H2 Detect (headline):** the label-free detector (LF) detects injected drift sooner than each baseline
  at a matched false-alarm rate (stationary background, censored delay).
- **H3 Canary:** canary labels add detection beyond LF on slow drift, at the same false-alarm rate.
- **H4 Explain and act:** themes recover injected changes; targeted labels beat random ones.

Always report LF results on their own before any result that uses canary labels.

## Workflow (mandatory)

1. Find the first unchecked step in the design doc's **Progress** list.
2. Implement only that step: code in `src/`, entry point in `scripts/`, tests in `tests/`.
3. Run `make test` and the step's acceptance check. Fix failures.
4. Tick the step, add one dated line to **Build log** in the design doc, and update `README.md`
   (build branch): the Progress table, verified facts, and any setup or deviation change. Keep it
   short. The `main` branch README is plain-language only; change it only when asked.
   Also add the step to `docs/NOTES.md`: plain-language What / Why / How (about half a page, with
   examples), a short Terms box, decisions made in the step, results marked provisional until
   final, and one Key note to remember.
5. Commit the step on the `build` branch (never on `main`): `make lint` and `make test` green first,
   one commit per step. Message: a short imperative title naming the work (e.g. `Scaffold project`,
   `Build phishing timelines`), never step numbers or the word "step", plus a short body.
   Never commit `data/` or `.venv/`. Never push: the user reviews the commits and pushes them.
6. Stop and report: what was built, files changed, test results, the numbers the step asks for,
   and any deviation from the design. Wait for the human before the next step.
7. If the design is ambiguous or wrong, ask. Do not silently redesign.

**Deadline sprint (agreed 2026-11-30; final results due 2026-12-03):** build steps back to back
instead of waiting after each one. Every step is still tested, logged and committed separately,
and the user reviews the commits. Still stop and ask for design questions, failures, or anything
that would change results. Priority: H1 + H2 final on the planned crawls; H4, then H3, only if
time allows. Chronological runs use 90 phishing a week (1:100) to keep benign reuse within cap
(2.98 on the 9-crawl panel; 100 a week gave 3.31).

## Hard rules

**Safety**
- Never send any request to a phishing URL or phishing host: no HTTP, no DNS, no WHOIS on the host,
  no screenshots. Allowed: git history, archive files, index metadata, registry APIs (RDAP, crt.sh)
  queried by registered domain.
- Any URL shown anywhere (logs, notebooks, figures, demo) goes through `url_parser.defang()`.
- `data/` is git-ignored. Never commit URL lists.

**Files**
- `data/raw/` is immutable. Log every download in `data/raw/data_log.csv` via `src/datalog.py`
  (key: path under `data/raw` + sha256).
- Ask before deleting or overwriting files outside `data/interim/`, `data/processed/`, `reports/`.

**Leakage**
- Chronological splits only. No shuffled train/test splits for results. The one exception is the
  stationary background of the injection experiments (design 2.5): whole campaigns and benign domain
  groups are assigned to synthetic weeks, so training and evaluation never share a campaign or a domain.
- Phishing near-duplicates are grouped into campaigns; each campaign is locked to its earliest week.
- Benign domains are split once into `train` and `eval` groups. Models train only on `train`-group benign
  (plus canary and budget labels); detectors and evaluation see only `eval`-group benign.
- Evaluation drops every URL (phishing or benign) seen in that model's training data, and every benign URL
  whose domain was in that model's training data.
- Never use as features: source, feed name, Tranco rank, crawl id, or anything describing where a URL
  came from.
- Everything fitted (scalers, vectorizers, IDF, bins, calibration, rules, centroids, slice cutoffs) is fit
  on the training window or its unlabeled anchor stream only. The reference window is used only to
  estimate each signal's null mean and sd.
- Signals S1 to S4, D1, E1, novelty and baselines B1 to B3 must never read `label`. Enforce in code.
- Thresholds come from validation data, reference windows, or stationary null calibration seeds, never
  from test labels or injection runs.

**Reproducibility**
- Every tunable number lives in `config.yaml`. No magic numbers.
- Every random function takes an explicit `seed`.
- Pipeline logic in `src/` (tested). `scripts/` write outputs. Notebooks only read outputs and plot.
- Every result records its benign provenance (`benign.benign_provenance`). Results are
  `provisional` until the benign source is the complete panel; never present provisional numbers
  as findings, and label them provisional wherever they are shown.

## Performance rules

- Partition streams, features and scores as parquet by `week_key`; each step reads only the weeks it needs.
- Cache per (run_id, week): features, scores, signals. Never recompute upstream work inside an experiment.
- Text matrices stay SciPy CSR; never densify. Fit vectorizers once per training window and reuse.
- No Python loops over rows: vectorized pandas, NumPy, DuckDB SQL. Loop over weeks, not URLs.
- Retrain once per (family, mode, model); all detector variants and rates reuse those scores.
- Run independent jobs (families, seeds, variants) in parallel with `joblib`, `n_jobs` from config.
- `make` targets declare file dependencies so a change reruns only what depends on it.
- Log wall time and peak memory per step to `reports/runtime.csv`.

## Conventions

- Python 3.15 (`.venv`, created by `make venv`), type hints, short docstrings. pandas / NumPy / SciPy CSR at module boundaries.
- Signatures in the design doc are contracts. If one must change, update the doc in the same step.
- `logging`, not print. Log row counts at every filter (in, dropped, reason).
- Network: only through `src/net.get`, which refuses hosts outside `network.allowed_hosts` (also on
  redirects). Cache every response, resumable, retry with backoff on 429/5xx, per-request total time
  limit, polite rate from config.
- Tests use tiny synthetic data, no network, run in seconds. `ruff format` and `ruff check` clean.

## Layout

```
config.yaml  Makefile  requirements.txt  pyproject.toml  CLAUDE.md
docs/        design doc
src/         modules listed in the design doc
scripts/     run_*.py, one per build step, called by make
notebooks/   primary/ (plots from results), secondary/ (exploratory, each with a note)
tests/       pytest
app/         streamlit_app.py, reads reports/demo/ only
data/        raw/ interim/ processed/   (git-ignored)
reports/     figures/ demo/
```
