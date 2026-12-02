"""Build docs/presentation/deck.html: the draft deck as one page that opens in any browser.

    python -m scripts.build_deck_html            # or: make deck

Reads docs/presentation/deck.json (slide order), deck.css, slides/<id>.html and figures.json
(uploaded picture id -> local file in figures/). Speaker notes are shown under each slide.
"""

import html
import json
import re

from src.config import repo_path
from src.log import get_logger

log = get_logger("deck_html")

PAGE_CSS = """
* { margin: 0; box-sizing: border-box; }
body { background: #2B2F36; padding: 24px 0; }
.wrap { width: 1920px; margin: 0 auto 48px; zoom: 0.55; }
.wrap > section { width: 1920px; height: 1080px; overflow: hidden; position: relative; }
.notes { width: 1920px; background: #FFFDF6; color: #222; padding: 24px 32px; font: 26px/1.45 Arial,
  sans-serif; white-space: pre-wrap; }
.notes b { display: block; margin-bottom: 6px; }
.arrow-text { width: 44px; text-align: center; font-size: 40px; color: #9C9C9C; }
"""


def main() -> None:
    root = repo_path("docs/presentation")
    deck = json.loads((root / "deck.json").read_text())
    figures = json.loads((root / "figures.json").read_text())
    fonts = {f["href"] for f in deck["faces"].values() if "href" in f}
    parts = []
    for i, sid in enumerate(deck["order"], 1):
        src = (root / "slides" / f"{sid}.html").read_text()
        src = re.sub(r"/_blob/([0-9a-f]{32})", lambda m: "figures/" + figures[m.group(1)], src)
        src = re.sub(
            r"<x-connector[^>]*></x-connector>", '<span class="arrow-text">&#8594;</span>', src
        )
        notes = re.search(r"<aside>(.*?)</aside>", src, re.S)
        src = re.sub(r"<aside>.*?</aside>", "", src, flags=re.S)
        note = html.escape(html.unescape(notes.group(1))) if notes else ""
        parts.append(
            f'<div class="wrap">{src}<div class="notes"><b>Slide {i} ({sid}): speaker notes'
            f"</b>{note}</div></div>"
        )
    links = "\n".join(f'<link rel="stylesheet" href="{h}">' for h in sorted(fonts))
    page = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(deck['title'])} (draft)</title>\n{links}\n"
        f'<link rel="stylesheet" href="deck.css">\n<style>{PAGE_CSS}</style></head>\n<body>\n'
        + "\n".join(parts)
        + "\n</body></html>\n"
    )
    (root / "deck.html").write_text(page)
    log.info("wrote %s (%d slides)", root / "deck.html", len(deck["order"]))


if __name__ == "__main__":
    main()
