// 第二次進度報告簡報（沿用 progress_report_1/build_deck.js 的版型與輔助函式）
// 用法：NODE_PATH=<含 pptxgenjs 的 node_modules> node build_deck.js [輸出檔]
// 數字來源：01_performance、02_ai_decisions、03_ai_branch_review、05_market_events、06_ranking 的 outputs 與 README。
// 05 已填（11/18）；04 測試集結果 11/19 03:00 後再填（第 14 頁是待補頁）。
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Team 11586 Progress Report 2";

const TEAL = "2A8C82", NAVY = "1D3A4B", TINT = "EAF4F2", GRAY = "F3F5F6",
  BODY = "2F3B44", MUTED = "6E7A82", WHITE = "FFFFFF", SILVER = "9AA5AC", LTEAL = "8CC4BC";
const F = "Calibri";
const TECH = "1F7A70";
function rich(txt, base = {}) {
  return txt.split("**").map((p, i) => ({ text: p, options: i % 2 ? { ...base, bold: true, color: TECH } : { ...base } })).filter((r) => r.text);
}
const NOTES = [];
let pageNo = 0;

// ---------- motif（同上次） ----------
function cornerTR(s, k = 1) {
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 13.33 - 1.3 * k, y: 0, w: 1.3 * k, h: 1.3 * k, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 13.33 - 1.95 * k, y: 0.22 * k, w: 0.55 * k, h: 0.55 * k, fill: { type: "none" }, line: { color: TEAL, width: 2 } });
}
function cornerBL(s, k = 1) {
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 7.5 - 0.6 * k, w: 0.6 * k, h: 0.6 * k, fill: { color: NAVY }, line: { color: NAVY } });
}
function frame(s, label, title, note) {
  pageNo++; NOTES.push(note);
  cornerTR(s, 0.8); cornerBL(s, 0.8);
  s.addShape(pres.shapes.DIAMOND, { x: 0.6, y: 0.42, w: 0.3, h: 0.3, fill: { color: TEAL }, line: { color: TEAL } });
  s.addText(label, { x: 1.05, y: 0.35, w: 9, h: 0.45, margin: 0, fontFace: F, fontSize: 16, bold: true, color: TEAL, charSpacing: 2, valign: "middle" });
  s.addText(title, { x: 0.6, y: 0.85, w: 11.2, h: 0.85, margin: 0, fontFace: F, fontSize: 30, bold: true, color: NAVY, valign: "middle" });
  s.addText(String(pageNo), { x: 12.2, y: 6.95, w: 0.6, h: 0.35, margin: 0, fontFace: F, fontSize: 15, color: MUTED, align: "right" });
  s.addNotes(note);
}
function rect(s, x, y, w, h, fill) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill } });
}
function card(s, x, y, w, h, headTxt, bodyTxt, { fill = TINT, hs = 18, bs = 16, num = null, headColor = NAVY } = {}) {
  rect(s, x, y, w, h, fill);
  let tx = x + 0.25;
  if (num !== null) {
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.18, w: 0.46, h: 0.46, fill: { color: TEAL }, line: { color: TEAL } });
    s.addText(String(num), { x: x + 0.2, y: y + 0.18, w: 0.46, h: 0.46, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: WHITE });
    tx = x + 0.82;
  }
  s.addText([
    { text: headTxt, options: { bold: true, color: headColor, fontSize: hs, breakLine: true } },
    ...rich(bodyTxt, { color: BODY, fontSize: bs }),
  ], { x: tx, y: y + 0.12, w: x + w - tx - 0.2, h: h - 0.24, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 4 });
}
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
// 「推測」：與上次 Hindsight check 同色系，用斜體標示
function guess(s, x, y, w, h, txt, bs = 15) {
  rect(s, x, y, w, h, GRAY);
  s.addShape(pres.shapes.LINE, { x, y, w: 0, h, line: { color: TEAL, width: 3 } });
  s.addText([{ text: "Hypothesis (not tested)", options: { bold: true, color: TEAL, fontSize: bs + 1, breakLine: true } }, { text: txt, options: { italic: true, color: BODY, fontSize: bs } }],
    { x: x + 0.25, y: y + 0.1, w: w - 0.4, h: h - 0.2, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 4 });
}
const chartBase = {
  showTitle: true, titleFontSize: 15, titleColor: NAVY, titleFontFace: F,
  catAxisLabelColor: BODY, catAxisLabelFontFace: F, valAxisLabelColor: MUTED, valAxisLabelFontFace: F,
  valGridLine: { style: "none" }, catGridLine: { style: "none" },
};
function hbar(s, x, y, w, h, title, labels, values, hi, { min, max, fmt = "0.0", size = 14 } = {}) {
  s.addChart(pres.charts.BAR, [{ name: title, labels, values }], {
    ...chartBase, x, y, w, h, barDir: "bar", chartColors: labels.map((_, i) => (hi.includes(i) ? TEAL : SILVER)), title,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: size, dataLabelColor: NAVY, dataLabelFormatCode: fmt,
    catAxisLabelFontSize: size, catAxisLabelPos: "low", valAxisHidden: true, showLegend: false, catAxisOrientation: "maxMin",
    valAxisMinVal: min, valAxisMaxVal: max, barGapWidthPct: 60,
  });
}
function pending(s, y, h, head, lines) {
  rect(s, 0.6, y, 12.13, h, WHITE);
  s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y, w: 12.13, h, fill: { type: "none" }, line: { color: SILVER, width: 1.5, dashType: "dash" } });
  s.addText([{ text: head, options: { bold: true, color: TEAL, fontSize: 18, breakLine: true } }, ...lines.map((t, i) => ({ text: t, options: { color: BODY, fontSize: 16, breakLine: i < lines.length - 1 } }))],
    { x: 0.9, y: y + 0.15, w: 11.5, h: h - 0.3, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 6 });
}

// ---------- 資料 ----------
const PR2 = path.resolve(__dirname, "..");
const csv = (f) => {
  const [hd, ...rows] = fs.readFileSync(f, "utf8").replace(/^﻿/, "").trim().split(/\r?\n/).map((l) => l.split(","));
  return rows.map((r) => Object.fromEntries(hd.map((h, i) => [h, isNaN(+r[i]) ? r[i] : +r[i]])));
};
const DAILY = csv(path.join(PR2, "06_ranking/outputs/daily.csv")).filter((r) => r.date !== "2026-10-28");
const R6 = JSON.parse(fs.readFileSync(path.join(PR2, "06_ranking/outputs/summary.json"), "utf8"));
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const md = (d) => `${MON[+d.slice(5, 7) - 1]} ${+d.slice(8, 10)}`;
const r2 = (v) => Math.round(v * 100) / 100;

// ---------- 1 Title ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Hi, we are Team 11586. This is our mid-contest review.");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.9, y: 4.3, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("AI CUP 2026 · E.SUN BANK AGENT FUND MANAGER", { x: 0.9, y: 1.5, w: 8.5, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL, charSpacing: 2 });
  s.addText("Mid-Contest Review", { x: 0.9, y: 2.1, w: 8.5, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Where our result came from, what the AI actually did, and whether giving it more authority would help", { x: 0.9, y: 3.35, w: 7.8, h: 1.0, margin: 0, fontFace: F, fontSize: 20, color: BODY });
  s.addText("Team 11586  |  Progress Report 2  |  Data Mining", { x: 0.9, y: 4.75, w: 8, h: 0.45, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  const members = [["113034008", "凃智中"], ["113034038", "林芷瀅"], ["113000220", "張津銪"], ["111096033", "許家炘"]];
  members.forEach(([id, name], i) => {
    s.addText([{ text: id + "  ", options: { color: MUTED } }, { text: name, options: { color: NAVY, bold: true } }],
      { x: 0.9 + (i % 2) * 2.9, y: 5.35 + Math.floor(i / 2) * 0.42, w: 2.8, h: 0.4, margin: 0, fontFace: F, fontSize: 16, valign: "middle" });
  });
  s.addNotes(NOTES[pageNo - 1]);
}

// ========== 故事線（11/18 使用者定）：從賠錢出發（01）→ A 線組合（06＋01）、B 線 AI（02 → 04 → 05 → 03，權限由小到大）==========
const lineChartDates = { catAxisLabelFontSize: 11, catAxisLabelFrequency: 2 };

// ---------- 2 Outline ----------
{
  const s = pres.addSlide();
  frame(s, "OUTLINE", "One starting point, two lines of inquiry",
    "We start from the loss, then follow two lines: was it our portfolio, and did the AI help? Then we sum up and plan next steps.");
  const items = [
    ["Where we stand", "A recap of the system, and our rank after 15 trading days"],
    ["Starting point: the loss", "How much of the 12.5% was the market, and how much was us"],
    ["Line A · The portfolio", "Why we trail the leaders, and which picks went wrong"],
    ["Line B · The AI", "Did the AI help? Would more authority help? Four levels"],
    ["Summary and next steps", "What each line found, how strong the evidence is, what we do next"],
  ];
  items.forEach(([a, b], i) => {
    const y = 1.95 + i * 0.98;
    rect(s, 0.6, y, 7.6, 0.88, i % 2 ? GRAY : TINT);
    s.addText(`0${i + 1}`, { x: 0.8, y, w: 0.9, h: 0.88, margin: 0, valign: "middle", fontFace: F, fontSize: 28, bold: true, color: TEAL });
    s.addText([{ text: a, options: { bold: true, color: NAVY, fontSize: 19, breakLine: true } }, { text: b, options: { color: BODY, fontSize: 15 } }],
      { x: 1.75, y, w: 6.3, h: 0.88, margin: 0, valign: "middle", fontFace: F });
  });
  // story tree
  rect(s, 9.0, 2.2, 3.7, 0.95, NAVY);
  s.addText("We lost 12.51%", { x: 9.0, y: 2.2, w: 3.7, h: 0.95, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 20, bold: true, color: WHITE });
  s.addShape(pres.shapes.LINE, { x: 10.85, y: 3.15, w: 0, h: 0.45, line: { color: TEAL, width: 2.5 } });
  s.addShape(pres.shapes.LINE, { x: 9.85, y: 3.6, w: 2.0, h: 0, line: { color: TEAL, width: 2.5 } });
  s.addShape(pres.shapes.LINE, { x: 9.85, y: 3.6, w: 0, h: 0.45, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  s.addShape(pres.shapes.LINE, { x: 11.85, y: 3.6, w: 0, h: 0.45, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  [["A", "The portfolio", 9.0], ["B", "The AI", 11.0]].forEach(([k, t, x]) => {
    rect(s, x, 4.1, 1.7, 1.25, TEAL);
    s.addText([{ text: "Line " + k, options: { fontSize: 15, breakLine: true } }, { text: t, options: { fontSize: 18, bold: true } }],
      { x, y: 4.1, w: 1.7, h: 1.25, margin: 0, align: "center", valign: "middle", fontFace: F, color: WHITE });
  });
  s.addShape(pres.shapes.DIAMOND, { x: 10.55, y: 5.85, w: 0.6, h: 0.6, fill: { type: "none" }, line: { color: TEAL, width: 2.5 } });
}

// ---------- 3 Recap ----------
{
  const s = pres.addSlide();
  frame(s, "01  WHERE WE STAND · RECAP", "Four factors pick the stocks; the AI may only brake",
    "A quick recap. Our four-factor rules pick twenty-two stocks every night. Claude reads the news, but may only pause a buy or trim a position, and only on a severe event confirmed by an official filing.");
  const steps = [["Official data", 0], ["Four-factor scores", 0], ["Rules set share counts", 0], ["AI may only pause or trim", 1], ["Checks, then submit", 0]];
  steps.forEach(([t, ai], i) => {
    const x = 0.6 + i * 2.48;
    rect(s, x, 1.95, 2.2, 1.1, ai ? TEAL : NAVY);
    s.addText(t, { x: x + 0.1, y: 1.95, w: 2.0, h: 1.1, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 17, bold: true, color: WHITE });
    if (i < 4) arrow(s, x + 2.22, 2.5, 0.24);
  });
  card(s, 0.6, 3.35, 3.9, 2.4, "The contest", "Simulated NT$1 billion, 150 Taiwan stocks, Oct 26–Nov 27, 393 teams, ranked only by return. Cash must stay below 25%.", { num: 1, bs: 16 });
  card(s, 4.71, 3.35, 3.9, 2.4, "Narrow AI authority", "Only a severe event in an official filing (restatement, audit opinion, lawsuit, guidance cut, shutdown, halt) lets the AI act.", { num: 2, bs: 16 });
  card(s, 8.83, 3.35, 3.9, 2.4, "Two AI side projects", "Claude rewrites the daily report text; a teammate tested letting Claude pick every stock. Neither sends orders.", { num: 3, bs: 16 });
}

// ---------- 4 Ranking ----------
{
  const s = pres.addSlide();
  frame(s, "01  WHERE WE STAND · RANKING", "After 15 trading days: −12.51%, 217th of 393",
    "As of November sixteenth we are down twelve and a half percent, two hundred seventeenth of three hundred ninety-three: right in the middle.");
  const R = [
    ["Our return", "**−12.51%** from Oct 27 to Nov 16"],
    ["Our rank", "**217 of 393**, the 55th percentile; student group 178 of 306"],
    ["Benchmark E0", "−11.97%: the same rules and limits, weighted by market cap"],
    ["Cut-offs", "1st −2.09%, 10th −4.95%, 50th −7.09%"],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.02, 6.2, 0.9, a, b, { lw: 1.9, size: 17, chip: i < 2 ? TEAL : NAVY }));
  s.addChart(pres.charts.LINE, [{ name: "Our rank as % of teams", labels: DAILY.map((d) => md(d.date)), values: DAILY.map((d) => r2(d.our_pct * 100)) }], {
    ...chartBase, ...lineChartDates, x: 7.1, y: 1.85, w: 5.65, h: 4.0, title: "Our rank as % of teams (lower is better)", chartColors: [TEAL], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 7,
    valAxisLabelFontSize: 12, valAxisMinVal: 20, valAxisMaxVal: 70, valAxisLabelFormatCode: "0", showLegend: false,
    valGridLine: { color: "E3E7E9", style: "solid", size: 0.5 },
  });
  s.addText("Team count changes daily (466 → 393), so we compare percentiles.", { x: 7.2, y: 5.9, w: 5.55, h: 0.35, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED });
  takeaway(s, 6.35, "We sit in the middle of the field.", 18, 0.5);
}

// ---------- 5 Starting point ----------
{
  const s = pres.addSlide();
  frame(s, "02  STARTING POINT · THE LOSS", "Of our 12.51% loss, the market took 11.97%",
    "Start from the loss. A benchmark with our rules, simply weighted by market cap, lost twelve percent; we lost only half a point more. So two questions remain: why do we trail the leaders, and did the AI help?");
  const R = [
    ["Market (E0)", "−11.97%: the same 22-stock rules, cap-weighted"],
    ["Lower exposure", "**+1.6 pts**: beta 0.86, not the 1.14 the backtest expected"],
    ["Stock picking", "**−2.2 pts**: a few tech stocks fell 25–36%"],
    ["Our fund", "−12.51%: 0.54 pts behind E0, inside the normal ±1.95 pts"],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.02, 6.6, 0.9, a, b, { lw: 1.9, size: 16, chip: i === 3 ? TEAL : NAVY }));
  s.addText("Exposure and picking are approximate and do not add up exactly.", { x: 0.7, y: 6.05, w: 6.5, h: 0.35, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED });
  [["Line A · The portfolio", "We match the market, but 50th place lost only 7.09%. Why the 5.4-pt gap, and which picks went wrong?"],
   ["Line B · The AI", "Claude read the news every day. Did it help, and would more authority help?"]].forEach(([h, b], i) => {
    const y = 1.95 + i * 2.1;
    rect(s, 7.6, y, 5.13, 1.9, i ? GRAY : TINT);
    rect(s, 7.6, y, 0.12, 1.9, TEAL);
    s.addText([{ text: h, options: { bold: true, color: TEAL, fontSize: 19, breakLine: true } }, { text: b, options: { color: BODY, fontSize: 16 } }],
      { x: 7.95, y: y + 0.1, w: 4.6, h: 1.7, margin: 0, fontFace: F, valign: "middle", paraSpaceAfter: 4 });
  });
  takeaway(s, 6.45, "The loss is the market's; the open questions are our gap to the leaders and the AI.", 17, 0.45);
}

// ---------- 6 Line A: rank follows market ----------
{
  const s = pres.addSlide();
  frame(s, "03  LINE A · THE PORTFOLIO", "Our rank follows the market and set in election week",
    "Line A, the portfolio. Our rank simply follows the market: top third on rebound days, back to the middle on crash days. After the election-week crash it barely moved.");
  const L = DAILY.map((d) => md(d.date));
  s.addChart(pres.charts.LINE, [
    { name: "Our fund", labels: L, values: DAILY.map((d) => r2(d.our_cum)) },
    { name: "E0", labels: L, values: DAILY.map((d) => r2(d.e0_cum)) },
    { name: "50th place", labels: L, values: DAILY.map((d) => r2(d.top50_cum)) },
    { name: "1st place", labels: L, values: DAILY.map((d) => r2(d.top1_cum)) },
  ], {
    ...chartBase, ...lineChartDates, x: 0.6, y: 1.85, w: 7.6, h: 4.45, title: "Cumulative return (%)", chartColors: [TEAL, SILVER, NAVY, LTEAL], lineSize: 2.5, lineDataSymbol: "none",
    valAxisLabelFontSize: 12, valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b", legendFontSize: 13, legendFontFace: F,
    valGridLine: { color: "E3E7E9", style: "solid", size: 0.5 },
  });
  card(s, 8.5, 1.9, 4.25, 2.1, "Up with rebounds", "On rebound days (Oct 29, Nov 10–11) we rose to the **top third**; on crash days we fell below the median.", { num: 1, bs: 15, hs: 17 });
  card(s, 8.5, 4.15, 4.25, 2.1, "Set in election week", "Of the final top 50, only 12 were there on Oct 27; by Nov 9, after the Nov 3–6 crash, 34 were.", { num: 2, bs: 15, hs: 17 });
  takeaway(s, 6.45, "We track the market almost exactly, while the leaders fell much less.", 17, 0.45);
}

// ---------- 7 Line A: crash days ----------
{
  const s = pres.addSlide();
  frame(s, "03  LINE A · THE PORTFOLIO", "Our 5.4-pt gap to 50th place is almost all in 5 crash days",
    "Almost all of our gap to fiftieth place comes from five crash days. When the market fell, the top fifty caught about forty percent of the fall; we caught ninety. Market exposure explains the gap; whether the leaders had skill or luck, fifteen days cannot tell.");
  const B = DAILY.filter((d) => d.e0_day <= -3), BL = B.map((d) => md(d.date));
  s.addChart(pres.charts.BAR, [
    { name: "E0", labels: BL, values: B.map((d) => r2(d.e0_day)) },
    { name: "Our fund", labels: BL, values: B.map((d) => r2(d.our_day)) },
    { name: "Top-50 median", labels: BL, values: B.map((d) => r2(d.top50_day_median)) },
  ], {
    ...chartBase, x: 0.6, y: 1.85, w: 6.6, h: 4.45, barDir: "col", barGrouping: "clustered", title: "Daily return on the 5 crash days (%)",
    chartColors: [SILVER, TEAL, NAVY], catAxisLabelFontSize: 13, valAxisLabelFontSize: 12, valAxisLabelFormatCode: "0", valAxisMinVal: -7, valAxisMaxVal: 0,
    showLegend: true, legendPos: "b", legendFontSize: 13, legendFontFace: F, catAxisLabelPos: "high", barGapWidthPct: 60,
    valGridLine: { color: "E3E7E9", style: "solid", size: 0.5 },
  });
  const c = R6.capture, bn = R6.beta_needed_alpha0;
  const R = [
    ["Down-capture", `On the 10 down days we fell **${c.down_days.ours_ratio.toFixed(2)}×** the market; the top-50 median **${c.down_days.top50_ratio.toFixed(2)}×**.`],
    ["Up-capture", `On the 5 up days: ours ${c.up_days.ours_ratio.toFixed(2)}×, top-50 median ${c.up_days.top50_ratio.toFixed(2)}×.`],
    ["Beta needed", `With no picking skill, a beta below **${bn.top50.toFixed(2)}** was needed for the top 50 (${bn.top10.toFixed(2)} for the top 10); ours was 0.86.`],
  ];
  R.forEach(([a, b], i) => row(s, 7.45, 1.9 + i * 1.1, 5.3, 1.0, a, b, { lw: 1.6, size: 15, ls: 16, chip: i === 2 ? TEAL : NAVY }));
  guess(s, 7.45, 5.25, 5.3, 1.05, "Leaders may hold defensive stocks, cut risk early, or be the lucky ones among 393; we only see the top 50.", 14);
  takeaway(s, 6.45, "Market exposure alone explains our gap; 15 days cannot separate skill from luck.", 17, 0.45);
}

// ---------- 7b Line A: who are the leaders (06 section 5) ----------
{
  const s = pres.addSlide();
  frame(s, "03  LINE A · THE PORTFOLIO", "No fixed leaders: the top 50 reshuffle every day",
    "Who are these leaders? Not a fixed group. No team stayed in the top fifty every day from October twenty-ninth, and none stayed in the top ten. Each day about thirty percent of the list changed, and newcomers mostly came from just outside, around the seventeenth percentile. Only in the last seven days did thirteen teams settle in. Rankings get stickier over time by construction, so this is a description, not a verdict on skill.");
  const PP = csv(path.join(PR2, "06_ranking/outputs/peers_pairs.csv")).filter((r) => r.main === "True" || r.main === true);
  const PS = JSON.parse(fs.readFileSync(path.join(PR2, "06_ranking/outputs/peers_summary.json"), "utf8"));
  const L = PP.map((r) => md(r.d1));
  s.addChart(pres.charts.LINE, [
    { name: "Top 50", labels: L, values: PP.map((r) => Math.round(r.stay50 * 100)) },
    { name: "Top 10", labels: L, values: PP.map((r) => Math.round(r.stay10 * 100)) },
  ], {
    ...chartBase, ...lineChartDates, x: 0.6, y: 1.85, w: 6.6, h: 4.45, title: "Teams still in the list the next day (%)",
    chartColors: [TEAL, NAVY], lineSize: 2.5, lineDataSymbol: "circle", lineDataSymbolSize: 7,
    valAxisLabelFontSize: 12, valAxisLabelFormatCode: "0", valAxisMinVal: 0, valAxisMaxVal: 100,
    showLegend: true, legendPos: "b", legendFontSize: 13, legendFontFace: F,
    valGridLine: { color: "E3E7E9", style: "solid", size: 0.5 },
  });
  const R = [
    ["Always on top", `Top 50 every day since Oct 29: **${PS.always_top50_1029_1116.n} teams**; last 7 days: ${PS.always_top50_last7_1106_1116.n}. Top 10 every day: none.`],
    ["Newcomers", `New top-50 teams sat at the **${Math.round(PS.new_prev_pct_median_of_daily_medians * 100)}th percentile** the day before (median): a swap within the top quarter.`],
    ["Groups", `Society teams: ${Math.round(PS.unique_top50_1029_1116.society_share * 100)}% of the ${PS.unique_top50_1029_1116.n} teams ever in the top 50, the same as their ${Math.round(PS.unique_top50_1029_1116.society_share_all_1116 * 100)}% of all teams.`],
  ];
  R.forEach(([a, b], i) => row(s, 7.45, 1.9 + i * 1.1, 5.3, 1.0, a, b, { lw: 1.6, size: 14, ls: 16, chip: i === 0 ? TEAL : NAVY }));
  s.addText("Only the top 50 are visible each day, so we report only measures the cut-off cannot bias; full data from Nov 18.", { x: 7.45, y: 5.25, w: 5.3, h: 0.95, margin: 0, fontFace: F, fontSize: 13, italic: true, color: MUTED, valign: "top" });
  takeaway(s, 6.45, "The leaders are a reshuffling top quarter, not a fixed group; a description, not a verdict on skill.", 17, 0.45);
}

// ---------- 8 Line A: which picks ----------
{
  const s = pres.addSlide();
  frame(s, "03  LINE A · THE PORTFOLIO", "Against E0, a few tech picks cost us; TSMC did not",
    "Against the benchmark, our stock picking cost about two points: a few tech stocks fell over a quarter. TSMC had the same weight as the benchmark, so it explains nothing.");
  hbar(s, 0.6, 1.85, 6.6, 4.0, "Contribution to our gap vs E0 (pts)",
    ["2360 Chroma ATE (held, −36%)", "2454 MediaTek (underweight)", "3037 Unimicron (overweight, −35%)", "2308 Delta (underweight, −28%)"],
    [-0.69, -0.38, -0.33, 0.57], [3], { min: -1.0, max: 0.9, fmt: "+0.00;−0.00" });
  card(s, 7.5, 1.9, 5.25, 1.45, "Not TSMC, not industries", "TSMC 24% vs E0 23%: no effect. Industry allocation added **+0.89 pts**; the loss is inside semiconductors.", { num: 1, bs: 15, hs: 17 });
  card(s, 7.5, 3.5, 5.25, 1.45, "Not the factors as a whole", "Our factor exposure implied +1.26 pts; the holdings lost 0.66, leaving about 1.9 pts the factors do not explain.", { num: 2, bs: 15, hs: 17 });
  guess(s, 7.5, 5.1, 5.25, 1.2, "The fallers ranked top 20% on revenue surprise and foreign ownership: popular tech stocks giving back gains. Found after the fact.", 14);
  takeaway(s, 6.45, "Our picking loss sits in a handful of popular tech stocks.", 17, 0.45);
}

// ---------- 9 Line A: score vs holdings ----------
{
  const s = pres.addSlide();
  frame(s, "03  LINE A · THE PORTFOLIO (EXPLORATORY)", "The score had signal, but our holdings did not follow it",
    "One more lead: stocks with higher scores fell less, but only ten of our twenty-two holdings were among the top twenty-two by score. Portfolio construction may dilute the signal; we need a backtest to confirm.");
  s.addChart(pres.charts.BAR, [{ name: "Return", labels: ["Lowest", "Q2", "Q3", "Q4", "Highest", "Top 22 (EW)", "E0", "Our fund"], values: [-16.0, -16.7, -15.4, -12.3, -10.7, -10.3, -12.0, -12.5] }], {
    ...chartBase, x: 0.6, y: 1.85, w: 7.2, h: 4.4, barDir: "col", title: "Return during the contest by score group (%)",
    chartColors: [SILVER, SILVER, SILVER, SILVER, SILVER, TEAL, SILVER, NAVY],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelColor: NAVY, dataLabelFormatCode: "0.0",
    catAxisLabelFontSize: 13, valAxisHidden: true, showLegend: false, valAxisMinVal: -20, valAxisMaxVal: 0, barGapWidthPct: 50, catAxisLabelPos: "high",
  });
  card(s, 8.1, 1.9, 4.65, 2.3, "Observation", "Higher-score groups fell less. An equal-weight **top 22 by score** lost 10.3%, better than E0 (−12.0%) and us (−12.5%), yet we held only 10 of them.", { bs: 16 });
  guess(s, 8.1, 4.35, 4.65, 1.9, "Weights stay close to market cap and the score only nudges them, so its edge is diluted.", 15);
  takeaway(s, 6.45, "One period, no costs, seen after the results: a lead to backtest, not a conclusion.", 17, 0.45);
}

// ---------- 10 Line B: authority ladder ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · THE AI", "Four levels of AI authority, from brake to full control",
    "Line B, the AI. We climb four levels of authority. Level one is what ran in the contest: a brake. Then we let the AI judge each stock, then the whole market, and finally pick every stock.");
  const L = [
    ["Level 1", "Brake only", "What ran in the contest", "02", "Never used: 0 orders changed", TEAL],
    ["Level 2", "Judge each stock", "Rules removed: will it rise or fall?", "04", "Results after Nov 19, 03:00", SILVER],
    ["Level 3", "Judge the market", "Read market news, set cash 0–24%", "05", "No skill shown; ceiling ≈ 5 pts", TEAL],
    ["Level 4", "Pick every stock", "Teammate's full-control test", "03", "Did not beat the rules", TEAL],
  ];
  L.forEach(([lv, t, d, part, res, col], i) => {
    const x = 0.6 + i * 3.08, h = 1.6 + i * 0.75, y = 5.75 - h;
    rect(s, x, y, 2.85, h, i % 2 ? NAVY : "24506A");
    s.addText([{ text: lv + "  ·  part " + part, options: { fontSize: 14, color: "CFE3E0", breakLine: true } }, { text: t, options: { fontSize: 20, bold: true, color: WHITE, breakLine: true } }, { text: d, options: { fontSize: 14, color: "DCE5EA" } }],
      { x: x + 0.15, y: y + 0.12, w: 2.55, h: 1.45, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 3 });
    rect(s, x, 5.85, 2.85, 0.62, col === TEAL ? TINT : GRAY);
    s.addText(res, { x: x + 0.1, y: 5.85, w: 2.65, h: 0.62, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 14, bold: true, color: col === TEAL ? TECH : MUTED });
  });
  s.addShape(pres.shapes.LINE, { x: 0.9, y: 2.2, w: 6.2, h: 0, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  s.addText("more authority", { x: 0.9, y: 1.8, w: 3, h: 0.35, margin: 0, fontFace: F, fontSize: 15, italic: true, color: TEAL });
}

// ---------- 11 Level 1: no order changed ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 1: BRAKE ONLY", "The AI read every day but changed no order",
    "Level one: in the contest the AI read nearly three thousand items and wrote forty assessment cards, but changed no order. It did not miss anything; the rules were too narrow. Every card it judged negative was blocked by the rules.");
  hbar(s, 0.6, 1.85, 6.9, 4.2, "From evidence to action (stock-days, 12 normal days × 40 candidates)",
    ["Candidate stock-days", "With new evidence", "Of which official filings", "Severe events under the rules", "AI wrote a card", "AI judged it negative", "Action proposed"],
    [480, 407, 107, 0, 40, 5, 0], [0, 1, 2], { min: 0, max: 560, fmt: "0", size: 14 });
  s.addText("Cards coded blind by three AI coders (two Claude, one GPT), majority vote; 2 more undecided.", { x: 0.7, y: 6.1, w: 6.8, h: 0.35, margin: 0, fontFace: F, fontSize: 13, italic: true, color: MUTED });
  card(s, 7.8, 1.9, 4.95, 1.4, "Zero orders changed", "In all 17 submissions, rule orders, AI-adjusted orders and sent orders were identical.", { num: 1, bs: 15, hs: 17 });
  card(s, 7.8, 3.45, 4.95, 1.6, "Blocked by the rules", "All 5–7 cards judged negative relied on news, which the rules do not accept. Missed events by the rules' own standard: 0.", { num: 2, bs: 15, hs: 17 });
  guess(s, 7.8, 5.2, 4.95, 1.25, "What worried the AI (weaker demand, inventory write-downs, post-election policy) may have been right; level 2 tests it.", 14);
  takeaway(s, 6.55, "The brake existed, but the rules never let the AI touch it.", 17, 0.42);
}

// ---------- 12 Level 1: did holding back cost us ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 1: BRAKE ONLY", "Holding back did not visibly cost us",
    "Did holding back cost us? Not that we can see. In two later crashes, the AI read the filings correctly; the falls seem to have other causes.");
  card(s, 0.6, 1.95, 3.9, 3.6, "No sign of missed bad news", "Stocks with a card did about **1.9 pts better** over 5 days than same-day candidates without one. Falling over 5% in 5 days: 23% with a card, 27% without. Only 11 days: description only.", { num: 1, bs: 16 });
  card(s, 4.71, 1.95, 3.9, 3.6, "Two later crashes", "Oct 27, UMC: the AI read a subsidiary's personnel change; −10.1% in 5 days. Nov 2, Chroma ATE: routine auditor rotation; −13.0%. Both readings were correct; the falls look unrelated.", { num: 2, bs: 16 });
  card(s, 8.83, 1.95, 3.9, 3.6, "Report text only", "The other AI role rewrote report wording: 841 fields in 13 days, mostly tone. Every added number was traceable; orders were never touched.", { num: 3, bs: 16 });
  takeaway(s, 5.9, "The event layer was switched off by its own rules, not by the AI.", 18);
}

// ---------- 13 Level 2 design ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 2: JUDGE EACH STOCK", "Remove the rules and ask: will this stock rise or fall?",
    "Level two: we remove the rules and ask the AI whether each stock will rise or fall, then compare how the stocks it called up and down actually did, against random guessing.");
  const steps = [["Filings and news before 08:30", 0], ["Sonnet 5.5: up, down or no effect", 1], ["Abnormal return over 3 or 10 days", 0], ["Up minus down, vs shuffled answers", 0]];
  steps.forEach(([t, ai], i) => {
    const x = 0.6 + i * 3.1;
    rect(s, x, 1.95, 2.8, 1.1, ai ? TEAL : NAVY);
    s.addText(t, { x: x + 0.1, y: 1.95, w: 2.6, h: 1.1, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: WHITE });
    if (i < 3) arrow(s, x + 2.82, 2.5, 0.26);
  });
  card(s, 0.6, 3.35, 3.9, 2.5, "One main test, fixed in advance", "The 90% CI of the up-minus-down spread must lie above 0 **and** beat shuffling the AI's answers within each day.", { num: 1, bs: 15 });
  card(s, 4.71, 3.35, 3.9, 2.5, "No peeking", "Training data ends June 2026; only items public before 08:30; dev and test sets split. A masked group hides names, codes, dates and amounts.", { num: 2, bs: 15 });
  card(s, 8.83, 3.35, 3.9, 2.5, "Robustness checks", "Industry-adjusted returns, returns from the open, a momentum rule, leave-one-day-out, and a trading-cost threshold.", { num: 3, bs: 15 });
  takeaway(s, 6.15, "Test set: 1,053 stock-days, run in a fixed random order until Nov 19, 03:00.", 17, 0.45);
}

// ---------- 14 Level 2 results (pending) ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 2: JUDGE EACH STOCK", "[Result headline: filled after Nov 19, 03:00]", "(To be filled after Nov 19, 03:00.)");
  pending(s, 1.95, 3.0, "Four outcomes written before seeing results (one will apply)", [
    "A.  Predictive, even after removing industry moves → the rules blocked useful judgment; shadow-test next",
    "B.  Predictive, but mostly industry moves → no evidence yet that the AI picks stocks",
    "C.  No evidence, and any effect is too small to pay trading costs (0.585%) → keep or remove the event layer",
    "D.  No evidence, and the sample cannot rule it out → not enough data; more samples next",
  ]);
  row(s, 0.6, 5.2, 12.13, 0.9, "Chart", "[Up-minus-down spread with 90% CI, against the shuffled baseline]", { lw: 1.8, size: 16 });
}

// ---------- 15 Level 3 design and ceiling ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 3: JUDGE THE MARKET", "Market news and cash: the ceiling is only about 5 pts",
    "Level three: can the AI read market news and help us dodge crashes? First the ceiling: even knowing every down day in advance and holding the maximum cash saves only about five points, roughly the top-fifty cut-off. This links back to line A: cash cannot fix our exposure.");
  card(s, 0.6, 1.9, 5.8, 1.5, "Design", "Each day at 08:30 the AI reads three days of Taiwan market news, predicts the market's direction, and suggests cash: keep, 12% or 24%.", { num: 1, bs: 15, hs: 17 });
  card(s, 0.6, 3.55, 5.8, 1.5, "Cash is the only legal hedge", "Cash must stay below 25%; a rule breach voids that day's trades, so warnings cannot be used as a hedge.", { num: 2, bs: 15, hs: 17 });
  card(s, 0.6, 5.2, 5.8, 1.1, "Fair comparison", "The AI must also beat holding its own average cash every day.", { num: 3, bs: 15, hs: 17 });
  const last = DAILY[DAILY.length - 1];
  hbar(s, 6.7, 1.85, 6.05, 4.45, "Loss to Nov 16 (%)",
    ["Our fund", "E0 benchmark", "Always 24% cash", "Perfect cash timing (ceiling)", "50th place", "10th place", "1st place"],
    [last.our_cum, last.e0_cum, -9.39, -7.14, last.top50_cum, last.top10_cum, last.top1_cum].map((v) => r2(-v)), [3], { min: 0, max: 15, fmt: "0.00", size: 14 });
  takeaway(s, 6.45, "Even perfect cash timing reaches only the top-50 cut-off, far from the top 10.", 17, 0.45);
}

// ---------- 16 Level 3 results ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 3: JUDGE THE MARKET", "Reading market news, the AI still could not call the market",
    "The result. Over the fifteen test days, the AI made nine up-or-down calls and got two right, worse than simply saying 'down' every day. On the election-week crash days it expected a rebound. Following its cash advice would have lost eleven point three percent instead of twelve point two, slightly better than holding the same average cash, but almost all of that came from one day, November sixteenth. Was it fooled by optimistic news? No: on the days it said 'up', the headlines were mostly bearish and foreign investors were selling. It bet on a rebound against the news, like a dip-buying retail investor; but it did not do this in September and October, so it may be a crash-week reaction, not a habit. So reading market news gave the AI no edge, and this route has a low ceiling anyway.");
  const nav = (k) => {
    const rows = csv(path.join(PR2, `05_market_events/outputs/test_nav_${k}.csv`));
    let v = 1; const out = [0];
    rows.forEach((r) => { v = r.nav_sim; out.push(r2((v - 1) * 100)); });
    return { labels: ["2026-10-27", ...rows.map((r) => r.date)].map(md), values: out };
  };
  const series = [["actual", "Actual"], ["ai", "Follow the AI"], ["same_avg_cash", "Same average cash"], ["always24", "Always 24% cash"], ["perfect", "Perfect timing"]]
    .map(([k, n]) => ({ name: n, ...nav(k) }));
  s.addChart(pres.charts.LINE, series, {
    ...chartBase, ...lineChartDates, x: 0.6, y: 1.85, w: 6.9, h: 4.45, title: "Cumulative return, Oct 27 – Nov 16 (%)",
    chartColors: [SILVER, TEAL, LTEAL, NAVY, "C9B79C"], lineSize: 2.5, lineDataSymbol: "none",
    valAxisLabelFontSize: 12, valAxisLabelFormatCode: "0", showLegend: true, legendPos: "b", legendFontSize: 12, legendFontFace: F,
    valGridLine: { color: "E3E7E9", style: "solid", size: 0.5 },
  });
  const R = [
    ["Direction", "1-day calls right **2 of 9**; 'always down' got 8 of 15."],
    ["Crash days", "Of 5 days below −3%, it called **up** on 3 (election week)."],
    ["Cash", "−11.28% vs −12.20%; **+0.4 pts** over the same average cash, but +0.64 from Nov 16 alone."],
  ];
  R.forEach(([a, b], i) => row(s, 7.75, 1.95 + i * 0.95, 5.0, 0.85, a, b, { lw: 1.45, size: 14, ls: 15, chip: i === 2 ? TEAL : NAVY }));
  guess(s, 7.75, 4.85, 5.0, 1.45, "Not swept up by optimism: on its 'up' days only 34% of headlines were bullish (59% on 'down' days) while foreigners sold. It bought the dip, but only in these 15 days, not in Sep–Oct.", 13);
  takeaway(s, 6.45, "No evidence of market timing: the small gain is one lucky day, under a low ceiling.", 17, 0.45);
}

// ---------- 17 Level 4: full control ----------
{
  const s = pres.addSlide();
  frame(s, "04  LINE B · LEVEL 4: PICK EVERY STOCK", "Letting the AI pick every stock did not beat the rules",
    "Level four: full control. A teammate let the AI pick every stock. It did not beat the rules, and we checked that the conclusion holds. Most of the gap is trading costs from frequent turnover, not stock picking.");
  const R = [
    ["No peeking", "All 84 calls checked: 0 of 24,037 news items after the decision time; tools disabled."],
    ["No moving goalposts", "6 changes after pre-registration; none made after seeing results in its favour."],
    ["Result", "Backtest +3.6% vs the rules' +6.0%; incremental **IC** +0.017, not significant."],
    ["Strength", "No extra skill at an IC of 0.05; the smallest detectable effect is 0.04–0.06."],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.0, 6.9, 0.88, a, b, { lw: 2.1, size: 15, ls: 16, chip: i === 2 ? TEAL : NAVY }));
  hbar(s, 7.8, 1.85, 4.95, 2.9, "Backtest gap to the rules: 2.42 pts", ["Trading costs (4.7× turnover)", "Stock picking"], [2.10, 0.32], [0], { min: 0, max: 2.8, fmt: "0.00" });
  guess(s, 7.8, 4.9, 4.95, 1.05, "A retry should cap turnover, or let the AI fine-tune the rules' picks rather than start from scratch.", 14);
  takeaway(s, 6.15, "Full AI control lost mainly to turnover costs, not to worse stock picks.", 17, 0.45);
}

// ---------- 18 Summary ----------
{
  const s = pres.addSlide();
  frame(s, "05  SUMMARY", "The loss is the market's; the AI has not helped yet",
    "To sum up. Line A: we lost what the market lost; our gap to the leaders is market exposure on crash days, plus a few tech picks. Line B: the AI changed no order, full control lost to turnover, reading market news gave no timing edge and the ceiling is low, and the stock-level test decides whether more authority is worth it.");
  const hd = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY } } });
  const tl = (t) => ({ text: t, options: { bold: true, color: TECH } });
  const rows = [
    [hd("Line"), hd("Finding"), hd("Impact on the fund"), hd("Evidence")],
    [tl("Start"), "Market (E0) lost 11.97%", "We are only 0.54 pts behind E0", "Medium: one period"],
    [tl("A"), "Exposure close to the market", "Main reason for our rank", "Medium: 15 days, bias"],
    [tl("A"), "A few tech picks", "About −2.2 pts vs E0", "Medium"],
    [tl("B · L1"), "Brake never used", "Zero: no order changed", "Strong"],
    [tl("B · L2"), "Judge each stock", "[pending]", "[pending]"],
    [tl("B · L3"), "Judge the market", "+0.9 pts, mostly one day; ceiling ≈ 5 pts", "Weak: 15 days, descriptive"],
    [tl("B · L4"), "Pick every stock", "−2.4 pts in backtest, mostly turnover", "Medium"],
  ];
  s.addTable(rows, { x: 0.6, y: 1.9, w: 12.13, colW: [1.4, 3.7, 4.2, 2.83], rowH: 0.5, fontFace: F, fontSize: 16, color: BODY, valign: "middle",
    border: { type: "solid", pt: 0.75, color: "D5DBDE" }, fill: { color: WHITE } });
  takeaway(s, 6.3, "Fix exposure and portfolio construction first; give the AI more authority only if level 2 says so.", 17, 0.5);
}

// ---------- 19 Next steps ----------
{
  const s = pres.addSlide();
  frame(s, "05  CHALLENGES AND NEXT STEPS", "Next steps, ranked by strength of evidence",
    "Our challenges were AI quota and reliability; the event layer stopped for four days and is now fixed. Next, in order of evidence: decide on the event layer from level two, backtest exposure and portfolio construction, and leave AI cash timing last.");
  card(s, 0.6, 1.9, 4.6, 4.55, "Challenges", "The event layer stopped for 4 trading days from Nov 12 (timeouts, API quota); **now fixed**.\n\nLimited AI quota: the stock test runs in a random order until 03:00, so any stopping point is a random sample.\n\nOnly 15 days, mostly down days: many results are descriptive.", { bs: 15, fill: GRAY });
  const N = [
    ["Event layer (line B)", "Widen it (shadow-test first: log, don't trade) or remove it, based on level 2."],
    ["Exposure (line A)", "Lower exposure is a bet on direction: weigh long-run return against volatility in a backtest."],
    ["Follow the score (line A)", "Backtest portfolio construction that reflects the score ranking more fully."],
    ["AI cash timing (line B)", "No timing skill shown, and a ceiling of about 5 pts: lowest priority."],
  ];
  N.forEach(([a, b], i) => card(s, 5.45, 1.9 + i * 1.16, 7.3, 1.06, a, b, { num: i + 1, bs: 15, hs: 17, fill: i % 2 ? GRAY : TINT }));
}

// ---------- 18 Close ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Thank you.");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("Thank you", { x: 0.9, y: 2.4, w: 8, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Team 11586  |  Progress Report 2  |  Data Mining", { x: 0.9, y: 3.7, w: 8, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  s.addNotes("Thank you.");
}

const out = process.argv[2] || path.join(__dirname, "Team11586_Progress2.pptx");
fs.writeFileSync(path.join(__dirname, "notes.json"), JSON.stringify(NOTES, null, 1));
pres.writeFile({ fileName: out }).then(() => {
  const words = NOTES.filter((n) => !n.startsWith("(")).join(" ").split(/\s+/).length;
  console.log("wrote", out, pageNo, "slides,", words, "narrated words");
});
