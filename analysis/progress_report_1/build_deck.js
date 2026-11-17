const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
const NOTES = require("./notes.json"); // narration, one per slide
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Team 11586 Progress Report 1";

// Minimal palette: teal + navy on white
const TEAL = "2A8C82", NAVY = "1D3A4B", TINT = "EAF4F2", GRAY = "F3F5F6",
  BODY = "2F3B44", MUTED = "6E7A82", WHITE = "FFFFFF", SILVER = "9AA5AC";
const F = "Calibri";
const TECH = "1F7A70"; // technique names: bold, darker teal
// "**term**" in a string marks a statistics / data-mining technique
function rich(txt, base = {}) {
  return txt.split("**").map((p, i) => ({ text: p, options: i % 2 ? { ...base, bold: true, color: TECH } : { ...base } })).filter((r) => r.text);
}
const STAGES = ["Selection", "Preprocessing", "Transformation", "Data mining", "Evaluation"];
const stage = (i, sub) => `0${i + 1}  ${STAGES[i].toUpperCase()}${sub ? " · " + sub : ""}`;
let pageNo = 0;

// ---------- motif ----------
function cornerTR(s, k = 1) {
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 13.33 - 1.3 * k, y: 0, w: 1.3 * k, h: 1.3 * k, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 13.33 - 1.95 * k, y: 0.22 * k, w: 0.55 * k, h: 0.55 * k, fill: { type: "none" }, line: { color: TEAL, width: 2 } });
}
function cornerBL(s, k = 1) {
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 7.5 - 0.6 * k, w: 0.6 * k, h: 0.6 * k, fill: { color: NAVY }, line: { color: NAVY } });
}
function frame(s, label, title) {
  pageNo++;
  cornerTR(s, 0.8); cornerBL(s, 0.8);
  s.addShape(pres.shapes.DIAMOND, { x: 0.6, y: 0.42, w: 0.3, h: 0.3, fill: { color: TEAL }, line: { color: TEAL } });
  s.addText(label, { x: 1.05, y: 0.35, w: 9, h: 0.45, margin: 0, fontFace: F, fontSize: 16, bold: true, color: TEAL, charSpacing: 2, valign: "middle" });
  s.addText(title, { x: 0.6, y: 0.85, w: 11.2, h: 0.85, margin: 0, fontFace: F, fontSize: 32, bold: true, color: NAVY, valign: "middle" });
  s.addText(String(pageNo), { x: 12.2, y: 6.95, w: 0.6, h: 0.35, margin: 0, fontFace: F, fontSize: 15, color: MUTED, align: "right" });
}

// ---------- building blocks ----------
function rect(s, x, y, w, h, fill) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill } });
}
// card: bold heading line + body statement
function card(s, x, y, w, h, headTxt, bodyTxt, { fill = TINT, hs = 18, bs = 16, num = null } = {}) {
  rect(s, x, y, w, h, fill);
  let tx = x + 0.25;
  if (num !== null) {
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.18, w: 0.46, h: 0.46, fill: { color: TEAL }, line: { color: TEAL } });
    s.addText(String(num), { x: x + 0.2, y: y + 0.18, w: 0.46, h: 0.46, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: WHITE });
    tx = x + 0.82;
  }
  s.addText([
    { text: headTxt, options: { bold: true, color: NAVY, fontSize: hs, breakLine: true } },
    ...rich(bodyTxt, { color: BODY, fontSize: bs }),
  ], { x: tx, y: y + 0.12, w: x + w - tx - 0.2, h: h - 0.24, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 4 });
}
// row: label chip on the left, statement on the right
function row(s, x, y, w, h, label, txt, { lw = 2.0, size = 16, ls = 17, chip = NAVY } = {}) {
  rect(s, x, y, lw, h, chip);
  s.addText(label, { x, y, w: lw, h, margin: 0.08, align: "center", valign: "middle", fontFace: F, fontSize: ls, bold: true, color: WHITE });
  rect(s, x + lw, y, w - lw, h, GRAY);
  s.addText(rich(txt, { color: BODY, fontSize: size }), { x: x + lw + 0.2, y, w: w - lw - 0.35, h, margin: 0, valign: "middle", fontFace: F });
}
function formula(s, x, y, w, h, txt, size = 18) {
  rect(s, x, y, w, h, NAVY);
  s.addText(txt, { x: x + 0.2, y, w: w - 0.4, h, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: size, color: WHITE, bold: true });
}
function arrow(s, x, y, w) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
}
function takeaway(s, y, txt, size = 18, h = 0.58, w = 11.6) {
  s.addShape(pres.shapes.DIAMOND, { x: 0.6, y: y + h / 2 - 0.16, w: 0.32, h: 0.32, fill: { color: TEAL }, line: { color: TEAL } });
  s.addText(rich(txt, { fontSize: size, bold: true, color: NAVY }), { x: 1.1, y, w, h, margin: 0, valign: "middle", fontFace: F });
}
// horizontal bar chart in the deck's style; `hi` = indices drawn in teal.
// With `ci` ([[lo, hi], ...]) the value and its 95% CI go into the category label,
// and error bars are added to the chart XML after writing (pptxgenjs has no error bars).
const ERRBARS = []; // { title, plus: [], minus: [] }
const sgn = (v, d) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d);
function hbar(s, x, y, w, h, title, labels, values, hi, { min, max, fmt = "0.00", size = 15, ci = null, dec = 2 } = {}) {
  const colors = labels.map((_, i) => (hi.includes(i) ? TEAL : SILVER));
  if (ci) {
    labels = labels.map((l, i) => `${l}\n${sgn(values[i], dec)}  [${sgn(ci[i][0], dec)}, ${sgn(ci[i][1], dec)}]`);
    ERRBARS.push({ title, plus: ci.map(([, b], i) => +(b - values[i]).toFixed(4)), minus: ci.map(([a], i) => +(values[i] - a).toFixed(4)) });
  }
  s.addChart(pres.charts.BAR, [{ name: title, labels, values }], {
    x, y, w, h, barDir: "bar", chartColors: colors,
    showTitle: true, title, titleFontSize: 16, titleColor: NAVY, titleFontFace: F,
    showValue: !ci, dataLabelPosition: "outEnd", dataLabelFontSize: size, dataLabelColor: NAVY, dataLabelFormatCode: fmt,
    catAxisLabelColor: BODY, catAxisLabelFontSize: size, catAxisLabelFontFace: F, catAxisLabelPos: "low", valAxisHidden: true,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, catAxisOrientation: "maxMin",
    valAxisMinVal: min, valAxisMaxVal: max, barGapWidthPct: 60,
  });
}
// problems in the raw data are numbered ①–⑨ in red, and fixed under the same number in preprocessing
const RED = "B5462F";
const CIRC = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨"];

// ---------- Title ----------
{
  const s = pres.addSlide();
  pageNo++;
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.9, y: 4.3, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("AI CUP 2026 · E.SUN BANK AGENT FUND MANAGER", { x: 0.9, y: 1.5, w: 8.5, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL, charSpacing: 2 });
  s.addText("Every Trade Decided by Data", { x: 0.9, y: 2.1, w: 8.5, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Knowledge discovery on stock tables, a company graph and news text, and the live system it feeds", { x: 0.9, y: 3.35, w: 7.8, h: 1.0, margin: 0, fontFace: F, fontSize: 20, color: BODY });
  s.addText("Team 11586  |  Progress Report 1  |  Data Mining", { x: 0.9, y: 4.75, w: 8, h: 0.45, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  const members = [["113034008", "凃智中"], ["113034038", "林芷瀅"], ["113000220", "張津銪"], ["111096033", "許家炘"]];
  members.forEach(([id, name], i) => {
    s.addText([{ text: id + "  ", options: { color: MUTED } }, { text: name, options: { color: NAVY, bold: true } }],
      { x: 0.9 + (i % 2) * 2.9, y: 5.35 + Math.floor(i / 2) * 0.42, w: 2.8, h: 0.4, margin: 0, fontFace: F, fontSize: 16, valign: "middle" });
  });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Outline ----------
{
  const s = pres.addSlide();
  frame(s, "OUTLINE", "What we will cover");
  const items = [
    ["The contest", "Rules, costs and our research question"],
    ["The data", "Raw data, exploration and preprocessing (stages 1–2)"],
    ["Transformation", "Stock tables to daily ranks, the company graph, news to scored events (stage 3)"],
    ["Data mining", "Factor funnel, LightGBM, graph and text tests (stage 4)"],
    ["Evaluation and the live system", "Simulated seasons, what went live, first results (stage 5)"],
  ];
  items.forEach(([a, b], i) => {
    const y = 1.95 + i * 1.0;
    rect(s, 0.6, y, 9.0, 0.9, i % 2 ? GRAY : TINT);
    s.addText(`0${i + 1}`, { x: 0.8, y, w: 0.9, h: 0.9, margin: 0, valign: "middle", fontFace: F, fontSize: 28, bold: true, color: TEAL });
    s.addText([{ text: a, options: { bold: true, color: NAVY, fontSize: 20, breakLine: true } }, { text: b, options: { color: BODY, fontSize: 16 } }],
      { x: 1.75, y, w: 7.7, h: 0.9, margin: 0, valign: "middle", fontFace: F });
  });
  s.addShape(pres.shapes.DIAMOND, { x: 10.2, y: 2.3, w: 2.0, h: 2.0, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 11.3, y: 4.0, w: 1.3, h: 1.3, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.15, y: 4.95, w: 0.8, h: 0.8, fill: { color: TEAL }, line: { color: TEAL } });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Competition ----------
{
  const s = pres.addSlide();
  frame(s, "COMPETITION", "A fund contest where no human may decide the trades");
  card(s, 0.6, 2.05, 3.85, 2.55, "The game", "We manage a simulated NT$1 billion fund on 150 official Taiwan stocks for 24 trading days, holding 20–30 of them, ranked only by return.", { num: 1, bs: 18 });
  card(s, 4.74, 2.05, 3.85, 2.55, "The rule", "Every trade must come from an AI agent; a person may not decide or edit the orders. Share counts follow an official formula.", { num: 2, bs: 18 });
  card(s, 8.88, 2.05, 3.85, 2.55, "The cost", "Each round trip costs about 0.585% in fees and tax, so a signal that trades too often loses money.", { num: 3, bs: 18 });
  formula(s, 0.6, 5.0, 12.13, 1.25, "Our question: does public data hold stock signals that are real, and still profitable after trading costs?", 21);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Roadmap ----------
{
  const s = pres.addSlide();
  frame(s, "ROADMAP", "Five knowledge-discovery stages, three kinds of data");
  const what = [
    "Choose sources; rebuild the stock list for every year",
    "Align every value to the time it became public",
    "Tables to ranks, a dated company graph, news to events",
    "Factor funnel; LightGBM, graph and text tests",
    "Simulated seasons and pre-registered comparisons",
  ];
  STAGES.forEach((t, i) => {
    const x = 0.6 + i * 2.5;
    s.addShape(pres.shapes.OVAL, { x: x + 0.62, y: 2.0, w: 1.0, h: 1.0, fill: { color: WHITE }, line: { color: TEAL, width: 2.5 } });
    s.addText(`0${i + 1}`, { x: x + 0.62, y: 2.0, w: 1.0, h: 1.0, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 24, bold: true, color: TEAL });
    if (i < 4) arrow(s, x + 1.75, 2.5, 0.95);
    s.addText(t, { x, y: 3.15, w: 2.25, h: 0.5, margin: 0, align: "center", fontFace: F, fontSize: 19, bold: true, color: NAVY });
    s.addText(what[i], { x: x + 0.05, y: 3.65, w: 2.15, h: 1.2, margin: 0, align: "center", valign: "top", fontFace: F, fontSize: 16, color: BODY });
  });
  const data = [["Stock tables", "prices, valuation, ownership, revenue"], ["Company graph", "five kinds of relationship"], ["News text", "news, revenue reports, announcements"]];
  data.forEach(([a, b], i) => {
    const x = 0.6 + i * 4.1;
    rect(s, x, 5.25, 3.9, 1.2, i === 0 ? TINT : GRAY);
    s.addText([{ text: a, options: { bold: true, color: NAVY, fontSize: 18, breakLine: true } }, { text: b, options: { color: BODY, fontSize: 16 } }],
      { x: x + 0.2, y: 5.25, w: 3.5, h: 1.2, margin: 0, align: "center", valign: "middle", fontFace: F });
  });
  s.addText(rich("Throughout the deck, **teal bold** marks a statistics or data-mining technique; the top-left label gives the stage.", { color: MUTED, fontSize: 15 }), { x: 0.6, y: 6.62, w: 11.4, h: 0.4, margin: 0, fontFace: F });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Selection: raw data and its problems ----------
{
  const s = pres.addSlide();
  frame(s, stage(0, "RAW DATA"), "The raw data, and what is wrong with them");
  s.addText([{ text: "Illustrative records. Each problem ", options: { color: MUTED } }, { text: "①–⑨", options: { color: RED, bold: true } }, { text: " is fixed under the same number in preprocessing.", options: { color: MUTED } }],
    { x: 0.6, y: 1.72, w: 12, h: 0.4, margin: 0, fontFace: F, fontSize: 15 });
  const cols = [
    ["Stock tables", "TEJ, licensed through the Department of Quantitative Finance (QF)",
      [["stock date  revenue", null], ["A     10-02 (blank)", 0], ["B     10-02 from June", 1], ["C     listed 15 days", 2]],
      ["Missing values", "Stale values", "Short price history"], "2018–2026 · 2,136 trading days × 260 stocks"],
    ["Company graph", "Annual reports, patents, shareholdings, input–output table",
      [["Major customers:", null], ["甲公司   32%", 3], ["[table inside a PDF]", 4], ["uploaded 2025-05-28", 5]],
      ["Company names, not stock codes", "Tables locked in PDFs", "Filed months after year end"], "Reports FY2012–2025 · 618k patents"],
    ["News text", "FinMind news, official revenue, company announcements",
      [["time: 05:30:00Z", 6], ["tagged to a supplier:", null], ["台積電營收年增54%", 7], ["same story × 6 outlets", 8]],
      ["Timestamps in UTC", "Numbers about another company", "One story, many articles"], "85,344 articles · 104 stocks · from 2025"],
  ];
  cols.forEach(([name, src, lines, probs, size], c) => {
    const x = 0.6 + c * 4.12, w = 3.9;
    rect(s, x, 2.2, w, 0.95, NAVY);
    s.addText([{ text: name, options: { bold: true, fontSize: 18, breakLine: true } }, { text: src, options: { fontSize: 15 } }],
      { x: x + 0.2, y: 2.2, w: w - 0.4, h: 0.95, margin: 0, valign: "middle", fontFace: F, color: WHITE });
    rect(s, x, 3.15, w, 1.75, GRAY);
    const runs = [];
    lines.forEach(([t, p], i) => {
      runs.push({ text: t, options: { color: BODY } });
      if (p !== null) runs.push({ text: "  " + CIRC[p], options: { color: RED, bold: true, fontFace: F } });
      if (i < lines.length - 1) runs[runs.length - 1].options.breakLine = true;
    });
    s.addText(runs, { x: x + 0.2, y: 3.2, w: w - 0.3, h: 1.65, margin: 0, valign: "middle", fontFace: "Consolas", fontSize: 15 });
    const pr = [];
    probs.forEach((t, i) => {
      pr.push({ text: CIRC[c * 3 + i] + " ", options: { color: RED, bold: true } });
      pr.push({ text: t, options: { color: NAVY, bold: true, breakLine: i < 2 } });
    });
    s.addText(pr, { x, y: 5.0, w, h: 1.2, margin: 0, valign: "top", fontFace: F, fontSize: 17, paraSpaceAfter: 4 });
    s.addText(size, { x, y: 6.3, w, h: 0.4, margin: 0, fontFace: F, fontSize: 15, italic: true, color: MUTED });
  });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Selection: exploration ----------
{
  const s = pres.addSlide();
  frame(s, stage(0, "EXPLORATION"), "Exploring the data changed our plans");
  card(s, 0.6, 2.0, 7.4, 1.45, "Survivorship bias", "Today's list made 2018–24 look twice as good, so we rebuild a **point-in-time list** each 31 July: top 100 listed and top 50 OTC by market cap.", { num: 1, bs: 17 });
  card(s, 0.6, 3.6, 7.4, 1.45, "Accuracy is not profit", "**Short-term reversal** predicted best but had 45–83% weekly **turnover** and trailed the market after costs.", { num: 2, bs: 17 });
  card(s, 0.6, 5.2, 7.4, 1.45, "A steady signal", "**Revenue surprise** had a positive **rank correlation** with future returns in every year from 2018 to 2026.", { num: 3, bs: 17 });
  s.addChart(pres.charts.BAR, [{ name: "Return a year", labels: ["2026 list", "Survivors", "Point-in-time"], values: [26.0, 17.0, 12.8] }], {
    x: 8.3, y: 1.95, w: 4.45, h: 4.7, barDir: "col", chartColors: [SILVER, SILVER, TEAL],
    showTitle: true, title: "Equal-weight return a year, 2018–24 (%)", titleFontSize: 15, titleColor: NAVY, titleFontFace: F,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 16, dataLabelColor: NAVY, dataLabelFormatCode: "0.0",
    catAxisLabelColor: BODY, catAxisLabelFontSize: 15, valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 30,
  });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Preprocessing ----------
{
  const s = pres.addSlide();
  frame(s, stage(1), "Preprocessing fixes each problem before any mining");
  const tl = ["Day d close: data known, decide", "Day d+1: trade at the average price", "Return label starts at day d+1"];
  tl.forEach((a, i) => {
    const x = 0.6 + i * 4.2;
    rect(s, x, 1.9, 3.7, 0.7, i === 1 ? TEAL : TINT);
    s.addText(a, { x: x + 0.1, y: 1.9, w: 3.5, h: 0.7, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: i === 1 ? WHITE : NAVY });
    if (i < 2) arrow(s, x + 3.75, 2.25, 0.4);
  });
  const fixes = [
    ["Stock tables", [
      "**Missing values**: score only if known factors carry half the weight; re-weight the rest.",
      "**Stale values**: revenue over 75 days or valuations over 400 days old count as missing.",
      "**Short history**: stocks listed under 120 trading days are left out."]],
    ["Company graph", [
      "**Entity matching** of names to stock codes; low-confidence matches are never merged.",
      "**LLM extraction** of the tables, checked on sampled pages: 83–97% precision.",
      "**Point-in-time** edges: valid only from the filing's upload date."]],
    ["News text", [
      "**Time-zone fix** to Taipei; usable that day only if out before 08:30.",
      "**Entity linking**: keep only numbers after the company's own name.",
      "**Deduplication**: reports of one event merge into one record."]],
  ];
  fixes.forEach(([name, items], c) => {
    const x = 0.6 + c * 4.12, w = 3.9;
    s.addText(name, { x, y: 2.8, w, h: 0.45, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
    items.forEach((t, i) => {
      const y = 3.3 + i * 1.07;
      rect(s, x, y, w, 0.97, GRAY);
      s.addText(CIRC[c * 3 + i], { x: x + 0.1, y, w: 0.45, h: 0.97, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 20, bold: true, color: RED });
      s.addText(rich(t, { color: BODY, fontSize: 15 }), { x: x + 0.6, y, w: w - 0.75, h: 0.97, margin: 0, valign: "middle", fontFace: F });
    });
  });
  takeaway(s, 6.55, "Every value is used only after it became public; **data leakage** tests confirm future noise never changes a score.", 17);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Transformation: stock tables ----------
{
  const s = pres.addSlide();
  frame(s, stage(2, "STOCK TABLES"), "Each factor becomes a daily rank, then one score");
  const steps = [
    ["271 candidate factors", "Each logged with a family; 157 primary (with an economic reason) can be selected, 114 auxiliary cannot."],
    ["Percentile rank each day", "Among that day's eligible stocks only, so outliers cannot dominate and every factor shares one scale."],
    ["Weighted composite", "Weights = past **rank correlation (IC)** with returns; a missing factor drops out; under half the weight known, no score."],
    ["Portfolio tilt", "Target weight ∝ capped market cap × exp(λ·z of the score), λ = 1; hold 22, keeping a stock while it ranks in the top 32."],
  ];
  steps.forEach(([a, b], i) => card(s, 0.6, 1.9 + i * 1.2, 6.0, 1.1, a, b, { num: i + 1, hs: 17, bs: 15, fill: i % 2 ? GRAY : TINT }));
  // worked example (illustrative values)
  s.addText("Worked example (illustrative): dividend yield on one day", { x: 6.9, y: 1.9, w: 5.83, h: 0.4, margin: 0, fontFace: F, fontSize: 16, bold: true, color: TEAL });
  const hd = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY } } });
  const rows = [
    [hd("Stock"), hd("Yield"), hd("Rank ÷ n"), hd("z")],
    ["A", "6.0%", "4 ÷ 4", "+1.73"], ["B", "4.5%", "3 ÷ 4", "+0.87"], ["C", "3.0%", "2 ÷ 4", "0.00"], ["D", "1.5%", "1 ÷ 4", "−0.87"],
    ["E", "blank", "—", "missing"],
  ];
  s.addTable(rows, { x: 6.9, y: 2.35, w: 5.83, colW: [1.2, 1.4, 1.6, 1.63], rowH: 0.36, fontFace: F, fontSize: 15, color: BODY, align: "center", valign: "middle", border: { type: "solid", pt: 0.75, color: "D5DBDE" }, fill: { color: WHITE } });
  formula(s, 6.9, 4.62, 5.83, 0.6, "z = (rank ÷ n − 0.5) ÷ 0.2887   (0.2887 = √(1/12))", 16);
  rect(s, 6.9, 5.35, 5.83, 1.2, TINT);
  s.addText([
    { text: "Stock A's composite, with its trend factor missing:", options: { bold: true, color: NAVY, breakLine: true } },
    { text: "S = (0.30 × 1.73 + 0.25 × 0.87 + 0.21 × (−0.87)) ÷ 0.76 = +0.73", options: { color: BODY } },
  ], { x: 7.1, y: 5.35, w: 5.5, h: 1.2, margin: 0, fontFace: F, fontSize: 15, valign: "middle", paraSpaceAfter: 4 });
  takeaway(s, 6.6, "The graph and the text end the same way: one value per stock per day.", 17, 0.45);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Transformation: company graph ----------
{
  const s = pres.addSlide();
  frame(s, stage(2, "COMPANY GRAPH"), "Graph mining, step 1: build a dated company graph");
  rect(s, 0.6, 1.85, 6.45, 4.65, GRAY);
  // nodes: kind 0 = contest stock, 1 = other Taiwan company, 2 = foreign company
  const N = {
    A: { x: 3.3, y: 3.95, r: 0.45, k: 0 }, C: { x: 6.0, y: 2.55, r: 0.36, k: 0 }, F: { x: 6.0, y: 5.4, r: 0.36, k: 2 },
    B: { x: 1.35, y: 2.75, r: 0.36, k: 1 }, E: { x: 1.2, y: 4.15, r: 0.36, k: 0 }, D: { x: 1.6, y: 5.55, r: 0.36, k: 0 },
    P: { x: 3.75, y: 5.7, r: 0.36, k: 0 },
  };
  const EDGE = [
    { a: "A", b: "C", n: 1, color: NAVY, dash: "solid", arrow: true },
    { a: "A", b: "F", n: 1, color: NAVY, dash: "solid", arrow: true },
    { a: "B", b: "A", n: 1, color: NAVY, dash: "solid", arrow: true },
    { a: "A", b: "D", n: 2, color: TEAL, dash: "dash" },
    { a: "A", b: "P", n: 3, color: "7A8790", dash: "sysDot" },
    { a: "A", b: "E", n: 4, color: "5FA79E", dash: "lgDashDot" },
  ];
  EDGE.forEach((e) => {
    const p = N[e.a], q = N[e.b];
    const dx = q.x - p.x, dy = q.y - p.y, L = Math.hypot(dx, dy), ux = dx / L, uy = dy / L;
    const x1 = p.x + ux * p.r, y1 = p.y + uy * p.r, x2 = q.x - ux * (q.r + 0.03), y2 = q.y - uy * (q.r + 0.03);
    s.addShape(pres.shapes.LINE, {
      x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1,
      line: { color: e.color, width: 2.75, dashType: e.dash, endArrowType: e.arrow ? "triangle" : undefined },
    });
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    s.addShape(pres.shapes.OVAL, { x: mx - 0.17, y: my - 0.17, w: 0.34, h: 0.34, fill: { color: WHITE }, line: { color: e.color, width: 1.5 } });
    s.addText(String(e.n), { x: mx - 0.17, y: my - 0.17, w: 0.34, h: 0.34, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 14, bold: true, color: e.color });
  });
  const KIND = [{ fill: TEAL, txt: WHITE, line: TEAL }, { fill: WHITE, txt: NAVY, line: TEAL }, { fill: NAVY, txt: WHITE, line: NAVY }];
  Object.entries(N).forEach(([id, n]) => {
    const k = KIND[n.k];
    s.addShape(pres.shapes.OVAL, { x: n.x - n.r, y: n.y - n.r, w: 2 * n.r, h: 2 * n.r, fill: { color: k.fill }, line: { color: k.line, width: 2.5 } });
    s.addText(id, { x: n.x - n.r, y: n.y - n.r, w: 2 * n.r, h: 2 * n.r, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: id === "A" ? 24 : 20, bold: true, color: k.txt });
  });
  const cap = (t, x, y, w, align = "center") => s.addText(t, { x, y, w, h: 0.32, margin: 0, align, valign: "middle", fontFace: F, fontSize: 14, color: BODY, italic: true });
  cap("stock i, to predict", 3.85, 3.8, 1.6, "left");
  cap("customer", 5.3, 2.95, 1.4); cap("foreign customer", 5.1, 5.8, 1.8);
  cap("supplier", 0.75, 2.0, 1.2); cap("text peer", 0.65, 4.55, 1.1);
  cap("group member", 0.85, 5.95, 1.5); cap("patent peer", 4.2, 5.55, 1.3, "left");
  s.addText("Letters are illustrative. Latest build: 616 core + 6,954 added nodes; 82,954 dated edges from 7 sources.", { x: 0.6, y: 6.55, w: 6.45, h: 0.4, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED });
  // legend
  const LX = 7.3, LW = 5.43;
  s.addText("Nodes: companies", { x: LX, y: 1.85, w: LW, h: 0.35, margin: 0, fontFace: F, fontSize: 17, bold: true, color: TEAL });
  ["Contest stock (150)", "Other Taiwan", "Foreign"].forEach((t, i) => {
    const k = KIND[i], x = LX + [0, 2.2, 3.85][i];
    s.addShape(pres.shapes.OVAL, { x, y: 2.28, w: 0.28, h: 0.28, fill: { color: k.fill }, line: { color: k.line, width: 2 } });
    s.addText(t, { x: x + 0.36, y: 2.22, w: 1.8, h: 0.4, margin: 0, valign: "middle", fontFace: F, fontSize: 14, color: BODY });
  });
  s.addText("Edges, each valid only from its public date", { x: LX, y: 2.72, w: LW, h: 0.35, margin: 0, fontFace: F, fontSize: 17, bold: true, color: TEAL });
  const LEG = [
    [1, NAVY, "Supply chain (directed): ", "annual reports (over 10% of sales, **LLM-extracted**), announcements, foreign 10-Ks"],
    [2, TEAL, "Business group: ", "director and major-shareholder holdings, a 20% stake or shared board seats"],
    [3, "7A8790", "Patent peers: ", "**cosine similarity** of 5-year patent-class counts, at least 0.5"],
    [4, "5FA79E", "Text peers: ", "**TF-IDF** cosine of business descriptions, top 5 per company"],
    [5, MUTED, "Industry links (not drawn): ", "**input–output table** sector pairs with a coefficient of at least 1%"],
  ];
  LEG.forEach(([n, color, head, txt], i) => {
    const y = 3.12 + i * 0.6;
    s.addShape(pres.shapes.OVAL, { x: LX, y: y + 0.1, w: 0.34, h: 0.34, fill: { color: WHITE }, line: { color, width: 1.5 } });
    s.addText(String(n), { x: LX, y: y + 0.1, w: 0.34, h: 0.34, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 14, bold: true, color });
    s.addText([{ text: head, options: { bold: true, color: NAVY } }, ...rich(txt, { color: BODY })], { x: LX + 0.45, y, w: LW - 0.45, h: 0.56, margin: 0, valign: "middle", fontFace: F, fontSize: 14 });
  });
  rect(s, LX, 6.15, LW, 0.8, TINT);
  s.addText(rich("Edge weight: equal, not learned (no LightGBM). Few supply edges report a share, and a **share-weighted** test showed no detectable difference.", { color: BODY, fontSize: 14 }),
    { x: LX + 0.15, y: 6.15, w: LW - 0.3, h: 0.8, margin: 0, valign: "middle", fontFace: F });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Transformation: news text ----------
{
  const s = pres.addSlide();
  frame(s, stage(2, "NEWS TEXT"), "Text mining, step 1: from articles to scored events");
  const steps = [
    ["Collect", "News on 104 stocks, official monthly revenue, company announcements (MOPS)"],
    ["Time it", "05:30Z = 13:30 Taipei, after the 08:30 cut-off, so usable the next trading day"],
    ["Link it", "Tagged to supplier 乙, but 54% follows 甲's name: the number goes to 甲 only"],
    ["Extract", "**Rule-based extraction**: YoY +54%, period Sep, actual (not a forecast)"],
    ["Merge, score", "6 articles, one event; score e = **tanh**(54 ÷ 30) = +0.95"],
  ];
  s.addText("Worked example (illustrative): \"甲 September revenue up 54% YoY; supplier 乙 benefits\"", { x: 0.6, y: 1.85, w: 12.1, h: 0.4, margin: 0, fontFace: F, fontSize: 16, bold: true, color: TEAL });
  steps.forEach(([a, b], i) => {
    const x = 0.6 + i * 2.47, w = 2.22;
    rect(s, x, 2.35, w, 0.62, i === 4 ? TEAL : NAVY);
    s.addText(`${i + 1}  ${a}`, { x, y: 2.35, w, h: 0.62, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 17, bold: true, color: WHITE });
    rect(s, x, 2.97, w, 1.75, GRAY);
    s.addText(rich(b, { color: BODY, fontSize: 15 }), { x: x + 0.12, y: 2.97, w: w - 0.24, h: 1.75, margin: 0, valign: "middle", fontFace: F });
    if (i < 4) arrow(s, x + w + 0.02, 2.66, 0.22);
  });
  card(s, 0.6, 4.95, 3.95, 1.75, "Event, not article", "One stock, one type, and the same tradable day, the same period, or titles at least 0.72 similar within 3 days.", { bs: 15, hs: 17 });
  card(s, 4.69, 4.95, 3.95, 1.75, "Rules on history", "A **language model** (Gemini) was tried only in a pilot: on past news it may already know what happened next.", { bs: 15, hs: 17, fill: GRAY });
  card(s, 8.78, 4.95, 3.95, 1.75, "Announcements", "Subject rules sort MOPS announcements into 7 pre-registered types, such as buybacks or attention notices (e = 1).", { bs: 15, hs: 17 });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Mining: factor funnel ----------
{
  const s = pres.addSlide();
  frame(s, stage(3, "FACTOR FUNNEL"), "A five-gate funnel cut 271 factors to four");
  const st = [["271", "candidates"], ["−101", "dropped"], ["55", "significant"], ["14", "non-redundant"], ["4", "selected"]];
  const widths = [3.6, 3.15, 2.7, 2.25, 1.8];
  const gates = [
    ["Register", "Every factor and every trial is logged with its family, so the **multiple-testing** count is honest."],
    ["Pre-filter", "Drop 101 with near-zero **information coefficient (IC)** or low **rank autocorrelation** (too fast to trade)."],
    ["Significance", "**Newey–West t** (lag 4) on daily IC, positive **quintile spread**; **Holm** at 5% or **Benjamini–Hochberg** at 10%."],
    ["Redundancy", "**Clustering** of factors correlated above 0.70: keep the strongest, then require **incremental IC** (t ≥ 1.96)."],
    ["Stability, pick", "**Blocked cross-validation**, 7 years with **purge and embargo**: same sign in 5; then one per family, tradable after costs."],
  ];
  st.forEach(([n, t], i) => {
    const y = 1.95 + i * 0.93, w = widths[i];
    const fill = i === 4 ? TEAL : (i % 2 ? "3C5A6B" : NAVY);
    rect(s, 0.6 + (3.6 - w) / 2, y, w, 0.83, fill);
    s.addText([{ text: n + "  ", options: { bold: true, fontSize: 22 } }, { text: t, options: { fontSize: 15 } }],
      { x: 0.6 + (3.6 - w) / 2, y, w, h: 0.83, margin: 0, align: "center", valign: "middle", fontFace: F, color: WHITE });
    row(s, 4.6, y, 8.13, 0.83, gates[i][0], gates[i][1], { lw: 1.9, size: 15, ls: 16 });
  });
  takeaway(s, 6.68, "Four survive (weight): dividend yield 30%, foreign ownership 25%, 60-day trend 24%, revenue surprise 21%.", 17);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Mining: LightGBM ----------
{
  const s = pres.addSlide();
  frame(s, stage(3, "LIGHTGBM"), "Predicting better is not earning more");
  row(s, 0.6, 1.9, 6.75, 0.95, "Inputs", "235 of the 271: dropped 14 using today's industry labels, 17 analyst forecasts (backfill risk), 3 news, 2 failing a truncation check.", { lw: 1.6, size: 15 });
  row(s, 0.6, 2.95, 6.75, 0.95, "Model", "**Gradient-boosted trees** on ranked 5-day returns: depth ≤ 3, ≥ 500 stock-days per leaf, **L2 regularization**, half the features per tree.", { lw: 1.6, size: 15 });
  row(s, 0.6, 4.0, 6.75, 0.95, "Validation", "**Walk-forward**, retrained each year on past data; a 21-day **purge**; **early stopping** on validation IC.", { lw: 1.6, size: 15 });
  row(s, 0.6, 5.05, 6.75, 0.95, "Result (v1)", "Rank IC 0.055 vs 0.051 for the four factors, but turnover 5.89 vs 1.35 a season, so net return 0.38% vs 1.99%.", { lw: 1.6, size: 15, chip: TEAL });
  rect(s, 0.6, 6.1, 6.75, 0.85, TINT);
  s.addText([
    { text: "Slower LightGBM (v2): ", options: { bold: true, color: NAVY } },
    ...rich("same inputs, but a 20-day label, **time-decay** sample weights, a 5-day **EMA** of scores, and a refit on all training days.", { color: BODY }),
  ], { x: 0.75, y: 6.1, w: 6.5, h: 0.85, margin: 0, valign: "middle", fontFace: F, fontSize: 15 });
  hbar(s, 7.6, 1.85, 5.15, 4.15, "LightGBM − four factors (points a season)",
    ["v1: model scores stocks", "v1: model picks 4 factors", "v2: slower LightGBM", "v3: only delays trades"],
    [-1.61, -1.13, -0.75, -0.02], [], { min: -2.6, max: 0.4, size: 14, ci: [[-2.29, -1.16], [-1.74, -0.65], [-1.23, -0.32], [-0.08, 0.02]] });
  s.addText(rich("Whiskers: 95% CI from a **moving-block bootstrap** of 48 seasons. Three intervals lie below 0 and v3's spans 0: none beat the four factors.", { color: MUTED, fontSize: 14, italic: true }),
    { x: 7.6, y: 6.05, w: 5.13, h: 0.9, margin: 0, fontFace: F, valign: "top" });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Mining: graph ----------
{
  const s = pres.addSlide();
  frame(s, stage(3, "GRAPH"), "Graph mining, step 2: neighbors' returns as a signal");
  formula(s, 0.6, 1.9, 6.55, 0.62, "Node value: r̃ = r − β · board index return   (β from 120 days)", 16);
  formula(s, 0.6, 2.6, 6.55, 0.62, "Signal for stock i on day t = mean r̃ over i's valid neighbors", 16);
  row(s, 0.6, 3.35, 6.55, 0.9, "Example", "A's supply signal = mean of C's and F's 5-day r̃ = (+1.2% − 0.4%) ÷ 2 = +0.4%; no neighbor → missing.", { lw: 1.5, size: 15, ls: 16 });
  row(s, 0.6, 4.35, 6.55, 0.9, "Test", "Daily **cross-sectional regression** on ranks of the 5-day return, controlling own and industry returns; monthly **t-test**.", { lw: 1.5, size: 15, ls: 16 });
  row(s, 0.6, 5.35, 6.55, 0.9, "Pass rule", "**Holm** p < 0.05, slope > 0, **permutation test** p < 0.05, and positive in both 2013–18 and 2019–24.", { lw: 1.5, size: 15, ls: 16 });
  // slope × 100 with 95% CI ≈ slope ± 1.96 × slope ÷ t (the t-test is on monthly mean slopes)
  const G = [["Business group", 0.84, 3.42], ["Patent peers", 0.88, 3.41], ["Customers, 5 days*", 1.17, 2.71], ["Text peers", 0.53, 2.21], ["Customers, 1 day", 0.61, 1.95], ["Industry links", 0.10, 0.55]];
  hbar(s, 7.4, 1.85, 5.35, 3.95, "Neighbor-signal slope × 100, 2013–24",
    G.map(([n, , t]) => `${n} (t ${t.toFixed(2)})`), G.map((g) => g[1]), [0, 1, 2, 3],
    { min: -0.4, max: 2.2, size: 14, ci: G.map(([, b, t]) => [+(b - 1.96 * b / t).toFixed(2), +(b + 1.96 * b / t).toFixed(2)]) });
  s.addText("Whiskers ≈ slope ± 1.96·slope/t; teal = passed. *Window chosen after the 1-day test. Suppliers (t 0.05) omitted.", { x: 7.5, y: 5.83, w: 5.25, h: 0.55, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED, valign: "top" });
  formula(s, 0.6, 6.4, 12.15, 0.55, "Added to the four factors (walk-forward, 48 seasons): −0.18 points a season with 1.4× turnover. Kept as research.", 15);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Mining: text ----------
{
  const s = pres.addSlide();
  frame(s, stage(3, "TEXT"), "Text mining, step 2: an event study with a placebo");
  const R = [
    ["Abnormal return", "5-day **excess log return** over the equal-weight market, from the event's tradable day."],
    ["Placebo", "Random non-event days of the same stock: 200 draws, 2,000 for announcements; conservative p."],
    ["Shrinkage", "**Empirical-Bayes** shrinkage toward 0 across types; fewer than 20 events gives 0."],
    ["Many tests", "**Bonferroni** over 12 tests: significant only if p < 0.05 ÷ 12 = 0.0042."],
    ["Revenue news", "Three pre-registered trials, 705 to 4,623 events: p = 0.27, 0.43, 0.69. No effect."],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.9 + i * 0.86, 6.55, 0.78, a, b, { lw: 1.8, size: 15, ls: 16, chip: i === 4 ? TEAL : NAVY }));
  // 95% CI = g ± 1.96 se (se from the event study)
  const T = [["Attention notice", 489, -0.83, 0.28], ["Buyback", 179, 0.78, 0.37], ["Litigation", 44, 0.66, 0.77], ["Board resolution", 1986, 0.17, 0.11],
    ["Asset deal", 1127, -0.19, 0.12], ["Guarantee / loan", 566, -0.25, 0.22], ["Media clarification", 534, -0.38, 0.22]];
  hbar(s, 7.4, 1.8, 5.35, 4.45, "5-day abnormal return by type (%)",
    T.map(([n, k]) => `${n} (${k.toLocaleString("en-US")})`), T.map((t) => t[2]), [0],
    { min: -1.6, max: 2.4, size: 14, ci: T.map(([, , g, se]) => [+(g - 1.96 * se).toFixed(2), +(g + 1.96 * se).toFixed(2)]) });
  s.addText("Whiskers: g ± 1.96 se. The test is the placebo p with Bonferroni: buyback's interval excludes 0, but its p = 0.036 > 0.0042.", { x: 7.5, y: 6.25, w: 5.25, h: 0.55, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED, valign: "top" });
  takeaway(s, 6.28, "Only attention / disposition notices passed (p = 0.002), on just 5 out-of-sample events and possibly price reversal: a risk flag.", 16, 0.75, 6.05);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Evaluation ----------
{
  const s = pres.addSlide();
  frame(s, stage(4), "48 simulated seasons: a real edge, partly hindsight");
  card(s, 0.6, 1.9, 6.2, 1.45, "48 simulated seasons", "**Walk-forward backtest**, 2020–24: each season 24 days from NT$1 billion cash, contest costs and limits; the comparison plan **pre-registered** with a hash.", { num: 1, bs: 15, hs: 17 });
  card(s, 0.6, 3.5, 6.2, 1.45, "Paired comparison", "Four factors − benchmark: +0.71 points a season (95% CI +0.43 to +1.15), won 73% of seasons; **moving-block bootstrap**, **Holm** p < 0.001.", { num: 2, bs: 15, hs: 17 });
  card(s, 0.6, 5.1, 6.2, 1.45, "Hindsight check", "Re-selecting factors each year from past data only: +0.25 (CI −0.01 to +0.50), not significant, so part of the edge is hindsight.", { num: 3, bs: 15, hs: 17 });
  hbar(s, 7.1, 1.85, 5.65, 4.25, "Paired gaps per season (points)",
    ["Four factors − benchmark", "Past-data funnel − benchmark", "Past-data funnel − four factors", "Other four factors − four factors", "Recency weights − four factors", "Slower LightGBM − four factors"],
    [0.71, 0.25, -0.47, 0.01, 0.04, -0.75], [0], { min: -1.5, max: 1.5, size: 14, ci: [[0.43, 1.15], [-0.01, 0.50], [-0.93, -0.19], [-0.62, 0.48], [-0.08, 0.19], [-1.23, -0.32]] });
  s.addText(rich("Whiskers: 95% CI, **moving-block bootstrap** (blocks of 4 seasons, 10,000 draws). Win rate = share of seasons with a gap above 0.", { color: MUTED, fontSize: 14, italic: true }),
    { x: 7.2, y: 6.1, w: 5.55, h: 0.5, margin: 0, fontFace: F, valign: "top" });
  takeaway(s, 6.65, "No alternative cleared its pre-set bar against the four factors, so they went live; graph and text stay research.", 17, 0.45);
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Live ----------
{
  const s = pres.addSlide();
  frame(s, "DEPLOYMENT", "Live since 27 October, submitting every night");
  const steps = [["Official data", 0], ["Four-factor scores", 0], ["Rules set share counts", 0], ["AI may only pause or trim", 1], ["9 checks, then submit", 0]];
  steps.forEach(([t, ai], i) => {
    const x = 0.6 + i * 2.48;
    rect(s, x, 1.95, 2.2, 1.1, ai ? TEAL : NAVY);
    s.addText(t, { x: x + 0.1, y: 1.95, w: 2.0, h: 1.1, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 17, bold: true, color: WHITE });
    if (i < 4) arrow(s, x + 2.22, 2.5, 0.24);
  });
  card(s, 0.6, 3.35, 3.9, 2.55, "Rules own the numbers", "Shares = floor(weight × NAV ÷ price ÷ 1000) × 1000, the official formula; the AI writes only the rationale. A failed check falls back to plain four factors.", { num: 1, bs: 16 });
  card(s, 4.71, 3.35, 3.9, 2.55, "AI can only reduce risk", "It reads announcements and news, and may pause buying or trim, at most 10% of NAV a day, only with an official document a program verifies.", { num: 2, bs: 16 });
  card(s, 8.83, 3.35, 3.9, 2.55, "Too early to judge", "As of 28 October: up 1.90% against the index's 2.16%, ranked 174 of 659. The contest is our first truly unseen test.", { num: 3, bs: 16 });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Close ----------
{
  const s = pres.addSlide();
  pageNo++;
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("Thank you", { x: 0.9, y: 2.4, w: 8, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Team 11586  |  Progress Report 1  |  Data Mining", { x: 0.9, y: 3.7, w: 8, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- Appendix: statistics ----------
{
  const s = pres.addSlide();
  frame(s, "APPENDIX", "How to read the statistics in this deck");
  const A = [
    ["Rank IC", "Spearman correlation across stocks between today's score and the next 5-day return, averaged over days."],
    ["t-statistic", "Mean ÷ its standard error; |t| ≥ 1.96 means p < 0.05 for a single test."],
    ["Newey–West t", "A t-test whose standard error allows for overlapping 5-day labels (autocorrelation)."],
    ["95% CI", "Range built to cover the true value 95% of the time; if it excludes 0, the effect is significant at 5%."],
    ["Block bootstrap", "Resample blocks of 4 consecutive seasons 10,000 times, keeping their correlation, to get a CI."],
    ["Holm / BH", "Corrections for many tests: Holm controls any false positive, Benjamini–Hochberg the share of false ones."],
    ["Bonferroni", "Divide 0.05 by the number of tests: 12 text tests give 0.0042."],
    ["Permutation test", "Shuffle the edges 100 times; p = share of shuffles that do at least as well as the real graph."],
    ["Placebo", "The same statistic on random non-event days of the same stock; a real effect must beat it."],
    ["Empirical Bayes", "Pull noisy estimates from small samples toward 0, in proportion to their noise."],
  ];
  A.forEach(([a, b], i) => row(s, 0.6 + (i % 2) * 6.16, 1.9 + Math.floor(i / 2) * 0.93, 5.97, 0.83, a, b, { lw: 1.75, size: 14, ls: 15 }));
  s.addNotes(NOTES[pageNo - 1]);
}

if (pageNo !== NOTES.length) throw new Error(`slides ${pageNo} != notes ${NOTES.length}`);

// add custom 95% CI error bars to the charts registered in ERRBARS (matched by title)
const JSZip = require("jszip");
const numLit = (vals) => `<c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="${vals.length}"/>${vals.map((v, i) => `<c:pt idx="${i}"><c:v>${v}</c:v></c:pt>`).join("")}</c:numLit>`;
(async () => {
  const zip = await JSZip.loadAsync(await pres.write({ outputType: "nodebuffer" }));
  const charts = Object.keys(zip.files).filter((n) => /^ppt\/charts\/chart\d+\.xml$/.test(n));
  for (const e of ERRBARS) {
    let done = false;
    for (const n of charts) {
      let xml = await zip.file(n).async("string");
      if (!xml.includes(`<a:t>${e.title}</a:t>`)) continue;
      const eb = `<c:errBars><c:errBarType val="both"/><c:errValType val="cust"/><c:noEndCap val="0"/><c:plus>${numLit(e.plus)}</c:plus><c:minus>${numLit(e.minus)}</c:minus>` +
        `<c:spPr><a:ln w="22225"><a:solidFill><a:srgbClr val="${NAVY}"/></a:solidFill></a:ln></c:spPr></c:errBars>`;
      if ((xml.match(/<c:cat>/g) || []).length !== 1) throw new Error("expected one series in " + n);
      xml = xml.replace("<c:cat>", eb + "<c:cat>");
      zip.file(n, xml); done = true;
    }
    if (!done) throw new Error("chart not found: " + e.title);
  }
  const out = process.argv[2] || "deck3.pptx";
  require("fs").writeFileSync(out, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("wrote", out, "with error bars on", ERRBARS.length, "charts");
})();
