"""E3 安全改造 F4（主檢定）與 E4 Hold／Frozen／Daily（PLAN_v2 §4、§5＋修訂一）。
python e3e4_strategies.py dev|val|test   （test 需要 FREEZE.txt＝HEAD；正式主檢定只在 test）
輸出 data/derived/final_report/e3e4/{stage}_*.csv
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import bridge as B, common as C

STAGE = sys.argv[1] if len(sys.argv) > 1 else "dev"
B.set_stage(STAGE)
OUT = os.path.join(B.OUT, "e3e4"); os.makedirs(OUT, exist_ok=True)
md, P = B.load_market("pit")
W = B.load_wf_scores()
F4 = B.align_scores(W, "F4", md); F4mF = B.align_scores(W, "F4_minus_F_HOLD", md)
zero = np.where(md.eligible, 0.0, np.nan)
m = C.e0_continuous(md)
U = C.universe(md)
codes = np.array(md.codes)
risk = C.own_risk(P, m)
fnv = C.pred_frames(md, ["F_NETVOL20"])["F_NETVOL20"]

# 安全分數（修訂一）：U_d 內百分位（同值平均名次，越高越安全）
r_vol = (-risk["VOL60"]).where(U).rank(axis=1, pct=True)
r_db = (-risk["DBETA120"]).where(U & risk["VOL60"].notna()).rank(axis=1, pct=True)
safety = (0.5 * r_vol + 0.5 * r_db).where(r_db.notna(), r_vol)
lowbeta = (-risk["BETA120"]).where(U).rank(axis=1, pct=True)
stats = dict(only_vol_share=float((r_db.isna() & r_vol.notna()).sum().sum() / r_vol.notna().sum().sum()),
             vol_missing_share=float((U & risk["VOL60"].isna()).sum().sum() / U.sum().sum()),
             beta_missing_share=float((U & risk["BETA120"].isna()).sum().sum() / U.sum().sum()))


def gate(score, X):
    """第 i 日：有效分數由低到高取前 floor(X×有效檔數)（同分以代號升冪）＋分數缺值者 → no_add。"""
    sets = {}
    Sv = score.to_numpy(); Uv = U.to_numpy()
    for i in range(len(md.dates)):
        ok = Uv[i] & np.isfinite(Sv[i]); idx = np.where(ok)[0]
        k = int(np.floor(X * len(idx)))
        order = sorted(idx, key=lambda j: (Sv[i, j], codes[j]))[:k]
        miss = np.where(Uv[i] & ~np.isfinite(Sv[i]))[0]
        sets[i] = frozenset(codes[list(order) + list(miss)])
    return lambda i: B.Overlay(no_add=sets[i])


Fd = C.foreign_breadth(fnv, U)
dev_m = (Fd.index >= pd.Timestamp(B.DEV[0])) & (Fd.index <= pd.Timestamp(B.DEV[1]))
F_thr = Fd[dev_m].quantile(0.7)

STRAT = {
    "E0": (zero, dict(lam=0.0), None, False),
    "F4": (F4, {}, None, False),
    "P1": (F4, {}, gate(safety, 0.20), False),
    "P2": (F4mF, {}, None, False),
    "C1": (F4, dict(cash_target=0.15), None, False),            # 15% 目標現金（報實際平均現金）
    "C2": (F4, {}, gate(lowbeta, 0.20), False),
    "P1_30": (F4, {}, gate(safety, 0.30), False),
    "Frozen": (F4, {}, None, True),
    "Hold": (F4, dict(rebal_threshold=1.0, buffer_extra=10 ** 6), None, True),   # 抑制一般再平衡
}
first = {"dev": md.dates[md.dates >= pd.Timestamp("2020-01-01")][0], "val": pd.Timestamp("2024-12-31"), "test": pd.Timestamp("2025-12-31")}[STAGE]
last = {"dev": B.DEV[1], "val": B.VAL[1], "test": B.TEST[1]}[STAGE]
win = B.seasons(md, first, last)
print(STAGE, "seasons", len(win), win[0][0].date(), "→", win[-1][1].date(), stats)

daily, seas = [], []
for nm, (S, kw, ov, frz) in STRAT.items():
    for k, (a, b) in enumerate(win):
        o, st = B.simulate(md, S, a, b, B.cfg(**kw), overlay_fn=ov, freeze_scores=frz)
        ia = int(np.where(md.dates == a)[0][0])
        daily.append(pd.DataFrame(dict(strategy=nm, season=k, date=o.index, r=o["ret"].to_numpy(), held=o["held"].to_numpy())))
        seas.append(dict(strategy=nm, season=k, decision=a.date(), end=b.date(), days=len(o), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1,
                         dq=bool(st.disqualified), warns=int(o.warns.max()), invalid=int((~o.valid.astype(bool)).sum()),
                         unfilled=int(o.unfilled.sum()), turnover=o.turnover.sum(), cost=o.cost.sum(), mean_cash=o.cash_ratio.mean(),
                         mean_n=o.n.mean(), first_fallback=o.fallback.iloc[0], first_score_cov=float(np.isfinite(S[ia][md.eligible[ia]]).mean()),
                         F_start=Fd.get(a, np.nan)))
Dl = pd.concat(daily); Sn = pd.DataFrame(seas)
Dl.to_csv(os.path.join(OUT, f"{STAGE}_daily.csv"), index=False, encoding="utf-8-sig")
Sn.to_csv(os.path.join(OUT, f"{STAGE}_seasons.csv"), index=False, encoding="utf-8-sig")
short = Sn[Sn.days < 24]
dq_main = Sn[Sn.strategy.isin(["E0", "F4", "P1", "P2"]) & (Sn.dq | (Sn.days < 24))]
print("short seasons:", len(short), "| main-group DQ/short:", len(dq_main))

R = Dl.pivot_table(index=["season", "date"], columns="strategy", values="r")
R = R.dropna(subset=["E0", "F4", "P1", "P2"])                 # 完整配對交易日


def caps(r, mt):
    up, dn = mt > 0, mt < 0
    return r[up].sum() / mt[up].sum(), r[dn].sum() / mt[dn].sum()


def dC(X, nm):
    dn = X["E0"].to_numpy() < 0
    if not dn.any():
        return np.nan
    return (X[nm].to_numpy()[dn] - X["F4"].to_numpy()[dn]).sum() / (-X["E0"].to_numpy()[dn].sum())


def draws(L, B_=10000, seed=20261215, by_season=False):
    """共用重抽索引；沒有 E0 下跌日的重抽不可估 → 重抽替代並記次數。"""
    n = len(R); rng = np.random.default_rng(seed); out, redo = [], 0
    e0 = R["E0"].to_numpy()
    if by_season:
        lv = R.index.get_level_values(0).to_numpy(); ss = np.unique(lv); groups = {s: np.where(lv == s)[0] for s in ss}
    while len(out) < B_:
        if by_season:
            idx = np.concatenate([groups[s] for s in rng.choice(ss, len(ss))])
        else:
            k = int(np.ceil(n / L)); st = rng.integers(0, n - L + 1, k); idx = (st[:, None] + np.arange(L)).ravel()[:n]
        if not (e0[idx] < 0).any():
            redo += 1; continue
        out.append(idx)
    return out, redo


def infer(nm, idxs):
    th = dC(R, nm); ts = np.array([dC(R.iloc[ix], nm) for ix in idxs])
    p = (1 + np.sum(ts - th >= th)) / (len(ts) + 1)                     # 虛無中心化單尾 p
    lo, hi = 2 * th - np.quantile(ts, .95), 2 * th - np.quantile(ts, .05)   # basic 90%
    return th, p, (lo, hi)


boots = {}
for L in (10, 5, 20):
    boots[f"L{L}"] = draws(L)
boots["season"] = draws(None, by_season=True)
rows = []
for nm in ["P1", "P2", "C1", "C2", "P1_30", "Frozen", "Hold"]:
    Cp, Cm = caps(R[nm], R["E0"]); Cp0, Cm0 = caps(R["F4"], R["E0"])
    x = Sn.pivot(index="season", columns="strategy", values="ret")
    row = dict(strategy=nm, dCminus=dC(R, nm), Cplus=Cp, Cminus=Cm, spread=Cp - Cm, Cplus_F4=Cp0, Cminus_F4=Cm0, spread_F4=Cp0 - Cm0,
               season_ret_diff=(x[nm] - x["F4"]).mean(), cost=Sn[Sn.strategy == nm].cost.mean(), turnover=Sn[Sn.strategy == nm].turnover.mean(),
               mean_cash=Sn[Sn.strategy == nm].mean_cash.mean(), dq=int(Sn[Sn.strategy == nm].dq.sum()))
    if nm in ("P1", "P2"):
        for key, (idxs, redo) in boots.items():
            th, p, ci = infer(nm, idxs)
            row.update({f"p_{key}": p, f"ci90_{key}_lo": ci[0], f"ci90_{key}_hi": ci[1], f"redo_{key}": redo})
    rows.append(row)
T = pd.DataFrame(rows)
pm = T.set_index("strategy").loc[["P1", "P2"], "p_L10"].sort_values(); adj, run = {}, 0
for r_, (k, p) in enumerate(pm.items()):
    run = max(run, min(1.0, p * (2 - r_))); adj[k] = run
T["p_holm"] = T.strategy.map(adj)
T["統計判定"] = np.where(T.p_holm.isna(), "", np.where(T.p_holm <= 0.10, "有正向改善證據", "正向改善證據不足"))
T["實務判定"] = np.where(T.p_holm.isna(), "", np.where(T.ci90_L10_lo >= 0.10, "個別區間支持達到實務門檻",
                        np.where(T.ci90_L10_hi < 0.10, "個別區間可排除預定幅度", "是否達標仍不確定")))
T["main_test_valid"] = STAGE == "test" and len(dq_main) == 0
T.to_csv(os.path.join(OUT, f"{STAGE}_e3_table.csv"), index=False, encoding="utf-8-sig")
print(T[["strategy", "dCminus", "Cplus", "Cminus", "spread", "season_ret_diff", "cost", "mean_cash", "p_L10", "p_holm", "ci90_L10_lo", "ci90_L10_hi", "統計判定", "實務判定"]].round(4).to_string())

# E4（修訂一）：Hold−Daily＝(Hold−Frozen)+(Frozen−Daily)，季為單位、整季 bootstrap
x = Sn.pivot(index="season", columns="strategy", values="ret"); x["Daily"] = x["F4"]
rng = np.random.default_rng(20261215); e4 = []
for a, b in (("Hold", "Daily"), ("Hold", "Frozen"), ("Frozen", "Daily")):
    d = (x[a] - x[b]).to_numpy(); bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(10000)]
    e4.append(dict(diff=f"{a}−{b}", mean=d.mean(), median=np.median(d), win=(d > 0).mean(), ci90_lo=np.quantile(bs, .05), ci90_hi=np.quantile(bs, .95),
                   cost_a=Sn[Sn.strategy == (a if a != "Daily" else "F4")].cost.mean(), cost_b=Sn[Sn.strategy == (b if b != "Daily" else "F4")].cost.mean()))
pd.DataFrame(e4).to_csv(os.path.join(OUT, f"{STAGE}_e4_table.csv"), index=False, encoding="utf-8-sig")
print(pd.DataFrame(e4).round(4).to_string())

# 情境（描述）：開賽前 F > 開發期第 70 百分位才用 P2，整季固定（開發期屬回溯描述）
fs = Sn[Sn.strategy == "F4"].set_index("season").F_start
cond = np.where(fs.reindex(x.index) > F_thr, x["P2"], x["F4"])
pd.DataFrame(dict(season=x.index, F_start=fs.reindex(x.index), cond_P2=cond, F4=x["F4"], P2=x["P2"])).to_csv(os.path.join(OUT, f"{STAGE}_cond_p2.csv"), index=False)
pd.Series({**stats, "F_thr_dev70": F_thr, "triggered": int((fs > F_thr).sum()), "cond_minus_F4": float((cond - x["F4"]).mean())}).to_csv(os.path.join(OUT, f"{STAGE}_meta.csv"))
print("cond-P2 − F4", float((cond - x["F4"]).mean()), "triggered", int((fs > F_thr).sum()))
