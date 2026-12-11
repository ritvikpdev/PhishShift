# PhishShift

A weekly drift monitor for a phishing URL classifier. Phishing campaigns change hosting, domains
and URL templates every few weeks, so a model trained once slowly stops catching them, and nobody
notices because missed phishing is never reported. PhishShift reads each week's **unlabeled** URL
traffic and:

1. **Detects** that the model is going stale, with a label-free detector (LF) that watches the
   model's riskiest and most novel URLs and raises a CUSUM alarm.
2. **Explains** what changed, as URL patterns (FP-Growth itemsets) merged into themes.
3. **Acts**: chooses which URLs to label and retrains the model.

Data: 107 weeks (Oct 2024 to Nov 2026) of real phishing from the OpenPhish feed history and benign
pages from 9 Common Crawl crawls, mixed at 1 phishing : 100 benign.

## Features

- URL classifier (logistic regression and HistGradientBoosting) with a fixed 1% false-positive threshold
- Label-free signals (n-gram divergence, rule coverage, novelty, feature PSI) and baselines B1 to B3
- Drift injection: real attack families (k-means clusters) planted into a drift-free background
- Matched false-alarm calibration (at most one false alarm per 26 weeks) and censored detection delay
- Canary labels, labeling strategies and retraining policies
- Brand-similarity features (brand in path, brand in domain, look-alike domains)
- Offline Streamlit demo of the results

Main results: recall at the fixed threshold fell 33.6 points over the study; LF detected planted
attacks sooner than every baseline on average (significantly for two of five); retraining at LF
alarms matched weekly retraining with 39% fewer retrains and labels.

## Set up locally

Needs Python 3.15, git and make. On Windows: `winget install Python.Python.3.15` and
`winget install ezwinports.make`, then use Git Bash.

```bash
git clone https://github.com/ritvikpdev/PhishShift.git
cd PhishShift
git checkout build
make venv          # create .venv and install pinned requirements
make check         # lint + tests (offline, synthetic data, about 30 s)
```

Get the data. The quickest way is the archive in [data_archive/](data_archive/README.md). It is
the full `data/` folder from the final run, and it holds live phishing URLs:

```bash
cat data_archive/phishshift-data.tar.xz.part-* | tar -xJf -   # creates data/
```

Or rebuild it from the sources:

```bash
make acquire       # download the sources (about 30 min)
make fetch-benign  # benign pages from Common Crawl (about 2 days; rerun to resume)
```

Run the pipeline and open the demo:

```bash
make freeze        # every step, final figures and the demo bundle (about 7 hours)
make demo          # Streamlit demo, reads reports/demo/ only
```

Walk through the results in the notebook (needs `data/` and the `reports/` that `make freeze`
writes; it runs in about 30 s and redraws the paper's figures):

```bash
.venv/bin/python -m pip install jupyter      # on Windows: .venv/Scripts/python
.venv/bin/jupyter notebook notebooks/primary/PhishShift_Notebook.ipynb
```

`make help` lists every step; each one can also be run on its own (`make models`, `make grid`, ...).
Every tunable number and seed is in `config.yaml`.

## Layout

```
src/        pipeline modules (tested)        scripts/  one entry script per step
tests/      pytest, synthetic data           app/      Streamlit demo
config.yaml every setting                    reports/  results and figures; written by make, not in git
docs/       design doc and step notes        data/     git-ignored; restore from data_archive/
notebooks/  primary/PhishShift_Notebook.ipynb: walkthrough that redraws the paper's figures
```

## Safety

No request is ever sent to a phishing host: all HTTP goes through `src/net.py`, which only allows
listed hosts. Phishing URLs come from git history and archives, and every URL shown in a report is
defanged (`hxxp`, `[.]`).

More detail: [design doc](docs/2026-11-30-phishshift-design.md), [step notes](docs/NOTES.md).
