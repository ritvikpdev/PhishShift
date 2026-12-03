# Hand-off: finishing PhishShift and presenting it

For the three presenters. Written 2026-12-02 (about 11:00 UTC). Read this top to bottom once.

| When | What |
|---|---|
| **Thu 3 Dec, evening (EDT)** | 10 to 12 minute talk plus 3 minutes of questions (Speakers A, B and C) |
| **Fri 11 Dec** | Submit final slides (with demo screenshots), the codebase and the paper |

Rubric: Presentation 15, Methodology 15, Creativity 5; Paper 15, Methodology 10, Codebase 10.

## 1. Where things stand

| Piece | State |
|---|---|
| Code | Steps 0 to 14 and 16 built, tested (390 tests) and committed on `build`. Step 15 skipped (optional); step 17 (reproducibility pass) not done. |
| Benign data | **6 of 9** Common Crawl snapshots in hand. Missing: `CC-MAIN-2026-34` (part 2 helper, expected about 17:30 UTC on 2 Dec), `CC-MAIN-2026-47` and `CC-MAIN-2026-08` (part 3 helper, status unknown). |
| Results | Everything in `reports/` and the deck is **provisional** (6 of 9 snapshots, or the older stand-in sample). Results become **final** only when all 9 are in and the pipeline is rerun. |
| Deck | First draft: [docs/presentation/PhishShift_draft.pptx](presentation/README.md), numbers from the 6-snapshot test run. |
| Demo | Streamlit app, `make demo`; reads `reports/demo/` only, rebuilt by `make freeze`. |

**Fallback:** if the final run is not finished by **Thu 12:00 EDT**, present the draft's 6-snapshot
numbers, labelled "provisional (6 of 9 snapshots)", as the slides already are. The story and methods
do not change, only the numbers.

## 2. Ground rules (do not skip)

- **Never open, visit or look up a phishing URL or host** (no browser, no curl, no DNS or WHOIS). The
  code only reads archives and index files.
- **Never put a raw phishing URL anywhere** (slides, paper, chat, screenshots). Show patterns
  ("subdomains on pages.dev"), counts, or defanged text from `src/url_parser.defang()`.
- **Never commit `data/`** or share it publicly: it holds real phishing URL lists. Pass it only
  through a private folder.
- Every tunable number is in `config.yaml`; a test checks it against section 6 of the design doc.
- Results are provisional until all 9 snapshots are in; never present a provisional number as
  final.
- Agree with Ritvik how changes come back (suggested: your own branch, Ritvik reviews and merges).

## 3. Set up (once, about 15 minutes)

Needs Python 3.15, git, `make` (Mac or Linux; on Windows see README "Setup"), **16 GB of RAM or more** (24 GB
measured comfortable) and about 5 GB of disk.

```bash
git clone https://github.com/ritvikpdev/PhishShift.git && cd PhishShift
git checkout build
make venv && make test          # 390 tests, under a minute
```

Get **`phishshift-data.tgz`** (about 350 MB) from Ritvik's private folder and unpack it inside the
project folder:

```bash
tar -xzf phishshift-data.tgz    # creates data/raw/... and data/interim/...
make check-env
make fetch-status               # should list the snapshots in hand ("done")
```

Ritvik makes the bundle on his Mac with:

```bash
tar -czf phishshift-data.tgz --exclude='*.log' data/raw/git data/raw/tranco data/raw/huggingface \
    data/raw/uci data/raw/commoncrawl/collinfo.json data/raw/data_log.csv data/interim/benign \
    data/interim/phish
```

## 4. Add the last snapshots as they arrive

Each missing snapshot comes as one file, for example `CC-MAIN-2026-34.parquet`. Put it in
`data/interim/benign/urls/` **with exactly that name**, then run `make fetch-status`. When it says
**`planned crawls finished: 9 of 9`**, start the final run.

Quick check of a new file (prints counts, no URLs):

```bash
.venv/bin/python -c "
import sys, pandas as pd
d = pd.read_parquet(sys.argv[1]); per = d.groupby('domain').size()
print(d['crawl_id'].unique(), len(d), 'rows', d['domain'].nunique(), 'domains', 'max/domain', per.max(),
      'nulls', int(d[['url','domain']].isna().sum().sum()), 'dups', int(d.duplicated(['domain','surt']).sum()))
" data/interim/benign/urls/CC-MAIN-2026-34.parquet
```

Expect one crawl id matching the file name, about 60,000 to 78,000 rows, 1,600 to 1,900 domains,
at most 50 per domain, and 0 nulls and 0 duplicates.

## 5. Run everything (about 8 hours on a 10-core, 24 GB Mac)

Start a smoke test **now** with the snapshots you have (about 15 minutes; it proves your setup
works):

```bash
make timelines warehouse families models
```

**Final run, once 9 of 9 are in.** On a Mac, `caffeinate -dimsu` keeps it awake: keep the lid open
and the charger in.

```bash
caffeinate -dimsu make timelines warehouse families benign   # steps 3, 5, 7, 4 (~10 min)
caffeinate -dimsu make freeze                                # steps 8, 6, 9 to 14, 16 (~7 to 8 h)
make deck-pptx                                               # rebuild the deck's charts and key numbers (needs Node.js)
```

`make freeze` does not run steps 4 and 7, which is why the first line does. Step 7 must run
after the warehouse (step 5) and before the grid (step 10).

| Step | Make target | Time in the 6-snapshot test |
|---|---|---|
| 3, 5, 7, 4 | `timelines warehouse families benign` | about 10 min |
| 8 signals | in `freeze` | 9 min |
| 6 models | in `freeze` | 5 min |
| 9 detection | in `freeze` | 14 min |
| 10 core grid (H2) | in `freeze` | 52 min with 3 jobs (4 now) |
| 11 stress (H3) | in `freeze` | 34 min |
| 13 labeling and policies (H4) | in `freeze` | cost check about 38 min, then about 3 to 4 h |
| 14 confirm and hypotheses | in `freeze` | about 1.5 h (estimate) |
| 16 freeze and demo bundle | in `freeze` | seconds |

**Less than 24 GB of RAM:** before starting, set `compute: {grid_jobs: 2, alarm_jobs: 2}` in
`config.yaml`. It changes only speed, not results, but it makes the run longer (about 12 hours).
That edit makes one test fail (the config must match the design doc), which is expected; undo it
before committing.

**If a step fails:** the run stops at that step. Read the last lines of the output, fix the cause,
and run the same `make` line again: finished steps are skipped. Wall time and peak memory per step
are in `reports/runtime.csv`.

**Check the run is final:** `reports/hypotheses.md` and every report's first lines must say
`Benign data: final`. If one says `provisional`, a snapshot is missing.

## 6. Update the deck (Thu morning)

The deck is **`docs/presentation/PhishShift_draft.pptx`** (PowerPoint, Keynote or Google Slides;
speaker notes for A, B and C are in each slide's notes).

1. **Charts and key numbers, automatically (recommended):** `make deck-pptx` rebuilds the file from
   the final results: all six charts, the H1 numbers (slide 7), the H2 bar values and verdict
   (slide 10) and the alarm counts (slide 11). It needs Node.js (`node -v`; install from
   nodejs.org if missing). **It overwrites the .pptx**, so run it before editing the file by hand,
   or copy your edits across afterwards. To change slide text for good, edit
   `docs/presentation/build/build_pptx.js` (slides) or `build/notes.json` (speaker notes).
   Without Node.js: `make deck-figures` writes the same charts as PNG to
   `docs/presentation/figures/`; paste them over the charts in PowerPoint.
2. **Check and update by hand** every number in square brackets and every number in this table:

| Slide | Number | Where to read it |
|---|---|---|
| 4 Data | 375,476 phishing URLs; 1.65M Phishing.Database | `reports/phishing_timelines.md` (unchanged) |
| 5 Hosting | vercel.app 8%, 19%, 1% | `make deck-figures` output (unchanged: phishing only) |
| 6 Fair test | audit AUC 0.675; trait percentages | `reports/warehouse_streams.md`, "Shortcut audit" |
| 7 Decay (H1) | 70% to 40%; drop 30 (CI 22 to 37); tree 24; 1:5 mix 34 | `reports/decay.md`, H1 table |
| 10 H2 | 6.0 vs 4.7 / 4.9 weeks; which baselines LF beats; verdict | `reports/injection_core.md`, H2 and Detectors tables |
| 11 Real traffic | 72 of 87 LF alarm weeks; B2 76, B3 77 | `reports/detection.md`, "Real drift" |
| 12 Explain (H4) | 72% of alarmed runs, 23% overall; labeling result | `reports/explain.md`; `reports/action.md` |
| 14 Takeaways | each claim | the slides above |
| 15 Limits | replication on Phishing.Database; H3 | `reports/confirm.md`; `reports/stress.md` |
| All | every hypothesis verdict | `reports/hypotheses.md` |

3. Remove "Provisional" from footers only if the reports say `final`.
4. Fill the placeholders: team names (slide 1), repository link (slide 15), the labeling result
   (slide 12), the replication line (slide 15).
5. **Check the takeaways still follow from the final numbers.** If H2 or H1 changes direction,
   rewrite the takeaway, don't keep the old story.

## 7. Demo and screenshots

```bash
make demo        # opens the Streamlit app in a browser (after make freeze)
```

Walk-through (2 minutes, script in slide 13's notes): Overview cards, Real timeline, "What changed
at an alarm?", Planted attacks. Take a screenshot of each of the four tabs into
`docs/presentation/screenshots/` and add them as backup slides after slide 13: the projector or
laptop may fail, and the Dec 11 submission requires demo screenshots.

## 8. Rehearse

- The draft runs about **14 minutes**; the slot is 10 to 12. Trim first: slide 9 (planted attacks,
  shorten to one sentence on slide 10) and slide 6 (fair test, keep only the audit line).
- Two timed run-throughs with the demo, Thursday afternoon. Test the room projector if possible.
- Q&A cheat sheet: [docs/presentation/QA.md](presentation/QA.md). Each speaker should be able to
  answer the questions on their own slides.

## 9. What is left after Thursday (for 11 Dec)

| Deliverable | To do |
|---|---|
| Paper | Abstract (business problem + key results); exploratory data analysis; every data source documented and cited (OpenPhish, Phishing.Database, Tranco, Common Crawl, HuggingFace and UCI sets); methods; validation (time-ordered splits, campaign grouping, shortcut audit, matched false-alarm calibration); results consistent with `reports/hypotheses.md`; limitations. |
| Codebase | Mark primary vs secondary code (README section); `notebooks/primary/` is empty: add notebooks that rebuild the figures from `data/processed/results/` and run them top to bottom; keep "failed" experiments and mark them (UCI sensitivity skipped, S2 constant at 1:100, stand-in sample runs). |
| Reproducibility | Step 17 in the design doc: fresh clone, data bundle, one documented command sequence, same numbers. |
| Slides | Final numbers, demo screenshots, export to PDF/PowerPoint. |

## 10. Things that matter when you explain the results

- **S2 is excluded from H2.** At 1 phishing per 100 benign, rules such as "no subdomain means
  benign" pass the confidence bar from the class ratio alone and explain every URL, so S2 is
  always 0 and can never alarm. Beating it says nothing, so it is listed but left out of the
  verdict (decided 2 Dec).
- **On real traffic most detectors alarm most weeks** (6-snapshot test: LF 72 of 87; B1 never). The normal
  web changes between snapshots, and the CUSUM fires again each week once drift persists. This is
  kept as designed and is a finding: drift is not the same as a broken model.
- **H2 was not supported** in the test run: simple checks B2 (score shift) and B3 (feature drift)
  were about a week faster. Present it plainly; the rubric rewards claims consistent with data.
- The deviations from the design, with reasons, are listed in `README.md` ("Deviations from the
  design") and the build log in `docs/2026-11-30-phishshift-design.md`.

## 11. Useful files

| File | What it is |
|---|---|
| `README.md` | Commands, progress, deviations |
| `docs/2026-11-30-phishshift-design.md` | Full design, hypotheses, build log |
| `docs/NOTES.md` | Plain-language notes for every step (good for Q&A prep) |
| `CLAUDE.md` | Build and safety rules |
| `reports/*.md` | One report per step; `reports/hypotheses.md` has every verdict |
| `docs/presentation/` | Deck (`PhishShift_draft.pptx`), PNG charts, Q&A sheet, deck builder in `build/` |
