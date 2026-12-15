"""加做 (a)～(d)（PLAN_live_cf 修訂一「加做」；描述用，不改主判讀）。python s4_extras.py [END=2026-11-16] [raw_root]
只讀 s3_p1 的輸出（p1_<END>/）與 e3e4/dev_daily.csv，不重跑任何模擬或 test。
(a) 10/26 晚上的第一張委託單：F4 與 P1 並列；前半只放 10/22（d）已知資訊，後半才揭露結果。
(b) 期中點名的 2360、2454、3037、2308：權重、安全分數、是否被擋、報酬、對 F4／P1 的貢獻（含 P1 沒救到的）。
(c) 11/16 的貢獻，以及逐一排除各 E0 下跌日後 ΔC⁻ 的範圍。
(d) 開發期 50 季前 15 天的 P1−F4、ΔC⁻ 分布，標出本案例位置。
個股貢獻（近似）：第 t 日貢獻＝前一日收盤持股 × (收盤×配股倍數＋現金股利 − 前收) ／ 前一日 NAV；當日新買進的部分以 (收盤 − VWAP) 計、
賣出的部分以 (VWAP − 前收) 計；成本不分攤（列在殘差）。
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L
import paths as PT

END = sys.argv[1] if len(sys.argv) > 1 else "2026-11-16"
RAWROOT = sys.argv[2] if len(sys.argv) > 2 else PT.RAW
IN = os.path.join(PT.OUT, f"p1_{END}"); OUT = os.path.join(IN, "extras"); os.makedirs(OUT, exist_ok=True)
L.wire(RAWROOT)
md, _ = L.live_md("2026-10-22", END)
codes = md.codes; dates = md.dates
cl = pd.DataFrame(md.close, index=dates, columns=codes); vw = pd.DataFrame(md.vwap, index=dates, columns=codes)
cac = pd.DataFrame(md.ca_cash, index=dates, columns=codes); car = pd.DataFrame(md.ca_ratio, index=dates, columns=codes)
T = pd.read_csv(os.path.join(IN, "daily_returns.csv"), index_col=0, parse_dates=True)
safety = pd.read_csv(os.path.join(IN, "safety.csv"), index_col=0, parse_dates=True); safety.columns = safety.columns.astype(str)
gate = pd.read_csv(os.path.join(IN, "gate_daily.csv"), dtype={"blocked": str})
blocked = {pd.Timestamp(r.d): set(str(r.blocked).split(";")) for r in gate.itertuples()}
sims = {k: pd.read_csv(os.path.join(IN, f"{k}_sim.csv"), index_col=0, parse_dates=True) for k in ("F4", "P1")}
names = {}
for src in ("twse_quotes", "tpex_quotes"):
    j = json.loads(open(os.path.join(L.F.RAW, src, "2026-10-22.raw"), "rb").read().decode("utf-8"))
    for t in j.get("tables", []):
        f = t.get("fields") or []
        if any("代號" in x for x in f) and any("名稱" in x for x in f):
            ic = next(i for i, x in enumerate(f) if "代號" in x); im = next(i for i, x in enumerate(f) if "名稱" in x)
            for r in t["data"]: names.setdefault(str(r[ic]).strip(), str(r[im]).strip())
d0, T0 = dates[0], dates[1]                                            # 決策日 10/22、第一個交易日 10/27
nav0 = 1e9
clp = cl.shift(1)


def contrib(sim):
    """逐日逐股貢獻（NAV 比例）。"""
    sh = {pd.Timestamp(d): json.loads(s) for d, s in sim.shares.items()}
    days = list(sh); out = pd.DataFrame(0.0, index=days, columns=codes)
    prev, nav_prev = {}, nav0
    for t in days:
        cur = sh[t]
        for c in set(prev) | set(cur):
            a, b = prev.get(c, 0), cur.get(c, 0)
            p0 = clp.at[t, c] if t != days[0] else np.nan
            pnl = 0.0
            keep = min(a, b)
            if keep: pnl += keep * (cl.at[t, c] * car.at[t, c] + cac.at[t, c] - p0)
            if b > a: pnl += (b - a) * (cl.at[t, c] - vw.at[t, c])
            if a > b: pnl += (a - b) * (vw.at[t, c] * car.at[t, c] + cac.at[t, c] - p0)
            out.at[t, c] = pnl / nav_prev
        prev, nav_prev = cur, float(sim.nav_plus_pot.loc[t])
    return out


CB = {k: contrib(v) for k, v in sims.items()}
resid = {k: float((T[k] - CB[k].sum(axis=1)).abs().max()) for k in CB}
ret15 = cl.iloc[-1] / vw.loc[T0] - 1                                    # VWAP(10/27) → 期末收盤（未含股利；有除權息的另列）
w = {k: pd.Series(json.loads(v.shares.iloc[0]), dtype=float).reindex(codes).fillna(0) * cl.loc[T0] / float(v.nav.iloc[0]) for k, v in sims.items()}

# ---------- (a) 第一張委託單
ords = {k: {o["ticker"]: o["shares"] for o in json.loads(v.orders.iloc[0])} for k, v in sims.items()}
A = pd.DataFrame(index=sorted(set(ords["F4"]) | set(ords["P1"])))
A["name"] = [names.get(c, "") for c in A.index]
A["safety_d"] = safety.loc[d0].reindex(A.index).round(3)
A["safety_rank"] = safety.loc[d0].rank(method="average").reindex(A.index).astype(int)
A["in_no_add"] = [c in blocked[d0] for c in A.index]
for k in ("F4", "P1"):
    A[f"{k}_shares"] = pd.Series(ords[k]).reindex(A.index).fillna(0).astype(int)
    A[f"{k}_w_1027"] = w[k].reindex(A.index).round(4)
A["--- 結果揭露 ---"] = ""
A[f"ret_vwap1027_to_{END}"] = ret15.reindex(A.index).round(4)
A["F4_contrib"] = CB["F4"].sum().reindex(A.index).round(4); A["P1_contrib"] = CB["P1"].sum().reindex(A.index).round(4)
A = A.sort_values("F4_w_1027", ascending=False)
A.to_csv(os.path.join(OUT, "a_first_orders.csv"), encoding="utf-8-sig")

# ---------- (b) 期中點名四檔
Bn = []
for c in ("2360", "2454", "3037", "2308"):
    nb = sum(c in s for s in blocked.values())
    Bn.append(dict(code=c, name=names.get(c, ""), safety_d0=round(float(safety.at[d0, c]), 3),
                   safety_pct_d0=round(float(safety.loc[d0].rank(pct=True)[c]), 3), blocked_days=nb, of_days=len(blocked),
                   F4_w_1027=round(float(w["F4"][c]), 4), P1_w_1027=round(float(w["P1"][c]), 4),
                   ret=round(float(ret15[c]), 4), F4_contrib=round(float(CB["F4"][c].sum()), 4), P1_contrib=round(float(CB["P1"][c].sum()), 4),
                   saved_by_P1=round(float(CB["P1"][c].sum() - CB["F4"][c].sum()), 4)))
pd.DataFrame(Bn).to_csv(os.path.join(OUT, "b_named4.csv"), index=False, encoding="utf-8-sig")

# ---------- 損益瀑布（P1−F4 期末差額依股票拆）
WF = (CB["P1"].sum() - CB["F4"].sum()); WF = WF[WF.abs() > 1e-5].sort_values()
wf = pd.DataFrame(dict(name=[names.get(c, "") for c in WF.index], P1_minus_F4=WF.round(5),
                       F4_contrib=CB["F4"].sum().reindex(WF.index).round(5), P1_contrib=CB["P1"].sum().reindex(WF.index).round(5)))
wf.loc["cost_and_residual"] = ["", float((T.P1.sum() - T.F4.sum()) - WF.sum()), np.nan, np.nan]
wf.to_csv(os.path.join(OUT, "waterfall_P1_minus_F4.csv"), encoding="utf-8-sig")


# ---------- (c) 11/16 與逐一排除下跌日
def dCm(X):
    dn = X.E0 < 0
    return float((X.P1[dn] - X.F4[dn]).sum() / (-X.E0[dn].sum()))


dn_days = T.index[T.E0 < 0]
loo = pd.DataFrame([dict(drop=str(t.date()), E0=T.E0[t], P1_minus_F4=T.P1[t] - T.F4[t], dC_minus=dCm(T.drop(t))) for t in dn_days])
c1116 = dict(E0=float(T.E0.get(pd.Timestamp("2026-11-16"), np.nan)),
             P1_minus_F4_1116=float(T.P1.get(pd.Timestamp("2026-11-16"), np.nan) - T.F4.get(pd.Timestamp("2026-11-16"), np.nan)),
             dC_minus_all=dCm(T), dC_minus_without_1116=dCm(T.drop(pd.Timestamp("2026-11-16"))) if pd.Timestamp("2026-11-16") in T.index else None,
             share_of_down_sum_1116=float(T.E0.get(pd.Timestamp("2026-11-16"), 0) / T.E0[T.E0 < 0].sum()),
             loo_min=float(loo.dC_minus.min()), loo_max=float(loo.dC_minus.max()), n_down_days=int(len(dn_days)),
             loo_all_positive=bool((loo.dC_minus > 0).all()))
loo.to_csv(os.path.join(OUT, "c_leave_one_out.csv"), index=False, encoding="utf-8-sig")

# ---------- (d) 開發期 50 季前 15 天
Dd = pd.read_csv(os.path.join(PT.ROOT, "data", "derived", "final_report", "e3e4", "dev_daily.csv"), parse_dates=["date"])
W = Dd.pivot_table(index=["season", "date"], columns="strategy", values="r")
rows = []
for s, X in W.groupby(level=0):
    X = X.droplevel(0).sort_index().iloc[:15][["E0", "F4", "P1"]].dropna()
    if len(X) < 15 or not (X.E0 < 0).any(): continue
    rows.append(dict(season=s, E0=float(np.prod(1 + X.E0) - 1), P1_minus_F4=float(np.prod(1 + X.P1) - np.prod(1 + X.F4)), dC_minus=dCm(X)))
H = pd.DataFrame(rows); H.to_csv(os.path.join(OUT, "d_dev_first15.csv"), index=False, encoding="utf-8-sig")
T15 = T.iloc[:15]
case = dict(E0=float(np.prod(1 + T15.E0) - 1), P1_minus_F4=float(np.prod(1 + T15.P1) - np.prod(1 + T15.F4)), dC_minus=dCm(T15))
dpos = dict(n_seasons=len(H), case=case,
            pct_rank_P1_minus_F4=float((H.P1_minus_F4 < case["P1_minus_F4"]).mean()), pct_rank_dC_minus=float((H.dC_minus < case["dC_minus"]).mean()),
            pct_rank_E0=float((H.E0 < case["E0"]).mean()),
            dev_median=dict(P1_minus_F4=float(H.P1_minus_F4.median()), dC_minus=float(H.dC_minus.median())),
            dev_share_dC_minus_pos=float((H.dC_minus > 0).mean()), dev_share_P1_better=float((H.P1_minus_F4 > 0).mean()),
            dev_min_E0=float(H.E0.min()),
            similar_E0_seasons=H.nsmallest(5, "E0").round(4).to_dict("records"))

summ = dict(end=END, contrib_residual_max=resid, a_n_orders=dict(F4=len(ords["F4"]), P1=len(ords["P1"])), b=Bn, c=c1116, d=dpos,
            waterfall_top=wf.head(5).round(5).reset_index().to_dict("records"))
json.dump(summ, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))
print(A.to_string())
