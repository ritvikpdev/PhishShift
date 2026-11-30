"""Rules and attack families (design step 7).

Strong rules (class-conditional support) on the chronological training weeks; k-means families per
4-week block with links and stability; global families for injection, written to the warehouse
(dim_campaign.family_id) and data/interim/phish/families.parquet. Report: reports/rules_families.md.
"""

import json

import duckdb
import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from src import families, features, inject, patterns
from src.config import load_config, repo_path
from src.log import get_logger
from src.runtime import track
from src.skeleton import markdown_table
from src.warehouse import path_bearing

log = get_logger("run_07")


def rules(cfg: dict) -> tuple[pd.DataFrame, dict]:
    """Focused and strong rules on the realistic chronological training view."""
    p, f = cfg["patterns"], cfg["features"]
    path = (
        repo_path(cfg["paths"]["processed"])
        / "streams"
        / "chronological"
        / "realistic"
        / "training"
    )
    train = pd.read_parquet(path)
    bins = features.fit_bins(train)
    vocab = features.token_vocab(train["url"], p["token_min_count"])
    tx = features.transactions(train, bins, vocab, f["sensitive_keywords"], cfg["shared_hosts"])
    all_rules = patterns.focused_rules(
        tx, train["label"].to_numpy(), p["min_class_support"], p["max_len"]
    )
    strong = patterns.strong_rules(all_rules, p["strong_conf"], p["strong_g2"])
    per_label = strong.groupby("consequent").size().to_dict()
    top = (
        strong.sort_values("g2", ascending=False)
        .groupby("consequent")
        .head(5)
        .assign(antecedent=lambda d: d["antecedent"].map(lambda s: " & ".join(sorted(s))))
    )
    facts = {
        "training_rows": int(len(train)),
        "candidates": int(len(all_rules)),
        "strong_per_label": {int(k): int(v) for k, v in per_label.items()},
        "top": top[["consequent", "antecedent", "n_a", "confidence", "g2"]].to_dict("records"),
    }
    return strong.assign(
        antecedent=strong["antecedent"].map(lambda s: " & ".join(sorted(s)))
    ), facts


def _block(i: int, X, k_grid: list[int], seed: int, sample: int):  # noqa: N803
    fm = families.fit_families(X, k_grid, seed, sample)
    return i, fm.k, fm.silhouette, fm.centroids


def block_families(cfg: dict, phish: pd.DataFrame, X) -> dict:  # noqa: N803
    """Families per `block_weeks` block, links between consecutive blocks."""
    fa = cfg["families"]
    weeks = sorted(phish["week_key"].unique())
    block_of = pd.Series(np.arange(len(weeks)) // cfg["patterns"]["block_weeks"], index=weeks)
    blk = phish["week_key"].map(block_of).to_numpy()
    jobs = [
        delayed(_block)(b, X[blk == b], fa["k_grid"], cfg["seed"], fa["silhouette_sample"])
        for b in np.unique(blk)
    ]
    done = sorted(Parallel(n_jobs=cfg["compute"]["n_jobs"])(jobs), key=lambda r: r[0])
    links = [
        len(families.link_blocks(a[3], b[3], fa["link_threshold"]))
        for a, b in zip(done, done[1:], strict=False)
    ]
    return {
        "blocks": [
            {"block": int(i), "k": int(k), "silhouette": round(s, 4)} for i, k, s, _ in done
        ],
        "links_per_step": links,
    }


def main() -> None:
    """Rules, block families, global families and the injection picks."""
    cfg = load_config()
    inj, fa = cfg["inject"], cfg["families"]
    with track("07_rules_families", repo_path(cfg["paths"]["runtime"])):
        strong, rule_facts = rules(cfg)
        res = repo_path(cfg["paths"]["results"])
        res.mkdir(parents=True, exist_ok=True)
        strong.to_parquet(res / "rules.parquet", index=False)

        phish = pd.read_parquet(repo_path(cfg["paths"]["interim"]) / "phish" / "openphish.parquet")
        phish = path_bearing(phish, "phishing").reset_index(drop=True)
        fam_path = repo_path(cfg["paths"]["interim"]) / "phish" / "families.parquet"
        prev = repo_path("reports") / "rules_families.json"
        digest = pd.util.hash_pandas_object(phish["url"], index=False).sum().item()
        old = json.loads(prev.read_text()) if prev.exists() else {}
        if fam_path.exists() and old.get("families", {}).get("phish_digest") == digest:
            # Families depend on phishing URLs only: reuse them when the phishing data is unchanged.
            log.info("phishing unchanged: reusing families from %s", fam_path.name)
            fam = pd.read_parquet(fam_path)["family_id"].set_axis(phish.index)
            blocks = {k: old["families"][k] for k in ("blocks", "links_per_step")}
            ari_mean, ari_sd = old["families"]["ari_mean"], old["families"]["ari_sd"]
        else:
            X = inject.family_matrix(phish["url"], cfg["features"])  # noqa: N806
            blocks = block_families(cfg, phish, X)
            fam = inject.global_families(phish, inj["global_k"], cfg["seed"], cfg["features"])
            rng = np.random.default_rng(cfg["seed"])
            sample = rng.choice(len(phish), size=min(20_000, len(phish)), replace=False)
            ari_mean, ari_sd = families.bootstrap_ari(
                X[sample], inj["global_k"], fa["ari_bootstrap"], cfg["seed"]
            )
        picked = inject.pick_families(
            fam,
            phish["week_key"],
            inj["grids"]["core"]["n_families"],
            inj["min_family_size"],
            cfg["seed"],
            inj["max_family_share"],
        )
        phish = phish.assign(family_id=fam.to_numpy())
        phish[["url", "campaign", "week_key", "family_id"]].to_parquet(
            repo_path(cfg["paths"]["interim"]) / "phish" / "families.parquet", index=False
        )
        camp_family = (
            phish.groupby("campaign")["family_id"]
            .agg(lambda s: s.mode().iloc[0])
            .rename("family_id")
        )
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])))
        keys = (
            pd.util.hash_pandas_object(
                ("OpenPhish:" + camp_family.index.astype(str)).to_series(), index=False
            )
            .to_numpy()
            .view("int64")
        )
        con.register(
            "_fam", pd.DataFrame({"campaign_key": keys, "family_id": camp_family.to_numpy()})
        )
        con.execute(
            "UPDATE dim_campaign SET family_id = _fam.family_id FROM _fam "
            "WHERE dim_campaign.campaign_key = _fam.campaign_key"
        )
        set_n = con.execute(
            "SELECT count(*) FROM dim_campaign WHERE family_id IS NOT NULL"
        ).fetchone()[0]
        con.close()

        sizes = fam.value_counts().sort_index()
        facts = {
            "rules": rule_facts,
            "families": {
                **blocks,
                "global_k": inj["global_k"],
                "global_sizes": {int(k): int(v) for k, v in sizes.items()},
                "ari_mean": round(ari_mean, 3),
                "ari_sd": round(ari_sd, 3),
                "eligible_rule": (
                    f">= {inj['min_family_size']} URLs and "
                    f"<= {inj['max_family_share']:.0%} of phishing"
                ),
                "picked": picked,
                "campaigns_with_family": int(set_n),
                "phish_digest": digest,
            },
        }
        out = repo_path("reports")
        (out / "rules_families.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "rules_families.md").write_text(render(facts))
        log.info("strong rules %s; picked families %s", rule_facts["strong_per_label"], picked)


def render(f: dict) -> str:
    r, fa = f["rules"], f["families"]
    blocks = pd.DataFrame(fa["blocks"])
    top = pd.DataFrame(r["top"]).assign(
        consequent=lambda d: d["consequent"].map({0: "benign", 1: "phishing"})
    )
    sizes = pd.DataFrame(
        {"family": list(fa["global_sizes"]), "urls": list(fa["global_sizes"].values())}
    ).assign(picked=lambda d: d["family"].isin(fa["picked"]))
    return "\n".join(
        [
            "# Step 7: rules and attack families",
            "",
            "Rules come from the chronological training weeks (benign side provisional); families "
            "use phishing URLs only (final).",
            "",
            "## Strong rules (class support >= 2%, confidence >= 0.80, G2 >= 50)",
            "",
            f"{r['candidates']:,} candidate rules on {r['training_rows']:,} training URLs. "
            f"Strong rules per label: {r['strong_per_label']} (0 = benign, 1 = phishing).",
            "",
            markdown_table(top, digits=2),
            "## Families per 4-week block",
            "",
            f"{len(blocks)} blocks; k chosen by silhouette: "
            f"{blocks['k'].value_counts().to_dict()}; "
            f"silhouette median {blocks['silhouette'].median():.3f} (range "
            f"{blocks['silhouette'].min():.3f} to {blocks['silhouette'].max():.3f}). Links between "
            "consecutive blocks (cosine >= 0.80): median "
            f"{int(np.median(fa['links_per_step']))} per "
            "step.",
            "",
            "## Global families (for injection)",
            "",
            f"k = {fa['global_k']}; bootstrap ARI {fa['ari_mean']} (sd {fa['ari_sd']}). Eligible: "
            f"{fa['eligible_rule']}. Picked: **{fa['picked']}**. "
            f"{fa['campaigns_with_family']:,} campaigns carry a family id in the warehouse.",
            "",
            markdown_table(sizes),
        ]
    )


if __name__ == "__main__":
    main()
