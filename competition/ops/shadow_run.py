"""賽前影子演練的模擬帳本（比賽開始前沒有官方資料包時用；儀表板 dashboard.py 讀它的 ledger.json）。

    python -X utf8 TZZ\\系統建置\\shadow_run.py 2026-10-19 2026-10-20

第一天從 10 億現金產生首日 D-Plan；之後每天用前一天結算後的持股合成資料包，照比賽第 2 天以後的方式產生 D-Plan，
再用當天官方成交均價成交、收盤估值（remediation_v1 的 reconcile.expected_settlement，規則與比賽相同，同 20 日回放）。
只讀快取：每一天的盤後資料要先用 daily.py fetch 抓好（一鍵腳本每晚會抓）。重跑同一段日期會沿用先前的 run（輸入相同）。
輸出全部在 D:\\esun-agent-fund\\shadow\\（不進 git）：runs\\、合成的 DataPack_<T>.json、ledger.json。
這是模擬帳本，不是官方帳本；比賽開始後持股以平台的資料包為準。
"""
from __future__ import annotations

import json
import os
import sys

RV = r"D:\esun-agent-fund\examination\remediation_v1"   # 目錄連結: remediation_v1 由自己的路徑往上找外部輸入
OUT = r"D:\esun-agent-fund\shadow"
sys.path.insert(0, RV)

import pandas as pd  # noqa: E402
from src.engine.decide import LedgerState  # noqa: E402
from src.live import daily as D, datapack as DP, factors as FX, feeds as F, reconcile as RC  # noqa: E402


def taiex(d: str) -> float:
    """證交所 MI_INDEX 快取裡的發行量加權股價指數收盤"""
    j = json.loads(open(os.path.join(F.RAW, "twse_quotes", f"{d}.raw"), "rb").read().decode("utf-8"))
    for t in j.get("tables", []):
        for r in t.get("data") or []:
            if str(r[0]).strip() == "發行量加權股價指數":
                return float(str(r[1]).replace(",", ""))
    raise SystemExit(f"{d}: MI_INDEX 快取裡找不到加權指數")


def main(start: str, end: str) -> None:
    TD = D.trading_days()
    days = [str(t.date()) for t in TD[(TD >= pd.Timestamp(start)) & (TD <= pd.Timestamp(end))]]
    if not days:
        sys.exit(f"{start}..{end} 沒有交易日")
    off, runs, ledger, dp_path = D.official150(), os.path.join(OUT, "runs"), [], None
    for k, T in enumerate(days):
        r = D.run(T, dp_path, first_day=(k == 0), offline=True, out_root=runs)
        if r["status"] not in ("OK", "DEGRADED") or not r.get("dplan_file"):
            sys.exit(f"{T}: {r['status']} {r.get('notes')}，停止（先用 daily.py fetch 抓齊 {r.get('asof', '前一日')} 與 {T} 的資料）")
        rdir = os.path.normpath(os.path.join(RV, r["run_dir"]))
        res = json.load(open(os.path.join(rdir, "result.json"), encoding="utf-8"))
        fz = json.load(open(os.path.join(rdir, "frozen_orders.json"), encoding="utf-8"))
        st = LedgerState(**json.load(open(os.path.join(rdir, "state.json"), encoding="utf-8")))
        new, rec = RC.expected_settlement(st, fz, r["asof"], T, offline=True, official150=off)
        c_T, c_d = FX.live_day(T, offline=True)[0].close, FX.live_day(r["asof"], offline=True)[0].close
        codes = sorted(set(st.shares) | set(new.shares) | {o["ticker"] for o in fz["orders"]})
        px = lambda s: {c: float(s[c]) for c in codes if c in s.index and pd.notna(s[c])}
        ledger.append(dict(
            trade_date=T, asof=r["asof"], mode="首日（10 億現金）" if k == 0 else "接續前一日持股",
            decision_id=res["decision_id"], status=res["status"], notes=res["notes"], code_version=res["code_version"],
            orders_sha256=res.get("orders_sha256"), n_orders=res.get("n_orders"),
            dplan=os.path.join(rdir, res["dplan_file"]), result=os.path.join(rdir, "result.json"),
            before=dict(cash=st.cash, nav=st.nav_tradable or st.cash, holdings={c: int(q) for c, q in st.shares.items() if q > 0}),
            after=dict(cash=new.cash, nav=rec["nav"], holdings={c: int(q) for c, q in new.shares.items() if q > 0}, valid=rec["valid"],
                       reasons=rec["reasons"], unfilled=rec["unfilled"], warns=rec["warns"], cost=rec["cost"] * rec["nav"],
                       turnover=rec["turnover"], cash_ratio=rec["cash_ratio"]),
            close=px(c_T), prev_close=px(c_d), taiex=taiex(T), taiex_prev=taiex(r["asof"])))
        print(f"{T} {res['status']} 委託 {res.get('n_orders')} 筆 → 收盤淨值 {rec['nav']:,.0f}（{'有效' if rec['valid'] else '無效 ' + rec['reasons']}）")
        if k + 1 < len(days):
            dp = DP.synthesize(new, D.TEAM, days[k + 1], T, c_T.to_dict(), outcome="executed" if rec["valid"] else "voided")
            dp_path = os.path.join(OUT, f"DataPack_{days[k + 1]}.json")
            json.dump(dp, open(dp_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(start_cash=1e9, team_id=D.TEAM, days=ledger), open(os.path.join(OUT, "ledger.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1, default=str)
    print("寫入", os.path.join(OUT, "ledger.json"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
