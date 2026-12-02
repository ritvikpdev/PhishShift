# Presentation: initial draft (2 Dec 2026)

**Status: draft.** Numbers come from the 6-of-9-snapshot test run and are **provisional**; update
them from the final run (see [../HANDOFF.md](../HANDOFF.md), section 6).

| File | What it is |
|---|---|
| `deck.html` | Every slide with its speaker notes, in one page: open it in a browser |
| `slides/<id>.html` | One file per slide (the source of the online deck) |
| `deck.css`, `deck.json` | Shared styles; slide order and the speaker sections |
| `figures/` | The six charts, redrawn by `make deck-figures` |
| `figures.json` | Maps the online deck's picture ids to the files in `figures/` |
| `QA.md` | Likely questions and short answers |

The live deck is a Claude Slides artifact owned by Ritvik; he shares the link. Its Share > Export
menu downloads PowerPoint or PDF, which is the easiest way to edit it in PowerPoint or Google
Slides.

After editing `slides/*.html`, run `make deck` to rebuild `deck.html`. After the final run, run
`make deck-figures` and replace the pictures in the deck.

## Slide plan (about 14 minutes; target 10 to 12)

| # | Slide | Speaker | Main figure |
|---|---|---|---|
| 1 | Cover | A | |
| 2 | Business problem | A | |
| 3 | Four hypotheses | A | |
| 4 | The data | A | `eda_data_timeline.png` |
| 5 | Attackers hop between hosting platforms | A | `eda_hosting_shift.png` |
| 6 | Making the test fair | A | `eda_traits.png` |
| 7 | H1 decay | B | `deck_decay.png` |
| 8 | The monitor (pipeline) | B | diagram |
| 9 | How we tested detection | B | |
| 10 | H2 headline | B | `deck_h2_delay.png` |
| 11 | Real traffic | B | `deck_real_timeline.png` |
| 12 | H4 explain and act | C | |
| 13 | Live demo | C | Streamlit (`make demo`) |
| 14 | Takeaways | C | |
| 15 | Limits, next steps, questions | C | |

Placeholders in square brackets: team names (1), labeling result (12), demo screenshots (13),
replication (15), repository link (15).
