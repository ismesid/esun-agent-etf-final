"""網頁儀表板的資料（Claude 網頁上的 Dashboard Artifact 讀這些 JSON）。

    python -X utf8 TZZ\\系統建置\\public_dashboard.py      # 寫 D:\\esun-agent-fund\\public_dash\\*.json

使用者 2026-10-26 決定：
- 只放正式送件（10/27 起），賽前演練與模擬帳本不放。
- 送出就放（不等 08:55）。所以這個頁面只能私人、只分享給隊友：公開的話別隊在截止前就看得到我們的下單。
- 淨值、持股、排名用平台官方數據（fetch_official.py 存的 D:\\esun-agent-fund\\official\\latest.json）；加權指數取模擬帳本記錄的官方收盤。
- 理由文字仍拿掉因子 z 值與殖利率數值（TEJ 授權資料衍生）。
官方 API 有資料後的欄位名稱 10/27 晚才能實測，所以讀官方數據時用幾個常見欄位名容錯；讀不到就留空，不猜。
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

TZ = dt.timezone(dt.timedelta(hours=8))
ROOT = Path(r"D:\esun-agent-fund")
RV = ROOT / "examination" / "remediation_v1"
LEDGER = ROOT / "shadow" / "ledger.json"
OFFICIAL = ROOT / "official" / "latest.json"
OUT = ROOT / "public_dash"
TEAM = "TEAM_11586"
FIRST_DAY = "2026-10-27"
START_CASH = 1e9
NAMES = {r["ticker"]: r["name"] for r in csv.DictReader(open(Path(__file__).resolve().parent / "ref" / "universe.csv", encoding="utf-8"))}
ACTION = {"BUY": "新建倉", "ADD": "加碼", "TRIM": "減碼", "SELL_ALL": "出清"}
KIND = {"NO_ADD": "暫緩買進", "CAP": "減碼上限", "EXIT": "出場"}


def clean(text: str) -> str:
    """拿掉 TEJ 衍生的因子數值：z 值、殖利率數值"""
    t = re.sub(r"\s*\(?\s*z\s*[+\-−]?\d+(?:\.\d+)?\s*\)?", "", text or "")
    t = re.sub(r"(殖利率)\s*[+\-−]?\d+(?:\.\d+)?\s*%", r"\1", t)
    t = re.sub(r"\(\s*\)|（\s*）", "", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def pick(d: dict, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None: return d[k]
    return default


def num(x):
    try: return float(x)
    except (TypeError, ValueError): return None


def formal_submissions() -> dict:
    """每個交易日最後一次平台確認收件的送出"""
    out, p = {}, RV / "runs" / "submissions.jsonl"
    if not p.exists(): return out
    for line in open(p, encoding="utf-8"):
        line = line.strip().lstrip("\ufeff")
        if not line: continue
        try: s = json.loads(line)
        except json.JSONDecodeError: continue
        if s.get("platform_status") == "confirmed": out[s["trade_date"]] = s
    return out


def main():
    now = dt.datetime.now(TZ)
    OUT.mkdir(exist_ok=True)
    days, orders, events, nav, holdings = [], [], [], [], []

    # ---- 正式送件：委託、理由、事件層
    for td, s in sorted(formal_submissions().items()):
        rdir = RV / "runs" / td / s["decision_id"].rsplit("-", 1)[-1]
        res = json.load(open(rdir / "result.json", encoding="utf-8"))
        doc = json.load(open(rdir / res["dplan_file"], encoding="utf-8"))
        inf = {i["inf_id"]: i for i in doc["inferences"]}
        dec = {x["decision_id"]: x for x in doc["decisions"]}
        for o in doc["orders"]:
            x = dec[o["decision_ref"]]
            i = inf[x["inference_refs"][0]] if x["inference_refs"] else {}
            orders.append(dict(trade_date=td, ticker=o["ticker"], name=NAMES.get(o["ticker"], ""), side=o["side"], action=ACTION.get(x["action"], x["action"]),
                               shares=o["shares"], target_weight=round(x["target_weight"], 6), reason=clean(i.get("logic", "")), counter=clean(i.get("counter_evidence") or "")))
        acts, delta = [], rdir / "event_overlay" / "restrictions_delta.json"
        if delta.exists():
            for r in json.load(open(delta, encoding="utf-8")).get("new", []):
                f = (r.get("facts") or [{}])[0]
                acts.append(f"{r['ticker']} {KIND.get(r['kind'], r['kind'])}")
                events.append(dict(trade_date=td, ticker=r["ticker"], name=NAMES.get(r["ticker"], ""), action=KIND.get(r["kind"], r["kind"]),
                                   expires_on=r.get("expires_on", ""), publisher=f.get("publisher", ""), published_at=f.get("published_at", ""),
                                   title=f.get("title", ""), quote=f.get("quote", ""), url=f.get("url", "")))
        eo = res.get("event_overlay") or {}
        days.append(dict(trade_date=td, status=res["status"], n_orders=res.get("n_orders"), posture=doc["market_view"]["posture"]["net_exposure_intent"],
                         event_mode=eo.get("mode", ""), event_actions="、".join(acts) or "無",
                         submitted_at=s["submitted_at"][:16].replace("T", " "), note="平台確認收件"))

    # ---- 官方數據：淨值走勢、持股、排名
    off = json.load(open(OFFICIAL, encoding="utf-8")) if OFFICIAL.exists() else {}
    dash_, port, hold, rank = off.get("dashboard") or {}, off.get("portfolio") or {}, off.get("holdings") or {}, off.get("ranking") or {}
    taiex, base = {}, None                                 # 加權指數收盤（模擬帳本記錄的官方數字），以 10/27 前一交易日收盤為起點
    if LEDGER.exists():
        for d in json.load(open(LEDGER, encoding="utf-8"))["days"]:
            if d["trade_date"] >= FIRST_DAY:
                base = base or d["taiex_prev"]; taiex[d["trade_date"]] = d["taiex"]
    for p in dash_.get("aum_series") or []:
        day, v = str(pick(p, "date", "day", "trading_date", "as_of", default=""))[:10], num(pick(p, "aum", "nav", "value", "nav_tradable", "total"))
        if not day or v is None: continue
        t = taiex.get(day)
        nav.append(dict(date=day, nav=round(v, 2), cum_ret=round(v / START_CASH - 1, 6), taiex_cum=round(t / base - 1, 6) if t and base else None))
    tot = sum(num(pick(h, "market_value", "value", "amount")) or 0 for h in hold.get("results") or [])
    for h in hold.get("results") or []:
        code = str(pick(h, "code", "ticker", "stock_code", default=""))
        val = num(pick(h, "market_value", "value", "amount"))
        w = num(pick(h, "weight", "ratio"))
        holdings.append(dict(ticker=code, name=pick(h, "name", default=NAMES.get(code, "")), shares=int(num(pick(h, "shares", "quantity")) or 0),
                             weight=round(w if w is not None and w <= 1 else (w / 100 if w is not None else (val / tot if val and tot else 0)), 6),
                             as_of=str(pick(hold, "date", default="") or "")))
    holdings.sort(key=lambda r: -r["weight"])
    kpi = dash_.get("kpi") or {}                          # 10/27 實測：排名在 dashboard.kpi（ranking 分頁，我們不一定在第一頁）
    aum = num(kpi.get("aum")) or num(port.get("aum"))
    day_pct = num(kpi.get("day_return")) if kpi.get("day_return") is not None else num(port.get("day_return"))

    status = [dict(updated_at=now.isoformat(timespec="minutes"), formal_days=len(days), latest=max([d["trade_date"] for d in days], default=""),
                   official_state=port.get("state") or "not_scored", official_date=port.get("date") or "",
                   aum=aum, cum_ret=round(aum / START_CASH - 1, 6) if aum else None,           # 平台的 cum_return、day_return 是百分比數字 (-0.3515 = -0.35%)
                   day_ret=round(day_pct / 100, 6) if day_pct is not None else None,
                   excess=(nav[-1]["cum_ret"] - nav[-1]["taiex_cum"]) if nav and nav[-1]["taiex_cum"] is not None else None,
                   rank=kpi.get("rank"), rank_total=kpi.get("total_teams"), group_rank=kpi.get("group_rank"), group_total=kpi.get("group_total"))]
    for name, rows in (("nav", nav), ("days", days), ("orders", orders), ("events", events), ("holdings", holdings), ("status", status)):
        json.dump(rows, open(OUT / f"{name}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    leak = [r for r in orders if re.search(r"z\s*[+\-−]?\d", r["reason"] + r["counter"])]
    print(json.dumps(dict(out=str(OUT), days=len(days), orders=len(orders), events=len(events), nav=len(nav), holdings=len(holdings),
                          official=status[0]["official_state"], z_left=len(leak)), ensure_ascii=False))


if __name__ == "__main__":
    main()
