"""
Phase 7 端到端回放 (錄製的真實官方資料, data_live/raw 快取, 2026-09-01..10-16; live_from=2026-09-01):
  每個交易日 T: DataPack(前一日結算; 第一天為全現金) → 官方資料 (offline 快取) → 因子/分數 → decide → AS 檢查 → D-Plan v4.3 + 自檢
             → 以 T 日真實官方成交均價/收盤/除權息用共用引擎結算 → 產生 T+1 DataPack (synthetic) → 對帳
  另外: (a) 冪等測試: 重跑某一天 → reused 且 decision_id 相同; (b) 與研究路徑 (TEJ 資料 + 研究分數) 同期持股重疊度
輸出 outputs/p7/replay_days.csv, outputs/p7/replay_summary.json; 執行目錄 runs_replay/
⚠ synthetic DataPack 由本系統產生, 對帳只驗證流程一致性, 不是與主辦方帳本對帳。
"""
import os, sys, json, shutil, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import daily as D, datapack as DP, reconcile as RC, factors as FX
from src.engine.decide import LedgerState, EngineConfig
OUT = os.path.join(RV, "outputs", "p7"); os.makedirs(OUT, exist_ok=True)
ROOT = os.path.join(RV, "runs_replay"); shutil.rmtree(ROOT, ignore_errors=True); os.makedirs(ROOT)
TD = D.trading_days(); OFF = D.official150()
days = list(TD[(TD >= "2026-09-16") & (TD <= "2026-10-16")])
rows, dp_path = [], None
for k, T in enumerate(days):
    t = str(T.date())
    r = D.run(t, dp_path, first_day=(k == 0), offline=True, live_from="2026-09-01", out_root=ROOT)
    rdir = os.path.join(RV, r["run_dir"]) if r.get("run_dir") else None
    row = dict(trade_date=t, status=r["status"], decision_id=r.get("decision_id"), n_orders=r.get("n_orders"), est_cash=r.get("est_cash_ratio"),
               selfcheck_fail=";".join(c["check"] for c in r.get("self_check", []) if not c["ok"]), as_min=min(r["active_share_min"].values()) if r.get("active_share_min") else None,
               notes=";".join(r.get("notes", []))[:200])
    if not rdir or r["status"].startswith("BLOCKED"):
        rows.append(row); print(t, r["status"], r.get("notes")); break
    st = LedgerState(**json.load(open(os.path.join(rdir, "state.json"), encoding="utf-8")))
    fz = json.load(open(os.path.join(rdir, "frozen_orders.json"), encoding="utf-8"))
    new, rec = RC.expected_settlement(st, fz, r["asof"], t, offline=True, official150=OFF)
    nxt = days[k + 1] if k + 1 < len(days) else None
    closes = {c: v for c, v in FX.live_day(t, offline=True)[0].close.items()}
    dp = DP.synthesize(new, D.TEAM, str(nxt.date()) if nxt is not None else "2026-10-19", t, closes,
                       outcome="executed" if rec["valid"] else "voided", excluded=[])
    dp_path = os.path.join(ROOT, f"DataPack_{dp['trade_date']}.json"); json.dump(dp, open(dp_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rc = RC.reconcile(new, rec, dp)
    row.update(valid=rec["valid"], reasons=rec["reasons"], nav=rec["nav"], cash_ratio=rec["cash_ratio"], n_hold=rec["n"], unfilled=rec["unfilled"],
               turnover=rec["turnover"], warns=rec["warns"], reconcile=rc["status"])
    rows.append(row); print(t, r["status"], "orders", r.get("n_orders"), "valid", rec["valid"], "n", rec["n"], "cash", round(rec["cash_ratio"], 4), "nav", round(rec["nav"] / 1e9, 4), flush=True)
R = pd.DataFrame(rows); R.to_csv(os.path.join(OUT, "replay_days.csv"), index=False, encoding="utf-8-sig")
# (a) 冪等
mid = days[len(days) // 2]; mid_s = str(mid.date())
prev_dp = os.path.join(ROOT, f"DataPack_{mid_s}.json")
r1 = D.run(mid_s, prev_dp, offline=True, live_from="2026-09-01", out_root=ROOT)
# (b) 研究路徑對照: 研究引擎 + TEJ 資料 + 研究 F4 分數, 同起點
from src.engine.data import load_market
from src.engine.run import simulate
md, _ = load_market("pit", "cash"); W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
o, _, _ = simulate(md, W["F4"], str(TD[TD < days[0]][-1].date()), "2026-10-14", EngineConfig(n=22, robust_sell_failures=1), keep_weights=True)
ov = []
for t in o.index:
    rr = R[R.trade_date == str(t.date())]
    if not len(rr): continue
    rdir = os.path.join(ROOT, str(t.date()))
    nxt_dp = os.path.join(ROOT, f"DataPack_{str(TD[TD > t][0].date())}.json")
    if os.path.exists(nxt_dp):
        live_hold = {h["code"] for h in json.load(open(nxt_dp, encoding="utf-8"))["holdings"] if h["shares"] > 0}
        ov.append(dict(date=str(t.date()), overlap=len(live_hold & set(o.loc[t, "weights"])), n_live=len(live_hold), n_research=len(o.loc[t, "weights"])))
OV = pd.DataFrame(ov); OV.to_csv(os.path.join(OUT, "replay_vs_research_holdings.csv"), index=False)
summ = dict(days=len(R), statuses=R.status.value_counts().to_dict(), all_valid=bool(R.valid.fillna(False).all()), max_warns=int(R.warns.max()),
            selfcheck_failures=int((R.selfcheck_fail.fillna("") != "").sum()), reconcile=R.reconcile.value_counts().to_dict(),
            n_hold_range=[int(R.n_hold.min()), int(R.n_hold.max())], cash_ratio_range=[float(R.cash_ratio.min()), float(R.cash_ratio.max())],
            unfilled_total=int(R.unfilled.sum()), final_nav=float(R.nav.iloc[-1]), idempotent_rerun=dict(day=mid_s, reused=bool(r1.get("reused")),
            same_id=r1.get("decision_id") == R[R.trade_date == mid_s].decision_id.iloc[0]),
            holdings_overlap_vs_research=dict(median=float(OV.overlap.median()) if len(OV) else None, min=int(OV.overlap.min()) if len(OV) else None),
            note="synthetic DataPack: 只驗證流程一致性; AS 快照為 10/15–16, 之前的日子依規則不得使用未來快照 → AS 未檢查 (DEGRADED)")
json.dump(summ, open(os.path.join(OUT, "replay_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))
