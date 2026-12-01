"""Explanation results: theme recovery (design step 12, H4 part 1).

The themes are mined inside the core grid (step 10) at LF's first alarm on step injections at
`explain.min_rate` or more; this step summarises them. H4 (part 1) is met if a theme recovers the
injected family in at least `explain.recovery_target` of those runs (a run with no LF alarm counts
as not recovered). Writes reports/explain.{md,json}; example URLs stay in data/ (defanged).
"""

import json

import pandas as pd

from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table

log = get_logger("run_12")


def main() -> None:
    cfg = load_config()
    e = cfg["explain"]
    with track("12_explain", repo_path(cfg["paths"]["runtime"])):
        th = pd.read_parquet(repo_path(cfg["paths"]["results"]) / "themes.parquet")
        status = th["benign_status"].iloc[0]
        rate_all = float(th["recovered"].mean())
        alarmed = th[th["lf_alarm"]]
        rate_alarmed = float(alarmed["recovered"].mean()) if len(alarmed) else float("nan")
        by_rate = (
            th.groupby("rate")
            .agg(
                runs=("recovered", "size"),
                lf_alarm=("lf_alarm", "mean"),
                recovered=("recovered", "mean"),
            )
            .reset_index()
        )
        by_family = (
            th.groupby("family_id")
            .agg(recovered=("recovered", "mean"), signature=("signature", "first"))
            .reset_index()
        )
        cols = [
            "family_id",
            "rate",
            "seed",
            "alarm_week",
            "significant",
            "themes",
            "best_theme_items",
            "best_theme_precision",
            "recovered",
        ]
        examples = alarmed.sort_values("best_theme_precision", ascending=False)[cols].head(8)
        facts = {
            "benign_status": status,
            "runs": int(len(th)),
            "recovery_all": rate_all,
            "recovery_given_alarm": rate_alarmed,
            "target": e["recovery_target"],
            "h4_themes_supported": bool(rate_all >= e["recovery_target"]),
        }
        res = repo_path(cfg["paths"]["results"])
        (res / "hypothesis_h4_themes.json").write_text(
            json.dumps(facts, indent=2, default=str) + "\n"
        )
        out = repo_path("reports")
        (out / "explain.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        verdict = "**met**" if facts["h4_themes_supported"] else "**not met**"
        intro = (
            f"At LF's first alarm on step injections at {e['min_rate']:.0%} or more, emerging "
            "patterns in the risky and novel slices (last 4 weeks vs the anchor) are FDR-filtered "
            "and merged into themes. A run recovers the family if a theme holds one of the "
            f"family's top 3 signature items and at least {e['min_theme_precision']:.0%} of the "
            "theme's URLs are injected."
        )
        summary = (
            f"Recovery: **{rate_all:.0%}** of {len(th)} runs (target "
            f"{e['recovery_target']:.0%}): {verdict}. Given an LF alarm: {rate_alarmed:.0%} of "
            f"{len(alarmed)} runs."
        )
        (out / "explain.md").write_text(
            "\n".join(
                [
                    "# Step 12: explanation (H4, part 1)",
                    "",
                    f"Benign data: **{status}**. Provisional numbers are not findings.",
                    "",
                    intro,
                    "",
                    summary,
                    "",
                    markdown_table(by_rate, digits=2),
                    "Per family (signature items, recovery share):",
                    "",
                    markdown_table(by_family, digits=2),
                    "Best themes found (items only; example URLs stay out of the repository):",
                    "",
                    markdown_table(examples, digits=2),
                ]
            )
        )
        log.info("theme recovery %.2f (given alarm %.2f)", rate_all, rate_alarmed)


if __name__ == "__main__":
    main()
