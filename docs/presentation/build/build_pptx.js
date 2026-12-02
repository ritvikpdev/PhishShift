// PhishShift presentation as a PowerPoint deck (pptxgenjs). Run by `make deck-pptx`:
//   node build_pptx.js deck_data.json notes.json ../PhishShift_draft.pptx
// deck_data.json comes from scripts/export_deck_data.py (counts and rates only, no URLs).
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const [, , dataPath, notesPath, outPath] = process.argv;
const D = JSON.parse(fs.readFileSync(dataPath, "utf8"));

const HEX = {
  dark: "13233A", light: "F6F5F1", card: "FFFFFF", soft: "4A5568", softDark: "C9D3E0",
  blue: "257DE0", blueText: "1C64B8", orange: "F47230", aqua: "00B894", yellow: "F2A600",
  grey: "9C9C9C", grid: "DEDBD3", cardDark: "1D3150",
};

// Speaker notes, one entry per slide id.
const NOTES = JSON.parse(fs.readFileSync(notesPath, "utf8"));
const notes = (id) => NOTES[id] || "";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.title = "PhishShift: when a phishing filter goes stale (draft)";
pres.author = "PhishShift team";
pres.theme = { headFontFace: "Cambria", bodyFontFace: "Calibri" };
// Plain hex colours, so the file needs no theme post-processing.
const C = {
  text1: HEX.dark, text2: HEX.soft, background1: HEX.card, background2: HEX.light,
  accent1: HEX.blue, accent2: HEX.orange, accent5: HEX.grey, accent6: HEX.cardDark,
};

const W = 13.333, M = 0.6, CW = W - 2 * M;
const SLIDE_NO = { x: 12.0, y: 7.0, w: 0.75, h: 0.3, fontSize: 10, align: "right" };

pres.defineSlideMaster({
  title: "Cover",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: M, y: 1.7, w: CW, h: 0.4,
      fontSize: 14, bold: true, color: C.accent2, charSpacing: 2, align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 11.5, h: 1.9,
      fontSize: 44, bold: true, color: C.background1, valign: "top", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 4.2, w: 10.5, h: 1.1,
      fontSize: 20, color: C.background2, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
for (const [name, bg, fg, eye] of [
  ["Content", C.background2, C.text1, C.accent1],
  ["Content dark", C.text1, C.background1, C.accent2],
]) {
  pres.defineSlideMaster({
    title: name,
    background: { color: bg },
    slideNumber: { ...SLIDE_NO, color: name === "Content" ? HEX.soft : HEX.softDark },
    objects: [
      { placeholder: { options: { name: "eyebrow", type: "body", x: M, y: 0.35, w: CW, h: 0.32,
        fontSize: 12, bold: true, color: eye, charSpacing: 2, align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.68, w: CW, h: 1.1,
        fontSize: 30, bold: true, color: fg, valign: "top", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "foot", type: "body", x: M, y: 7.0, w: 11.2, h: 0.3,
        fontSize: 10, color: name === "Content" ? C.text2 : C.background2, align: "left", margin: 0 },
        text: "" } },
    ],
  });
}

const FOOT = "PhishShift · CSCI 6443";
const PROV = `${FOOT} · Provisional: 6 of 9 normal-web snapshots`;

function slide(master, section, eyebrow, title, foot, id) {
  const s = pres.addSlide({ masterName: master, sectionTitle: section });
  s.addText(eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  s.addText(title, { placeholder: "title" });
  if (foot !== null) s.addText(foot, { placeholder: "foot" });
  s.addNotes(notes(id));
  return s;
}
function text(s, t, o) {
  s.addText(t, { isTextBox: true, fontSize: 16, color: C.text1, valign: "top", margin: 0, ...o });
}
function card(s, x, y, w, h, name, dark = false) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, objectName: name,
    fill: { color: dark ? C.accent6 : C.background1 },
    line: { color: dark ? C.accent6 : C.background1 },
    shadow: { type: "outer", color: "000000", opacity: 0.12, blur: 6, offset: 2, angle: 90 },
  });
}
function pill(s, x, y, label, color) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w: 2.0, h: 0.42, rectRadius: 0.21, fill: { color }, line: { color }, objectName: "verdict",
  });
  text(s, label, { x, y, w: 2.0, h: 0.42, fontSize: 14, bold: true, color: C.text1,
    align: "center", valign: "middle" });
}
const AXIS = {
  catAxisLabelColor: HEX.soft, valAxisLabelColor: HEX.soft, catAxisLabelFontSize: 10,
  valAxisLabelFontSize: 10, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: HEX.grid, size: 0.75 }, catGridLine: { style: "none" },
  catAxisLineShow: false, valAxisLineShow: false,
  legendFontFace: "+mn-lt", legendFontSize: 11, legendColor: HEX.dark,
  dataLabelFontFace: "+mn-lt", titleFontFace: "+mn-lt",
};

// ---------- Section A ----------
pres.addSection({ title: "Speaker A: problem and data" });
const A = "Speaker A: problem and data";

{ // 1 cover
  const s = pres.addSlide({ masterName: "Cover", sectionTitle: A });
  s.addText("CSCI 6443 DATA MINING · FINAL PROJECT", { placeholder: "eyebrow" });
  s.addText("PhishShift: when a phishing filter goes stale", { placeholder: "title" });
  s.addText("Can unlabeled traffic warn us that a URL classifier is falling behind, say what " +
    "changed, and tell us what to label next?", { placeholder: "body" });
  text(s, "[Team member names] · December 3, 2026", { x: M, y: 5.6, w: 8, h: 0.4, fontSize: 14,
    color: C.background2 });
  s.addNotes(notes("cover"));
}

{ // 2 problem
  const s = slide("Content", A, "The business problem",
    "A phishing filter is trained once, but attackers change every week", FOOT, "problem");
  const items = [
    ["Attackers move", "New hosting platforms, new domains, new page tricks: phishing shifts week to week."],
    ["Labels arrive late", "Knowing which URLs were really phishing takes analysts, feeds and time. Until then the filter’s misses are invisible."],
    ["Misses are expensive", "One credential-phishing page that slips through can mean an account takeover or a wire-fraud loss."],
  ];
  items.forEach(([h, b], i) => {
    const x = M + i * 4.1;
    card(s, x, 2.05, 3.85, 2.85, `problem card ${i + 1}`);
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: 2.3, w: 0.55, h: 0.55, fill: { color: C.accent2 },
      line: { color: C.accent2 }, objectName: `problem marker ${i + 1}` });
    text(s, String(i + 1), { x: x + 0.3, y: 2.3, w: 0.55, h: 0.55, fontSize: 18, bold: true,
      color: C.background1, align: "center", valign: "middle" });
    text(s, h, { x: x + 0.3, y: 3.05, w: 3.3, h: 0.45, fontSize: 20, bold: true, fontFace: "Cambria" });
    text(s, b, { x: x + 0.3, y: 3.55, w: 3.3, h: 1.25, fontSize: 15, color: C.text2 });
  });
  text(s, [
    { text: "The question a security lead faces: ", options: {} },
    { text: "is our model still working this week, and if not, what should we fix first?", options: { bold: true } },
  ], { x: M, y: 5.35, w: 11.5, h: 0.9, fontSize: 20, color: C.text2 });
}

{ // 3 question
  const s = slide("Content", A, "What we set out to test",
    "Four hypotheses, pass/fail rules set first", FOOT, "question");
  const items = [
    ["H1", "Decay", "Does a model trained once really lose recall over time?"],
    ["H2", "Detect", "Can a label-free monitor alarm sooner than standard checks, at the same false-alarm rate?"],
    ["H3", "Canary", "Do a few labeled samples a week add earlier warnings?"],
    ["H4", "Explain and act", "Can it say what changed, and pick better URLs to label?"],
  ];
  items.forEach(([k, h, b], i) => {
    const x = M + i * 3.07;
    card(s, x, 1.95, 2.85, 3.6, `hypothesis ${k}`);
    text(s, k, { x: x + 0.3, y: 2.2, w: 2.3, h: 0.75, fontSize: 40, bold: true, color: C.accent1, fontFace: "Cambria" });
    text(s, h, { x: x + 0.3, y: 3.0, w: 2.3, h: 0.45, fontSize: 18, bold: true, fontFace: "Cambria" });
    text(s, b, { x: x + 0.3, y: 3.5, w: 2.3, h: 1.9, fontSize: 15, color: C.text2 });
  });
  text(s, "H2 is the headline. We report every hypothesis, including the ones that failed.",
    { x: M, y: 5.9, w: 11.5, h: 0.5, fontSize: 18, color: C.text2 });
}

{ // 4 data
  const s = slide("Content", A, "The data",
    "Two years of real phishing, mixed 1 to 100 with ordinary web traffic",
    `${FOOT} · Sources: OpenPhish, Phishing.Database, Tranco, Common Crawl`, "data");
  const stats = [
    ["375,476", "phishing URLs over 107 weeks (OpenPhish)"],
    ["2,900", "popular websites (Tranco), pages from 9 Common Crawl snapshots"],
    ["1.65M", "URLs from Phishing.Database, to replicate"],
  ];
  stats.forEach(([n, l], i) => {
    const y = 1.95 + i * 1.45;
    text(s, n, { x: M, y, w: 3.6, h: 0.65, fontSize: 36, bold: true, color: C.accent1, fontFace: "Cambria" });
    text(s, l, { x: M, y: y + 0.65, w: 3.6, h: 0.7, fontSize: 14, color: C.text2 });
  });
  text(s, "We never visit a phishing URL: archives and index files only.",
    { x: M, y: 6.3, w: 3.6, h: 0.55, fontSize: 12, italic: true, color: C.text2 });
  s.addChart(pres.charts.LINE, [{ name: "Phishing URLs per week", labels: D.weekly_phish.labels,
    values: D.weekly_phish.values }], {
    x: 4.55, y: 1.9, w: 8.2, h: 4.85, ...AXIS, chartColors: [HEX.orange], lineSize: 2,
    lineDataSymbol: "none", showLegend: false, showTitle: true, titleFontSize: 13,
    titleColor: HEX.dark, title: "Phishing URLs per week in our sample",
    valAxisLabelFormatCode: "#,##0", catAxisLabelFrequency: 1, objectName: "weekly phishing chart",
  });
}

{ // 5 hosting
  const s = slide("Content", A, "What the data shows",
    "Attackers hop between free hosting platforms from quarter to quarter",
    `${FOOT} · Source: OpenPhish history · share of phishing URLs per quarter (2026 Q4 partial, left out)`, "hosting");
  const hosts = Object.keys(D.hosting.series);
  s.addChart(pres.charts.LINE, hosts.map((h) => ({ name: h, labels: D.hosting.labels,
    values: D.hosting.series[h] })), {
    x: M, y: 1.9, w: 8.1, h: 4.9, ...AXIS, chartColors: [HEX.blue, HEX.orange, HEX.aqua, HEX.yellow],
    lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 7, showLegend: true,
    legendPos: "b", valAxisLabelFormatCode: "0\"%\"", showTitle: true, titleFontSize: 13,
    titleColor: HEX.dark, title: "Share of phishing URLs (%)", objectName: "hosting share chart",
  });
  const v = D.hosting.series["vercel.app"];
  text(s, [
    { text: "vercel.app", options: { bold: true, breakLine: true } },
    { text: `${Math.round(v[0])}% of all phishing in late 2024, ${Math.round(v[2])}% six months later, ${Math.round(v[4])}% by the end of 2025.`, options: {} },
  ], { x: 9.1, y: 2.1, w: 3.6, h: 1.8, fontSize: 18 });
  text(s, "A model trained in late 2024 has never seen most of what arrives a year later.",
    { x: 9.1, y: 4.1, w: 3.6, h: 1.4, fontSize: 18, color: C.text2 });
}

{ // 6 fair test
  const s = slide("Content", A, "Making the test fair",
    "No easy shortcuts: phishing and normal URLs look alike on the surface", PROV, "fairtest");
  s.addChart(pres.charts.BAR, [
    { name: "Phishing", labels: D.traits.labels, values: D.traits.phishing },
    { name: "Benign", labels: D.traits.labels, values: D.traits.benign },
  ], {
    x: M, y: 1.9, w: 7.3, h: 4.9, barDir: "bar", barGrouping: "clustered", ...AXIS,
    chartColors: [HEX.orange, HEX.grey], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0\"%\"", dataLabelFontSize: 11, dataLabelColor: HEX.dark,
    valAxisMaxVal: 110, valAxisHidden: true, valGridLine: { style: "none" },
    catAxisOrientation: "maxMin", showLegend: true, legendPos: "b", barGapWidthPct: 60,
    objectName: "URL traits chart",
  });
  const pts = [
    ["Shortcut audit", `URL form alone scores ${D.traits.audit_auc.toFixed(3)} AUC, inside our 0.5 to 0.7 bound (0.795 before we fixed two collection artifacts).`],
    ["Time order only", "Train on the past, test on the future."],
    ["No leaks", "Near-duplicate phishing grouped into campaigns; no campaign or website in both training and testing."],
  ];
  pts.forEach(([h, b], i) => {
    const y = 2.0 + i * 1.55;
    text(s, h, { x: 8.3, y, w: 4.4, h: 0.4, fontSize: 18, bold: true, fontFace: "Cambria" });
    text(s, b, { x: 8.3, y: y + 0.42, w: 4.4, h: 1.05, fontSize: 15, color: C.text2 });
  });
}

// ---------- Section B ----------
pres.addSection({ title: "Speaker B: decay, monitor, results" });
const B = "Speaker B: decay, monitor, results";
const h1 = D.decay.h1["realistic logreg"];
const pts = (x) => Math.round(x * 100);

{ // 7 decay
  const s = slide("Content", B, "H1 · Decay",
    `A filter trained once drops from catching ${pts(h1.r_val)}% of phishing to ${pts(h1.recall_last)}%`, PROV, "decay");
  s.addChart(pres.charts.LINE, [
    { name: "Phishing caught, 4-week mean (%)", labels: D.decay.labels, values: D.decay.recall4 },
    { name: "When trained (%)", labels: D.decay.labels, values: D.decay.labels.map(() => pts(D.decay.r_val)) },
  ], {
    x: M, y: 1.9, w: 8.4, h: 4.9, ...AXIS, chartColors: [HEX.blue, HEX.dark], lineSize: 2.5,
    lineDataSymbol: "none", valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: "0\"%\"", showLegend: true, legendPos: "b", catAxisLabelFrequency: 1,
    objectName: "decay chart",
  });
  pill(s, 9.4, 2.05, h1.supported ? "Supported" : "Not supported", h1.supported ? HEX.aqua : HEX.orange);
  text(s, [
    { text: `Drop over the last 13 weeks: ${pts(h1.value)} points`, options: { bold: true, breakLine: true } },
    { text: `95% CI ${pts(h1.ci_lo)} to ${pts(h1.ci_hi)}`, options: {} },
  ], { x: 9.4, y: 2.75, w: 3.35, h: 1.0, fontSize: 17 });
  text(s, "Same 1% false-alarm setting throughout.", { x: 9.4, y: 3.9, w: 3.35, h: 0.7, fontSize: 15, color: C.text2 });
  const hgb = D.decay.h1["realistic hgb"], dev = D.decay.h1["dev logreg"];
  text(s, `Also holds for a tree model (${pts(hgb.value)} points) and a 1:5 mix (${pts(dev.value)} points).`,
    { x: 9.4, y: 4.7, w: 3.35, h: 1.0, fontSize: 15, color: C.text2 });
  text(s, "Logistic regression on URL text, 1:100 mix.", { x: 9.4, y: 5.9, w: 3.35, h: 0.5, fontSize: 12, italic: true, color: C.text2 });
}

{ // 8 monitor
  const s = slide("Content", B, "Our approach",
    "A weekly monitor that never needs labels to raise the alarm", FOOT, "monitor");
  const steps = [
    ["1 · Traffic", "This week’s URLs and the model’s scores. No labels."],
    ["2 · Focus", "Only risky (high score) and novel (unlike training) URLs."],
    ["3 · Signals", "Text shift, novelty, slice size, feature drift: z-scores."],
    ["4 · Alarm", "CUSUM adds up small shifts; alarm past a calibrated line."],
    ["5 · Explain", "Mine the URL patterns that grew: themes."],
    ["6 · Act", "Pick which URLs to label and retrain on."],
  ];
  const bw = 1.75, gap = 0.31;
  steps.forEach(([h, b], i) => {
    const x = M + i * (bw + gap);
    const hot = i === 3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.2, w: bw, h: 2.6, rectRadius: 0.1,
      fill: { color: C.background1 }, line: { color: hot ? C.accent2 : C.accent1, width: 2 },
      objectName: `step ${i + 1}` });
    text(s, h, { x: x + 0.15, y: 2.35, w: bw - 0.3, h: 0.45, fontSize: 15, bold: true, fontFace: "Cambria" });
    text(s, b, { x: x + 0.15, y: 2.85, w: bw - 0.3, h: 1.85, fontSize: 13, color: C.text2 });
    if (i < steps.length - 1) {
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + bw + 0.04, y: 3.38, w: gap - 0.08, h: 0.24,
        fill: { color: C.accent5 }, line: { color: C.accent5 }, objectName: `arrow ${i + 1}` });
    }
  });
  text(s, "The alarm line is set on calm, drift-free weeks so that every detector, ours and the " +
    "standard ones, raises at most 1 false alarm per 26 weeks.",
    { x: M, y: 5.3, w: 11.8, h: 0.9, fontSize: 18, color: C.text2 });
}

{ // 9 planted
  const s = slide("Content", B, "How we tested detection",
    "We planted real attack families into calm traffic and timed the alarms", FOOT, "planted");
  const items = [
    ["10", "attack families", "Groups of similar phishing found by clustering, each hidden from training."],
    ["5–40%", "of weekly phishing", "Injected as a sudden step or a slow ramp into an otherwise calm stream."],
    ["240", "runs per detector", "10 families × 2 shapes × 4 rates × 3 seeds: we know when each attack began."],
  ];
  items.forEach(([n, h, b], i) => {
    const x = M + i * 4.1;
    card(s, x, 1.95, 3.85, 3.25, `planted card ${i + 1}`);
    text(s, n, { x: x + 0.3, y: 2.15, w: 3.3, h: 0.85, fontSize: 44, bold: true, color: C.accent1, fontFace: "Cambria" });
    text(s, h, { x: x + 0.3, y: 3.0, w: 3.3, h: 0.45, fontSize: 19, bold: true, fontFace: "Cambria" });
    text(s, b, { x: x + 0.3, y: 3.5, w: 3.3, h: 1.6, fontSize: 15, color: C.text2 });
  });
  text(s, "Score: weeks from the attack’s start to the first alarm. An attack never caught counts " +
    "as the full 6-week window plus one.", { x: M, y: 5.6, w: 11.8, h: 0.9, fontSize: 18, color: C.text2 });
}

{ // 10 H2
  const s = slide("Content", B, "H2 · Detect (headline)",
    "Simple drift checks beat our label-free monitor by about a week", PROV, "h2");
  const colors = D.h2.keys.map((k, i) => (k === "LF" ? HEX.blue : i === 0 || (i === 1 && D.h2.keys[0] === "LF") ? HEX.orange : HEX.grey));
  s.addChart(pres.charts.BAR, [{ name: "Mean weeks to first alarm", labels: D.h2.labels, values: D.h2.values }], {
    x: M, y: 1.9, w: 7.6, h: 4.9, barDir: "bar", ...AXIS, chartColors: colors,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0\" wk\"",
    dataLabelFontSize: 12, dataLabelColor: HEX.dark, catAxisOrientation: "maxMin",
    valAxisHidden: true, valGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 45,
    showTitle: true, title: "Mean weeks from attack start to first alarm (lower is faster)",
    titleFontSize: 13, titleColor: HEX.dark, objectName: "H2 delay chart",
  });
  pill(s, 8.6, 2.05, D.h2.supported ? "Supported" : "Not supported", D.h2.supported ? HEX.aqua : HEX.orange);
  const lf = D.h2.values[D.h2.keys.indexOf("LF")];
  text(s, [
    { text: `LF averages ${lf.toFixed(1)} weeks. `, options: { bold: true } },
    { text: `It is faster than S1 only, and significantly slower than score shift (B2, ${D.h2.values[0].toFixed(1)} weeks) and feature drift (B3, ${D.h2.values[1].toFixed(1)}).`, options: {} },
  ], { x: 8.6, y: 2.75, w: 4.15, h: 2.0, fontSize: 16 });
  text(s, "S2 is excluded: its signal is constant at a 1:100 mix, so it can never alarm. Paired " +
    "differences with family-level confidence intervals, Holm-corrected.",
    { x: 8.6, y: 4.9, w: 4.15, h: 1.4, fontSize: 13, color: C.text2 });
}

{ // 11 real world
  const s = slide("Content", B, "On real traffic",
    "In real traffic most detectors alarm almost every week", PROV, "realworld");
  const r = D.real;
  s.addChart([
    { type: pres.charts.BAR, data: [
      { name: "LF alarm week", labels: r.labels, values: r.lf },
      { name: `${r.best_name} alarm week`, labels: r.labels, values: r.best },
    ], options: { barGrouping: "clustered", chartColors: [HEX.blue, HEX.orange], barGapWidthPct: 20 } },
    { type: pres.charts.LINE, data: [
      { name: "Phishing caught, 4-week mean (%)", labels: r.labels, values: r.recall4 },
    ], options: { chartColors: [HEX.dark], lineSize: 2.5, lineDataSymbol: "none" } },
  ], {
    x: M, y: 1.9, w: 8.4, h: 4.9, ...AXIS, valAxisMinVal: 0, valAxisMaxVal: 100,
    valAxisLabelFormatCode: "0\"%\"", showLegend: true, legendPos: "b", catAxisLabelFrequency: 1,
    objectName: "real timeline chart",
  });
  text(s, [
    { text: `Alarm weeks out of ${r.n_weeks}: `, options: {} },
    { text: `LF ${r.counts.LF}`, options: { bold: true } },
    { text: `, B2 ${r.counts.B2}, B3 ${r.counts.B3}.`, options: {} },
  ], { x: 9.4, y: 2.1, w: 3.35, h: 1.0, fontSize: 17 });
  text(s, "They keep firing while recall falls and while it recovers.",
    { x: 9.4, y: 3.25, w: 3.35, h: 0.9, fontSize: 17, color: C.text2 });
  text(s, [
    { text: "The normal web changes too: ", options: {} },
    { text: "drift is not the same as a broken model.", options: { bold: true } },
  ], { x: 9.4, y: 4.35, w: 3.35, h: 1.3, fontSize: 17 });
}

// ---------- Section C ----------
pres.addSection({ title: "Speaker C: explain, demo, takeaways" });
const SC = "Speaker C: explain, demo, takeaways";

{ // 12 explain
  const s = slide("Content", SC, "H4 · Explain and act",
    "When it does alarm, the monitor can name what changed", PROV, "explain");
  const stats = [["72%", "of alarmed runs: a mined theme points at the planted family (29 runs)", HEX.blue],
    ["23%", "of all runs, below our 80% target, because LF often never alarms", HEX.orange]];
  stats.forEach(([n, l, col], i) => {
    const x = M + i * 3.55;
    card(s, x, 1.95, 3.3, 2.7, `explain stat ${i + 1}`);
    text(s, n, { x: x + 0.3, y: 2.15, w: 2.7, h: 0.95, fontSize: 48, bold: true, color: col, fontFace: "Cambria" });
    text(s, l, { x: x + 0.3, y: 3.15, w: 2.7, h: 1.4, fontSize: 15, color: C.text2 });
  });
  text(s, [
    { text: "Themes are URL patterns that grew since training (frequent-pattern mining, false-discovery-rate filtered). ", options: {} },
    { text: "H4 not supported overall.", options: { bold: true } },
  ], { x: M, y: 4.95, w: 6.85, h: 1.2, fontSize: 14, color: C.text2 });
  card(s, 8.0, 1.95, 4.73, 4.2, "example theme");
  text(s, "Example theme, in plain words", { x: 8.3, y: 2.15, w: 4.2, h: 0.45, fontSize: 18, bold: true, fontFace: "Cambria" });
  text(s, [
    { text: "“A subdomain on ", options: {} }, { text: "pages.dev", options: { bold: true } },
    { text: " (free hosting), path containing ", options: {} }, { text: "html", options: { bold: true } },
    { text: " forms”", options: {} },
  ], { x: 8.3, y: 2.7, w: 4.2, h: 1.2, fontSize: 17 });
  text(s, "Precision 1.00: every URL matching it that week was from the planted family.",
    { x: 8.3, y: 4.0, w: 4.2, h: 0.8, fontSize: 14, color: C.text2 });
  text(s, "Targeted vs random labeling: [result pending: final run]",
    { x: 8.3, y: 5.0, w: 4.2, h: 0.8, fontSize: 14, bold: true, color: C.accent2 });
}

{ // 13 demo
  const s = slide("Content dark", SC, "Live demo",
    "The weekly monitor, as a security lead would use it", FOOT, "demo");
  const items = [
    ["Overview", "Each hypothesis as a card: verdict plus the caveat next to it."],
    ["Real timeline", "Recall, false-alarm rate and the alarm line, week by week."],
    ["What changed?", "Pick an alarm week and read its themes: the URL patterns that grew."],
    ["Planted attack", "One planted family: when it started, when each detector fired."],
  ];
  items.forEach(([h, b], i) => {
    const x = M + i * 3.07;
    card(s, x, 2.0, 2.85, 3.4, `demo step ${i + 1}`, true);
    text(s, String(i + 1), { x: x + 0.3, y: 2.2, w: 2.3, h: 0.75, fontSize: 40, bold: true, color: C.accent2, fontFace: "Cambria" });
    text(s, h, { x: x + 0.3, y: 3.0, w: 2.3, h: 0.45, fontSize: 19, bold: true, color: C.background1, fontFace: "Cambria" });
    text(s, b, { x: x + 0.3, y: 3.5, w: 2.3, h: 1.8, fontSize: 15, color: C.background2 });
  });
  text(s, "Runs offline from saved results (make demo); no URL is ever shown or visited. " +
    "Backup screenshots: [add after the final run].",
    { x: M, y: 5.8, w: 11.8, h: 0.6, fontSize: 14, color: C.background2 });
}

{ // 14 takeaways
  const s = slide("Content", SC, "What a security lead should do", "Four takeaways",
    `${FOOT} · Draft: numbers from 6 of 9 normal-web snapshots; confirm with the final run`, "takeaways");
  const items = [
    ["Retrain on a schedule", `A model left alone lost ${pts(h1.value)} points of recall within two years. Don’t wait for an alarm.`],
    ["Start with simple checks", "Watching the average score and top-feature drift caught planted attacks about a week sooner than our monitor."],
    ["Drift is not failure", "Real traffic drifts most weeks because the normal web changes too. Confirm with a small labeled sample before acting."],
    ["Use alarms to explain", "Mined themes named the planted attack in 72% of alarmed runs: a head start for analysts."],
  ];
  items.forEach(([h, b], i) => {
    const x = M + (i % 2) * 6.15, y = 1.75 + Math.floor(i / 2) * 2.45;
    card(s, x, y, 5.95, 2.2, `takeaway ${i + 1}`);
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: y + 0.3, w: 0.6, h: 0.6,
      fill: { color: i === 2 ? C.accent2 : C.accent1 }, line: { color: i === 2 ? C.accent2 : C.accent1 },
      objectName: `takeaway marker ${i + 1}` });
    text(s, String(i + 1), { x: x + 0.3, y: y + 0.3, w: 0.6, h: 0.6, fontSize: 20, bold: true,
      color: C.background1, align: "center", valign: "middle" });
    text(s, h, { x: x + 1.15, y: y + 0.3, w: 4.5, h: 0.5, fontSize: 20, bold: true, fontFace: "Cambria" });
    text(s, b, { x: x + 1.15, y: y + 0.85, w: 4.5, h: 1.25, fontSize: 15, color: C.text2 });
  });
}

{ // 15 limits
  const s = slide("Content dark", SC, "Limits and next steps", "What we would do with more time",
    `${FOOT} · Code and reports: [repository link]`, "limits");
  const col = (x, head, items) => {
    text(s, head, { x, y: 1.9, w: 5.6, h: 0.5, fontSize: 22, bold: true, color: C.background1, fontFace: "Cambria" });
    text(s, items.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1 } })),
      { x, y: 2.5, w: 5.6, h: 3.0, fontSize: 17, color: C.background2, paraSpaceAfter: 10, margin: [0, 0, 0, 4] });
  };
  col(M, "Limits", [
    "URL text only: no page content, no email context.",
    "One main phishing feed; second-feed replication: [final run].",
    "Planted attacks are realistic but still simulated.",
    "A few labels a week (H3) did not add earlier warnings.",
  ]);
  col(6.9, "Next", [
    "Combine the simple checks with our themes.",
    "Alarm on model-relevant drift only, not all web change.",
    "Test on a company’s own mail-filter logs.",
  ]);
  text(s, "Thank you. Questions?", { x: M, y: 5.85, w: 11.8, h: 0.7, fontSize: 28, bold: true,
    color: C.background1, fontFace: "Cambria" });
}

(async () => {
  await pres.writeFile({ fileName: outPath });
  console.log("wrote", outPath);
})();
