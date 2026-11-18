// 第二次進度報告簡報（沿用 progress_report_1/build_deck.js 的版型與輔助函式）
// 用法：NODE_PATH=<含 pptxgenjs 的 node_modules> node build_deck.js [輸出檔]
// 數字來源：01_performance、02_ai_decisions、03_ai_branch_review、05_market_events、06_ranking 的 outputs 與 README。
// 11/18 依新課程要求改版（P1 回顧、為什麼只有一種方法、17 次送件＋排行榜截圖）並依 11/18 簡報審查 修訂；11/18 晚填入 04 結果（不遮名組 862/1,053 筆停跑，結果 D）。
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Team 07 Progress Report 2";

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
  pageNo++; NOTES.push("Hi, we are Team 07. This is our mid-contest review.");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.9, y: 4.3, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("AI CUP 2026 · E.SUN BANK AGENT FUND MANAGER", { x: 0.9, y: 1.5, w: 8.5, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL, charSpacing: 2 });
  s.addText("Mid-Contest Review", { x: 0.9, y: 2.1, w: 8.5, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("17 submissions of one frozen system: where the result came from, what the AI did, and what we tested offline", { x: 0.9, y: 3.35, w: 7.8, h: 1.0, margin: 0, fontFace: F, fontSize: 20, color: BODY });
  s.addText("Team 07  |  Progress Report 2  |  Data Mining", { x: 0.9, y: 4.75, w: 8, h: 0.45, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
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
  frame(s, "OUTLINE", "One frozen method, many questions",
    "(Optional, skip if short on time.) First a recap, then our result, what we learned from the live run, the four levels of AI authority, and next steps.");
  const items = [
    ["Recap", "Progress 1 in 30 seconds, and why we run only one method"],
    ["Submissions and result", "17 nightly submissions of one frozen system; our rank"],
    ["Insights from the live run", "Why we lost what the market lost, and trail the leaders"],
    ["The AI: one level live, three offline", "What the AI did live, and three higher levels tested offline"],
    ["Reflection and next steps", "What each finding means, how strong it is, what we do next"],
  ];
  items.forEach(([a, b], i) => {
    const y = 1.95 + i * 0.98;
    rect(s, 0.6, y, 7.6, 0.88, i % 2 ? GRAY : TINT);
    s.addText(`0${i + 1}`, { x: 0.8, y, w: 0.9, h: 0.88, margin: 0, valign: "middle", fontFace: F, fontSize: 28, bold: true, color: TEAL });
    s.addText([{ text: a, options: { bold: true, color: NAVY, fontSize: 19, breakLine: true } }, { text: b, options: { color: BODY, fontSize: 15 } }],
      { x: 1.75, y, w: 6.3, h: 0.88, margin: 0, valign: "middle", fontFace: F });
  });
  rect(s, 9.0, 2.2, 3.7, 0.95, NAVY);
  s.addText("17 submissions, one method", { x: 9.0, y: 2.2, w: 3.7, h: 0.95, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 18, bold: true, color: WHITE });
  s.addShape(pres.shapes.LINE, { x: 10.85, y: 3.15, w: 0, h: 0.45, line: { color: TEAL, width: 2.5 } });
  s.addShape(pres.shapes.LINE, { x: 9.85, y: 3.6, w: 2.0, h: 0, line: { color: TEAL, width: 2.5 } });
  s.addShape(pres.shapes.LINE, { x: 9.85, y: 3.6, w: 0, h: 0.45, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  s.addShape(pres.shapes.LINE, { x: 11.85, y: 3.6, w: 0, h: 0.45, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  [["Insights", "The portfolio", 9.0], ["Offline", "The AI", 11.0]].forEach(([k, t, x]) => {
    rect(s, x, 4.1, 1.7, 1.25, TEAL);
    s.addText([{ text: k, options: { fontSize: 15, breakLine: true } }, { text: t, options: { fontSize: 18, bold: true } }],
      { x, y: 4.1, w: 1.7, h: 1.25, margin: 0, align: "center", valign: "middle", fontFace: F, color: WHITE });
  });
  s.addShape(pres.shapes.DIAMOND, { x: 10.55, y: 5.85, w: 0.6, h: 0.6, fill: { type: "none" }, line: { color: TEAL, width: 2.5 } });
}

// ---------- 3 Progress 1 recap (≤30 s) ----------
{
  const s = pres.addSlide();
  frame(s, "01  RECAP · PROGRESS 1", "Progress 1: four factors survived a five-gate funnel",
    "In progress one we cleaned three kinds of data with no look-ahead, and a five-gate funnel cut two hundred seventy-one factors to four. We went live on October twenty-seventh.");
  const R = [
    ["Data", "TEJ tables, a dated company graph and news; every value used only **after it became public**."],
    ["Funnel", "**271 factors → 4**: dividend yield, 60-day up days, revenue surprise, foreign ownership."],
    ["Graph and text", "Some signals passed tests but did not improve the strategy; filings on attention and disposition stocks kept as a risk flag."],
    ["Backtest", "48 simulated seasons: +0.71 pts a season over the benchmark (CI 0.43–1.15), partly hindsight."],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.02, 12.13, 0.9, a, b, { lw: 2.1, size: 16, chip: i === 1 ? TEAL : NAVY }));
  takeaway(s, 6.2, "Live since Oct 27: the four factors pick 22 stocks every night.", 18, 0.5);
}

// ---------- 4 Why only one method ----------
{
  const s = pres.addSlide();
  frame(s, "01  RECAP · WHY ONE METHOD", "We froze one method to keep the AI autonomous",
    "Unlike a usual competition, we did not switch methods. Trades must come from the AI agent with no human intervention, and our strategy was filed in advance. To stay clearly inside that rule, we froze one method and tested others offline.");
  const steps = [["Official data", 0], ["Four-factor scores", 0], ["Rules set share counts", 0], ["AI may only pause or trim", 1], ["Checks, then submit", 0]];
  steps.forEach(([t, ai], i) => {
    const x = 0.6 + i * 2.48;
    rect(s, x, 1.95, 2.2, 1.0, ai ? TEAL : NAVY);
    s.addText(t, { x: x + 0.1, y: 1.95, w: 2.0, h: 1.0, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: WHITE });
    if (i < 4) arrow(s, x + 2.22, 2.45, 0.24);
  });
  card(s, 0.6, 3.2, 3.9, 2.75, "The contest rules", "Trades must come from the AI agent; **no human may decide or intervene**. The strategy was filed Oct 21–26; decisions are spot-checked against trades; top teams' code is reviewed.", { num: 1, bs: 15 });
  card(s, 4.71, 3.2, 3.9, 2.75, "Our one live method", "Our AI agent is this whole automated pipeline: rules set every share; Claude may only pause a buy or trim, on a severe event in an **official filing**. Same code version in all 17 submissions.", { num: 2, bs: 15 });
  card(s, 8.83, 3.2, 3.9, 2.75, "Our other attempts", "Rewriting the live method after seeing results could count as human intervention, so **we chose not to**. We re-ran alternatives offline on the same data, with tests fixed in advance.", { num: 3, bs: 15 });
  takeaway(s, 6.25, "One live method; every other attempt is an offline test with rules set before the results.", 17, 0.5);
}

// ---------- 5 Submissions and leaderboard ----------
{
  const s = pres.addSlide();
  frame(s, "02  SUBMISSIONS AND RESULT", "17 nightly submissions, one method: 201st of 388",
    "We submitted seventeen times, once per trading day, with the same code. A run took about six minutes, and forty-one of forty-four orders came in the first two days. On November seventeenth we were two hundred first of three hundred eighty-eight.");
  const R = [
    ["Attempts", "**17 submissions**, Oct 27–Nov 17, one per trading day; same code version every time. Oct 28 twice: the first run lacked foreign-ownership data; the full-data run replaced it."],
    ["Time", "Scheduled 22:00 the night before (4 runs started 19:46–01:13); **6 min** median. Nov 12: 29 min (AI timed out); Nov 13–17: AI out of credit, 1.5–3 min, rules only."],
    ["Trades", "44 orders: 41 to build the portfolio on Oct 27–28, then 3."],
    ["Result", "Nov 17 close: **−14.36%, 201st of 388** (student 163rd). Our analysis covers Oct 27–Nov 16: −12.51%, 217th of 393."],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.9 + i * 1.08, 6.2, 0.98, a, b, { lw: 1.5, size: 14, ls: 16, chip: i === 3 ? TEAL : NAVY }));
  s.addText("Public leaderboard, Nov 17 close: our row (top) and the top 4 (bottom)", { x: 7.05, y: 1.9, w: 5.7, h: 0.35, margin: 0, fontFace: F, fontSize: 14, bold: true, color: NAVY });
  s.addImage({ path: path.join(__dirname, "screenshots/leaderboard_ours_1117_crop.png"), x: 7.05, y: 2.3, w: 5.7, h: 5.7 * 721 / 2238 });
  s.addImage({ path: path.join(__dirname, "screenshots/leaderboard_top3_1117_crop.png"), x: 7.05, y: 4.3, w: 5.7, h: 5.7 * 432 / 2188 });
  s.addText("Full screenshots: deck/screenshots/.", { x: 7.05, y: 5.5, w: 5.7, h: 0.3, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
  takeaway(s, 6.3, "Every submission ran the same frozen system; our insights come from analysing them.", 17, 0.5);
}

// ---------- 6 The result: loss vs market ----------
{
  const s = pres.addSlide();
  frame(s, "02  SUBMISSIONS AND RESULT", "Of our 12.51% loss, the market took 11.97%",
    "Benchmark E0, our rules weighted by market cap, lost twelve percent; we lost only half a point more. So why do we trail the leaders, and did the AI help?");
  const R = [
    ["Benchmark E0", "−11.97%: the same 22-stock rules, cap-weighted (our market proxy)"],
    ["Lower exposure", "**+1.6 pts**: beta 0.86, not the 1.14 the backtest expected"],
    ["Stock picking", "**−2.2 pts**: a few tech stocks fell 25–36%"],
    ["Our fund", "−12.51%: 0.54 pts behind E0, inside the normal ±1.95 pts"],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.02, 6.6, 0.9, a, b, { lw: 1.9, size: 16, chip: i === 3 ? TEAL : NAVY }));
  s.addText("Oct 27–Nov 16. Exposure and picking are approximate and do not add up exactly.", { x: 0.7, y: 6.05, w: 6.5, h: 0.35, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED });
  s.addText("All-team figures rebuilt from the Nov 17 full leaderboard.", { x: 7.6, y: 6.05, w: 5.13, h: 0.35, margin: 0, fontFace: F, fontSize: 14, italic: true, color: MUTED });
  [["Insights · the portfolio", "All 388 teams were down by Nov 16 (median −11.81%), yet 50th place lost only 7.09%. Why our 5.4-pt gap, and which picks went wrong?"],
   ["Offline attempts · the AI", "Claude read the news every day. Did it help, and would more authority help?"]].forEach(([h, b], i) => {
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
  frame(s, "03  INSIGHTS · THE PORTFOLIO", "Our rank follows the market and set in election week",
    "First insight: our rank follows the market. It rose after rallies, fell on crash days, and barely moved after election week.");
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
  card(s, 8.5, 1.9, 4.25, 2.1, "Up after rallies", "After the market rallied (Oct 28, Nov 10–11) we rose to the **top third**; on crash days we fell below the median.", { num: 1, bs: 15, hs: 17 });
  card(s, 8.5, 4.15, 4.25, 2.1, "Set in election week", "Of the final top 50, only 12 were there on Oct 27; by Nov 9, after the Nov 3–6 crash, 34 were.", { num: 2, bs: 15, hs: 17 });
  takeaway(s, 6.45, "We track the market almost exactly, while the leaders fell much less.", 17, 0.45);
  s.addText("Oct 28 not plotted: the platform ranked 659 teams that day.", { x: 0.7, y: 6.12, w: 7.4, h: 0.3, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
}

// ---------- 7 Line A: crash days ----------
{
  const s = pres.addSlide();
  frame(s, "03  INSIGHTS · THE PORTFOLIO", "Our 5.4-pt gap to 50th place opens on 5 crash days",
    "The gap opens on five crash days: the top fifty fell about forty percent as much as the market; we fell ninety. That exposure is enough to explain it; skill or luck, fifteen days cannot tell.");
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
    ["Beta needed", `Our beta 0.86 is below E0's (hence +1.6 pts vs E0), but with no picking skill the top 50 needed below **${bn.top50.toFixed(2)}** (top 10: ${bn.top10.toFixed(2)}).`],
  ];
  R.forEach(([a, b], i) => row(s, 7.45, 1.9 + i * 1.1, 5.3, 1.0, a, b, { lw: 1.6, size: 15, ls: 16, chip: i === 2 ? TEAL : NAVY }));
  guess(s, 7.45, 5.25, 5.3, 1.05, "Leaders may hold defensive stocks, cut risk early, or be the lucky ones among 393; we only see the top 50.", 14);
  takeaway(s, 6.45, "Market exposure is enough to explain our gap; 15 days cannot separate skill from luck.", 17, 0.45);
}

// ---------- 7b Line A: who are the leaders (06 section 5) ----------
{
  const s = pres.addSlide();
  frame(s, "03  INSIGHTS · THE PORTFOLIO", "No fixed leaders: about 30% of the top 50 change each day",
    "(Optional, skip if short on time.) And the leaders are not a fixed group: about thirty percent change each day.");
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
    ["Always on top", `Top 50 every day since Oct 29: **${PS.always_top50_1029_1116.n} teams** (only 5 stayed Oct 29→30); last 7 days: ${PS.always_top50_last7_1106_1116.n}. Top 10 every day: none.`],
    ["Newcomers", `New top-50 teams sat at the **${Math.round(PS.new_prev_pct_median_of_daily_medians * 100)}th percentile** the day before (median): a swap within the top quarter.`],
    ["Groups", `Society teams: ${Math.round(PS.unique_top50_1029_1116.society_share * 100)}% of the ${PS.unique_top50_1029_1116.n} teams ever in the top 50, the same as their ${Math.round(PS.unique_top50_1029_1116.society_share_all_1116 * 100)}% of all teams.`],
  ];
  R.forEach(([a, b], i) => row(s, 7.45, 1.9 + i * 1.1, 5.3, 1.0, a, b, { lw: 1.6, size: 14, ls: 16, chip: i === 0 ? TEAL : NAVY }));
  s.addText("Only the top 50 are visible each day, so we report only measures the cut-off cannot bias; full data from Nov 17.", { x: 7.45, y: 5.25, w: 5.3, h: 0.95, margin: 0, fontFace: F, fontSize: 13, italic: true, color: MUTED, valign: "top" });
  takeaway(s, 6.45, "The leaders are a reshuffling top quarter, not a fixed group; a description, not a verdict on skill.", 17, 0.45);
}

// ---------- 8 Line A: which picks ----------
{
  const s = pres.addSlide();
  frame(s, "03  INSIGHTS · THE PORTFOLIO", "Against E0, a few tech picks cost us; TSMC did not",
    "Against E0, a few tech stocks cost us about two points; TSMC explains nothing.");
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
  frame(s, "03  INSIGHTS · THE PORTFOLIO (EXPLORATORY)", "We held only 10 of the 22 highest-scoring stocks",
    "We held only ten of our twenty-two highest-scoring stocks. An equal-weight portfolio of all twenty-two lost ten point three percent; we lost twelve and a half. One period, before costs, so next we separate stock selection from weighting.");
  s.addChart(pres.charts.BAR, [{ name: "Return", labels: ["Lowest", "Q2", "Q3", "Q4", "Highest", "Top 22 (EW)", "E0", "Our fund"], values: [-16.0, -16.7, -15.4, -12.3, -10.7, -10.3, -12.0, -12.5] }], {
    ...chartBase, x: 0.6, y: 1.85, w: 7.2, h: 4.4, barDir: "col", title: "Return during the contest by score group (%)",
    chartColors: [SILVER, SILVER, SILVER, SILVER, SILVER, TEAL, SILVER, NAVY],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelColor: NAVY, dataLabelFormatCode: "0.0",
    catAxisLabelFontSize: 13, valAxisHidden: true, showLegend: false, valAxisMinVal: -20, valAxisMaxVal: 0, barGapWidthPct: 50, catAxisLabelPos: "high",
  });
  card(s, 8.1, 1.9, 4.65, 2.3, "Observation", "Higher-score groups broadly fell less. An equal-weight **top 22 by score** lost 10.3%, better than E0 (−12.0%) and us (−12.5%), yet we held only 10 of them.", { bs: 16 });
  guess(s, 8.1, 4.35, 4.65, 1.9, "Weights stay close to market cap and the score only nudges them, so its edge is diluted.", 15);
  takeaway(s, 6.45, "One period, no costs, seen after the results: a lead to backtest, not a conclusion.", 17, 0.45);
}

// ---------- 10 Line B: authority ladder ----------
{
  const s = pres.addSlide();
  frame(s, "04  THE AI · ONE LEVEL LIVE, THREE OFFLINE", "Four levels of AI authority: why, how long, and what we found",
    "Now the AI. Level one ran live: a brake. Levels two to four we tested offline, each with its own reason and cost.");
  const L = [
    ["Level 1", "Brake only", "Live in the contest", "Designed before the start: brake on severe official events", "About 6 min a night, 17 runs", "02", "Never used: 0 orders changed", TEAL],
    ["Level 2", "Judge each stock", "Offline: rules removed, rise or fall?", "Were the 5–7 negative cards right?", "862 of 1,053 stock-days, 1 call each; Nov 18", "04", "No evidence yet; too little data", TEAL],
    ["Level 3", "Judge the market", "Offline: market news; cash keep, 12% or 24%", "Market news had no channel in our rules", "50 calls, about 6 s each", "05", "No evidence of timing; ceiling ≈ 5 pts", TEAL],
    ["Level 4", "Pick every stock", "Offline: a teammate's full-control test", "Test the other extreme: full AI control", "84 calls, Nov 8–17", "03", "Lost the backtest (turnover)", TEAL],
  ];
  L.forEach(([lv, t, d, why, time, part, res, col], i) => {
    const x = 0.6 + i * 3.08, h = 2.3 + i * 0.5, y = 5.75 - h;
    rect(s, x, y, 2.85, h, i % 2 ? NAVY : "24506A");
    s.addText([{ text: lv + "  ·  part " + part, options: { fontSize: 13, color: "CFE3E0", breakLine: true } }, { text: t, options: { fontSize: 19, bold: true, color: WHITE, breakLine: true } }, { text: d, options: { fontSize: 13, color: "DCE5EA", breakLine: true } },
      { text: "Why: ", options: { fontSize: 12, bold: true, color: LTEAL } }, { text: why, options: { fontSize: 12, color: "DCE5EA", breakLine: true } },
      { text: "Time: ", options: { fontSize: 12, bold: true, color: LTEAL } }, { text: time, options: { fontSize: 12, color: "DCE5EA" } }],
      { x: x + 0.15, y: y + 0.1, w: 2.6, h: h - 0.2, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 3 });
    rect(s, x, 5.85, 2.85, 0.62, col === TEAL ? TINT : GRAY);
    s.addText(res, { x: x + 0.1, y: 5.85, w: 2.65, h: 0.62, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 14, bold: true, color: col === TEAL ? TECH : MUTED });
  });
  s.addShape(pres.shapes.LINE, { x: 0.9, y: 2.75, w: 5.6, h: 0, line: { color: TEAL, width: 2.5, endArrowType: "triangle" } });
  s.addText("more authority", { x: 0.9, y: 2.35, w: 3, h: 0.35, margin: 0, fontFace: F, fontSize: 15, italic: true, color: TEAL });
}

// ---------- 11 Level 1: no order changed ----------
{
  const s = pres.addSlide();
  frame(s, "04  THE AI · LEVEL 1: BRAKE ONLY (LIVE)", "The AI read every day but changed no order",
    "Live, the AI wrote forty cards but changed no order: every negative card was blocked by the narrow rules, and holding back did not visibly cost us.");
  hbar(s, 0.6, 1.85, 6.9, 4.2, "From evidence to action (stock-days, 12 normal days × 40 candidates)",
    ["Candidate stock-days", "With new evidence", "Of which official filings", "Severe events under the rules", "AI wrote a card", "AI judged it negative", "Action proposed"],
    [480, 407, 107, 0, 40, 5, 0], [0, 1, 2], { min: 0, max: 560, fmt: "0", size: 14 });
  s.addText("Cards coded blind by three AI coders (two Claude, one GPT), majority vote; 2 more undecided.", { x: 0.7, y: 6.1, w: 6.8, h: 0.35, margin: 0, fontFace: F, fontSize: 13, italic: true, color: MUTED });
  card(s, 7.8, 1.9, 4.95, 1.4, "Zero orders changed", "In all 17 submissions, rule orders, AI-adjusted orders and sent orders were identical.", { num: 1, bs: 15, hs: 17 });
  card(s, 7.8, 3.45, 4.95, 1.6, "Blocked by the rules", "All 5–7 cards judged negative relied on news, which the rules do not accept. Missed events by the rules' own standard: 0.", { num: 2, bs: 15, hs: 17 });
  guess(s, 7.8, 5.2, 4.95, 1.25, "What worried the AI (weaker demand, inventory write-downs, post-election policy) might have mattered; level 2 found no evidence it did.", 14);
  takeaway(s, 6.55, "The brake existed, but the rules never let the AI touch it.", 17, 0.42);
}

// ---------- 12 Level 1: did holding back cost us ----------
{
  const s = pres.addSlide();
  frame(s, "04  THE AI · LEVEL 1: BRAKE ONLY (LIVE)", "Holding back did not visibly cost us",
    "(Optional, skip if short on time.) And holding back did not visibly cost us: stocks with a card did no worse afterwards, and two later crashes were unrelated to what the AI read.");
  card(s, 0.6, 1.95, 3.9, 3.6, "No sign of missed bad news", "Stocks with a card did about **1.9 pts better** over 5 days than same-day candidates without one. Falling over 5% in 5 days: 23% with a card, 27% without. Only 11 days: description only.", { num: 1, bs: 16 });
  card(s, 4.71, 1.95, 3.9, 3.6, "Two later crashes", "Oct 27, UMC: the AI read a subsidiary's personnel change; −10.1% in 5 days. Nov 2, Chroma ATE: routine auditor rotation; −13.0%. Both readings were correct; the falls look unrelated.", { num: 2, bs: 16 });
  card(s, 8.83, 1.95, 3.9, 3.6, "Report text only", "The other AI role rewrote report wording: 841 fields in 13 days, mostly tone. Every added number was traceable; orders were never touched.", { num: 3, bs: 16 });
  takeaway(s, 5.9, "The event layer was kept idle by its own rules, not by the AI.", 18);
}

// ---------- 13 Level 2 design ----------
{
  const s = pres.addSlide();
  frame(s, "04  OFFLINE ATTEMPT · LEVEL 2: JUDGE EACH STOCK", "Remove the rules and ask: will this stock rise or fall?",
    "Level two, offline: we remove the rules, ask the AI whether each stock will rise or fall, and test its calls against shuffled answers.");
  const steps = [["Filings and news before 08:30", 0], ["Sonnet 5.5: up, down or no effect", 1], ["Abnormal return over 3 or 10 days", 0], ["Up minus down, vs shuffled answers", 0]];
  steps.forEach(([t, ai], i) => {
    const x = 0.6 + i * 3.1;
    rect(s, x, 1.95, 2.8, 1.1, ai ? TEAL : NAVY);
    s.addText(t, { x: x + 0.1, y: 1.95, w: 2.6, h: 1.1, margin: 0, align: "center", valign: "middle", fontFace: F, fontSize: 16, bold: true, color: WHITE });
    if (i < 3) arrow(s, x + 2.82, 2.5, 0.26);
  });
  card(s, 0.6, 3.35, 3.9, 2.5, "One main test, fixed in advance", "The 90% CI of the up-minus-down spread must lie above 0 **and** beat shuffling the AI's answers within each day.", { num: 1, bs: 15 });
  card(s, 4.71, 3.35, 3.9, 2.5, "No peeking", "Training data ends June 2026; only items public before 08:30; dev and test sets split. A masked check was planned, but the AI still recognized most companies (see next page).", { num: 2, bs: 15 });
  card(s, 8.83, 3.35, 3.9, 2.5, "Robustness checks", "Industry-adjusted returns, returns from the open, a momentum rule, leave-one-day-out, and a trading-cost threshold.", { num: 3, bs: 15 });
  takeaway(s, 6.15, "Cost: one AI call per stock-day; 862 of 1,053 test stock-days ran in a fixed random order before we stopped.", 17, 0.45);
}

// ---------- 14 Level 2 results（04 step5_test_summary.json；11/18 停跑，862/1,053） ----------
{
  const s = pres.addSlide();
  frame(s, "04  OFFLINE ATTEMPT · LEVEL 2: JUDGE EACH STOCK", "No evidence yet that the AI can call stocks",
    "Result: no evidence yet. The AI's up calls did no better than its down calls beyond chance. One surprise: it mostly bet on reversals, while these weeks rewarded momentum.");
  s.addImage({ path: path.join(PR2, "figures/f10_level2.png"), x: 0.6, y: 1.85, w: 7.9, h: 7.9 * 776 / 1770 });
  card(s, 8.75, 1.85, 4.0, 1.12, "Sample", "**862 of 1,053** stock-days ran in a fixed random order; 683 scored.", { num: 1, bs: 14, hs: 16 });
  card(s, 8.75, 3.04, 4.0, 1.12, "Not a momentum follower", "Agreed with the past-5-day rule only **37%** of the time.", { num: 2, bs: 14, hs: 16 });
  card(s, 8.75, 4.23, 4.0, 1.12, "Cannot rule it out", "CI top over 3 days: **1.2%**, above the 0.585% trading cost.", { num: 3, bs: 14, hs: 16 });
  row(s, 0.6, 5.5, 12.13, 0.5, "Known", "Masked check dropped: with names and amounts hidden, the AI still named **33 of 50** companies.", { lw: 1.8, size: 15 });
  takeaway(s, 6.08, "Outcome **D** of four written in advance: no evidence, and the sample cannot rule it out → more samples next.", 16, 0.45);
  s.addText("A: predictive beyond industry moves · B: predictive, mostly industry · C: no evidence, too small to pay costs · D: no evidence, cannot rule out",
    { x: 1.1, y: 6.58, w: 10.9, h: 0.32, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
}

// ---------- 15 Level 3 design and ceiling ----------
{
  const s = pres.addSlide();
  frame(s, "04  OFFLINE ATTEMPT · LEVEL 3: JUDGE THE MARKET", "Market news and cash: the ceiling is only about 5 pts",
    "Level three, offline: can the AI read market news and raise cash before crashes? Even perfect timing saves only about five points.");
  card(s, 0.6, 1.9, 5.8, 1.5, "Design", "Each day at 08:30 the AI reads three days of Taiwan market news, predicts the market's direction, and suggests cash: keep, 12% or 24%. 50 calls, about 6 s each.", { num: 1, bs: 15, hs: 17 });
  card(s, 0.6, 3.55, 5.8, 1.5, "Cash is the only legal hedge", "Cash must stay below 25%; a rule breach voids that day's trades, so warnings cannot be used as a hedge.", { num: 2, bs: 15, hs: 17 });
  card(s, 0.6, 5.2, 5.8, 1.1, "Fair comparison", "The AI must also beat holding its own average cash every day.", { num: 3, bs: 15, hs: 17 });
  const last = DAILY[DAILY.length - 1];
  hbar(s, 6.7, 1.85, 6.05, 4.45, "Loss to Nov 16 (%)",
    ["Our fund", "E0 benchmark", "Always 24% cash", "Perfect cash timing (ceiling)", "50th place", "10th place", "1st place"],
    [last.our_cum, last.e0_cum, -9.39, -7.14, last.top50_cum, last.top10_cum, last.top1_cum].map((v) => r2(-v)), [3], { min: 0, max: 15, fmt: "0.00", size: 14 });
  takeaway(s, 6.45, "Even perfect cash timing reaches only the top-50 cut-off, far from the top 10.", 17, 0.45);
  s.addText("Cash lines are approximate re-computations (official fund: −12.51%).", { x: 6.8, y: 6.12, w: 5.9, h: 0.3, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
}

// ---------- 16 Level 3 results ----------
{
  const s = pres.addSlide();
  frame(s, "04  OFFLINE ATTEMPT · LEVEL 3: JUDGE THE MARKET", "Reading market news, the AI did not call the market",
    "Of nine up-or-down calls, two were right; always saying down on those days got five. Its cash advice beat holding the same average cash by only zero point four points, almost all on one day.");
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
    ["Direction", "1-day calls right **2 of 9**; 'always down' got 5 of the same 9."],
    ["Crash days", "Of 5 days below −3%, it called **up** on 3 (election week)."],
    ["Cash", "−11.28% vs −12.20% (approx.); **+0.4 pts** vs same average cash, +0.64 on Nov 16 alone."],
  ];
  R.forEach(([a, b], i) => row(s, 7.75, 1.95 + i * 0.95, 5.0, 0.85, a, b, { lw: 1.45, size: 14, ls: 15, chip: i === 2 ? TEAL : NAVY }));
  guess(s, 7.75, 4.85, 5.0, 1.45, "Not swept up by optimism: on its 'up' days only 34% of headlines were bullish (59% on 'down' days) while foreigners sold. It bought the dip, but only in these 15 days, not in Sep–Oct.", 13);
  takeaway(s, 6.45, "No evidence of market timing: the small gain is one lucky day, under a low ceiling.", 17, 0.45);
}

// ---------- 17 Level 4: full control ----------
{
  const s = pres.addSlide();
  frame(s, "04  OFFLINE ATTEMPT · LEVEL 4: PICK EVERY STOCK", "Full AI stock picking lost the backtest, mostly to turnover",
    "Level four, offline: a teammate let the AI pick every stock. It lost the backtest, mostly to turnover costs; it led in nine contest days, too few to count.");
  const R = [
    ["No peeking", "All 84 calls checked: 0 of 24,037 news items after the decision time; tools disabled."],
    ["No moving goalposts", "6 changes after pre-registration; none made after seeing results in its favour."],
    ["Result", "Backtest Jul 31–Oct 21: +3.6% vs the rules' +6.0%. Contest Oct 27–Nov 6: −11.8% vs −14.2%, only 9 days. Incremental **IC** +0.017, not significant."],
    ["Strength", "Probably no extra skill at an IC of 0.05; smallest detectable effect 0.04–0.06, sensitive to method."],
  ];
  R.forEach(([a, b], i) => row(s, 0.6, 1.95 + i * 1.0, 6.9, 0.88, a, b, { lw: 2.1, size: 15, ls: 16, chip: i === 2 ? TEAL : NAVY }));
  hbar(s, 7.8, 1.85, 4.95, 2.9, "Backtest gap to the rules: 2.42 pts", ["Trading costs (4.7× turnover)", "Stock picking"], [2.10, 0.32], [0], { min: 0, max: 2.8, fmt: "0.00" });
  guess(s, 7.8, 4.9, 4.95, 1.05, "A retry should cap turnover, or let the AI fine-tune the rules' picks rather than start from scratch.", 14);
  takeaway(s, 6.15, "In the backtest, full AI control lost mainly to turnover; 9 contest days are too few to count.", 17, 0.45);
}

// ---------- 18 Summary ----------
{
  const s = pres.addSlide();
  frame(s, "05  REFLECTION", "The loss is the market's; the AI has not shown it helps yet",
    "Our reflection: the loss is the market's, and the gap to the leaders is crash-day exposure. The AI has not helped yet: no order changed, no timing edge, no stock-picking edge. That narrows where to look.");
  const hd = (t) => ({ text: t, options: { bold: true, color: WHITE, fill: { color: NAVY } } });
  const tl = (t) => ({ text: t, options: { bold: true, color: TECH } });
  const rows = [
    [hd("Line"), hd("Finding"), hd("Impact on the fund"), hd("Evidence")],
    [tl("Result"), "Benchmark E0 lost 11.97%", "We are only 0.54 pts behind E0", "Medium: one period"],
    [tl("Insight"), "Exposure close to the market", "Enough to explain our rank", "Medium: 15 days, bias"],
    [tl("Insight"), "A few tech picks", "About −2.2 pts vs E0", "Medium"],
    [tl("AI · L1"), "Brake never used (live)", "Zero: no order changed", "Strong"],
    [tl("AI · L2"), "Judge each stock (offline)", "No evidence; CI spans 0 (+0.15%/day)", "Weak: 862 stock-days; mask failed"],
    [tl("AI · L3"), "Judge the market (offline)", "+0.4 pts vs same cash, one day; ceiling ≈ 5 pts", "Weak: 15 days, descriptive"],
    [tl("AI · L4"), "Pick every stock (offline)", "−2.4 pts in backtest (turnover); +2.4 in 9 contest days", "Medium"],
  ];
  s.addTable(rows, { x: 0.6, y: 1.9, w: 12.13, colW: [1.4, 3.7, 4.2, 2.83], rowH: 0.5, fontFace: F, fontSize: 16, color: BODY, valign: "middle",
    border: { type: "solid", pt: 0.75, color: "D5DBDE" }, fill: { color: WHITE } });
  takeaway(s, 6.3, "Backtest exposure and portfolio construction before changing them; do not widen the AI until more data supports it.", 17, 0.5);
}

// ---------- 19 Next steps ----------
{
  const s = pres.addSlide();
  frame(s, "05  CHALLENGES AND NEXT STEPS", "Next steps, in priority order",
    "Our challenges were AI quota and timeouts, now fixed. With those options narrowed, next we backtest exposure and portfolio construction, and keep testing the AI offline before giving it more authority. Thank you.");
  card(s, 0.6, 1.9, 4.6, 4.55, "Challenges", "The event layer stopped for 4 trading days from Nov 12 (timeouts, API quota); **now fixed**.\n\nLimited AI quota: the stock test ran 862 of 1,053 stock-days in a random order, so the stopping point still gives a random sample.\n\nOnly 15 days, mostly down days: many results are descriptive.", { bs: 15, fill: GRAY });
  const N = [
    ["Event layer (AI)", "Level 2 found no evidence yet: keep it narrow and gather more samples (shadow test: log, don't trade)."],
    ["Exposure (portfolio)", "Lower exposure is a bet on direction: weigh long-run return against volatility in a backtest."],
    ["Follow the score (portfolio)", "Backtest portfolio construction that reflects the score ranking more fully."],
    ["AI cash timing (AI)", "No evidence of timing skill, and a ceiling of about 5 pts: lowest priority."],
  ];
  N.forEach(([a, b], i) => card(s, 5.45, 1.9 + i * 1.16, 7.3, 1.06, a, b, { num: i + 1, bs: 15, hs: 17, fill: i % 2 ? GRAY : TINT }));
}

// ---------- 18 Close ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("(Closing slide.)");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("Thank you", { x: 0.9, y: 2.4, w: 8, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Team 07  |  Progress Report 2  |  Data Mining", { x: 0.9, y: 3.7, w: 8, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  s.addNotes("Thank you.");
}

const out = process.argv[2] || path.join(__dirname, "Team07_Progress2.pptx");
fs.writeFileSync(path.join(__dirname, "notes.json"), JSON.stringify(NOTES, null, 1));
pres.writeFile({ fileName: out }).then(() => {
  const words = NOTES.filter((n) => !n.startsWith("(")).join(" ").split(/\s+/).length;
  const opt = NOTES.filter((n) => n.startsWith("(Optional")).map((n) => n.replace(/^\([^)]*\)\s*/, "")).join(" ").split(/\s+/).length;
  console.log("wrote", out, pageNo, "slides,", words, "narrated words,", opt, "optional words");
});
