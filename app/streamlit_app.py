"""PhishShift demo: runs offline from reports/demo/ only (design step 16).

    streamlit run app/streamlit_app.py

The folder can be overridden with the PHISHSHIFT_DEMO_DIR environment variable (tests use it).
The bundle holds only aggregates and pattern items, never URLs.
"""

import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DEMO = Path(
    os.environ.get("PHISHSHIFT_DEMO_DIR", Path(__file__).resolve().parents[1] / "reports" / "demo")
)
LF_BLUE, BEST_ORANGE, OTHER_GRAY, MUTED = "#257de0", "#f47230", "#9c9c9c", "#666666"
ICON = {"supported": "✅", "not supported": "❌"}
SIGNATURE_MISS = "precise theme, but none of the family's signature items"


@st.cache_data
def load(demo_dir: str) -> dict:
    d = Path(demo_dir)
    tables = {p.stem: pd.read_csv(p) for p in sorted(d.glob("*.csv"))}
    tables["meta"] = json.loads((d / "meta.json").read_text())
    return tables


def figure(name: str, caption: str) -> None:
    p = DEMO / "figures" / name
    if p.exists():
        st.image(str(p), caption=caption, width="stretch")


def overview(b: dict) -> None:
    meta = b["meta"]
    st.markdown(
        "A phishing URL filter decays as attackers change. PhishShift watches the weekly "
        f"**unlabeled** traffic ({meta['ratio']} phishing to benign) and asks: is the model going "
        "stale, what changed, and what should a person label to fix it?"
    )
    head = b.get("headline", pd.DataFrame())
    if len(head):
        cols = st.columns(len(head))
        for col, r in zip(cols, head.itertuples(), strict=True):
            with col:
                st.markdown(f"**{r.key}**: {r.claim}")
                st.markdown(f"{ICON.get(r.verdict, '⚪')} **{r.verdict}**")
                st.caption(r.caveat)
    st.subheader("Every hypothesis")
    st.dataframe(b["hypotheses"], hide_index=True, width="stretch")
    if "glossary" in b:
        with st.expander("What the detector names mean"):
            st.dataframe(b["glossary"], hide_index=True, width="stretch")


def _week_label(alarms: pd.DataFrame, w: int) -> str:
    return f"{w} ({alarms.loc[alarms['week_key'] == w, 'week_start'].iloc[0]:%Y-%m-%d})"


def timeline(b: dict) -> None:
    meta = b["meta"]
    tl = b["timeline"].assign(week_start=lambda d: pd.to_datetime(d["week_start"]))
    st.markdown(
        f"The model is trained once on the first {meta['train_weeks']} weeks. Its threshold was "
        f"set for {meta['fpr_target']:.0%} false positives on validation data; on websites it "
        f"never saw, it actually flags a median **{meta['fpr_median_unseen']:.0%}** of benign "
        "URLs a week (second chart), so its recall below is measured at that false-positive rate."
    )
    base = alt.Chart(tl).encode(x=alt.X("week_start:T", title=None))
    band = base.mark_area(color=LF_BLUE, opacity=0.15).encode(
        y=alt.Y("ci_lo:Q", title="recall", scale=alt.Scale(domain=[0, 1])), y2="ci_hi:Q"
    )
    line = base.mark_line(color=LF_BLUE, strokeWidth=2).encode(
        y="recall_fixed:Q",
        tooltip=[
            alt.Tooltip("week_key:N", title="week"),
            alt.Tooltip("recall_fixed:Q", title="recall", format=".2f"),
            alt.Tooltip("ci_lo:Q", format=".2f"),
            alt.Tooltip("ci_hi:Q", format=".2f"),
            alt.Tooltip("n_phish:Q", title="phishing URLs"),
        ],
    )
    st.altair_chart((band + line).properties(height=220, title="Recall"), width="stretch")
    fpr = base.mark_line(color=LF_BLUE, strokeWidth=2).encode(
        y=alt.Y("fpr_fixed:Q", title="false-positive rate", axis=alt.Axis(format="%")),
        tooltip=[
            alt.Tooltip("week_key:N", title="week"),
            alt.Tooltip("fpr_fixed:Q", title="FPR", format=".1%"),
            alt.Tooltip("n_benign:Q", title="benign URLs"),
        ],
    )
    target = (
        alt.Chart(pd.DataFrame({"y": [meta["fpr_target"]]}))
        .mark_rule(color=MUTED, strokeDash=[4, 4])
        .encode(y="y:Q")
    )
    title = f"False positives on unseen websites (dashed: the {meta['fpr_target']:.0%} target)"
    st.altair_chart((fpr + target).properties(height=140, title=title), width="stretch")
    cus = tl.dropna(subset=["lf_cusum"])
    c = alt.Chart(cus).encode(x=alt.X("week_start:T", title=None))
    cl = c.mark_line(color=LF_BLUE, strokeWidth=2).encode(
        y=alt.Y("lf_cusum:Q", title="LF CUSUM"),
        tooltip=[
            alt.Tooltip("week_key:N", title="week"),
            alt.Tooltip("lf_cusum:Q", format=".2f"),
            alt.Tooltip("lf_alarm:N", title="alarm"),
        ],
    )
    pts = (
        c.transform_filter(alt.datum.lf_alarm)
        .mark_point(color=LF_BLUE, filled=True, size=70, stroke="white", strokeWidth=2)
        .encode(y="lf_cusum:Q")
    )
    rule = (
        alt.Chart(cus.head(1)).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(y="lf_threshold:Q")
    )
    st.altair_chart(
        (cl + pts + rule).properties(height=170, title="LF alarm score (dots: alarms)"),
        width="stretch",
    )
    lead, best = meta.get("lead_time", {}), meta.get("best_baseline_short", "")
    note = (
        f"The alarm score starts on {meta['first_cusum_week']}: the first {meta['train_weeks']} "
        f"weeks train the model and the next {meta['ref_weeks']} set each signal's normal range. "
        f"It alarms when it crosses the dashed line, set for at most {meta['cap_per_26_weeks']} "
        "false alarm per 26 quiet weeks."
    )
    if "LF" in lead:
        lf = lead["LF"]
        note += (
            " The alarms do not line up with recall drops: LF's best correlation with the coming "
            f"weeks' recall drop is {lf['rho']:.2f} (p {lf['p']:.2f})"
        )
        note += (
            f", against {lead[best]['rho']:.2f} (p {lead[best]['p']:.2f}) for {best}."
            if best in lead
            else "."
        )
    st.caption(note)
    alarms = tl[tl["lf_alarm"].fillna(False).astype(bool)]
    if alarms.empty:
        return
    st.subheader("What changed at an alarm?")
    week = st.selectbox(
        "Alarm week", alarms["week_key"].tolist(), format_func=lambda w: _week_label(alarms, w)
    )
    real = b.get("real_alarm_themes")
    themes = real[real["alarm_week"] == week] if real is not None else pd.DataFrame()
    if themes.empty:
        st.markdown("No significant theme at this alarm: the change is spread thin.")
        return
    st.markdown(
        "Themes in the suspicious slices over the last 4 weeks, versus the training weeks "
        "(pattern items only). The phishing and missed shares use the true labels, which the "
        "detector never saw."
    )
    st.dataframe(
        themes[
            ["theme_rank", "items", "n_urls", "share_of_slice", "phish_share", "missed_phish_share"]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            c: st.column_config.NumberColumn(format="percent")
            for c in ("share_of_slice", "phish_share", "missed_phish_share")
        },
    )


def planted(b: dict) -> None:
    best = b["meta"].get("best_baseline_short", "")
    st.markdown(
        "To test detection with a known answer, an attack family is removed from the background "
        "and planted back at a chosen week and share of the weekly phishing. Every detector gets "
        "the same false-alarm budget."
    )
    power = b["power"]
    kind = st.radio("Injection", sorted(power["injection_type"].unique()), horizontal=True)
    best_role = f"{best} (best baseline)"
    p = power[(power["injection_type"] == kind) & (power["detector"] != "LF+E1")].assign(
        rate_pct=lambda d: d["rate"] * 100,
        role=lambda d: d["detector"].map(
            lambda x: "LF" if x == "LF" else (best_role if x == best else "other")
        ),
    )
    chart = (
        alt.Chart(p)
        .mark_line(point=True, strokeWidth=2)
        .encode(
            x=alt.X("rate_pct:Q", title="injected share of weekly phishing (%)"),
            y=alt.Y("power:Q", title="share of runs with an alarm", scale=alt.Scale(domain=[0, 1])),
            detail="detector:N",
            color=alt.Color(
                "role:N",
                scale=alt.Scale(
                    domain=["LF", best_role, "other"], range=[LF_BLUE, BEST_ORANGE, OTHER_GRAY]
                ),
                title=None,
            ),
            tooltip=[
                "detector",
                alt.Tooltip("rate_pct:Q", title="rate %"),
                alt.Tooltip("power:Q", format=".2f"),
                alt.Tooltip("censored_delay:Q", title="mean censored delay", format=".2f"),
            ],
        )
    )
    st.altair_chart(chart.properties(height=300), width="stretch")
    st.subheader("How much sooner LF alarms (H2)")
    figure("h2_delays.png", "Baseline minus LF censored delay, weeks; > 0 means LF is faster.")
    st.dataframe(b["h2"], hide_index=True, width="stretch")


def explanations(b: dict) -> None:
    th = b["themes"]
    st.markdown(
        "At LF's first alarm, patterns that became much more common in the suspicious slices are "
        "merged into **themes**. A theme recovers the planted family if it holds one of the "
        "family's typical items (its signature) and at least half its URLs are planted. Items "
        "only; example URLs are never part of this demo."
    )
    rates = sorted(th["rate"].unique())
    rate = st.select_slider(
        "Injected share", options=rates, value=rates[-1], format_func=lambda r: f"{r:.0%}"
    )
    sel = th[th["rate"] == rate]
    st.metric(
        "Runs where a theme recovered the family",
        f"{sel['recovered'].mean():.0%}",
        help=f"{len(sel)} runs",
    )
    if "outcome" in sel:
        counts = sel["outcome"].value_counts().rename_axis("outcome").reset_index(name="runs")
        st.dataframe(counts, hide_index=True)
        if (sel["outcome"] == SIGNATURE_MISS).any():
            st.caption(
                "A precise theme can still miss: the signature is the family's 3 fastest-growing "
                "items, which favours rare endings (for example .ml or .ge), while the theme "
                "describes the family with its common items. Recorded, not tuned after the fact."
            )
    cols = [
        "family_id",
        "seed",
        "outcome",
        "best_theme_items",
        "best_theme_precision",
        "signature",
        "recovered",
    ]
    st.dataframe(sel[[c for c in cols if c in sel]], hide_index=True, width="stretch")


def labeling(b: dict) -> None:
    st.markdown(
        "After an alarm, a person labels a small budget of URLs and the model is retrained. "
        "Schedules compared on the real timeline: never, every week, every 4 weeks, and after "
        "each alarm."
    )
    st.info(
        "Not a fair comparison yet. A retrained model learns from benign URLs of the websites it "
        "is tested on (through the weekly labeled sample), so almost no unseen benign URLs are "
        "left to measure its false-positive rate, and its recall is measured at a different, "
        "unknown false-positive rate than the model trained once. Lower recall here does not "
        "mean retraining hurts. The full benign data (about 20 times more websites) fixes this.",
        icon="ℹ️",
    )
    figure("policies.png", "Weekly recall at each model's own threshold.")
    st.dataframe(b["policies"], hide_index=True, width="stretch")


def main() -> None:
    st.set_page_config(page_title="PhishShift", layout="wide")
    st.title("PhishShift: is the phishing filter going stale?")
    if not (DEMO / "meta.json").exists():
        st.error(f"No demo bundle in {DEMO}. Run `make freeze` first.")
        return
    b = load(str(DEMO))
    prov = b["meta"]["provenance"]
    if prov.get("status") != "final":
        st.warning(
            f"Provisional: benign data from `{prov.get('source')}` "
            f"({prov.get('n_crawls')} of {prov.get('n_crawls_window')} crawls). These numbers are "
            "not findings.",
            icon="⚠️",
        )
    tabs = st.tabs(
        ["Overview", "Real timeline", "Planted attacks", "Explanations", "Labeling and retraining"]
    )
    for tab, fn in zip(tabs, (overview, timeline, planted, explanations, labeling), strict=True):
        with tab:
            fn(b)
    st.caption(f"Code commit {b['meta']['commit'][:12]}; bundle checksums in manifest.json.")


main()
