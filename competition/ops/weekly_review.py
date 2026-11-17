r"""
每週複盤（使用者 2026-11-05 要求）：每週六 09:30 由工作排程「玉山週報」執行，盤點剛結束那一週（週一～週五）。
  python tools/weekly_review.py                    最近一個已過去的週五那一週
  python tools/weekly_review.py --week 2026-10-30  指定週（任一天都可，取它所在的週一～週五）
只讀：官方淨值與排名（儀表板資料 public_dash\*.json）、每日資料包、已送出的 D-Plan 與 result.json、盤後行情快取、事件層研究紀錄、
送件紀錄。不呼叫任何 AI、不連網、不改 remediation_v1 的任何檔案。
輸出：D:\esun-agent-fund\reviews\週報_<週五>.md；排名快照 reviews\rank_history.jsonl；桌面「送件紀錄.txt」加一行 [週報]。
報告含每筆委託與持股，比賽期間只留在本機。
"""
from __future__ import annotations
import argparse, datetime as dt, glob, json, os, re, sys
import pandas as pd

ROOT = r"D:\esun-agent-fund"
RV = os.path.join(ROOT, "examination", "remediation_v1")
DASH = os.path.join(ROOT, "public_dash")
OUT = os.path.join(ROOT, "reviews")
BOOK = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop", "送件紀錄.txt")
HOLIDAYS = os.path.join(ROOT, "examination", "audit_inlcude_bloombreg_2ndo", "evidence", "twse_holidaySchedule_115.json")
CONTEST_START, INITIAL_NAV = "2026-10-27", 1_000_000_000.0
FEE, TAX = 0.001425, 0.003                       # 買賣手續費各 0.1425%，賣出證交稅 0.3%（rules.yaml）
CAP_2330, CAP_OTHER = 0.25, 0.10

sys.path.insert(0, RV)
from src.live import feeds as F                  # noqa: E402  只用它的解析器讀行情快取


def jload(p, default=None):
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def trading_days(start: str, end: str) -> list[str]:
    """與 src/live/daily.py trading_days 同口徑：證交所年度休市表＋configs/calendar_closures.json"""
    cal = jload(HOLIDAYS)
    hol = {r[0] for r in cal["data"] if "開始交易" not in r[1] and "最後交易" not in r[1]}
    hol |= set(jload(os.path.join(RV, "configs", "calendar_closures.json"), {}).get("closed", []))
    return [d.strftime("%Y-%m-%d") for d in pd.bdate_range(start, end) if d.strftime("%Y-%m-%d") not in hol]


def submissions() -> dict[str, dict]:
    """每個交易日最後一次（平台確認的）送出"""
    last = {}
    with open(os.path.join(RV, "runs", "submissions.jsonl"), encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                last[r["trade_date"]] = r
    return last


def run_dir(sub: dict) -> str:
    return os.path.join(RV, "runs", sub["trade_date"], sub["decision_id"].split("-")[-1])


def quotes(day: str) -> pd.DataFrame | None:
    """當天上市＋上櫃收盤價與成交均價（盤後行情快取）"""
    parts = []
    for k in ("twse_quotes", "tpex_quotes"):
        p = os.path.join(RV, "data_live", "raw", k, f"{day}.raw")
        if os.path.exists(p):
            with open(p, "rb") as f:
                parts.append(F.PARSERS[k](f.read())[["close", "vwap"]])
    if not parts:
        return None
    q = pd.concat(parts)
    return q[~q.index.duplicated()]


def datapack_asof(day: str) -> dict | None:
    """as_of_date == day 的資料包（＝下一個交易日的資料包，含 day 收盤後的官方持股）"""
    for p in sorted(glob.glob(os.path.join(RV, "inbox", "DataPack_*.json"))):
        j = jload(p)
        if j and j.get("as_of_date") == day:
            return j
    return None


def names() -> dict[str, str]:
    m = {}
    for f in ("orders.json", "holdings.json"):
        for r in jload(os.path.join(DASH, f), []):
            m[str(r["ticker"])] = r.get("name", "")
    return m


def pct(x, d=2):
    return "—" if x is None else f"{x * 100:+.{d}f}%"


def money(x):
    return "—" if x is None else f"{x:,.0f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", help="週內任一天 YYYY-MM-DD；預設最近一個已過去的週五")
    ap.add_argument("--no-log", action="store_true", help="不寫送件紀錄（測試用）")
    a = ap.parse_args()
    now = dt.datetime.now()
    if a.week:
        ref = dt.date.fromisoformat(a.week)
        mon = ref - dt.timedelta(days=ref.weekday())
    else:
        mon = now.date() - dt.timedelta(days=(now.weekday() - 4) % 7 + 4)    # 最近一個 ≤ 今天的週五往回 4 天
        if now.weekday() == 4:                                               # 週五當天跑：盤點上一週
            mon -= dt.timedelta(days=7)
    fri = mon + dt.timedelta(days=4)
    closed_until = str(now.date()) if now.hour >= 19 else str(now.date() - dt.timedelta(days=1))    # 結算 19:00 前完成
    week_days = [d for d in trading_days(str(mon), str(fri)) if CONTEST_START <= d <= closed_until]
    if not week_days:
        print(f"{mon}～{fri} 沒有比賽交易日"); return 0
    all_days = trading_days(CONTEST_START, week_days[-1])
    subs, nm = submissions(), names()
    navs = {r["date"]: r for r in jload(os.path.join(DASH, "nav.json"), [])}
    status = (jload(os.path.join(DASH, "status.json"), [{}]) or [{}])[0]
    findings = []                                      # 要人看的事，放報告最上面

    # ---------- 逐日重建持股、計算每檔損益與手續費 ----------
    hold, prev_close = {}, {}
    per_stock, daily = {}, []
    for day in all_days:
        sub = subs.get(day)
        orders = []
        if sub:
            dp_file = os.path.join(run_dir(sub), f"D-Plan_TEAM_11586_{day}.json")
            orders = (jload(dp_file, {}) or {}).get("orders", [])
        nxt = datapack_asof(day)
        voided = bool(nxt and nxt.get("prev_day_orders", {}).get("outcome") not in (None, "executed"))
        q = quotes(day)
        # 當天收盤價：資料包（官方）優先，其次盤後行情快取，都沒有才沿用前一天
        official = {h["code"]: float(h["close_price"]) for h in (nxt or {}).get("holdings", [])}
        close = {}
        for c in set(hold) | {str(o["ticker"]) for o in orders} | set(official):
            if c in official:
                close[c] = official[c]
            elif q is not None and c in q.index and pd.notna(q.at[c, "close"]):
                close[c] = float(q.at[c, "close"])
            elif c in prev_close:
                close[c] = prev_close[c]
        pnl, fee, traded = {}, 0.0, 0.0
        new = dict(hold)
        if not voided:
            for o in orders:
                c, sh = str(o["ticker"]), int(o["shares"])
                px = float(q.at[c, "vwap"]) if q is not None and c in q.index and pd.notna(q.at[c, "vwap"]) else close.get(c)
                val = sh * px
                traded += val
                if o["side"] == "BUY":
                    new[c] = new.get(c, 0) + sh; pnl[c] = pnl.get(c, 0) - val; fee += val * FEE
                else:
                    new[c] = new.get(c, 0) - sh; pnl[c] = pnl.get(c, 0) + val; fee += val * (FEE + TAX)
        for c in set(new) | set(hold):
            pnl[c] = pnl.get(c, 0) + new.get(c, 0) * close.get(c, 0) - hold.get(c, 0) * prev_close.get(c, close.get(c, 0))
        new = {c: s for c, s in new.items() if s}
        mismatch = []
        if nxt:                                            # 官方持股為準
            off = {h["code"]: int(h["shares"]) + int(h.get("receivable_shares") or 0) for h in nxt.get("holdings", [])}
            mismatch = sorted(c for c in set(off) | set(new) if off.get(c, 0) != new.get(c, 0))
            new = off
        hold, prev_close = new, close
        if day in week_days:
            for c, v in pnl.items():
                per_stock[c] = per_stock.get(c, 0) + v
            daily.append(dict(day=day, pnl=sum(pnl.values()), fee=fee, traded=traded, n_orders=len(orders),
                              voided=voided, mismatch=mismatch, official_holdings=bool(nxt), sub=sub))

    # ---------- ① 成績 ----------
    prev_day = all_days[all_days.index(week_days[0]) - 1] if all_days.index(week_days[0]) > 0 else None
    nav0 = navs[prev_day]["nav"] if prev_day in navs else INITIAL_NAV
    tx0 = navs[prev_day]["taiex_cum"] if prev_day in navs else 0.0
    have = [d for d in week_days if d in navs]
    missing_nav = [d for d in week_days if d not in navs]
    if missing_nav:
        findings.append(f"官方淨值還沒有 {', '.join(missing_nav)}（儀表板每天 09:05 抓官方數字）；成績只算到 {have[-1] if have else '—'}，晚點重跑本腳本即可補上。")
    nav1 = navs[have[-1]]["nav"] if have else None
    wk_ret = nav1 / nav0 - 1 if nav1 else None
    tx_ret = (1 + navs[have[-1]]["taiex_cum"]) / (1 + tx0) - 1 if have else None
    cum = navs[have[-1]]["cum_ret"] if have else None
    tx_cum = navs[have[-1]]["taiex_cum"] if have else None

    os.makedirs(OUT, exist_ok=True)
    rh_path = os.path.join(OUT, "rank_history.jsonl")
    hist = []
    if os.path.exists(rh_path):
        with open(rh_path, encoding="utf-8") as f:
            hist = [json.loads(x) for x in f if x.strip()]
    snap = {k: status.get(k) for k in ("official_date", "rank", "rank_total", "group_rank", "group_total", "cum_ret")}
    if snap.get("official_date") and all(h.get("official_date") != snap["official_date"] for h in hist):
        with open(rh_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snap, ensure_ascii=False) + "\n")
        hist.append(snap)
    before = [h for h in hist if h.get("official_date", "") < str(mon)]
    prev_rank = before[-1] if before else None

    # ---------- ② 成本 ----------
    fees = sum(d["fee"] for d in daily)
    traded = sum(d["traded"] for d in daily)
    avg_nav = sum(navs[d]["nav"] for d in have) / len(have) if have else nav0

    # ---------- ③ 持股 ----------
    tot_pnl = sum(d["pnl"] for d in daily)
    contrib = sorted(((c, v) for c, v in per_stock.items() if abs(v) > 0.5), key=lambda x: x[1])
    last_dp = None
    for d in reversed(week_days):
        last_dp = datapack_asof(d)
        if last_dp:
            break
    w = {}
    if last_dp:
        w = {h["code"]: float(h["tradable_weight"]) for h in last_dp.get("holdings", [])}
    w2330 = w.get("2330")
    max_other = max(((c, x) for c, x in w.items() if c != "2330"), key=lambda t: t[1], default=(None, None))
    if w2330 is not None and w2330 > CAP_2330 - 0.02:
        findings.append(f"台積電權重 {w2330:.1%}，離 25% 上限不到 2 個百分點（超過會記違規；引擎會自動減碼，留意有沒有發生）。")
    if max_other[1] is not None and max_other[1] > CAP_OTHER - 0.01:
        findings.append(f"{max_other[0]} {nm.get(max_other[0], '')} 權重 {max_other[1]:.1%}，接近單檔 10% 上限。")
    mism = [(d["day"], d["mismatch"]) for d in daily if d["mismatch"]]
    for day, cs in mism:
        findings.append(f"{day} 收盤後的官方持股與「前一天持股＋送出的委託」對不上：{', '.join(cs)}（可能是委託沒成交，查資料包 prev_day_orders）。")
    resid = None
    if have and len(have) == len(week_days):
        resid = (nav1 - nav0) - (tot_pnl - fees)

    # ---------- ④ 事件層 ----------
    ev_rows, ev_cost = [], 0.0
    for d in week_days:
        res = jload(os.path.join(run_dir(subs[d]), "result.json"), {}) if d in subs else {}
        eo = res.get("event_overlay") or {}
        cost = 0.0
        for m in glob.glob(os.path.join(RV, "data_live", "events", "research", d, "*", "meta.json")):
            cost += float(((jload(m, {}) or {}).get("budget") or {}).get("est_cost_usd") or 0)
        ev_cost += cost
        acc = eo.get("accepted") or {}
        ev_rows.append(dict(day=d, status=res.get("status"), notes=res.get("notes") or [], ev_status=eo.get("status"),
                            A=len(acc.get("A") or []), B=len(acc.get("B") or []), LIFT=len(acc.get("LIFT") or []),
                            rej=eo.get("n_rejected"), failed=eo.get("research_failed"), variant=eo.get("submittable_variant"),
                            active=len(eo.get("active") or []), cost=cost))

    # ---------- ⑤ 系統與資格 ----------
    missed = [d for d in week_days if d not in subs]
    for d in missed:
        findings.insert(0, f"**{d} 沒有送出紀錄**：累計 3 次未繳交會喪失晉級資格，請立刻到平台確認。")
    all_missed = [d for d in all_days if d not in subs]
    late = []
    for d in week_days:
        if d in subs:
            t = dt.datetime.fromisoformat(subs[d]["submitted_at"]).replace(tzinfo=None)
            if t.hour >= 23 or t.date().isoformat() == d:
                late.append((d, t.strftime("%m-%d %H:%M")))
    comp = (last_dp or {}).get("compliance") or {}
    if comp.get("violations") or comp.get("notices") or comp.get("incidents"):
        findings.insert(0, f"平台合規紀錄：違規 {comp.get('violations')}、警告 {comp.get('notices')}、事件 {comp.get('incidents')}。")
    acct = (last_dp or {}).get("account") or {}
    if acct.get("holdings_count") is not None and not 20 <= acct["holdings_count"] <= 30:
        findings.insert(0, f"持股 {acct['holdings_count']} 檔，不在 20–30 檔範圍。")
    if acct.get("cash_ratio_tradable") is not None and acct["cash_ratio_tradable"] >= 0.25:
        findings.insert(0, f"現金比例 {acct['cash_ratio_tradable']:.1%}，達 25% 上限。")
    log_lines = []
    if os.path.exists(BOOK):
        lo, hi = str(mon - dt.timedelta(days=2)), str(fri)
        with open(BOOK, encoding="utf-8-sig") as f:
            for line in f:
                m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) \[([^\]]+)\] (.*)", line.strip())
                if m and lo <= m.group(1) <= hi and ("需要處理" in m.group(4) or "停止" in m.group(4)) and m.group(3) != "週報":
                    log_lines.append((f"{m.group(1)} {m.group(2)}", m.group(3), m.group(4)))
    degraded = [r for r in ev_rows if r["status"] == "DEGRADED"]
    known = re.compile(r"tpex_exright:FeedMissing|AS 使用 .* 的 ETF 持股快照")
    for r in degraded:
        other = [n for n in r["notes"] if not known.search(n)]
        if other:
            findings.append(f"{r['day']} DEGRADED，原因不在已知無害清單：{'；'.join(other)}")

    # ---------- 報告 ----------
    L = ["## ① 成績（官方）", "",
          "| | 本週 | 累計 |", "|---|---|---|",
          f"| 我們 | {pct(wk_ret)} | {pct(cum)} |",
          f"| 加權指數 | {pct(tx_ret)} | {pct(tx_cum)} |",
          f"| 差距（百分點） | {('—' if wk_ret is None else f'{(wk_ret - tx_ret) * 100:+.2f}')} | {('—' if cum is None else f'{(cum - tx_cum) * 100:+.2f}')} |",
          "", f"- 淨值 {money(nav0)} → {money(nav1)}（{have[-1] if have else '—'}）。"]
    if snap.get("rank"):
        label = "排名" if snap["official_date"] <= str(fri) else "目前排名（產生報告時，不是這週末的）"
        line = f"- {label} {snap['rank']}／{snap['rank_total']}（學生組 {snap.get('group_rank')}／{snap.get('group_total')}，{snap['official_date']}）"
        if prev_rank:
            line += f"；上週末 {prev_rank['rank']}／{prev_rank['rank_total']}（{prev_rank['official_date']}）"
        L.append(line + "。總隊數會因別隊失去晉級資格而變動（10/28 起排行榜只列有資格的隊伍），名次變化不等於表現變化。")
    L += ["- 讀法：一週的雜訊遠大於策略的預期優勢（回測每季 +0.71 個百分點、單季標準差約 5.9%），本週輸贏不能拿來判斷策略好壞，也不據此改策略。", ""]
    L += ["## ② 交易與成本（估計）", "",
          "| 交易日 | 狀態 | 委託 | 成交金額 | 估計費用 |", "|---|---|---|---|---|"]
    for d, r in zip(daily, ev_rows):
        L.append(f"| {d['day']} | {r['status'] or '—'} | {d['n_orders']}{'（作廢）' if d['voided'] else ''} | {money(d['traded'])} | {money(d['fee'])} |")
    L += ["", f"- 本週估計費用 {money(fees)}，約淨值的 {fees / avg_nav:.3%}；換手 {traded / avg_nav:.2f} 倍淨值。"
          f" 回測預期：每季（24 天）換手約 1.35 倍，其中約 0.92 是第一天建倉，成本約淨值 0.25%。",
          "- 費用用成交均價 × 0.1425%（賣出加 0.3% 證交稅）估算，平台實際取整可能差幾元。", ""]
    L += ["## ③ 持股貢獻（本週，含交易）", ""]
    if contrib:
        top = contrib[::-1][:5]
        bot = [x for x in contrib[:5] if x[1] < 0]
        L += ["| 賺最多 | 損益 | | 虧最多 | 損益 |", "|---|---|---|---|---|"]
        for i in range(max(len(top), len(bot))):
            t = top[i] if i < len(top) else ("", None)
            b = bot[i] if i < len(bot) else ("", None)
            L.append(f"| {t[0]} {nm.get(t[0], '')} | {money(t[1]) if t[1] is not None else ''} | | {b[0]} {nm.get(b[0], '')} | {money(b[1]) if b[1] is not None else ''} |")
        s2330 = per_stock.get("2330", 0.0)
        L += ["", f"- 全部持股合計 {money(tot_pnl)}；台積電 {money(s2330)}，占 {s2330 / tot_pnl:.0%}。" if tot_pnl else ""]
    if w:
        L.append(f"- 期末權重：台積電 {w2330:.1%}（上限 25%）；其他最大 {max_other[0]} {nm.get(max_other[0], '')} {max_other[1]:.1%}（上限 10%）；"
                 f"持股 {acct.get('holdings_count')} 檔、現金 {acct.get('cash_ratio_tradable', 0):.1%}（來源：{last_dp.get('as_of_date')} 收盤後的資料包）。")
    if resid is not None:
        L.append(f"- 對帳：淨值變動 {money(nav1 - nav0)}，持股損益 − 估計費用 = {money(tot_pnl - fees)}，差 {money(resid)}"
                 "（股利入帳、費用取整與價格口徑；差額大於淨值 0.05% 才需要查）。")
        if abs(resid) > 0.0005 * nav0:
            findings.append(f"淨值對帳差 {money(resid)}，超過淨值 0.05%，要查是不是有除息、委託沒成交或價格口徑不同。")
    L.append("")
    L += ["## ④ AI 事件層", "",
          "| 交易日 | 送出方案 | 暫緩 A | 減碼 B | 解除 | 驗證器拒絕 | 研究失敗 | 生效中限制 | 研究費用 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in ev_rows:
        L.append(f"| {r['day']} | {r['variant'] or '—'} | {r['A']} | {r['B']} | {r['LIFT']} | {r['rej'] if r['rej'] is not None else '—'} | "
                 f"{'是' if r['failed'] else '否'} | {r['active']} | US${r['cost']:.2f} |")
    acts = sum(r["A"] + r["B"] for r in ev_rows)
    L += ["", f"- 本週動作 {acts} 次，研究費用約 US${ev_cost:.2f}。動作之後那檔怎麼走，要累積幾週才看得出這層值不值得。", ""]
    L += ["## ⑤ 系統與資格", "",
          f"- 送件：本週 {len(week_days) - len(missed)}／{len(week_days)} 天有平台確認收件；比賽以來未繳交 {len(all_missed)} 次（3 次喪失晉級資格）。",
          f"- 晚送（23:00 後或當天早上才送）：{'、'.join(f'{d}（{t}）' for d, t in late) if late else '無'}。",
          f"- DEGRADED：{'、'.join(r['day'] for r in degraded) if degraded else '無'}。"]
    for r in degraded:
        L.append(f"  - {r['day']}：{'；'.join(r['notes']) or '（無備註）'}")
    L.append(f"- 平台合規（{(last_dp or {}).get('as_of_date', '—')}）：違規 {comp.get('violations', '—')}、警告 {comp.get('notices', '—')}。")
    dash = [x for x in log_lines if x[1] == "儀表板"]
    other = [x for x in log_lines if x[1] != "儀表板"]
    L.append(f"- 送件紀錄裡的「需要處理」：送件類 {len(other)} 則" + ("。" if not other else "："))
    for t, tag, msg in other:
        L.append(f"  - {t} [{tag}] {msg[:160]}")
    L.append(f"- 網頁儀表板沒更新 {len(dash)} 次（不影響送件；最後一次 {dash[-1][0]}）。" if dash else "- 網頁儀表板：沒有失敗。")
    L.append("")
    head = [f"# 週報 {mon:%m/%d}–{fri:%m/%d}（交易日 {len(week_days)} 天）", "",
            f"> 產生於 {now:%Y-%m-%d %H:%M}，`tools/weekly_review.py`。只讀本機資料；含委託與持股明細，比賽期間不外流。", "",
            "## 要看的事", ""] + ([f"- {x}" for x in findings] or ["- 沒有。送件、資格、權重上限都正常。"]) + [""]
    text = "\n".join(head + L)

    path = os.path.join(OUT, f"週報_{fri}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    summary = (f"{mon:%m/%d}–{fri:%m/%d} 本週 {pct(wk_ret)}（指數 {pct(tx_ret)}），送件 {len(week_days) - len(missed)}／{len(week_days)}，"
               f"費用約 {money(fees)}，事件層 {acts} 次；要看的事 {len(findings)} 項（{path}）")
    if not a.no_log:
        with open(BOOK, "a", encoding="utf-8") as f:
            f.write(f"{now:%Y-%m-%d %H:%M} [週報] {summary}\n")
    print(summary)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:                       # 排程無人看著：失敗也要在送件紀錄留一行
        with open(BOOK, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} [週報] 需要處理：週報產生失敗：{type(e).__name__}: {e}\n")
        raise
