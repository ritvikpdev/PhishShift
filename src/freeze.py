"""Results freeze: checksummed manifests for figures and the demo bundle (design step 16).

A manifest records, for every output file, its sha256 and the sha256 of every result file it was
made from, with the benign provenance and the code commit. A figure is `frozen` only when the
benign data is final; provisional figures are marked so in their title and in the manifest.
"""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src.log import get_logger

log = get_logger("freeze")
CHUNK = 1 << 20


def sha256(path: str | Path) -> str:
    """Hex sha256 of a file, read in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def git_commit(repo: str | Path) -> str:
    """Current commit of `repo` (with `-dirty` when tracked files have changes), or `unknown`."""
    try:
        head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return "unknown"
    return head + ("-dirty" if dirty else "")


def manifest(
    outputs: dict[str, list[str | Path]], root: str | Path, prov: dict, commit: str
) -> dict:
    """Manifest for `outputs` ({output path: [input paths]}), paths relative to `root`.

    Every output and input carries its sha256; `frozen` is true only for final benign data.
    """
    root = Path(root)

    def entry(p: str | Path) -> dict:
        p = Path(p)
        return {
            "path": p.relative_to(root).as_posix(),
            "sha256": sha256(p),
            "bytes": p.stat().st_size,
        }

    return {
        "created_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": commit,
        "benign_status": prov.get("status", "unknown"),
        "benign_source": prov.get("source", "unknown"),
        "frozen": prov.get("status") == "final",
        "files": [
            {**entry(out), "inputs": [entry(i) for i in ins]} for out, ins in outputs.items()
        ],
    }


def write_manifest(m: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(m, indent=2) + "\n")
    log.info("manifest %s: %d files, frozen=%s", path, len(m["files"]), m["frozen"])


def check_manifest(path: str | Path, root: str | Path) -> pd.DataFrame:
    """Re-hash every file in a manifest: one row per file and input, with `ok` (hash matches)."""
    m = json.loads(Path(path).read_text())
    root = Path(root)
    rows = []
    for f in m["files"]:
        for e, role in [(f, "output"), *((i, "input") for i in f["inputs"])]:
            p = root / e["path"]
            rows.append(
                {
                    "path": e["path"],
                    "role": role,
                    "ok": p.exists() and sha256(p) == e["sha256"],
                }
            )
    return pd.DataFrame(rows).drop_duplicates(["path", "role"])


# --- demo presentation (step 16): plain names, verdicts with their caveats --------------------

GLOSSARY = {
    "LF": "Label-free detector: drift score on the risky and novel slices against the training "
    "weeks and the last 5 weeks, combined over 5 signals (S1 to S4, D1), with a CUSUM",
    "LF+E1": "LF, plus an alarm when the estimated recall (E1) drops",
    "FUSED": "LF or the canary CUSUM (weekly labeled sample); each at half the false-alarm budget",
    "B1": "Baseline: share of scores between 0.3 and 0.7 (model uncertainty), whole stream",
    "B2": "Baseline: change in the mean score since training, whole stream",
    "B3": "Baseline: mean PSI over the 10 most important engineered features (feature drift)",
    "S1": "Single signal: character 4-gram distribution shift (Jensen-Shannon), whole stream",
    "S2": "Single signal: share of URLs no learned rule explains, whole stream",
    "S3": "Single signal: mean novelty (distance to the training URLs' centroids), whole stream",
    "Censored delay": "Weeks from the attack's start to the first alarm; runs never caught count "
    "as the horizon plus one",
    "Recall": "Share of phishing URLs the filter flags at its fixed threshold",
}


def plain(text: str) -> str:
    """Internal detector names to their short names ('baseline:b3' -> 'B3')."""
    import re

    return re.sub(r"baseline:([a-z]\d)", lambda m: m.group(1).upper(), str(text))


def _pairs(note: str) -> int | None:
    import re

    m = re.search(r"(\d+) pairs", str(note))
    return int(m.group(1)) if m else None


def readable_hypotheses(report: pd.DataFrame, min_pairs: int) -> pd.DataFrame:
    """The hypothesis report for people: plain names, `value (95% CI lo to hi)`, and a verdict
    that says when a paired test rests on fewer than `min_pairs` pairs."""

    def result(r) -> str:
        if pd.isna(r.value):
            return "-"
        if pd.isna(r.ci_lo):
            return f"{r.value:.0%}" if "share" in r.statistic else f"{r.value:.3f}"
        return f"{r.value:.3f} (95% CI {r.ci_lo:.3f} to {r.ci_hi:.3f})"

    def verdict(r) -> str:
        n = _pairs(r.notes)
        if "skipped" in str(r.notes):
            return "skipped"
        if n is not None and n < min_pairs:
            return f"too few runs to judge ({n} pairs)"
        return "supported" if r.supported else "not supported"

    def note(r) -> str:
        parts = [p for p in str(r.notes).split("; ") if p not in ("provisional", "final")]
        return plain("; ".join(parts))

    return pd.DataFrame(
        {
            "Hypothesis": [plain(h) for h in report["hypothesis"]],
            "Measure": [plain(s) for s in report["statistic"]],
            "Result": [result(r) for r in report.itertuples()],
            "Verdict": [verdict(r) for r in report.itertuples()],
            "Note": [note(r) for r in report.itertuples()],
        }
    )


def headline(report: pd.DataFrame, min_pairs: int) -> pd.DataFrame:
    """One card per hypothesis: verdict plus the caveat a reader needs next to it."""
    rows = []
    get = report.set_index("hypothesis")

    def has(h: str) -> bool:
        return h in get.index

    if has("H1"):
        r = get.loc["H1"]
        others = report[report["hypothesis"].str.startswith("H1 (")]
        names = {
            "replication": "on Phishing.Database",
            "sensitivity: huggingface benign": "with HuggingFace benign",
            "sensitivity: uci benign": "with UCI benign",
        }
        held = [
            ("skipped " if "skipped" in n else ("holds " if ok else "does not hold "))
            + names.get(h.split("(", 1)[1].rstrip(")"), plain(h.split("(", 1)[1].rstrip(")")))
            for h, ok, n in zip(
                others["hypothesis"], others["supported"], others["notes"], strict=True
            )
        ]
        rows.append(
            (
                "H1",
                "A model trained once loses recall",
                "supported" if r["supported"] else "not supported",
                f"main run {r['value']:.3f} (CI {r['ci_lo']:.3f} to {r['ci_hi']:.3f}); "
                + "; ".join(held),
            )
        )
    if has("H2 (all baselines)"):
        core = report[report["hypothesis"] == "H2"]
        dropped = core["notes"].str.contains("not computable", regex=False)
        excluded = [plain(s.split(" minus")[0]) for s in core.loc[dropped, "statistic"]]
        core = core[~dropped]
        lost = [
            plain(s.split(" minus")[0])
            for s, ok in zip(core["statistic"], core["supported"], strict=True)
            if not ok
        ]
        conf = report[report["hypothesis"].str.startswith("H2 (confirm")]
        rows.append(
            (
                "H2",
                "LF alarms sooner than every baseline (headline)",
                "supported" if get.loc["H2 (all baselines)", "supported"] else "not supported",
                f"faster than {int(core['supported'].sum())} of {len(core)} baselines"
                + (f" (not {', '.join(lost)})" if lost else "")
                + (f"; {', '.join(excluded)} excluded: constant on the null" if excluded else "")
                + (
                    f"; confirm runs: {int(conf['supported'].sum())} of {len(conf)}"
                    if len(conf)
                    else ""
                ),
            )
        )
    if has("H3"):
        r = get.loc["H3"]
        rows.append(
            (
                "H3",
                "Canary labels add detection on slow drift",
                "supported" if r["supported"] else "not supported",
                f"LF minus FUSED delay {r['value']:.2f} weeks (CI {r['ci_lo']:.2f} to "
                f"{r['ci_hi']:.2f})",
            )
        )
    if has("H4 (themes)"):
        r = get.loc["H4 (themes)"]
        rows.append(
            (
                "H4 themes",
                "Themes recover the planted change",
                "supported" if r["supported"] else "not supported",
                f"{r['value']:.0%} of runs; {plain(r['notes']).split('; ', 1)[-1]}",
            )
        )
    if has("H4 (budget, overall)"):
        r = get.loc["H4 (budget, overall)"]
        pairs = [
            p
            for p in map(_pairs, report.loc[report["hypothesis"] == "H4 (budget)", "notes"])
            if p is not None
        ]
        n = max(pairs) if pairs else 0
        v = (
            "too few runs to judge"
            if n < min_pairs
            else ("supported" if r["supported"] else "not supported")
        )
        rows.append(
            (
                "H4 labels",
                "Targeted labels beat random ones",
                v,
                f"{r['notes'].split('; ', 1)[-1]}; paired test on {n} pairs",
            )
        )
    return pd.DataFrame(rows, columns=["key", "claim", "verdict", "caveat"])


def theme_outcomes(themes: pd.DataFrame, min_precision: float) -> pd.DataFrame:
    """Add `outcome` to the planted-attack themes, in words, and blank items shown as '-'."""
    alarm = themes["lf_alarm"].fillna(False).astype(bool)
    has_theme = themes["best_theme_items"].fillna("").ne("")
    rec = themes["recovered"].fillna(False).astype(bool)
    precise = themes["best_theme_precision"].fillna(0) >= min_precision
    outcome = np.select(
        [~alarm, ~has_theme, rec, precise],
        [
            "no LF alarm",
            "alarm, no significant theme",
            "recovered",
            "precise theme, but none of the family's signature items",
        ],
        "theme is mostly other traffic",
    )
    return themes.assign(outcome=outcome, best_theme_items=themes["best_theme_items"].fillna("-"))


def reliable_rates(policies: pd.DataFrame, min_benign: float) -> pd.DataFrame:
    """Blank FPR and recall-at-1%-FPR where the weekly benign rows behind them are too few."""
    few = policies["benign_per_week"] < min_benign
    out = policies.copy()
    for c in ("fpr_mean", "recall_at_1fpr_mean"):
        if c in out:
            out[c] = out[c].mask(few)
    out["rate_note"] = np.where(
        few,
        [
            f"only {n:.0f} unseen benign rows a week: FPR not measurable"
            for n in policies["benign_per_week"]
        ],
        "",
    )
    return out
