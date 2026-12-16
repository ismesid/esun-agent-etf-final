// 期末簡報（沿用 progress_report_2/deck/build_deck.js 的版型與輔助函式）
// 用法：NODE_PATH=<含 pptxgenjs 的 node_modules> node build_deck.js [輸出檔]
// 數字來源：report/Team07_Final_Report.html（已逐項回原始輸出檔核對）；圖：figures/slide/（make_figures.py slide）。
// 頁序（PROGRESS.md 期末交付）：封面／概覽＋前兩次回顧／成績＋截圖／期末問題／E1／E2／E5／E3／E4／反事實／瀑布與運氣／反思／結尾
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Team 07 Final Report";

const TEAL = "2A8C82", NAVY = "1D3A4B", TINT = "EAF4F2", GRAY = "F3F5F6",
  BODY = "2F3B44", MUTED = "6E7A82", WHITE = "FFFFFF", SILVER = "9AA5AC";
const SURF = "FAF8F4"; // 莫蘭迪圖的底色
const F = "Calibri";
const TECH = "1F7A70";
function rich(txt, base = {}) {
  return txt.split("**").map((p, i) => ({ text: p, options: i % 2 ? { ...base, bold: true, color: TECH } : { ...base } })).filter((r) => r.text);
}
const NOTES = [];
let pageNo = 0;
const FIG = path.resolve(__dirname, "../figures/slide");

// ---------- motif（同 P1／P2） ----------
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
// 圖：放在同底色的面板上；寬固定、高依原圖比例
const SIZE = {
  f00_pipeline: [1351, 426], f01_live: [1463, 760], f03_e1: [1477, 799], f04_e2: [1457, 737], f05_e5: [1470, 656],
  f06_e3: [1868, 800], f07_e4: [1785, 590], f08_waterfall: [1448, 786], f09_luck: [1440, 668],
};
function fig(s, name, x, y, w, caption = null) {
  const [pw, ph] = SIZE[name];
  const h = (w * ph) / pw;
  rect(s, x, y, w, h + (caption ? 0.34 : 0), SURF);
  s.addImage({ path: path.join(FIG, name + ".png"), x, y, w, h });
  if (caption) s.addText(caption, { x: x + 0.15, y: y + h, w: w - 0.3, h: 0.32, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED, valign: "middle" });
  return h + (caption ? 0.34 : 0);
}
function stat(s, x, y, w, h, big, small, { fill = NAVY, bigColor = WHITE, smallColor = "D7E6E3", bs = 30 } = {}) {
  rect(s, x, y, w, h, fill);
  s.addText([{ text: big, options: { fontSize: bs, bold: true, color: bigColor, breakLine: true } }, { text: small, options: { fontSize: 14, color: smallColor } }],
    { x: x + 0.1, y, w: w - 0.2, h, margin: 0, align: "center", valign: "middle", fontFace: F });
}

// ---------- 1 Title ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Hi, we are Team 07. Our question: if we cannot beat a falling market, can we lose less?");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.9, y: 4.3, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("AI CUP 2026 · E.SUN BANK AGENT FUND MANAGER", { x: 0.9, y: 1.5, w: 8.5, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL, charSpacing: 2 });
  s.addText("Can We at Least Lose Less?", { x: 0.9, y: 2.1, w: 8.5, h: 1.2, margin: 0, fontFace: F, fontSize: 46, bold: true, color: NAVY });
  s.addText("Factor mining, an AI audit and a safety gate for a 24-day Taiwan equity fund contest", { x: 0.9, y: 3.35, w: 7.8, h: 1.0, margin: 0, fontFace: F, fontSize: 20, color: BODY });
  s.addText("Team 07  |  Final Report  |  Data Mining", { x: 0.9, y: 4.75, w: 8, h: 0.45, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  const members = [["113034008", "凃智中"], ["113034038", "林芷瀅"], ["113000220", "張津銪"], ["111096033", "許家炘"]];
  members.forEach(([id, name], i) => {
    s.addText([{ text: id + "  ", options: { color: MUTED } }, { text: name, options: { color: NAVY, bold: true } }],
      { x: 0.9 + (i % 2) * 2.9, y: 5.35 + Math.floor(i / 2) * 0.42, w: 2.8, h: 0.4, margin: 0, fontFace: F, fontSize: 16, valign: "middle" });
  });
  s.addNotes(NOTES[pageNo - 1]);
}

// ---------- 2 Overview + recap ----------
{
  const s = pres.addSlide();
  frame(s, "01  OVERVIEW", "From finding signals to managing downside",
    "The contest: one billion virtual dollars, 150 Taiwan stocks, 24 trading days, ranked only by return, with no human trading decisions. Progress one cut 271 factors to four; progress two found we lost like the market, and the AI never acted.");
  fig(s, "f00_pipeline", 0.6, 1.8, 9.2);
  card(s, 10.0, 1.8, 2.73, 2.9, "The contest", "NT$1 billion virtual fund, **150 Taiwan stocks**, 24 trading days, ranked **only by return**; trades must come from the AI agent.", { bs: 14, hs: 17 });
  row(s, 0.6, 4.95, 12.13, 0.82, "Data", "TEJ daily tables 2018–2026, a dated company graph, news and exchange notices; final phase adds **margin-trading balance** since 2018.", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.87, 12.13, 0.82, "Preprocessing", "Universe **rebuilt every July** (no survivor bias); news used only if **published before 08:30**; duplicate news merged; features **rank-standardized** daily.", { lw: 2.3, size: 15, chip: TEAL });
}

// ---------- 3 Final result ----------
{
  const s = pres.addSlide();
  frame(s, "02  FINAL RESULT", "−15.52%, 117th of 346: we did not reach the semifinal",
    "Our final result: minus 15.52 percent, 117th of 346 teams, so we did not reach the semifinal. Our benchmark lost 15.62: we did almost exactly what the market did. Even the leader lost eight percent.");
  const W = 8.0, H = (W * 598) / 2210;
  rect(s, 0.6, 1.85, W, H, WHITE);
  s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: 1.85, w: W, h: H, fill: { type: "none" }, line: { color: SILVER, width: 1 } });
  s.addImage({ path: path.join(__dirname, "screenshots/leaderboard_final_1127.png"), x: 0.6, y: 1.85, w: W, h: H });
  s.addText("Official public leaderboard, Nov 27 2026 (final day). Our team: TEAM_11586 (我的隊伍), NAV NT$844.84 million.", { x: 0.6, y: 1.85 + H + 0.05, w: W, h: 0.32, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
  stat(s, 8.85, 1.85, 3.88, 1.05, "−15.52%", "our fund · 117th / 346 (95th student)");
  stat(s, 8.85, 3.0, 3.88, 1.05, "−15.62%", "benchmark E0 (22 largest, cap-weighted)", { fill: GRAY, bigColor: NAVY, smallColor: MUTED });
  row(s, 0.6, 4.55, 12.13, 0.72, "Submissions", "One frozen method (**F4 + AI event layer**) every evening for 24 days; same code in all 17 audited runs; **no human edited an order**.", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.37, 12.13, 0.72, "Semifinal", "**Not reached**: only the top 6 student teams advance; the 6th lost −9.70%, the leader −8.39%.", { lw: 2.3, size: 15, chip: TEAL });
  takeaway(s, 6.25, "We did almost exactly what the market did.", 18, 0.5);
}

// ---------- 4 Final-phase question ----------
{
  const s = pres.addSlide();
  frame(s, "03  THE FINAL QUESTION", "We cannot beat a falling market. Can we lose less?",
    "Progress two showed we had optimised which stocks rise, but the contest was decided by how much we fell. So we measure down-capture: our loss divided by the benchmark's loss on falling days. Lower is better.");
  formula(s, 0.6, 1.85, 12.13, 0.75, "Down-capture C⁻ = our loss ÷ benchmark loss, summed over falling days   (lower = better)", 19);
  const steps = [["E1", "Understand", "Which factors avoid drawdowns?"], ["E2", "Predict", "Can market stress warn us?"], ["E5", "Diversify", "Do 22 stocks protect us?"],
    ["E3", "Manage", "Can a rule cut the downside?"], ["E4", "Hold", "Rebalance daily or hold?"]];
  steps.forEach(([k, t, q], i) => {
    const x = 0.6 + i * 2.48;
    rect(s, x, 2.85, 2.2, 1.75, i === 3 ? TEAL : NAVY);
    s.addText([{ text: k, options: { fontSize: 15, color: "D7E6E3", breakLine: true } }, { text: t, options: { fontSize: 20, bold: true, breakLine: true } }, { text: q, options: { fontSize: 14 } }],
      { x: x + 0.1, y: 2.85, w: 2.0, h: 1.75, margin: 0, align: "center", valign: "middle", fontFace: F, color: WHITE });
    if (i < 4) arrow(s, x + 2.22, 3.72, 0.24);
  });
  row(s, 0.6, 4.85, 12.13, 0.72, "Periods", "Development 2018–24 · Validation 2025 (**already seen**) · Locked 2026 (**frozen code, run once**)", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.67, 12.13, 0.72, "Replay", "Then replay the **real 24-day contest** with the best rule, written down before a single run.", { lw: 2.3, size: 15, chip: TEAL });
}

// ---------- 5 E1 ----------
{
  const s = pres.addSlide();
  frame(s, "04  E1 · UNDERSTAND", "Danger is volatility and β, not foreign ownership",
    "First, understand. For each factor: does it pick winners, and does it avoid drawdowns? Dividend yield is defensive. Foreign holding looked dangerous in falls, but after controlling size and beta the link mostly disappears, which points to confounding. Beta and volatility are the strongest warning signs.");
  fig(s, "f03_e1", 0.6, 1.8, 7.7);
  card(s, 8.55, 1.8, 4.18, 1.35, "Dividend yield: defensive", "Safety IC **0.122**, still 0.067 after controls.", { bs: 15, hs: 17 });
  card(s, 8.55, 3.25, 4.18, 1.6, "Foreign holding: confounded", "**−0.099 → −0.004** (t −8.6 → −0.3) after size and β: consistent with confounding. Return IC stays (0.045).", { bs: 15, hs: 17, fill: GRAY });
  card(s, 8.55, 4.95, 4.18, 1.2, "β and volatility", "Strongest danger signals: 120-day β **−0.343**, 60-day volatility **−0.273**.", { bs: 15, hs: 17 });
  takeaway(s, 6.35, "Safety IC = rank correlation with average return on benchmark-down days (not drawdown itself).", 15, 0.45);
}

// ---------- 6 E2 ----------
{
  const s = pres.addSlide();
  frame(s, "05  E2 · PREDICT", "No stable advance warning",
    "Second, predict. Can market stress before a season forecast its downside better than volatility alone? Only in one of three periods. Margin debt jumps in 2026, but on only 163 days and nowhere earlier. We found no stable warning.");
  fig(s, "f04_e2", 0.6, 1.8, 8.3);
  card(s, 9.15, 1.8, 3.58, 2.05, "Stress score", "Share of stocks below their 20-day average + share with net foreign selling. Helps in **1 of 3** periods.", { bs: 15, hs: 17 });
  card(s, 9.15, 3.95, 3.58, 2.25, "Margin debt", "**+20.5** pts in 2026, but on **163 days** and in no earlier period: not something to trade on.", { bs: 15, hs: 17, fill: GRAY });
  takeaway(s, 6.35, "Y-axis: out-of-sample R² gain over a volatility-only forecast of the next 24 days' downside.", 15, 0.45);
}

// ---------- 7 E5 ----------
{
  const s = pres.addSlide();
  frame(s, "06  E5 · DIVERSIFY", "On big days, 22 stocks act like two",
    "Third, diversify, our teammate's analysis. On big-move days our 22 stocks behave like about two independent stocks, against twelve on normal days. Part of that is mechanical, but in a crash what you hold matters more than how many.");
  fig(s, "f05_e5", 0.6, 1.8, 8.3);
  card(s, 9.15, 1.8, 3.58, 1.85, "≈ 2 independent stocks", "1.7 on big down days, 2.0 on big up days, **12.3** on normal days.", { bs: 15, hs: 17 });
  card(s, 9.15, 3.75, 3.58, 2.45, "Partly mechanical", "Big-move days are chosen for strong common movement. Drops were **not worse** than rallies (+0.004, 90% CI −0.020 to +0.026).", { bs: 15, hs: 17, fill: GRAY });
  takeaway(s, 6.35, "Stocks the gate blocks: **1.42×** of E0's drops (rest 0.84×), but also 1.13× of rallies (rest 0.67×).", 15, 0.45);
}

// ---------- 8 E3 ----------
{
  const s = pres.addSlide();
  frame(s, "07  E3 · MANAGE (PRIMARY TEST)", "A safety gate cuts downside in every period",
    "Fourth, manage: our main test, frozen before 2026 was opened, and run once. P1, a safety gate: never add to the twenty percent least-safe stocks. P2: drop foreign holding. Both cut down-capture in every period. But P2 just slides toward cash and costs 2.5 points a season, while the gate avoids more downside than upside. Yet in 2026 it lowered down-capture in all seven seasons but beat F4 in only three.");
  fig(s, "f06_e3", 0.6, 1.75, 8.6);
  card(s, 9.7, 1.75, 3.03, 2.0, "P1 safety gate", "Never **add** to the 20% least-safe stocks (½ 60-day volatility, ½ down-market β).", { bs: 14, hs: 16 });
  card(s, 9.7, 3.85, 3.03, 1.15, "P2", "Drop the foreign-holding factor.", { bs: 14, hs: 16, fill: GRAY });
  const y = 5.6;
  row(s, 0.6, y, 12.13, 0.55, "2026 · P1", "ΔC⁻ **0.119** (individual 90% CI 0.069–0.166; Holm-significant) · lower C⁻ in **7/7** seasons · higher return in **3/7** · −0.19 pts/season", { lw: 1.6, size: 14, ls: 15, chip: TEAL });
  row(s, 0.6, y + 0.62, 12.13, 0.55, "2026 · P2", "ΔC⁻ 0.162 but **−2.49 pts/season**: it gives up rallies as much as it avoids drops", { lw: 1.6, size: 14, ls: 15 });
}

// ---------- 9 E4 ----------
{
  const s = pres.addSlide();
  frame(s, "08  E4 · HOLD", "Holding instead of rebalancing: no consistent advantage",
    "Fifth, should we simply hold the opening portfolio instead of rebalancing daily? No consistent advantage: plus 0.01, plus 0.14, and in 2026 minus 0.54 points a season, marginally worse.");
  fig(s, "f07_e4", 0.6, 1.8, 11.0);
  row(s, 0.6, 5.55, 12.13, 0.62, "E4", "Keep the **day-1 portfolio** all season vs F4's **daily re-scoring**: +0.01 · +0.14 · **−0.54** pts/season (2026 interval −1.03 to −0.004, only 7 seasons).", { lw: 1.6, size: 15 });
  takeaway(s, 6.3, "Holding showed no consistent advantage; in 2026 it was marginally worse.", 18, 0.55);
}

// ---------- 10 Counterfactual ----------
{
  const s = pres.addSlide();
  frame(s, "09  REPLAYING THE REAL CONTEST", "With the gate from day 1: −14.25% instead of −15.60%",
    "Finally, we replayed the real contest. Our engine rebuilt all fifteen archived order sets exactly, ending at minus 15.60 against 15.52 on the leaderboard. Then we added the gate from day one, frozen before a single run. The fund ends at minus 14.25: 1.35 points better.");
  fig(s, "f01_live", 0.6, 1.8, 8.6);
  card(s, 9.45, 1.8, 3.28, 2.0, "Fidelity first", "Archived inputs reproduce **15 of 15** order sets exactly; replayed F4 −15.60% vs live −15.52%.", { bs: 14, hs: 16 });
  card(s, 9.45, 3.9, 3.28, 1.35, "Gate from day 1", "**+1.35 pts**, rule frozen before the single run.", { bs: 14, hs: 16, fill: GRAY });
  card(s, 9.45, 5.35, 3.28, 1.1, "Caveat", "Gate designed after the crash: a **case study**.", { bs: 14, hs: 16, fill: GRAY });
}

// ---------- 11 Waterfall + luck ----------
{
  const s = pres.addSlide();
  frame(s, "10  WHERE THE 1.35 POINTS CAME FROM", "A plain exposure cut gives most of it; one stock gives the rest",
    "Where did the 1.35 come from? Two blocked stocks, mainly Unimicron, which then fell forty percent. Money moved elsewhere gave back 1.4. A plain exposure cut would give 1.22 of the 1.35. The gain sits at the 92nd percentile of past seasons. With the gate we would rank about 89th, still far from the semifinal.");
  fig(s, "f08_waterfall", 0.6, 1.75, 6.0);
  fig(s, "f09_luck", 6.73, 1.75, 6.0);
  const y = 5.25, w = 3.95;
  stat(s, 0.6, y, w, 1.2, "≈ 1.22 of 1.35", "from a plain exposure cut (F4 × 0.922): a diagnostic, not the mechanism", { bs: 24 });
  stat(s, 0.6 + w + 0.14, y, w, 1.2, "−0.67 pts", "gate minus Unimicron's (3037) contribution (arithmetic)", { fill: GRAY, bigColor: NAVY, smallColor: MUTED, bs: 24 });
  stat(s, 0.6 + 2 * (w + 0.14), y, w, 1.2, "≈ 89th", "estimated rank; 6th student team was 4.55 pts ahead", { fill: TEAL, bs: 24 });
}

// ---------- 12 Reflection ----------
{
  const s = pres.addSlide();
  frame(s, "11  REFLECTION", "We built a careful answer to the wrong question",
    "Our reflection. The best method was F4 with the safety gate, mostly because it holds less of what falls hardest. Three lessons. A better ranking model is not a better portfolio. Look for confounders before acting. And before deploying an AI agent, check it will ever be allowed to act. Ironically, we once dropped a signal that only told us what to avoid; avoiding danger is what finally paid.");
  formula(s, 0.6, 1.8, 12.13, 0.8, "Best method: F4 + safety gate, mostly because it holds less of what falls hardest", 19);
  const L = [
    ["Better ranking ≠ better portfolio", "The ensemble had the best IC (**.064**) but earned **1.38%** a season vs F4's **1.99%**: evaluate the whole pipeline, costs included."],
    ["Look for confounders", "Foreign holding's safety IC **−.099 → −.004** after size and β: check before acting on a pattern."],
    ["Can the AI ever act?", "**480** candidate stock-days, **0** proposals, **0** orders changed: measure how often an agent may act before how well it reasons."],
  ];
  L.forEach(([a, b], i) => card(s, 0.6 + i * 4.11, 2.8, 3.91, 2.7, a, b, { num: i + 1, bs: 15, hs: 17, fill: i % 2 ? GRAY : TINT }));
  takeaway(s, 5.75, "We dropped skewness because it only flagged **stocks to avoid**; avoiding danger is what finally paid. Mine for the objective that is scored.", 17, 0.7);
}

// ---------- 13 Close ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Thank you.");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("Thank you", { x: 0.9, y: 2.2, w: 8, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Can we lose less? A little, and a plain exposure cut gets most of the way.", { x: 0.9, y: 3.4, w: 8, h: 0.6, margin: 0, fontFace: F, fontSize: 20, color: BODY });
  s.addText("Team 07  |  Final Report  |  Data Mining", { x: 0.9, y: 4.2, w: 8, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  s.addNotes("Thank you.");
}

const out = process.argv[2] || path.join(__dirname, "Team07_Final.pptx");
fs.writeFileSync(path.join(__dirname, "notes.json"), JSON.stringify(NOTES, null, 1));
pres.writeFile({ fileName: out }).then(() => {
  const words = NOTES.join(" ").split(/\s+/).length;
  console.log("wrote", out, pageNo, "slides,", words, "narrated words");
});
