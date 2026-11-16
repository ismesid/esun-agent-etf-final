"""
Phase 3 PIT 個案結案 (RM-39, RM-40)
A. 32 筆 TEJ 隱含 EPS4 改變「較接近含未公布季的 TTM」(第二輪 d01 [4])
   - 逐筆列出 (無法線上逐筆查 MOPS → 個案狀態 UNKNOWN, 需人工對 MOPS)
   - 統計對照 (安慰劑): 用同樣「明確吻合」準則 (誤差 < 2% 且另一視窗 > 10%), 計算 TEJ 新值與兩個「錯誤視窗」的吻合數:
       P1 = 舊一季 TTM (已過時), P2 = 去年同期的「未來」視窗 ttm(y−1, q+1)
     若安慰劑吻合數與 32 同量級 → 32 筆與巧合一致, 不構成前視證據 (但不能逐筆排除)
   - EP 敏感度: 把 32 筆從改變日到該「未公布季」實際公布日之間的 EP 設為缺值, 重算 EP 開發期 IC5
B. 20 筆 TEJ 報酬率異常改寫 (01_build_panel): 以 TEJ 次日參考價核對 ret_new = close/ref − 1, 並標記是否落在漲跌幅內
輸出 outputs/p3/pit_case_closure.csv, outputs/p3/pit_cases_summary.json
"""
import os, sys, json, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import V3R, load_panel, REPRO
OUT = os.path.join(RV, "outputs", "p3")
Q = pd.read_csv(os.path.join(RV, "..", "audit_inlcude_bloombreg_2ndo", "outputs", "d01_tej_eps_quarter_match.csv"), dtype={"code": str}, parse_dates=["date", "next_q_ann"])
B = pd.read_pickle(os.path.join(V3R, "bbg_long.pkl")); E = B["earn"].copy()


def per_key(p):
    s = str(p); y = int(s[:4]) if s[:4].isdigit() else 0; q = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, ":A": 4}
    return y * 10 + next((v for k, v in q.items() if k in s), 0)


E["pk"] = E.period.map(per_key); E = E[E.pk > 0].sort_values(["code", "pk", "ann_date"]).drop_duplicates(["code", "pk"], keep="last")
EQ = {c: g.set_index("pk") for c, g in E.groupby("code")}


def qeps(q, yy, qq):
    k = yy * 10 + qq
    if k not in q.index: return np.nan
    if qq < 4: return q.loc[k, "eps_actual"]
    s3 = [q.loc[yy * 10 + t, "eps_actual"] if yy * 10 + t in q.index else np.nan for t in (1, 2, 3)]
    return q.loc[k, "eps_actual"] - np.nansum(s3) if all(np.isfinite(s3)) else np.nan


def ttm(q, yy, qq):
    v = []
    for t in range(4):
        y2, q2 = yy, qq - t
        while q2 <= 0: q2 += 4; y2 -= 1
        v.append(qeps(q, y2, q2))
    return sum(v) if all(np.isfinite(v)) else np.nan


NEWQ = {6: 1, 10: 2, 12: 3}
rows = []
for r in Q.itertuples():
    q = EQ.get(r.code); y = r.date.year; nq = NEWQ.get(r.date.month, NEWQ.get(r.date.month - 1 if r.date.day < 10 else r.date.month))
    if q is None or nq is None: continue
    p1 = ttm(q, y, nq - 1) if nq > 1 else ttm(q, y - 1, 4)                  # 舊一季 (已過時)
    p2 = ttm(q, y - 1, nq + 1)                                            # 去年同期的未來視窗
    rows.append(dict(code=r.code, date=r.date, new=r.new, ann=r.ttm_announced, fut=r.ttm_with_unannounced, p1=p1, p2=p2, next_q_ann=r.next_q_ann))
D = pd.DataFrame(rows)
err = lambda a, b: (a - b).abs() / b.abs().clip(lower=0.05)
for c in ["ann", "fut", "p1", "p2"]: D[f"e_{c}"] = err(D.new, D[c])
clear = lambda x, y: (D[f"e_{x}"] < 0.02) & (D[f"e_{y}"] > 0.10)
summ = {"cases_compared": int(D[["e_ann", "e_fut", "e_p1", "e_p2"]].notna().all(1).sum()),
        "clear_match_announced_vs_future": int(clear("ann", "fut").sum()), "clear_match_future_vs_announced": int(clear("fut", "ann").sum()),
        "placebo_clear_match_stale_vs_announced": int(clear("p1", "ann").sum()), "placebo_clear_match_lastyear_future_vs_announced": int(clear("p2", "ann").sum())}
sus = D[clear("fut", "ann")].copy()
sus["status"] = "UNKNOWN — 需人工對 MOPS 該季財報公告日與 TEJ 本益比欄位更新日"
sus["window_end"] = sus.next_q_ann
# EP 敏感度
cwd = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
from common import load_factors, eligible, inp
P = pd.read_pickle(inp("panel.pkl")); F = load_factors(); os.chdir(cwd)
EP = F["EP"].astype(float).copy(); EP2 = EP.copy()
for r in sus.itertuples():
    if r.code in EP2.columns and pd.notna(r.window_end):
        EP2.loc[(EP2.index >= r.date) & (EP2.index < r.window_end), r.code] = np.nan
el = eligible(P, universe="pit"); AV = P["avwap"]; lab = (AV.shift(-6) / AV.shift(-1) - 1).where(el)
dev = (EP.index >= "2018-08-01") & (EP.index <= "2024-12-31")
def ic(f):
    f = f.where(el & lab.notna()); l = lab.where(f.notna()); r = f.rank(axis=1).corrwith(l.rank(axis=1), axis=1); return r.where(f.notna().sum(1) >= 30)
summ["EP_IC5_dev_original"] = float(ic(EP)[dev].mean()); summ["EP_IC5_dev_32_masked"] = float(ic(EP2)[dev].mean())
summ["EP_cells_masked"] = int((EP.notna() & EP2.isna()).sum().sum())
# B. 20 筆報酬率異常
W = pd.read_pickle(os.path.join(RV, "outputs", "p2_market_extra.pkl"))
anom = [("4749", "2025-01-17"), ("4772", "2024-09-20"), ("5876", "2018-10-19"), ("6515", "2021-01-20"), ("6547", "2018-04-17"), ("6550", "2022-06-06"),
        ("6561", "2018-06-05"), ("6584", "2023-05-18"), ("6643", "2019-01-23"), ("6669", "2019-03-27"), ("6679", "2019-05-09"), ("6732", "2020-06-08"),
        ("6770", "2021-12-06"), ("6789", "2022-06-30"), ("6919", "2024-10-04"), ("7734", "2025-02-26"), ("7750", "2025-09-17"), ("7751", "2025-08-26"),
        ("7769", "2025-11-27"), ("7828", "2026-04-22")]
ra = P["ret_adj"]; cl = P["close"]; br = []
for c, d in anom:
    d = pd.Timestamp(d); i = cl.index.get_loc(d); prev = cl.index[i - 1]
    ref = W["next_ref"].at[prev, c] if c in W["next_ref"].columns else np.nan
    rn = ra.at[d, c]; chk = cl.at[d, c] / ref - 1 if np.isfinite(ref) else np.nan
    br.append(dict(case="ret_anomaly", code=c, date=d.date(), ret_used=rn, close_over_ref=chk, consistent=bool(np.isfinite(chk) and abs(chk - rn) < 1e-6),
                   within_limit=bool(abs(rn) <= 0.105), in_dev=d <= pd.Timestamp("2024-12-31"),
                   status="CLOSED: TEJ 報酬含除權(現增)權值, 以參考價報酬取代 — 與交易所參考價一致" if np.isfinite(chk) and abs(chk - rn) < 1e-6 else "OPEN: 與參考價不一致"))
BR = pd.DataFrame(br)
summ["ret_anomalies_consistent_with_ref"] = int(BR.consistent.sum()); summ["ret_anomalies_total"] = len(BR)
out = pd.concat([sus.assign(case="eps_unannounced_match")[["case", "code", "date", "new", "ann", "fut", "e_ann", "e_fut", "next_q_ann", "status"]], BR], ignore_index=True)
out.to_csv(os.path.join(OUT, "pit_case_closure.csv"), index=False, encoding="utf-8-sig")
json.dump(summ, open(os.path.join(OUT, "pit_cases_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
print(BR[["code", "date", "ret_used", "close_over_ref", "consistent", "within_limit"]].to_string())
