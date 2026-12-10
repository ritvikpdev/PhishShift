# PhishShift build. Targets declare their file dependencies so a change reruns only what depends on it.
# Windows: run make from Git Bash; a Windows venv keeps its programs in Scripts/, not bin/.
VENV   := .venv
ifeq ($(OS),Windows_NT)
PYTHON ?= py -3.15
BIN    := $(VENV)/Scripts
EXE    := .exe
else
PYTHON ?= python3.15
BIN    := $(VENV)/bin
EXE    :=
endif
PY     := $(BIN)/python$(EXE)
RUFF   := $(BIN)/ruff$(EXE)
SRC    := $(wildcard src/*.py)

.PHONY: help venv test lint format check check-env acquire fetch-benign skeleton timelines benign warehouse models families signals detection grid stress explain action action-cost confirm freeze demo fetch-part fetch-crawls fetch-status deck-figures deck-pptx feedback paper-figures

help:  ## List targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

$(VENV)/.installed: requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements.txt
	$(PY) -c "import pathlib, sys; pathlib.Path(sys.argv[1]).touch()" $@

venv: $(VENV)/.installed  ## Create .venv and install pinned requirements

test: $(VENV)/.installed  ## Run the test suite (tiny synthetic data, no network)
	$(PY) -m pytest

lint: $(VENV)/.installed  ## ruff check and ruff format --check
	$(RUFF) check .
	$(RUFF) format --check .

format: $(VENV)/.installed  ## Apply ruff formatting and safe fixes
	$(RUFF) format .
	$(RUFF) check --fix .

check: lint test  ## Lint, then test

# Step 0
reports/env_check.json: scripts/run_00_check_env.py config.yaml requirements.txt src/config.py src/runtime.py | $(VENV)/.installed
	$(PY) -m scripts.run_00_check_env

check-env: reports/env_check.json  ## Step 0: verify toolchain, create data folders, record versions

# Step 1 (network: GitHub, Common Crawl, Tranco, HuggingFace, UCI; resumable via data/ caches)
reports/verification_report.md: scripts/run_01_acquire.py config.yaml src/benign.py src/net.py src/gitrepo.py src/datalog.py | $(VENV)/.installed
	$(PY) -m scripts.run_01_acquire

acquire: reports/verification_report.md  ## Step 1: acquire sources, feasibility test, projection

# Step 2: walking skeleton (no network; uses the step 1 feasibility sample). Also the integration test.
reports/skeleton/weekly_table.csv: scripts/run_02_skeleton.py config.yaml $(SRC) | $(VENV)/.installed
	$(PY) -m scripts.run_02_skeleton

skeleton: reports/skeleton/weekly_table.csv  ## Step 2: every stage once, 16 weeks end to end

# Step 3: phishing timelines and campaigns (no network; reads the cloned feeds)
reports/phishing_timelines.md: scripts/run_03_timelines.py config.yaml src/timeline.py src/campaigns.py src/url_parser.py | $(VENV)/.installed
	$(PY) -m scripts.run_03_timelines

timelines: reports/phishing_timelines.md  ## Step 3: OpenPhish + Phishing.Database timelines, campaigns

# Step 4: benign pool summary, projected reuse, static-set label checks (no network)
reports/benign_pool.md: scripts/run_04_benign.py config.yaml src/benign.py src/static_sets.py | $(VENV)/.installed
	$(PY) -m scripts.run_04_benign

benign: reports/benign_pool.md  ## Step 4: benign pool + reuse projection + HF/UCI label checks

# Step 5: warehouse, streams for both backgrounds and modes, shortcut audit (no network)
reports/warehouse_streams.md: scripts/run_05_warehouse.py config.yaml src/warehouse.py src/streams.py src/audit.py src/benign.py reports/phishing_timelines.md | $(VENV)/.installed
	$(PY) -m scripts.run_05_warehouse

warehouse: reports/warehouse_streams.md  ## Step 5: DuckDB warehouse, streams, leakage checks, audit

# Step 6: features, models, calibration, decay curve (H1)
reports/decay.md: scripts/run_06_models.py config.yaml src/models.py src/features.py src/decay.py src/metrics.py reports/warehouse_streams.md | $(VENV)/.installed
	$(PY) -m scripts.run_06_models

models: reports/decay.md  ## Step 6: train once, measure weekly decay, H1 statistic

# Step 7: rules, families, global families for injection (writes family ids to the warehouse)
reports/rules_families.md: scripts/run_07_rules_families.py config.yaml src/patterns.py src/families.py src/inject.py src/features.py reports/warehouse_streams.md | $(VENV)/.installed
	$(PY) -m scripts.run_07_rules_families

families: reports/rules_families.md  ## Step 7: strong rules, block and global families

# Step 8: every signal on every slice and reference
reports/signals.md: scripts/run_08_signals.py config.yaml src/radar.py src/models.py src/features.py src/patterns.py reports/warehouse_streams.md | $(VENV)/.installed
	$(PY) -m scripts.run_08_signals

signals: reports/signals.md  ## Step 8: signal table for every week (chronological + stationary)

# Step 9: threshold calibration on null runs, real drift, lead time
reports/detection.md: scripts/run_09_detection.py config.yaml src/detect.py src/experiment.py src/radar.py reports/signals.md reports/decay.md | $(VENV)/.installed
	$(PY) -m scripts.run_09_detection

detection: reports/detection.md  ## Step 9: calibrated thresholds, real-drift alarms, lead time

# Step 10: core injection grid, the headline H2 test
reports/injection_core.md: scripts/run_10_core_grid.py config.yaml src/inject.py src/evaluate.py src/experiment.py src/detect.py src/radar.py src/explain.py src/patterns.py reports/detection.md | $(VENV)/.installed
	$(PY) -m scripts.run_10_core_grid

grid: reports/injection_core.md  ## Step 10: core injection grid (H2)

# Step 11: canary, FUSED tier and the stress grid (H3)
reports/stress.md: scripts/run_11_stress.py config.yaml src/canary.py src/inject.py src/experiment.py src/detect.py reports/injection_core.md | $(VENV)/.installed
	$(PY) -m scripts.run_11_stress

stress: reports/stress.md  ## Step 11: canary + FUSED, stress grid (H3)

# Step 12: explanation summary (themes are mined inside the core grid, step 10)
reports/explain.md: scripts/run_12_explain.py config.yaml reports/injection_core.md | $(VENV)/.installed
	$(PY) -m scripts.run_12_explain

explain: reports/explain.md  ## Step 12: theme recovery (H4 part 1)

# Step 13: labeling budget and retraining policies (H4 part 2); the cost check runs first
ACTION_SRC := scripts/run_13_action.py config.yaml src/policy.py src/models.py src/canary.py src/experiment.py src/streams.py
reports/action_cost.json: $(ACTION_SRC) reports/explain.md | $(VENV)/.installed
	$(PY) -m scripts.run_13_action --cost

reports/action.md: $(ACTION_SRC) reports/action_cost.json | $(VENV)/.installed
	$(PY) -m scripts.run_13_action

action-cost: reports/action_cost.json  ## Step 13: time one unit, project the full run
action: reports/action.md  ## Step 13: budget experiments and policies (H4 part 2)

# Step 14: confirm grid, replication, sensitivity, hypothesis report (H1 to H4)
reports/confirm.md: scripts/run_14_confirm.py config.yaml src/experiment.py src/evaluate.py src/inject.py src/decay.py reports/stress.md reports/action.md | $(VENV)/.installed
	$(PY) -m scripts.run_14_confirm

confirm: reports/confirm.md  ## Step 14: confirm grid, replication, sensitivity, hypothesis report

# Step 16: figures with a checksummed manifest, and the offline demo bundle
reports/demo/manifest.json: scripts/run_16_freeze.py src/freeze.py reports/confirm.md | $(VENV)/.installed
	$(PY) -m scripts.run_16_freeze

freeze: reports/demo/manifest.json  ## Step 16: freeze figures (manifest) and build the demo bundle
demo: $(VENV)/.installed  ## Step 16: open the demo (offline, reads reports/demo/ only)
	$(BIN)/streamlit$(EXE) run app/streamlit_app.py

# Presentation (docs/presentation/): PNG charts, and the PowerPoint deck rebuilt from the results
deck-figures: | $(VENV)/.installed  ## Deck charts as PNG (docs/presentation/figures/), e.g. for the paper
	$(PY) -m scripts.make_deck_figures

deck-pptx: | $(VENV)/.installed  ## Rebuild docs/presentation/PhishShift_draft.pptx from the results (needs Node.js)
	$(PY) -m scripts.export_deck_data
	cd docs/presentation/build && npm install --no-audit --no-fund && \
	  node build_pptx.js deck_data.json notes.json ../PhishShift_draft.pptx && \
	  (zip -dq ../PhishShift_draft.pptx '*/' || true)  # folder entries break cloud co-editing

# Add-ons after the final run: read its outputs, change none of them
feedback: | $(VENV)/.installed  ## Feedback add-on: base model test table, brand features (reports/feedback/)
	$(PY) -m scripts.run_feedback

paper-figures: | $(VENV)/.installed  ## Paper figures, EDA and results (reports/paper/figures/)
	$(PY) -m scripts.make_paper_figures

# Benign URL pool for step 4. Long (days, Common Crawl throttles) and resumable: rerun to continue.
fetch-benign: | $(VENV)/.installed  ## Fetch the benign panel's URLs for every crawl (resumable)
	$(PY) -m scripts.run_04_fetch_benign

fetch-part: | $(VENV)/.installed  ## One machine's share of the crawls: make fetch-part PART=2
	@test -n "$(PART)" || (echo "usage: make fetch-part PART=1|2|3" && exit 2)
	$(PY) -m scripts.run_04_fetch_benign --part $(PART)

fetch-crawls: | $(VENV)/.installed  ## Named crawls only: make fetch-crawls CRAWLS="CC-MAIN-2025-18"
	@test -n "$(CRAWLS)" || (echo "usage: make fetch-crawls CRAWLS=\"CC-MAIN-...\"" && exit 2)
	$(PY) -m scripts.run_04_fetch_benign --crawls $(CRAWLS)

fetch-status: | $(VENV)/.installed  ## Which planned crawls are finished, and which part each belongs to
	$(PY) -m scripts.run_04_fetch_benign --status
