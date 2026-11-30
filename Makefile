# PhishShift build. Targets declare their file dependencies so a change reruns only what depends on it.
PYTHON ?= python3.15
VENV   := .venv
PY     := $(VENV)/bin/python
RUFF   := $(VENV)/bin/ruff
SRC    := $(wildcard src/*.py)

.PHONY: help venv test lint format check check-env

help:  ## List targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

$(VENV)/.installed: requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements.txt
	touch $@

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
reports/env_check.json: scripts/run_00_check_env.py config.yaml requirements.txt $(SRC) | $(VENV)/.installed
	$(PY) -m scripts.run_00_check_env

check-env: reports/env_check.json  ## Step 0: verify toolchain, create data folders, record versions
