"""儀表板：帳本 (shadow_run.py 的 ledger.json) + 每天的 D-Plan → 單一 HTML（資料內嵌、不連外部網站，雙擊即可開）。

    python -X utf8 TZZ\\系統建置\\dashboard.py            # 寫 D:\\esun-agent-fund\\儀表板.html

D-Plan 內含由 TEJ 算出的因子值（授權資料），所以 HTML 只放在 repo 外的本機資料夾，不上傳。
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

LEDGER = Path(r"D:\esun-agent-fund\shadow\ledger.json")
PENDING = Path(r"D:\esun-agent-fund\送件\last_run.json")           # 一鍵腳本放進送件資料夾、還沒結算的那一份
RV = Path(r"D:\esun-agent-fund\examination\remediation_v1")
OUT = Path(r"D:\esun-agent-fund\儀表板.html")
REPO_COPY = Path(__file__).resolve().parents[1] / "競賽繳交" / "我方繳交" / "儀表板.html"   # push 給隊友看 (私人 repo)
NAMES = Path(__file__).resolve().parent / "ref" / "universe.csv"
ACTION = {"BUY": "新建倉", "ADD": "加碼", "TRIM": "減碼", "SELL_ALL": "出清"}


def plan_view(dplan: str, result: str, names: dict) -> dict:
    """一份 D-Plan + result.json → 畫面要的欄位（委託、理由、自檢、市場看法、AI 文字層）"""
    doc = json.load(open(dplan, encoding="utf-8"))
    res = json.load(open(result, encoding="utf-8"))
    inf = {i["inf_id"]: i for i in doc["inferences"]}
    dec = {x["decision_id"]: x for x in doc["decisions"]}
    orders = []
    for o in doc["orders"]:
        x = dec[o["decision_ref"]]
        i = inf[x["inference_refs"][0]] if x["inference_refs"] else {}
        orders.append(dict(ticker=o["ticker"], name=names.get(o["ticker"], ""), side=o["side"], shares=o["shares"],
                           action=ACTION.get(x["action"], x["action"]), target_weight=x["target_weight"],
                           reason=i.get("logic", ""), counter=i.get("counter_evidence") or ""))
    mv, md, llm = doc["market_view"], doc["agent_metadata"], res.get("llm") or {}
    return dict(decision_id=res["decision_id"], status=res["status"], notes=res["notes"], code_version=res["code_version"],
                dplan=dplan.replace("\\", "/"), posture=mv["posture"]["net_exposure_intent"], cash_range=mv["posture"]["target_cash_pct_range"],
                logic=mv["logic"], counter=mv.get("counter_evidence") or "", self_check=res.get("self_check", []), orders=orders,
                no_trade=[dict(ticker=n["ticker"], name=names.get(n["ticker"], ""), reason=n["reason"]) for n in doc["no_trade_decisions"]],
                n_sources=len(doc["sources"]), model=f"{md['model_provider']} {md['model_version']}",
                ai=f"{llm.get('accepted')}/{llm.get('fields')} 欄由 AI 撰寫" if llm.get("used") else "模板（未使用 AI）")


def load_days(ledger: dict, names: dict) -> list:
    days = []
    for d in ledger["days"]:
        days.append(plan_view(d["dplan"], d["result"], names) | dict(
            trade_date=d["trade_date"], asof=d["asof"], mode=d["mode"], before=d["before"], after=d["after"],
            close=d["close"], prev_close=d["prev_close"], taiex=d["taiex"], taiex_prev=d["taiex_prev"]))
    return days


def load_pending(days: list, names: dict):
    """送件資料夾裡、交易日晚於帳本最後一天的 D-Plan（還沒結算）; 沒有 → None"""
    if not PENDING.exists():
        return None
    p = json.load(open(PENDING, encoding="utf-8-sig"))
    if days and p["trade_date"] <= days[-1]["trade_date"]:
        return None
    rdir = RV / p["run_dir"]
    st = json.load(open(rdir / "state.json", encoding="utf-8"))
    res = json.load(open(rdir / "result.json", encoding="utf-8"))
    first = not any(q > 0 for q in st["shares"].values())
    return plan_view(str(rdir / p["dplan_file"]), str(rdir / "result.json"), names) | dict(
        trade_date=p["trade_date"], asof=res["asof"], mode="首日模式（賽前演練：從 10 億現金建倉，與上方累加帳本無關）" if first else "接續官方資料包的持股",
        before=dict(cash=st["cash"], nav=st.get("nav_tradable") or st["cash"], holdings={c: int(q) for c, q in st["shares"].items() if q > 0}),
        after=None, staged=dict(file=str(Path(r"D:\esun-agent-fund\送件") / p["dplan_file"]).replace("\\", "/"), sha256=p["dplan_sha256"][:12], at=p["staged_at"]))


def main() -> None:
    if not LEDGER.exists():
        sys.exit(f"找不到 {LEDGER}：先跑 shadow_run.py")
    ledger = json.load(open(LEDGER, encoding="utf-8"))
    names = {r["ticker"]: r["name"] for r in csv.DictReader(open(NAMES, encoding="utf-8-sig"))}
    days = load_days(ledger, names)
    data = dict(team=ledger["team_id"], start_cash=ledger["start_cash"], days=days, pending=load_pending(days, names),
                built=dt.datetime.now().strftime("%Y-%m-%d %H:%M"), source="賽前模擬帳本（shadow_run.py；非官方資料包）")
    html = TEMPLATE.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    for p in (OUT, REPO_COPY):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html, encoding="utf-8", newline="\n")
        print("寫入", p)
    print(f"帳本 {len(days)} 天，最新 {days[-1]['trade_date']}；待送出 {data['pending']['trade_date'] if data['pending'] else '無'}")


TEMPLATE = r"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TEAM_11586 儀表板</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1c2430;--muted:#5d6b7c;--line:#e3e7ec;--accent:#2457c5;--up:#c2362f;--down:#1f8a4c;--warn:#b26a00;--chip:#eef2f7;--bar:#cfdcf5}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b2129;--ink:#e6ebf1;--muted:#9aa7b6;--line:#2c3540;--accent:#7aa2ff;--up:#ff7b72;--down:#4cc38a;--warn:#f0b35a;--chip:#25303b;--bar:#2c4677}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Noto Sans TC","Microsoft JhengHei","PingFang TC",system-ui,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:20px 16px 48px}
header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 16px;margin-bottom:16px}
h1{font-size:22px;margin:0}
h2{font-size:17px;margin:0 0 12px}
.badge{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--chip);color:var(--warn);border:1px solid var(--line)}
.meta{color:var(--muted);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}
.kpi .label{color:var(--muted);font-size:13px}
.kpi .value{font-size:24px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:2px}
.kpi .sub{color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.up{color:var(--up)} .down{color:var(--down)}
section{margin-bottom:16px}
.two{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;margin-bottom:16px}
.two section{margin-bottom:0}
@media (min-width:980px){.two{grid-template-columns:minmax(0,5fr) minmax(0,7fr)}}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:13px;position:sticky;top:0;background:var(--card)}
td.l,th.l{text-align:left}
td,th{white-space:nowrap}
.scroll{overflow:auto;max-height:560px}
.wbar{display:flex;align-items:center;justify-content:flex-end;gap:8px}
.wbar i{display:block;width:60px;height:8px;background:var(--chip);border-radius:4px;overflow:hidden}
.wbar i span{display:block;height:100%;background:var(--accent);opacity:.55}
.wbar b{font-weight:400;min-width:52px}
.daily{margin-top:12px}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.tabs button{font:inherit;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}
.tabs button[aria-selected="true"]{background:var(--accent);border-color:var(--accent);color:#fff}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--chip)}
.chip.ok::before{content:"✓ ";color:var(--down)} .chip.bad::before{content:"✗ ";color:var(--up)}
.side{font-size:12px;padding:1px 6px;border-radius:4px;border:1px solid currentColor}
.rbtn{font:inherit;font-size:13px;color:var(--accent);background:none;border:0;padding:0;cursor:pointer}
.rbtn::before{content:"▸ "} .rbtn[aria-expanded="true"]::before{content:"▾ "}
tr.rsn td{color:var(--muted);font-size:13px;background:var(--chip);white-space:normal;text-align:left}
.kv{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:4px 14px;font-size:14px;margin-bottom:12px}
.kv dt{color:var(--muted)} .kv dd{margin:0;overflow-wrap:anywhere}
.meta{overflow-wrap:anywhere}
.note{color:var(--muted);font-size:13px;margin:8px 0 0}
svg text{fill:var(--muted);font-size:11px}
a{color:var(--accent)}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1 id="title"></h1>
  <span class="badge" id="badge"></span>
  <span class="meta" id="meta"></span>
</header>
<div class="grid" id="kpis"></div>
<div class="two">
  <section class="card"><h2>淨值走勢</h2><div id="chart"></div><p class="note" id="chartnote"></p><div class="scroll daily"><table id="daily"></table></div></section>
  <section class="card"><h2 id="htitle">目前持股</h2><div class="scroll"><table id="hold"></table></div></section>
</div>
<section class="card">
  <h2>每日 D-Plan</h2>
  <div class="tabs" role="tablist" id="tabs"></div>
  <div id="plan"></div>
</section>
</div>
<script>
const DATA = /*__DATA__*/null;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const int = x => Math.round(x).toLocaleString("zh-TW");
const yi = x => (x / 1e8).toFixed(4) + " 億";
const pct = (x, d = 2) => (x >= 0 ? "+" : "") + (x * 100).toFixed(d) + "%";
const cls = x => x > 0 ? "up" : x < 0 ? "down" : "";
const POSTURE = {increase: "增加曝險", hold: "維持", reduce: "降低曝險"};

const days = DATA.days, last = days[days.length - 1];
const nav = last.after.nav, cum = nav / DATA.start_cash - 1, day = nav / last.before.nav - 1;
const tx = last.taiex / last.taiex_prev - 1;

$("title").textContent = `${DATA.team} 主動 ETF 儀表板`;
$("badge").textContent = DATA.source;
$("meta").textContent = `資料到 ${last.trade_date} 收盤 · 程式版本 ${last.code_version} · 產生於 ${DATA.built}`;

const kpi = (label, value, sub, c = "") => `<div class="card kpi"><div class="label">${label}</div><div class="value ${c}">${value}</div><div class="sub">${sub}</div></div>`;
$("kpis").innerHTML = [
  kpi("淨值（收盤）", yi(nav), int(nav) + " 元"),
  kpi("累計報酬", pct(cum), `起始 ${yi(DATA.start_cash)}`, cls(cum)),
  kpi(`當日報酬 ${last.trade_date.slice(5)}`, pct(day), `加權指數 ${pct(tx)}（收盤→收盤）`, cls(day)),
  kpi("現金", yi(last.after.cash), `占淨值 ${pct(last.after.cash_ratio, 1).replace("+", "")}`),
  kpi("持股檔數", Object.keys(last.after.holdings).length + " 檔", "規則 20–30 檔"),
  kpi("警告次數", last.after.warns, last.after.valid ? "最近一天委託有效" : "最近一天委託無效：" + esc(last.after.reasons), last.after.warns ? "up" : ""),
].join("");

// 淨值走勢：起點 = 第一天決策資料日的 10 億；加權指數換算成同起點
(function chart() {
  const pts = [{d: days[0].asof, v: DATA.start_cash, t: DATA.start_cash}];
  const base = days[0].taiex_prev;
  days.forEach(x => pts.push({d: x.trade_date, v: x.after.nav, t: DATA.start_cash * x.taiex / base}));
  const W = 520, H = 230, L = 64, R = 16, T = 14, B = 30;
  const vs = pts.flatMap(p => [p.v, p.t]), lo = Math.min(...vs), hi = Math.max(...vs), pad = (hi - lo) * 0.15 || 1e6;
  const y = v => T + (H - T - B) * (1 - (v - (lo - pad)) / (hi - lo + 2 * pad));
  const x = i => L + (W - L - R) * (pts.length === 1 ? 0.5 : i / (pts.length - 1));
  const line = k => pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[k]).toFixed(1)}`).join(" ");
  const ticks = [lo - pad / 2, (lo + hi) / 2, hi + pad / 2];
  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="淨值走勢與加權指數（同起點換算）">`;
  ticks.forEach(v => s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${(v / 1e8).toFixed(3)}億</text>`);
  pts.forEach((p, i) => s += `<text x="${x(i)}" y="${H - 10}" text-anchor="middle">${p.d.slice(5)}</text>`);
  s += `<path d="${line("t")}" fill="none" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="4 4"/>`;
  s += `<path d="${line("v")}" fill="none" stroke="var(--accent)" stroke-width="2.5"/>`;
  pts.forEach((p, i) => s += `<circle cx="${x(i)}" cy="${y(p.v)}" r="3.5" fill="var(--accent)"><title>${p.d} 淨值 ${int(p.v)} 元</title></circle>`);
  $("chart").innerHTML = s + "</svg>";
  $("chartnote").textContent = "實線：我們的淨值（以當天成交均價成交、收盤估值）；虛線：加權指數換算成同一個 10 億起點。起點是第一天的決策資料日。";
  $("daily").innerHTML = `<thead><tr><th class="l" scope="col">交易日</th><th scope="col">收盤淨值</th><th scope="col">當日</th><th scope="col">累計</th><th scope="col">加權指數</th><th scope="col">委託</th></tr></thead><tbody>` +
    days.slice().reverse().map(x => { const r = x.after.nav / x.before.nav - 1, c = x.after.nav / DATA.start_cash - 1, t = x.taiex / x.taiex_prev - 1;
      return `<tr><td class="l">${x.trade_date}</td><td>${yi(x.after.nav)}</td><td class="${cls(r)}">${pct(r)}</td><td class="${cls(c)}">${pct(c)}</td><td class="${cls(t)}">${pct(t)}</td><td>${x.orders.length} 筆</td></tr>`; }).join("") + "</tbody>";
})();

// 目前持股
(function holdings() {
  const h = last.after.holdings;
  const rows = Object.keys(h).map(c => {
    const px = last.close[c], pv = last.prev_close[c], v = h[c] * px;
    return {c, n: (last.orders.find(o => o.ticker === c) || last.no_trade.find(o => o.ticker === c) || {}).name || "", q: h[c], px, chg: pv ? px / pv - 1 : null, v, w: v / nav};
  }).sort((a, b) => b.w - a.w);
  const maxw = Math.max(...rows.map(r => r.w), 0.0001);
  $("htitle").textContent = `目前持股（${last.trade_date} 收盤後，${rows.length} 檔）`;
  $("hold").innerHTML = `<thead><tr><th class="l" scope="col">代號</th><th class="l" scope="col">名稱</th><th scope="col">股數</th><th scope="col">收盤</th><th scope="col">當日漲跌</th><th scope="col">市值</th><th scope="col">權重</th></tr></thead><tbody>` +
    rows.map(r => `<tr><td class="l">${r.c}</td><td class="l">${esc(r.n)}</td><td>${int(r.q)}</td><td>${r.px}</td><td class="${cls(r.chg)}">${r.chg === null ? "—" : pct(r.chg)}</td><td>${int(r.v)}</td>` +
      `<td><div class="wbar"><i><span style="width:${(r.w / maxw * 100).toFixed(1)}%"></span></i><b>${(r.w * 100).toFixed(2)}%</b></div></td></tr>`).join("") +
    `<tr><td class="l" colspan="5">現金</td><td>${int(last.after.cash)}</td><td>${(last.after.cash_ratio * 100).toFixed(2)}%</td></tr></tbody>`;
})();

// 每日 D-Plan
const all = DATA.pending ? days.concat([DATA.pending]) : days;
function plan(i) {
  const d = all[i];
  document.querySelectorAll("#tabs button").forEach((b, k) => b.setAttribute("aria-selected", String(k === i)));
  const settle = d.after
    ? `${d.orders.length - (d.after.unfilled || 0)}/${d.orders.length} 筆成交 · 交易成本 ${int(d.after.cost)} 元 · 換手率 ${(d.after.turnover * 100).toFixed(1)}% · 收盤淨值 ${int(d.after.nav)} 元（${pct(d.after.nav / d.before.nav - 1)}）`
    : `<b>尚未結算（待送出）</b> · 送件檔 ${esc(d.staged.file.split("/").pop())}（sha256 ${esc(d.staged.sha256)}…，${esc(d.staged.at)} 放入）`;
  const ord = d.orders.map((o, k) => `<tr><td class="l">${o.ticker}</td><td class="l">${esc(o.name)}</td><td class="l"><span class="side ${o.side === "BUY" ? "up" : "down"}">${o.side === "BUY" ? "買" : "賣"}</span> ${esc(o.action)}</td>` +
    `<td>${int(o.shares)}</td><td>${(o.target_weight * 100).toFixed(2)}%</td><td class="l"><button class="rbtn" type="button" aria-expanded="false" aria-controls="rsn${k}">理由</button></td></tr>` +
    `<tr class="rsn" id="rsn${k}" hidden><td colspan="6">${esc(o.reason)}${o.counter ? `<br><b>反方：</b>${esc(o.counter)}` : ""}</td></tr>`).join("");
  const nt = d.no_trade.length ? `<p class="note">不交易（續抱）：${d.no_trade.map(n => `${n.ticker} ${esc(n.name)}`).join("、")}</p>` : "";
  $("plan").innerHTML = `
    <dl class="kv">
      <dt>交易日</dt><dd>${d.trade_date}（用 ${d.asof} 收盤後資料）· ${esc(d.mode)}</dd>
      <dt>狀態</dt><dd>${esc(d.status)}${d.notes.length ? "：" + esc(d.notes.join("；")) : ""}</dd>
      <dt>decision_id</dt><dd>${esc(d.decision_id)}</dd>
      <dt>曝險意圖</dt><dd>${POSTURE[d.posture] || esc(d.posture)}，預估委託後現金 ${(d.cash_range[0] * 100).toFixed(2)}%–${(d.cash_range[1] * 100).toFixed(2)}%</dd>
      <dt>當天結算</dt><dd>${settle}</dd>
      <dt>判斷文字</dt><dd>${esc(d.ai)} · ${esc(d.model)} · 程式版本 ${esc(d.code_version)}</dd>
      <dt>市場看法</dt><dd>${esc(d.logic)}${d.counter ? `<br><span class="meta">反方：${esc(d.counter)}</span>` : ""}</dd>
      <dt>D-Plan 檔</dt><dd><a href="file:///${encodeURI(d.dplan)}">${esc(d.dplan.split("/").pop())}</a>（引用 ${d.n_sources} 個資料來源）</dd>
    </dl>
    <div class="chips" aria-label="自檢">${d.self_check.map(c => `<span class="chip ${c.ok ? "ok" : "bad"}" title="${esc(c.detail)}">${esc(c.check)}</span>`).join("")}</div>
    <div class="scroll" style="margin-top:12px"><table><thead><tr><th class="l" scope="col">代號</th><th class="l" scope="col">名稱</th><th class="l" scope="col">動作</th><th scope="col">股數</th><th scope="col">目標權重</th><th class="l" scope="col">依據</th></tr></thead><tbody>${ord || '<tr><td class="l" colspan="6">今天沒有委託</td></tr>'}</tbody></table></div>${nt}`;
}
$("plan").addEventListener("click", e => {
  const b = e.target.closest(".rbtn"); if (!b) return;
  const open = b.getAttribute("aria-expanded") !== "true";
  b.setAttribute("aria-expanded", String(open)); document.getElementById(b.getAttribute("aria-controls")).hidden = !open;
});
$("tabs").innerHTML = all.map((d, i) => `<button role="tab" type="button" onclick="plan(${i})">${d.trade_date}（${d.orders.length} 筆${d.after ? "" : "，待送出"}）</button>`).join("");
plan(all.length - 1);
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
