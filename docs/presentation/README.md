# Presentation: initial draft (2 Dec 2026)

**[PhishShift_draft.pptx](PhishShift_draft.pptx)**: 15 slides, speaker notes for Speakers A, B and C
in each slide's notes. Opens in PowerPoint, Keynote or Google Slides.

**Status: draft.** Numbers come from the 6-of-9-snapshot test run and are **provisional**; update
them from the final run ([../HANDOFF.md](../HANDOFF.md), section 6).

| File | What it is |
|---|---|
| `PhishShift_draft.pptx` | The deck |
| `QA.md` | Likely questions and short answers, by speaker |
| `figures/` | The charts as PNG (`make deck-figures`), for the paper or to paste into the deck |
| `build/` | Rebuilds the deck from the results: `make deck-pptx` (needs Node.js). Slide text is in `build_pptx.js`, speaker notes in `notes.json` |

## Slide plan (about 14 minutes; target 10 to 12)

| # | Slide | Speaker |
|---|---|---|
| 1 | Cover | A |
| 2 | Business problem | A |
| 3 | Four hypotheses | A |
| 4 | The data (chart: phishing per week) | A |
| 5 | Attackers hop between hosting platforms (chart) | A |
| 6 | Making the test fair (chart: URL traits) | A |
| 7 | H1 decay (chart) | B |
| 8 | The monitor (pipeline) | B |
| 9 | How we tested detection | B |
| 10 | H2 headline (chart: weeks to alarm) | B |
| 11 | Real traffic (chart: recall and alarm weeks) | B |
| 12 | H4 explain and act | C |
| 13 | Live demo (`make demo`) | C |
| 14 | Takeaways | C |
| 15 | Limits, next steps, questions | C |

Placeholders in square brackets: team names (1), labeling result (12), demo screenshots (13),
replication (15), repository link (15).
