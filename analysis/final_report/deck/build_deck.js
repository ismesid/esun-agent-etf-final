// 期末簡報（沿用 progress_report_2/deck/build_deck.js 的版型與輔助函式）
// 用法：NODE_PATH=<含 pptxgenjs 的 node_modules> node build_deck.js [輸出檔]
// 數字來源：report/Team07_Final_Report.html（已逐項回原始輸出檔核對）；圖：figures/slide/（make_figures.py slide）。
// 12/17 降低 AI 感：白話標題（不用冒號揭曉、「不是 X 而是 Y」）、段落式說明取代三卡片、少粗體、拿掉重複標題的結論句、講稿口語化。
// 頁序（PROGRESS.md 期末交付）：封面／概覽＋前兩次回顧／成績＋截圖／期末問題／E1／E2／E5／E3／E4／反事實／瀑布與運氣／反思／結尾
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.title = "Team 07 Final Report";

const TEAL = "2A8C82", NAVY = "1D3A4B", TINT = "EAF4F2", GRAY = "F3F5F6",
  BODY = "2F3B44", MUTED = "6E7A82", WHITE = "FFFFFF", SILVER = "9AA5AC";
const SURF = "FFFFFF"; // 簡報圖底色（白，與 figures/make_figures.py slide 一致）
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
  f06_e3: [1868, 800], f07_e4: [1785, 590], f08_waterfall: [1448, 786], f09_luck: [1464, 668],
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

// 說明段：灰底、段落式（取代「三張卡＋結論句」的固定版型，降低 AI 感）；註腳：小字灰色
function notes(s, x, y, w, h, paras, { size = 15, fill = GRAY } = {}) {
  rect(s, x, y, w, h, fill);
  s.addShape(pres.shapes.LINE, { x, y, w: 0, h, line: { color: TEAL, width: 3 } });
  const runs = [];
  paras.forEach((p, i) => {
    const r = rich(p, { color: BODY, fontSize: size });
    if (i < paras.length - 1) r[r.length - 1].options.breakLine = true;
    runs.push(...r);
  });
  s.addText(runs,
    { x: x + 0.25, y: y + 0.15, w: w - 0.45, h: h - 0.3, margin: 0, fontFace: F, valign: "top", paraSpaceAfter: 10 });
}
function foot(s, y, txt) {
  s.addText(txt, { x: 0.6, y, w: 11.5, h: 0.35, margin: 0, fontFace: F, fontSize: 12.5, italic: true, color: MUTED, valign: "middle" });
}

// ---------- 1 Title ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Hi, we're Team 07. The market fell hard during the contest, so our final question was: can we at least lose less?");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.DIAMOND, { x: 10.9, y: 4.3, w: 1.1, h: 1.1, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("AI CUP 2026 · E.SUN BANK AGENT FUND MANAGER", { x: 0.9, y: 1.5, w: 8.5, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL, charSpacing: 2 });
  s.addText("Can We at Least Lose Less?", { x: 0.9, y: 2.1, w: 8.5, h: 1.2, margin: 0, fontFace: F, fontSize: 46, bold: true, color: NAVY });
  s.addText("What we learned running a fully automated fund through a 24-day market fall", { x: 0.9, y: 3.35, w: 7.8, h: 1.0, margin: 0, fontFace: F, fontSize: 20, color: BODY });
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
  frame(s, "01  OVERVIEW", "The contest and how our project developed",
    "Quick recap. Each team gets a billion virtual dollars, 150 Taiwan stocks and 24 trading days, ranked only by return, with no human touching the trades. Progress one narrowed 271 factors to four; progress two found we were just losing with the market, and the AI never stepped in.");
  fig(s, "f00_pipeline", 0.6, 1.8, 9.2);
  card(s, 10.0, 1.8, 2.73, 2.9, "The contest", "NT$1 billion of virtual money, 150 Taiwan stocks, 24 trading days. Ranked only by return, and every trade has to come from the AI agent.", { bs: 14, hs: 17 });
  row(s, 0.6, 4.95, 12.13, 0.82, "Data", "TEJ daily data 2018–2026, a dated company graph, news and exchange notices. For the final phase we added daily margin-trading balances.", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.87, 12.13, 0.82, "Preprocessing", "We rebuild the stock universe every July so later winners don't leak in, use news only if it was out before 08:30, merge duplicate stories, and rank-standardize features daily.", { lw: 2.3, size: 15, chip: TEAL });
}

// ---------- 3 Final result ----------
{
  const s = pres.addSlide();
  frame(s, "02  FINAL RESULT", "117th of 346, and about 89th with our safety gate",
    "We ended at minus 15.52 percent, 117th out of 346, so we didn't reach the semifinal. Our benchmark lost 15.62, so we basically moved with the market. Even the leader lost about eight percent. But if the safety gate we built afterwards had been on from day one, we'd have finished around 89th. I'll show how later.");
  const W = 8.0, H = (W * 598) / 2210;
  rect(s, 0.6, 1.85, W, H, WHITE);
  s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: 1.85, w: W, h: H, fill: { type: "none" }, line: { color: SILVER, width: 1 } });
  s.addImage({ path: path.join(__dirname, "screenshots/leaderboard_final_1127.png"), x: 0.6, y: 1.85, w: W, h: H });
  s.addText("Public leaderboard on the last day (Nov 27, 2026). Our team is TEAM_11586 (我的隊伍), NAV NT$844.84 million.", { x: 0.6, y: 1.85 + H + 0.05, w: W, h: 0.32, margin: 0, fontFace: F, fontSize: 12, italic: true, color: MUTED });
  stat(s, 8.85, 1.85, 3.88, 0.8, "−15.52%", "our fund, 117th of 346 (95th among students)", { bs: 24 });
  stat(s, 8.85, 2.72, 3.88, 0.8, "≈ 89th", "safety gate from day 1, replayed: −14.25%", { fill: TEAL, bs: 24 });
  stat(s, 8.85, 3.59, 3.88, 0.8, "−15.62%", "benchmark E0 (22 largest, cap-weighted)", { fill: GRAY, bigColor: NAVY, smallColor: MUTED, bs: 24 });
  row(s, 0.6, 4.55, 12.13, 0.72, "Submissions", "The same frozen method (four factors plus the AI event layer) ran every evening for 24 days. Nobody edited an order by hand.", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.37, 12.13, 0.72, "Semifinal", "Only the top 6 student teams went through. The 6th lost 9.70%, and the overall leader lost 8.39%.", { lw: 2.3, size: 15, chip: TEAL });
}

// ---------- 4 Final-phase question ----------
{
  const s = pres.addSlide();
  frame(s, "03  THE FINAL QUESTION", "If we can't beat a falling market, can we lose less?",
    "Looking back, we'd focused on picking stocks that rise, but the contest was decided by how much we fell. So we measured down-capture: how much we lose compared with the benchmark on down days. Lower is better.");
  formula(s, 0.6, 1.85, 12.13, 0.75, "Down-capture C⁻ = our loss ÷ the benchmark's loss, added up over its down days (lower is better)", 18);
  const steps = [["E1", "Understand", "Which factors hold up in a fall?"], ["E2", "Predict", "Can we see a fall coming?"], ["E5", "Diversify", "Do 22 stocks spread the risk?"],
    ["E3", "Manage", "Does a simple rule help?"], ["E4", "Hold", "Rebalance daily or hold?"]];
  steps.forEach(([k, t, q], i) => {
    const x = 0.6 + i * 2.48;
    rect(s, x, 2.85, 2.2, 1.75, i === 3 ? TEAL : NAVY);
    s.addText([{ text: k, options: { fontSize: 15, color: "D7E6E3", breakLine: true } }, { text: t, options: { fontSize: 20, bold: true, breakLine: true } }, { text: q, options: { fontSize: 14 } }],
      { x: x + 0.1, y: 2.85, w: 2.0, h: 1.75, margin: 0, align: "center", valign: "middle", fontFace: F, color: WHITE });
    if (i < 4) arrow(s, x + 2.22, 3.72, 0.24);
  });
  row(s, 0.6, 4.85, 12.13, 0.72, "Periods", "Development 2018–24, validation 2025 (we had already looked at it), and 2026 locked: code frozen first, run once.", { lw: 2.3, size: 15 });
  row(s, 0.6, 5.67, 12.13, 0.72, "Replay", "Last, we replayed the real 24-day contest with the best rule, fixed before the run.", { lw: 2.3, size: 15, chip: TEAL });
}

// ---------- 5 E1 ----------
{
  const s = pres.addSlide();
  frame(s, "04  E1 · UNDERSTAND", "Which factors hold up when the market falls?",
    "First we asked which factors hold up in a falling market. Dividend yield does. Foreign holding looked risky at first, but after we controlled for size and beta the effect mostly went away, so it was probably confounding. The clearest warning signs were beta and volatility.");
  fig(s, "f03_e1", 0.6, 1.8, 7.7);
  notes(s, 8.55, 1.8, 4.18, 4.17, [
    "Dividend yield is the defensive one: safety IC 0.122, and still 0.067 after controls.",
    "Foreign holding looked risky (−0.099), but after controlling for size and β it is close to zero (−0.004). Most likely confounding.",
    "The strongest warning signs are 120-day β (−0.343) and 60-day volatility (−0.273). Our safety gate later uses the volatility one.",
  ]);
  foot(s, 6.2, "Safety IC: rank correlation with a stock's average return on days the benchmark fell.");
}

// ---------- 6 E2 ----------
{
  const s = pres.addSlide();
  frame(s, "05  E2 · PREDICT", "We couldn't find a reliable early warning",
    "Next, could we see a fall coming? A market stress score beat a plain volatility forecast in only one of three periods. Margin debt looked great in 2026, but on just 163 days and never before.");
  fig(s, "f04_e2", 0.6, 1.8, 8.3);
  notes(s, 9.15, 1.8, 3.58, 4.2, [
    "Stress score: share of stocks below their 20-day average plus share with net foreign selling. It only helped in 2025.",
    "Margin debt jumped to +20.5 in 2026, but that rests on 163 days and never showed up earlier, so we don't trust it yet.",
  ]);
  foot(s, 6.2, "Bars: out-of-sample R² gain over a forecast that uses volatility alone (downside over the next 24 days).");
}

// ---------- 7 E5 ----------
{
  const s = pres.addSlide();
  frame(s, "06  E5 · DIVERSIFY", "On big market days, our 22 stocks moved like two",
    "Our teammate then checked diversification. On big market days our 22 stocks moved like about two independent stocks, against twelve on normal days. Partly that's how those days are picked, but the number of stocks says little about protection then.");
  fig(s, "f05_e5", 0.6, 1.8, 8.3);
  notes(s, 9.15, 1.8, 3.58, 4.4, [
    "About 1.7 independent stocks on big down days and 2.0 on big up days, against 12.3 on normal days.",
    "Some of this is built in, because big days are the ones where everything moves together. Down days were not worse than up days.",
    "Stocks the gate would block fell 1.42 times as much as the benchmark (others 0.84), but they also rose more in rallies.",
  ], { size: 14 });
}

// ---------- 8 E3 ----------
{
  const s = pres.addSlide();
  frame(s, "07  E3 · MANAGE (MAIN TEST)", "A simple safety rule lowered down-capture in every period",
    "Then the main test, frozen before we opened 2026 and run once. P1 is a safety gate: don't add to the 20 percent least-safe stocks. P2 drops foreign holding. Both lowered down-capture everywhere, but P2 mostly sits closer to cash and costs two and a half points a season. The gate does better, yet in 2026 it beat F4 in only three of seven seasons.");
  fig(s, "f06_e3", 0.6, 1.75, 8.6);
  notes(s, 9.45, 1.75, 3.28, 3.68, [
    "P1, safety gate: never add to the 20% least-safe stocks, scored half on 60-day volatility and half on down-market β. Stocks we already hold can stay.",
    "P2: drop the foreign-holding factor.",
  ], { size: 14 });
  const y = 5.6;
  row(s, 0.6, y, 12.13, 0.55, "2026 · P1", "Down-capture 0.119 lower (90% interval 0.069–0.166). Lower in all 7 seasons, higher return in only 3, −0.19 pts a season.", { lw: 1.6, size: 14, ls: 15, chip: TEAL });
  row(s, 0.6, y + 0.62, 12.13, 0.55, "2026 · P2", "Down-capture 0.162 lower, but −2.49 pts a season, because it misses the rallies too.", { lw: 1.6, size: 14, ls: 15 });
}

// ---------- 9 E4 ----------
{
  const s = pres.addSlide();
  frame(s, "08  E4 · HOLD", "Holding the first portfolio didn't help either",
    "We also tried simply holding the opening portfolio instead of rebalancing every day. There was no consistent advantage, and in 2026 it was slightly worse, about half a point a season.");
  fig(s, "f07_e4", 0.6, 1.8, 11.0);
  row(s, 0.6, 5.55, 12.13, 0.62, "E4", "Keep the day-1 portfolio all season instead of re-scoring daily: +0.01, +0.14 and −0.54 pts a season (2026 interval −1.03 to −0.004, only 7 seasons).", { lw: 1.6, size: 15 });
}

// ---------- 10 Counterfactual ----------
{
  const s = pres.addSlide();
  frame(s, "09  REPLAYING THE REAL CONTEST", "With the gate from day one, the replay ends at −14.25%",
    "Finally, we replayed the real contest. First we made sure our engine could rebuild all fifteen archived order sets, and it did. Then we switched on the gate from day one, fixed before the run. The fund would have ended at minus 14.25 instead of 15.60.");
  fig(s, "f01_live", 0.6, 1.8, 8.6);
  notes(s, 9.45, 1.8, 3.28, 4.65, [
    "We checked the replay first: it rebuilds all 15 archived order sets exactly and ends at −15.60%, against −15.52% on the leaderboard.",
    "With the gate on from day one, fixed before the run: −14.25%, 1.35 points better.",
    "We designed the gate after seeing the crash, so this is a case study, not proof.",
  ], { size: 14 });
}

// ---------- 11 Waterfall + 24-day comparison ----------
{
  const s = pres.addSlide();
  frame(s, "10  THE GAIN, BROKEN DOWN", "Where the extra 1.35 points came from",
    "Most of the gain came from two blocked stocks, mainly Unimicron, which then fell 40 percent; moving that money elsewhere gave back 1.4 points. A plain exposure cut would give about 1.22 of it, and only 5 of 50 past seasons gained this much. We'd be around 89th, still far from the semifinal.");
  fig(s, "f08_waterfall", 0.6, 1.75, 6.0);
  fig(s, "f09_luck", 6.73, 1.75, 6.0);
  const y = 5.3;
  stat(s, 0.6, y, 6.0, 1.15, "≈ 1.22 of 1.35", "an across-the-board exposure cut gets about this much too (a comparison, not how the gate worked)", { bs: 24 });
  stat(s, 6.73, y, 6.0, 1.15, "≈ 89th", "our estimated rank with the gate, still 4.55 pts behind the 6th student team", { fill: TEAL, bs: 24 });
}

// ---------- 12 Reflection ----------
{
  const s = pres.addSlide();
  frame(s, "11  REFLECTION", "What we would do differently",
    "Looking back, the best result was F4 plus the safety gate, mainly because it stopped buying the stocks that fall hardest. Next time we'd judge models on the full trading result, watch for confounders, and check early whether the AI can ever act. And we threw away skewness for only saying what to avoid, which turned out to be what helped.");
  formula(s, 0.6, 1.8, 12.13, 0.75, "Best result: F4 with the safety gate, mainly because it stopped buying the stocks that fall hardest", 18);
  const L = [
    ["Model choice", "Our ensemble ranked stocks best (IC .064) but earned 1.38% a season against F4's 1.99%. We should judge models on the full trading result, costs included."],
    ["Confounding", "Foreign holding looked dangerous until we controlled for size and β. We now check for confounders before acting on a pattern."],
    ["The AI layer", "480 candidate stock-days, 0 proposals, 0 orders changed. We should have checked early how often it would even get a chance to act."],
    ["Skewness", "We dropped it because it only flagged stocks to avoid. In the end, avoiding risky stocks is what helped."],
  ];
  L.forEach(([a, b], i) => row(s, 0.6, 2.75 + i * 0.92, 12.13, 0.82, a, b, { lw: 2.3, size: 15, chip: i === 3 ? TEAL : NAVY }));
}

// ---------- 13 Close ----------
{
  const s = pres.addSlide();
  pageNo++; NOTES.push("Thanks for listening.");
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 9.33, y: 0, w: 4.0, h: 4.0, rotate: 180, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.DIAMOND, { x: 9.0, y: 3.2, w: 1.6, h: 1.6, fill: { type: "none" }, line: { color: TEAL, width: 3 } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 7.4, y: 6.1, w: 2.8, h: 1.4, fill: { color: NAVY }, line: { color: NAVY } });
  s.addShape(pres.shapes.ISOSCELES_TRIANGLE, { x: 9.6, y: 6.5, w: 2.0, h: 1.0, fill: { color: TEAL }, line: { color: TEAL } });
  s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: 0, y: 6.3, w: 1.2, h: 1.2, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText("Thank you", { x: 0.9, y: 2.4, w: 8, h: 1.2, margin: 0, fontFace: F, fontSize: 48, bold: true, color: NAVY });
  s.addText("Team 07  |  Final Report  |  Data Mining", { x: 0.9, y: 3.7, w: 8, h: 0.5, margin: 0, fontFace: F, fontSize: 18, bold: true, color: TEAL });
  s.addNotes("Thanks for listening.");
}

const out = process.argv[2] || path.join(__dirname, "..", "Team07_Final.pptx") // 交付檔與 PDF 同放 final_report/;
fs.writeFileSync(path.join(__dirname, "notes.json"), JSON.stringify(NOTES, null, 1));
pres.writeFile({ fileName: out }).then(() => {
  const words = NOTES.join(" ").split(/\s+/).length;
  console.log("wrote", out, pageNo, "slides,", words, "narrated words");
});
