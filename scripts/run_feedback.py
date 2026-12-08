"""Feedback add-on (2026-12-08), kept apart from the final run.

Answers the presentation feedback without changing any final result:
1. the base classifier on the held-out test weeks (precision, recall, FPR, ROC-AUC, PR-AUC),
2. a taller catch-rate figure (catch rate = recall at the fixed 1%-FPR threshold),
3. real (defanged) phishing examples per family, the strongest FP-Growth rules and the family
   signatures,
4. brand-similarity features (brand outside the registered domain, combo-squats, look-alikes):
   how often they fire, and the base model retrained with them vs without, on the same test rows.

Reads the final run's streams, warehouse and results (read only). Settings: config_feedback.yaml.
Writes reports/feedback/ only. URL examples go to reports/feedback/examples.md and
slide_examples.json, both git-ignored.
"""

import json

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scripts.run_06_models import load_stream  # noqa: E402
from src import benign, brand, models  # noqa: E402
from src.config import load_config, repo_path  # noqa: E402
from src.log import get_logger  # noqa: E402
from src.runtime import track  # noqa: E402
from src.skeleton import markdown_table  # noqa: E402
from src.url_parser import defang  # noqa: E402

log = get_logger("run_feedback")
OUT = "reports/feedback"


def week_dates(week_key: pd.Series) -> pd.Series:
    return pd.to_datetime(
        (week_key // 100).astype(str) + "-W" + (week_key % 100).astype(str).str.zfill(2) + "-1",
        format="%G-W%V-%u",
    )


def with_domains(df: pd.DataFrame, domains: pd.DataFrame) -> pd.DataFrame:
    out = df.merge(domains, on="domain_key", how="left", validate="many_to_one")
    missing = int(out["registered_domain"].isna().sum())
    if missing:
        raise ValueError(f"{missing} rows have no registered domain in the warehouse")
    out.index = df.index
    return out


def tall_figure(weekly: pd.DataFrame, r_val: dict, path) -> None:
    """One panel per run, taller than the step 6 figure; validation recall as a dashed line."""
    runs = list(weekly.groupby(["mode", "model"], sort=False))
    fig, axes = plt.subplots(len(runs), 1, figsize=(10, 3.4 * len(runs)), sharex=True)
    for ax, ((mode, kind), g) in zip(np.atleast_1d(axes), runs, strict=True):
        x = week_dates(g["week_key"])
        ax.plot(x, g["recall_fixed"], color="#1f5f8b", lw=1.6, label="weekly catch rate")
        ax.fill_between(x, g["ci_lo"], g["ci_hi"], color="#1f5f8b", alpha=0.15, lw=0)
        v = r_val[f"{mode} {kind}"]
        ax.axhline(v, color="#c0392b", ls="--", lw=1.2, label=f"validation {v:.0%}")
        ax.set_ylim(0, 1.02)
        ax.set_ylabel("catch rate (recall)")
        ax.set_title(f"{mode} {kind}", loc="left", fontsize=11)
        ax.grid(alpha=0.3)
        ax.legend(frameon=False, loc="lower left")
    fig.suptitle(
        "Catch rate = share of phishing flagged at the fixed threshold "
        "(set so 1% of validation benign is flagged)",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def brand_figure(base: tuple, variants: dict, path) -> None:
    """Weekly catch rate (4-week mean) of the base model and of each brand-feature model."""

    def weekly(d: pd.DataFrame, t: float) -> pd.Series:
        ph = d[d["label"] == 1]
        return (ph["score"] > t).groupby(ph["week_key"]).mean()

    lines = [("base model", base, "#1f5f8b")] + [
        (f"+ brand features ({k})", v, c)
        for (k, v), c in zip(variants.items(), ("#d35400", "#27ae60"), strict=False)
    ]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for name, (d, t), c in lines:
        s = weekly(d, t)
        x = week_dates(s.index.to_series())
        ax.plot(x, s.rolling(4, min_periods=1).mean(), color=c, lw=1.8, label=name)
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("catch rate (recall), 4-week mean")
    ax.set_title("Realistic logreg: with and without brand features (same test rows)", loc="left")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def examples(con: duckdb.DuckDBPyConnection, picked: list[int], n: int) -> pd.DataFrame:
    """Up to `n` real phishing URLs per picked family, deterministic order, defanged."""
    df = con.execute(
        f"""
        select c.family_id, u.url_canonical as url
        from (select distinct url_key, campaign_key from fact_url_observation where label = 1) f
        join dim_campaign c using (campaign_key) join dim_url u using (url_key)
        where c.family_id in ({",".join(map(str, picked))})
        qualify row_number() over (partition by c.family_id order by hash(u.url_key)) <= {n}
        order by c.family_id
        """
    ).df()
    return df.assign(url=df["url"].map(defang))


def parts(run: str, brands: str, model, sc: pd.DataFrame, last: list, fpr: float) -> list[dict]:
    """Validation, all test weeks and the last test weeks, at the model's fixed threshold."""
    lw = sc["week_key"].isin(last)
    out = []
    for part, y, s in (
        ("validation", model.val["label"], model.val["score"]),
        ("test (all weeks)", sc["label"], sc["score"]),
        ("test (last 13 weeks)", sc.loc[lw, "label"], sc.loc[lw, "score"]),
    ):
        head = {"run": run, "brands": brands, "part": part}
        out.append(head | brand.summary(y, s, model.threshold, fpr))
    return out


def main() -> None:
    cfg, fb = load_config(), load_config("config_feedback.yaml")
    out = repo_path(OUT)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    lay, m = cfg["layout"], cfg["model"]
    with track("feedback_addon", out / "runtime.csv"):
        prov = benign.benign_provenance(benign.load_benign_pool(cfg), cfg)
        con = duckdb.connect(str(repo_path(cfg["paths"]["duckdb"])), read_only=True)
        domains = con.execute("select domain_key, registered_domain from dim_domain").df()
        b = fb["brand"]
        top = pd.read_csv(repo_path(b["tranco_csv"]), header=None, names=["rank", "domain"])
        lists = {
            "tranco_top100": brand.brand_list(
                top.sort_values("rank")["domain"], b["top_n"], b["min_len"]
            ),
            "phished_brands": sorted(fb["phished_brands"]),
        }
        log.info("brand lists: %s", {k: len(v) for k, v in lists.items()})
        shared = "|".join(h.replace(".", r"\.") for h in cfg["shared_hosts"])

        base_rows, brand_rows, diffs, prev, brand_ex = [], [], {}, {}, {}
        weekly_scores = {}
        for i, (mode, kind) in enumerate(fb["runs"]):
            name = f"{mode} {kind}"
            train_df = load_stream(cfg, mode, "training")
            mon = load_stream(cfg, mode, "monitored")
            weeks = sorted(mon["week_key"].unique())
            test = mon[mon["week_key"].isin(weeks[lay["train_weeks"] :])]
            last = weeks[-m["h1_last_weeks"] :]
            base = models.train(train_df, kind, cfg, cfg["seed"])
            st = brand.scored_test(base, test)
            base_rows += parts(name, "none", base, st, last, m["fpr"])
            if i >= fb["brand_runs"]:
                continue
            tr, te = with_domains(train_df, domains), with_domains(test, domains)
            weekly_scores[name] = {"base": (st, base.threshold)}
            for lname, names in lists.items():
                pipe = brand.BrandPipe(kind, cfg, cfg["seed"], names, b)
                bm = brand.train_with_pipe(tr, kind, cfg, cfg["seed"], pipe)
                sb = brand.scored_test(bm, te)
                brand_rows += parts(name, lname, bm, sb, last, m["fpr"])
                diffs[f"{name} | {lname}"] = brand.paired_diff(
                    st, base.threshold, sb, bm.threshold, fb["bootstrap_n"], cfg["seed"]
                )
                weekly_scores[name][lname] = (sb, bm.threshold)
                if i == 0:  # feature prevalence on the realistic stream (train + test rows)
                    rows = pd.concat([tr, te])
                    feats = brand.brand_features(rows, names, b["homoglyphs"], b["edit_ratio"])
                    prev[lname] = brand.prevalence(feats, rows["label"])
                    hits = rows.assign(**feats)
                    own = hits["label"].eq(1) & ~hits["url"].str.contains(shared, regex=True)
                    brand_ex[lname] = {
                        f: hits.loc[own & hits[f].eq(1)]
                        .drop_duplicates("registered_domain")
                        .sort_values("url_key")["url"]
                        .head(fb["slide_examples_per_feature"])
                        .map(defang)
                        .tolist()
                        for f in brand.BRAND_FEATURES
                    }
        base_t, brand_t = pd.DataFrame(base_rows), pd.DataFrame(brand_rows)

        weekly = pd.read_parquet(repo_path(cfg["paths"]["results"]) / "weekly_metrics.parquet")
        r_val = {
            k: v["r_val"]
            for k, v in json.loads((repo_path("reports") / "decay.json").read_text())["h1"].items()
        }
        tall_figure(weekly, r_val, out / "figures" / "catch_rate_tall.png")
        p = fb["runs"][0]
        w0 = weekly_scores[f"{p[0]} {p[1]}"]
        brand_figure(w0.pop("base"), w0, out / "figures" / "brand_vs_base.png")

        fam = json.loads((repo_path("reports") / "rules_families.json").read_text())["families"]
        picked = sorted(int(x) for x in fam["picked"])
        res = repo_path(cfg["paths"]["results"])
        sig = (
            pd.read_parquet(res / "themes.parquet", columns=["family_id", "signature"])
            .dropna()
            .drop_duplicates("family_id")
            .sort_values("family_id")
        )
        sig["urls"] = sig["family_id"].astype(str).map(fam["global_sizes"]).astype(int)
        rules = pd.read_parquet(res / "rules.parquet")
        top_rules = (
            rules.assign(cls=rules["consequent"].map({0: "benign", 1: "phishing"}))
            .sort_values("g2", ascending=False)
            .groupby("cls", sort=False)
            .head(fb["top_rules"])
            .sort_values(["cls", "g2"], ascending=[False, False])
        )[["cls", "antecedent", "n_a", "confidence", "g2"]]
        ex = examples(con, picked, fb["examples_per_family"])
        con.close()

        facts = {
            "provenance": prov,
            "status": "add-on; the final run's results are unchanged",
            "brand_lists": lists,
            "base": base_t.to_dict("records"),
            "brand": brand_t.to_dict("records"),
            "brand_minus_base": diffs,
            "prevalence": {
                k: v.reset_index(names="feature").to_dict("records") for k, v in prev.items()
            },
        }
        (out / "findings.json").write_text(json.dumps(facts, indent=2, default=str) + "\n")
        (out / "findings.md").write_text(
            render(facts, base_t, brand_t, prev, diffs, sig, top_rules)
        )
        (out / "examples.md").write_text(render_examples(ex, brand_ex))
        slide_ex = brand_ex["phished_brands"]
        (out / "slide_examples.json").write_text(json.dumps(slide_ex, indent=2) + "\n")
        log.info("wrote %s", out)


CATCH = """**Catch rate = recall** at the model's fixed threshold: the threshold is set once,
on the validation weeks, so that 1% of validation benign URLs are flagged; it then stays fixed.
Test = every week after the 8 training weeks (rows seen in training dropped). Traffic is
1 phishing : 100 benign (realistic) or 1 : 5 (dev), so precision depends on the mode."""

BRAND_TEXT = """Features use only the URL and its registered domain:

- `brand_outside`: a brand appears in the subdomain, path or query, and the registered domain
  is not that brand (apple.com.login-verify.example).
- `brand_combo`: the registered name contains a brand but is not it (paypal-secure.com).
- `brand_lookalike`: the registered name imitates a brand after undoing look-alike swaps
  (0 to o, 1 to l, rn to m) or within 1 to 2 edits (paypa1, app1e).

An exact match to a top domain is deliberately not a feature: our benign panel is drawn from
Tranco, so that feature would leak the label (and CLAUDE.md forbids Tranco rank as a feature)."""

RULES_NOTE = """Note: `reports/rules_families.md` says "benign side provisional". That sentence is
fixed text in `scripts/run_07_rules_families.py`; the rules were mined from the final warehouse.
It is left as is so the final run's make targets stay current; fix it in the reproducibility
pass."""


def render(f, base_t, brand_t, prev, diffs, sig, top_rules) -> str:
    p, lists = f["provenance"], f["brand_lists"]
    cols = ["run", "brands", "part", "n_phish", "n_benign", "recall", "precision", "fpr"]
    cols += ["roc_auc", "pr_auc"]
    d = pd.DataFrame(diffs).T.reset_index(names="run | brands")
    pv = pd.concat([v.add_prefix(f"{k}: ") for k, v in prev.items()], axis=1).reset_index(
        names="feature"
    )
    return "\n".join(
        [
            "# Feedback add-on: base model on the test weeks, and brand-similarity features",
            "",
            f"Benign data: **{p['status']}** (source `{p['source']}`, {p['n_crawls']} crawls). "
            "Add-on run: it reads the final run's data and changes none of its results.",
            "",
            CATCH,
            "",
            "## 1. Base classifier: validation and held-out test weeks",
            "",
            markdown_table(base_t[[c for c in cols if c != "brands"]]),
            "",
            "## 2. Brand-similarity features (add-on)",
            "",
            "Two brand lists. `tranco_top100`: first labels of the Tranco top 100 domains with at "
            f"least 4 letters ({len(lists['tranco_top100'])} names; mostly infrastructure such as "
            "akadns or msedge, and no PayPal). `phished_brands`: "
            f"{len(lists['phished_brands'])} commonly impersonated brands, fixed in "
            "config_feedback.yaml before the run. " + BRAND_TEXT,
            "",
            "Share of URLs with each feature (realistic stream, training + test rows):",
            "",
            markdown_table(pv),
            "",
            "Model retrained with the three features added (same rows, split, seed, threshold):",
            "",
            markdown_table(brand_t[cols]),
            "",
            "Brand minus base on the same test rows (95% CI from resampling test weeks):",
            "",
            markdown_table(d),
            "",
            "## 3. Families (K-means) and FP-Growth rules",
            "",
            "Signature items of the 10 phishing families used as planted attacks (example URLs "
            "are in the git-ignored `examples.md`):",
            "",
            markdown_table(sig),
            "",
            "Strongest class rules (FP-Growth on the training weeks, ranked by G2):",
            "",
            markdown_table(top_rules),
            "",
            RULES_NOTE,
            "",
        ]
    )


def render_examples(ex: pd.DataFrame, brand_ex: dict) -> str:
    lines = ["# Real phishing URL examples (defanged; git-ignored, never commit)", ""]
    for fid, g in ex.groupby("family_id"):
        lines += [f"## Family {fid}", ""] + [f"- `{u}`" for u in g["url"]] + [""]
    for lname, feats in brand_ex.items():
        lines += [f"## Brand features firing on phishing ({lname}, off shared hosts)", ""]
        for f, urls in feats.items():
            lines += [f"### {f}", ""] + [f"- `{u}`" for u in urls] + [""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
