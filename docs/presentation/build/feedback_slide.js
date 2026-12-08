// One slide answering the presentation feedback, styled like FINAL__PhishShift.pptx.
// Usage (from docs/presentation/build): node feedback_slide.js <reports/feedback dir>
// Reads findings.json and slide_examples.json; writes feedback_slide.pptx there (git-ignored:
// it shows real, defanged phishing URLs).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const dir = process.argv[2];
const f = JSON.parse(fs.readFileSync(path.join(dir, "findings.json"), "utf8"));
const ex = JSON.parse(fs.readFileSync(path.join(dir, "slide_examples.json"), "utf8"));

const C = { bg: "0E1014", panel: "161A21", line: "2A303B", text: "E8EAEE", muted: "8E96A3", teal: "5EEAD4", orange: "F5A97F" };
const HEAD = "Segoe UI Semibold", MONO = "Consolas";
const pct = (v, d = 1) => (100 * v).toFixed(d) + "%";
const num = (v) => v.toFixed(3);
const pts = (v) => (v >= 0 ? "+" : "") + (100 * v).toFixed(1) + " pts";

const RUN = "realistic logreg";
const base = f.base.filter((r) => r.run === RUN);
const LIST = "phished_brands"; // the chart shows this list; the text reports both
const brandRows = (list) => f.brand.filter((r) => r.run === RUN && r.brands === list);
const withBrand = brandRows(LIST);
const withTop = brandRows("tranco_top100");
const pick = (rows, part) => rows.find((r) => r.part === part);
const d = f.brand_minus_base[RUN + " | " + LIST];
const dTop = f.brand_minus_base[RUN + " | tranco_top100"];

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625 in, as in the final deck
pres.title = "PhishShift feedback";
const s = pres.addSlide();
s.background = { color: C.bg };

const text = (t, o) => s.addText(t, { isTextBox: true, margin: 0, fontFace: HEAD, color: C.text, ...o });
text("FEEDBACK • BASE MODEL AND BRAND FEATURES", { x: 0.45, y: 0.28, w: 6, h: 0.22, fontFace: MONO, fontSize: 9, color: C.teal, charSpacing: 1 });
text("How good is the base model, and do brand look-alikes help?", { x: 0.45, y: 0.5, w: 9.1, h: 0.45, fontSize: 22 });
text("PHISHSHIFT  •  CSCI 6443  •  DATA MINING", { x: 0.45, y: 5.3, w: 5, h: 0.2, fontFace: MONO, fontSize: 8, color: C.muted });
text("Add-on run on the final data (9 crawls); headline results unchanged", { x: 5.0, y: 5.3, w: 4.55, h: 0.2, fontFace: MONO, fontSize: 8, color: C.muted, align: "right" });

// Left panel: base model table
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.45, y: 1.1, w: 4.55, h: 3.0, fill: { color: C.panel }, line: { color: C.line, width: 0.75 }, rectRadius: 0.08 });
text("BASE MODEL  •  LOGISTIC REGRESSION  •  1 PHISHING : 100 ORDINARY", { x: 0.65, y: 1.22, w: 4.2, h: 0.22, fontFace: MONO, fontSize: 8, color: C.teal });
const hdr = ["", "Catch rate (recall)", "Precision", "False-pos. rate", "ROC-AUC", "PR-AUC"].map((t) => ({
  text: t, options: { bold: false, color: C.muted, fontFace: MONO, fontSize: 8 },
}));
const row = (label, r) => [
  { text: label, options: { color: C.text, fontFace: HEAD, fontSize: 9 } },
  ...[pct(r.recall), pct(r.precision), pct(r.fpr, 2), num(r.roc_auc), num(r.pr_auc)].map((t) => ({ text: t, options: { color: C.text, fontFace: MONO, fontSize: 10 } })),
];
s.addTable(
  [hdr, row("Validation", pick(base, "validation")), row("Test, all 99 weeks", pick(base, "test (all weeks)")), row("Test, last 13 weeks", pick(base, "test (last 13 weeks)"))],
  { x: 0.6, y: 1.55, w: 4.25, colW: [1.13, 0.68, 0.72, 0.62, 0.55, 0.55], rowH: 0.36, border: { type: "solid", pt: 0.5, color: C.line }, fill: { color: C.panel }, valign: "middle", margin: 0.04 }
);
text(
  "Catch rate = recall: the share of phishing flagged at one fixed threshold, set on validation so 1% of ordinary links are flagged. Test = every week after the 8 training weeks.",
  { x: 0.65, y: 3.22, w: 4.2, h: 0.75, fontSize: 9, color: C.muted, fontFace: "Segoe UI" }
);

// Right panel: brand features
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.2, y: 1.1, w: 4.35, h: 3.0, fill: { color: C.panel }, line: { color: C.line, width: 0.75 }, rectRadius: 0.08 });
text("BRAND FEATURES  •  " + f.brand_lists[LIST].length + " COMMONLY PHISHED BRANDS", { x: 5.4, y: 1.22, w: 4.0, h: 0.22, fontFace: MONO, fontSize: 8, color: C.teal });
const order = ["brand_outside", "brand_combo", "brand_lookalike"];
const names = { brand_outside: "Brand outside real domain", brand_combo: "Brand inside a longer name", brand_lookalike: "Look-alike (paypa1)" };
const prev = Object.fromEntries(f.prevalence[LIST].map((r) => [r.feature, r]));
s.addChart(
  pres.charts.BAR,
  [
    { name: "Phishing", labels: order.map((k) => names[k]), values: order.map((k) => +(100 * prev[k].phishing).toFixed(1)) },
    { name: "Ordinary", labels: order.map((k) => names[k]), values: order.map((k) => +(100 * prev[k].benign).toFixed(1)) },
  ],
  {
    x: 5.3, y: 1.42, w: 4.15, h: 1.62, barDir: "bar", valAxisMinVal: 0, valAxisMaxVal: Math.ceil(Math.max(...order.map((k) => 100 * prev[k].phishing)) * 1.3), barGrouping: "clustered", chartColors: [C.orange, C.muted],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"', dataLabelColor: C.text, dataLabelFontSize: 8, dataLabelFontFace: MONO,
    catAxisLabelColor: C.text, catAxisLabelFontSize: 8, catAxisLabelFontFace: "Segoe UI", catAxisOrientation: "maxMin",
    valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendColor: C.muted, legendFontSize: 8, legendFontFace: MONO,
  }
);
const tb = pick(base, "test (all weeks)"), tw = pick(withBrand, "test (all weeks)"), tt = pick(withTop, "test (all weeks)");
const ci = (x) => `${pts(x.recall_diff)}, CI ${pts(x.recall_ci_lo)} to ${pts(x.recall_ci_hi)}`;
text(
  [
    { text: "Retrained with them, same test rows: catch rate ", options: { color: C.muted } },
    { text: `${pct(tb.recall)} → ${pct(tw.recall)} (${ci(d)}), precision ${pct(tb.precision)} → ${pct(tw.precision)}.`, options: { color: C.text, breakLine: true } },
    { text: "Tranco top-100 names instead: ", options: { color: C.muted } },
    { text: `${pct(tt.recall)} (${ci(dTop)}).`, options: { color: C.text } },
  ],
  { x: 5.4, y: 3.08, w: 4.0, h: 0.62, fontSize: 9, fontFace: "Segoe UI", paraSpaceAfter: 2 }
);
text(
  "Brand signals separate phishing from ordinary links, but the text features already cover them: no gain in catch rate.",
  { x: 5.4, y: 3.7, w: 4.0, h: 0.34, fontSize: 9, fontFace: HEAD, color: C.teal }
);

// Bottom strip: real (defanged) phishing links where each feature fires
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.45, y: 4.25, w: 9.1, h: 0.92, fill: { color: C.panel }, line: { color: C.line, width: 0.75 }, rectRadius: 0.08 });
text("REAL PHISHING LINKS FROM THE FEED (DEFANGED)", { x: 0.65, y: 4.33, w: 6, h: 0.2, fontFace: MONO, fontSize: 8, color: C.teal });
const clip = (u) => (u.length > 92 ? u.slice(0, 89) + "..." : u);
// One example per feature: the shortest that no other feature line also lists (clearest case).
const others = (k) => new Set(order.filter((o) => o !== k).flatMap((o) => ex[o] || []));
const example = (k) => [...(ex[k] || [])].filter((u) => !others(k).has(u)).sort((a, b) => a.length - b.length)[0] || "(none)";
text(
  order.map((k, i) => ({
    text: `${names[k]}:  ${clip(example(k))}`,
    options: { breakLine: i < order.length - 1 },
  })),
  { x: 0.65, y: 4.55, w: 8.75, h: 0.55, fontFace: MONO, fontSize: 8, color: C.text, paraSpaceAfter: 2 }
);

s.addNotes(
  "Answers the feedback. Left: the base classifier on held-out test weeks; catch rate is recall at the fixed 1%-FPR threshold. " +
  "Right: the suggested brand-similarity features (brand outside the registered domain, combo-squats, look-alikes after undoing 0/o and 1/l swaps), " +
  "how often they fire, and the model retrained with them. Exact matches to top domains are not used: our ordinary links come from Tranco, so that would leak the label. " +
  "This is an add-on run; H1 to H4 are unchanged."
);

pres.writeFile({ fileName: path.join(dir, "feedback_slide.pptx") }).then((p) => console.log("wrote " + p));
