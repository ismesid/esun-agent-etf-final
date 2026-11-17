"""01 比賽表現 — 步驟 1：每檔損益對帳（標準 1-1）。

只讀本機存檔，不呼叫任何 API。
輸出：outputs/per_stock_pnl.csv、outputs/daily_nav_check.csv、outputs/reconcile_summary.json
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
SNAP = PACK / "extra/platform_fetch_20261117/platform_snapshot.json"
OFFICIAL = PACK / "esun-agent-fund/official"
INBOX = PACK / "repo_資料探勘/remediation_v1/inbox"
OUT = Path(__file__).resolve().parent / "outputs"
END = "2026-11-16"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    OUT.mkdir(exist_ok=True)
    snap = load(SNAP)
    cap = snap["dashboard"]["baseline_capital"]
    tol = cap * 0.001
    trades = [t for t in snap["trades"]["results"] if t["outcome"] == "filled"]
    assert len(trades) == snap["trades"]["count"], "有非 filled 的成交，需另外處理"
    corp = snap["trades"]["corporate_actions"]

    # ---- 每檔損益 ----
    agg = defaultdict(lambda: dict(buy=0.0, sell=0.0, fee=0.0, tax=0.0, sh=0))
    for t in trades:
        a = agg[t["code"]]
        a["fee"] += t["fee"]; a["tax"] += t["tax"]
        if t["side"] == "buy":
            a["buy"] += t["amount"]; a["sh"] += t["shares"]
        else:
            a["sell"] += t["amount"]; a["sh"] -= t["shares"]
    hold = {h["code"]: h for h in snap["holdings"]["results"]}
    rows, share_mismatch = [], []
    for code in sorted(set(agg) | set(hold)):
        a = agg[code]; h = hold.get(code)
        mv = h["market_value"] if h else 0.0
        sh_off = h["shares"] if h else 0
        if sh_off != a["sh"]:
            share_mismatch.append((code, a["sh"], sh_off))
        pnl = mv + a["sell"] - a["buy"] - a["fee"] - a["tax"]
        rows.append(dict(code=code, shares_from_trades=a["sh"], shares_official=sh_off,
                         market_value=mv, buy=round(a["buy"], 2), sell=round(a["sell"], 2),
                         fee=round(a["fee"], 2), tax=round(a["tax"], 2), pnl=round(pnl, 2)))
    rows.sort(key=lambda r: r["pnl"])
    with open(OUT / "per_stock_pnl.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    pnl_sum = sum(r["pnl"] for r in rows) + corp["cash"]
    port = snap["portfolio"]
    nav_end = port["aum"]
    nav_change = nav_end - cap
    # 現金變動已經包含在每檔損益裡（買賣、費用、稅都是現金流），所以「損益加總」直接對「淨值變化」
    cash_calc = cap - sum(r["buy"] + r["fee"] + r["tax"] - r["sell"] for r in rows) + corp["cash"]
    diff_total = pnl_sum - nav_change

    # ---- 每日重建淨值：股數由成交累加，價格用平台資料包（DataPack）的收盤價 ----
    packs = {}
    for f in sorted(INBOX.glob("DataPack_*.json")):
        d = load(f); packs[d["as_of_date"]] = d
    series = {x["date"]: x["aum"] for x in snap["dashboard"]["aum_series"]}
    daily_files = {f.stem: load(f) for f in OFFICIAL.glob("2026-*.json")}
    by_date = defaultdict(list)
    for t in trades:
        by_date[t["trade_date"]].append(t)
    dates = sorted(series)
    sh = defaultdict(int); cash = cap
    drows, missing = [], []
    for d in dates:
        for t in by_date.get(d, []):
            if t["side"] == "buy":
                sh[t["code"]] += t["shares"]; cash -= t["amount"] + t["fee"] + t["tax"]
            else:
                sh[t["code"]] -= t["shares"]; cash += t["amount"] - t["fee"] - t["tax"]
        pk = packs.get(d)
        if pk is None:
            missing.append(d); continue
        px = {h["code"]: h["close_price"] for h in pk["holdings"]}
        pk_sh = {h["code"]: h["shares"] for h in pk["holdings"]}
        held = {c: s for c, s in sh.items() if s}
        sh_ok = held == pk_sh
        no_px = [c for c in held if c not in px]
        hv = sum(s * px.get(c, 0.0) for c, s in held.items())
        nav = cash + hv
        off_daily = daily_files[d]["portfolio"]["aum"] if d in daily_files else None
        drows.append(dict(date=d, nav_rebuilt=round(nav, 2), cash_rebuilt=round(cash, 2),
                          cash_datapack=pk["account"]["cash"], nav_official_series=series[d],
                          nav_official_daily_file=off_daily, nav_datapack=pk["account"]["aum"],
                          diff_vs_series=round(nav - series[d], 2),
                          diff_vs_daily_file=round(nav - off_daily, 2) if off_daily else None,
                          shares_match_datapack=sh_ok, codes_without_price=";".join(no_px)))
    with open(OUT / "daily_nav_check.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(drows[0])); w.writeheader(); w.writerows(drows)

    max_daily = max(abs(r["diff_vs_series"]) for r in drows)
    max_daily_file = max(abs(r["diff_vs_daily_file"]) for r in drows if r["diff_vs_daily_file"] is not None)
    pass_total = abs(diff_total) <= tol
    pass_daily = max_daily <= tol and not missing and all(r["shares_match_datapack"] for r in drows)
    summary = dict(
        baseline_capital=cap, tolerance=tol, nav_end_official=nav_end, nav_change=nav_change,
        pnl_sum=round(pnl_sum, 2), diff_total=round(diff_total, 2),
        cash_rebuilt_end=round(cash_calc, 2), cash_official_end=port["cash"],
        corporate_actions=corp, share_mismatch_vs_official_holdings=share_mismatch,
        days_checked=len(drows), days_missing_price=missing,
        max_abs_daily_diff_vs_series=max_daily, max_abs_daily_diff_vs_daily_file=max_daily_file,
        pass_1_1_total=pass_total, pass_1_1_daily=pass_daily, pass_1_1=pass_total and pass_daily,
    )
    (OUT / "reconcile_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in drows:
        print(r["date"], r["diff_vs_series"], r["diff_vs_daily_file"], r["shares_match_datapack"], r["codes_without_price"])
    sys.exit(0 if summary["pass_1_1"] else 1)


if __name__ == "__main__":
    main()
