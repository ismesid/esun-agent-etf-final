"""
Phase 5 依 reports/EXPERIMENT_PREREGISTRATION.md 執行 (先驗證雜湊)。
輸出 outputs/p5/: seasons.csv (逐季), pairs.csv (成對差統計), decisions.json, continuous.csv, cost_sensitivity.csv, run.log
"""
import os, sys, json, hashlib, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
OUT = os.path.join(RV, "outputs", "p5")
PRE = os.path.join(RV, "reports", "EXPERIMENT_PREREGISTRATION.md")
h = hashlib.sha256(open(PRE, "rb").read()).hexdigest()
assert h == open(os.path.join(OUT, "PREREG_SHA256.txt")).read().split()[0], "preregistration changed!"
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig
LOG = open(os.path.join(OUT, "run.log"), "w", encoding="utf-8")
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); LOG.write(s + "\n"); LOG.flush()
say("prereg sha256 verified", h)
md, P = load_market("pit", "cash")
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
zero = np.where(md.eligible, 0.0, np.nan)
STRAT = {"E0": (zero, dict(lam=0.0)), "F4": (W["F4"], {}), "V3_WF": (W["V3_WF"], {}), "S4": (W["S4"], {}),
         "F4_minus_DY": (W["F4_minus_DY"], {}), "F4_minus_F_HOLD": (W["F4_minus_F_HOLD"], {}),
         "F4_minus_REV_YOY_Z": (W["F4_minus_REV_YOY_Z"], {}), "F4_minus_CNTD60": (W["F4_minus_CNTD60"], {}),
         "F4_N20": (W["F4"], dict(n=20))}
CFG = lambda **kw: EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **kw})


def seasons(first_decision, last_end):
    td = md.dates[md.dates >= pd.Timestamp(first_decision)]
    out = []
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end): break
        out.append((td[s], td[s + 24]))
    return out


def run_seasons(win, tag, extra_cost=0.0, names=None):
    rows = []
    for nm, (S, kw) in STRAT.items():
        if names and nm not in names: continue
        cfg = CFG(**kw, buy_cost=0.001425 + extra_cost, sell_cost=0.004425 + extra_cost)
        for a, b in win:
            o, _, st = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(window=tag, strategy=nm, decision=a.date(), end=b.date(), days=len(o), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1,
                             warns=int(o.warns.max()), invalid=int((~o.valid.astype(bool)).sum()), dq=bool(st.disqualified),
                             turnover=o.turnover.sum(), cost=o.cost.sum(), mean_cash=o.cash_ratio.mean(), mean_n=o.n.mean(),
                             first_day_cost=o.cost.iloc[0], unfilled=int(o.unfilled.sum()), budget_scaled=int((o.budget_scale < 1).sum())))
    return pd.DataFrame(rows)


def block_boot(d, B=10000, L=4, seed=20261018):
    d = np.asarray(d, float); n = len(d); rng = np.random.default_rng(seed); k = int(np.ceil(n / L)); m = np.empty(B)
    for b in range(B):
        st = rng.integers(0, n - L + 1, k); idx = (st[:, None] + np.arange(L)[None, :]).ravel()[:n]; m[b] = d[idx].mean()
    return m


MAIN = seasons("2019-12-31", "2024-12-31"); VIEW = seasons("2024-12-31", "2026-10-14")
say("main seasons", len(MAIN), MAIN[0][0].date(), "→", MAIN[-1][1].date(), "| viewed seasons", len(VIEW))
D = pd.concat([run_seasons(MAIN, "main_2020_2024"), run_seasons(VIEW, "viewed_2025_2026")], ignore_index=True)
D.to_csv(os.path.join(OUT, "seasons.csv"), index=False, encoding="utf-8-sig")
C = run_seasons(MAIN, "main_cost+0.3%", extra_cost=0.003, names={"E0", "F4", "V3_WF", "S4"})
C.to_csv(os.path.join(OUT, "cost_sensitivity.csv"), index=False, encoding="utf-8-sig")

summ = D.groupby(["window", "strategy"]).agg(n=("ret", "size"), mean=("ret", "mean"), median=("ret", "median"), sd=("ret", "std"),
                                             p10=("ret", lambda v: v.quantile(.1)), p90=("ret", lambda v: v.quantile(.9)), worst=("ret", "min"),
                                             warns=("warns", "sum"), dq=("dq", "sum"), turnover=("turnover", "mean"), cost=("cost", "mean"),
                                             cash=("mean_cash", "mean"), n_hold=("mean_n", "mean"), unfilled=("unfilled", "sum"))
summ.to_csv(os.path.join(OUT, "season_summary.csv"), encoding="utf-8-sig"); say(summ.round(4).to_string())

def pair(a, b, win="main_2020_2024", data=D):
    x = data[(data.window == win)].pivot(index="decision", columns="strategy", values="ret")
    d = (x[a] - x[b]).dropna(); bs = block_boot(d.values)
    return dict(pair=f"{a}-{b}", window=win, n=len(d), mean=d.mean(), median=d.median(), p10=d.quantile(.1), p90=d.quantile(.9), worst=d.min(),
                win_rate=(d > 0).mean(), ci90=(np.quantile(bs, .05), np.quantile(bs, .95)), ci95=(np.quantile(bs, .025), np.quantile(bs, .975)),
                p_one_sided=float((bs <= 0).mean()))
fam = [pair("F4", "E0"), pair("V3_WF", "E0"), pair("V3_WF", "F4"), pair("S4", "F4")]
ps = np.array([f["p_one_sided"] for f in fam]); o = np.argsort(ps); adj = np.empty(4); run = 0
for r, i in enumerate(o):
    run = max(run, min(1.0, ps[i] * (4 - r))); adj[i] = run
for f, a in zip(fam, adj): f["p_holm"] = float(a)
diag = [pair("F4", f"F4_minus_{k}") for k in ("DY", "F_HOLD", "REV_YOY_Z", "CNTD60")] + [pair("F4_N20", "F4")]
viewed = [pair(a, b, "viewed_2025_2026") for a, b in [("F4", "E0"), ("V3_WF", "E0"), ("V3_WF", "F4"), ("S4", "F4")]]
cost = [pair(a, b, "main_cost+0.3%", C) for a, b in [("F4", "E0"), ("V3_WF", "E0"), ("V3_WF", "F4"), ("S4", "F4")]]
PR = pd.DataFrame([dict(f, family="primary") for f in fam] + [dict(f, family="diagnostic") for f in diag] +
                  [dict(f, family="viewed") for f in viewed] + [dict(f, family="cost+0.3%") for f in cost])
PR.to_csv(os.path.join(OUT, "pairs.csv"), index=False, encoding="utf-8-sig"); say(PR.drop(columns=["ci90"]).round(4).to_string())

S = summ.loc["main_2020_2024"]
ann_turn = lambda nm: S.loc[nm, "turnover"]
def passes(f, extra=True):
    return f["mean"] >= 0.002 and f["p_holm"] < 0.05 and f["p10"] >= -0.010 and (f["worst"] >= -0.03 if extra else True)
costd = {c["pair"]: c for c in cost}
s4 = fam[3]
dec = dict(
    H1_F4_vs_E0=dict(pass_=passes(fam[0], False), **{k: fam[0][k] for k in ("mean", "p_holm", "p10")}),
    selection_mechanism=dict(pass_=passes(fam[1], False) and passes(fam[2], False), H2=passes(fam[1], False), H3=passes(fam[2], False)),
    switch_to_S4=dict(pass_=passes(s4) and S.loc["S4", "warns"] <= S.loc["F4", "warns"] and ann_turn("S4") <= 1.5 * ann_turn("F4") and costd["S4-F4"]["mean"] > 0,
                      mean=s4["mean"], p_holm=s4["p_holm"], p10=s4["p10"], worst=s4["worst"], cost_adj_mean=costd["S4-F4"]["mean"],
                      warns_S4=int(S.loc["S4", "warns"]), warns_F4=int(S.loc["F4", "warns"]), turnover_ratio=ann_turn("S4") / ann_turn("F4")),
)
json.dump(dec, open(os.path.join(OUT, "decisions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
say(json.dumps(dec, ensure_ascii=False, indent=1, default=float))

# 連續回放 (描述)
ann = lambda r: (1 + r).prod() ** (252 / len(r)) - 1
cont = []
for nm in ("E0", "F4", "V3_WF", "S4"):
    S_, kw = STRAT[nm]
    o, _, _ = simulate(md, S_, "2019-12-31", "2024-12-31", CFG(**kw), dividend_mode="research_total_return", stop_on_dq=False)
    nav = (1 + o.ret).cumprod()
    cont.append(dict(strategy=nm, ann=ann(o.ret), mdd=float((nav / nav.cummax() - 1).min()), warns=int(o.warns.max()),
                     turnover=o.turnover.sum() * 252 / len(o), **{f"y{y}": float((1 + g.ret).prod() - 1) for y, g in o.groupby(o.index.year)}))
CT = pd.DataFrame(cont); CT.to_csv(os.path.join(OUT, "continuous.csv"), index=False); say(CT.round(4).to_string())
say("done")
