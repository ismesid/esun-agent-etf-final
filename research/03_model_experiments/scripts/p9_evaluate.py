"""
P9 S6: 引擎評估 (計畫 §6), 結果密封。用法: python scripts/p9_evaluate.py --trial k
只寫入 outputs/p9/sealed/trial_k/; 畫面只印進度與筆數, 不印任何報酬或統計量 (A13)。
與 Phase 5 相同: 賽季切法、EngineConfig、成本、移動區塊 bootstrap (區塊 4、10,000 次、種子 20261018)、Holm、門檻。
"""
import argparse, json, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig

ap = argparse.ArgumentParser(); ap.add_argument("--trial", required=True, type=int); args = ap.parse_args()
PC.verify_plan(); t0 = time.time()
SEAL = os.path.join(PC.OUT, "sealed", f"trial_{args.trial}"); assert not os.path.exists(SEAL), f"{SEAL} 已存在 (每次試驗用新編號)"
os.makedirs(SEAL)
md, _ = load_market("pit", "cash")
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
M = pd.read_pickle(os.path.join(PC.OUT, "scores_models.pkl"))["scores"]
V = {k: pd.read_pickle(os.path.join(PC.OUT, f"funnel_{k}.pkl"))["scores"] for k in ("tej", "tej_a101")}
STRAT = {"E0": (np.where(md.eligible, 0.0, np.nan), dict(lam=0.0)), "F4": (W["F4"], {}), "V3_WF": (W["V3_WF"], {}),
         "V3_TEJ": (V["tej"], {}), "V3_TEJ_A101": (V["tej_a101"], {}),
         **{k: (M[k], {}) for k in ("LGB_SEL", "LGB_SCORE", "EN_SEL", "EN_SCORE", "ENS", "LGB_SCORE_noCS")}}
CFG = lambda **kw: EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **kw})


def seasons(first_decision, last_end):
    td = md.dates[md.dates >= pd.Timestamp(first_decision)]; out = []
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end): break
        out.append((td[s], td[s + 24]))
    return out


def run_seasons(win, tag, extra_cost=0.0):
    rows = []
    for nm, (S, kw) in STRAT.items():
        cfg = CFG(**kw, buy_cost=0.001425 + extra_cost, sell_cost=0.004425 + extra_cost)
        for a, b in win:
            o, _, st = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(window=tag, strategy=nm, decision=a.date(), end=b.date(), days=len(o), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1,
                             warns=int(o.warns.max()), invalid=int((~o.valid.astype(bool)).sum()), dq=bool(st.disqualified),
                             turnover=o.turnover.sum(), cost=o.cost.sum(), mean_cash=o.cash_ratio.mean(), mean_n=o.n.mean(),
                             unfilled=int(o.unfilled.sum())))
        print(f"{tag} {nm} seasons {len(win)} ({time.time() - t0:.0f}s)", flush=True)
    return pd.DataFrame(rows)


def block_boot(d, B=10000, L=4, seed=20261018):
    d = np.asarray(d, float); n = len(d); rng = np.random.default_rng(seed); k = int(np.ceil(n / L)); m = np.empty(B)
    for b in range(B):
        st = rng.integers(0, n - L + 1, k); idx = (st[:, None] + np.arange(L)[None, :]).ravel()[:n]; m[b] = d[idx].mean()
    return m


MAIN = seasons("2019-12-31", "2024-12-31"); VIEW = seasons("2024-12-31", "2026-10-14")
D = pd.concat([run_seasons(MAIN, "main_2020_2024"), run_seasons(VIEW, "viewed_2025_2026")], ignore_index=True)
C = run_seasons(MAIN, "main_cost+0.3%", extra_cost=0.003)
D.to_csv(os.path.join(SEAL, "seasons.csv"), index=False, encoding="utf-8-sig")
C.to_csv(os.path.join(SEAL, "cost_sensitivity.csv"), index=False, encoding="utf-8-sig")


def pair(a, b, win="main_2020_2024", data=D):
    x = data[data.window == win].pivot(index="decision", columns="strategy", values="ret")
    d = (x[a] - x[b]).dropna(); bs = block_boot(d.values)
    return dict(pair=f"{a}-{b}", window=win, n=len(d), mean=d.mean(), median=d.median(), sd=d.std(), p10=d.quantile(.1), p90=d.quantile(.9),
                worst=d.min(), win_rate=(d > 0).mean(), ci90_lo=np.quantile(bs, .05), ci90_hi=np.quantile(bs, .95),
                ci95_lo=np.quantile(bs, .025), ci95_hi=np.quantile(bs, .975), p_one_sided=float((bs <= 0).mean()))


def holm(fam):
    ps = np.array([f["p_one_sided"] for f in fam]); o = np.argsort(ps); m = len(ps); run = 0; adj = np.empty(m)
    for r, i in enumerate(o):
        run = max(run, min(1.0, ps[i] * (m - r))); adj[i] = run
    for f, a_ in zip(fam, adj): f["p_holm"] = float(a_)
    return fam


dec_fam = holm([pair("LGB_SCORE", "F4"), pair("LGB_SEL", "F4")])                 # H1, H2
res_fam = holm([pair("LGB_SCORE", "V3_TEJ"), pair("LGB_SEL", "V3_TEJ")])          # H3, H4
others = [n for n in STRAT if n not in ("E0", "F4")]
desc = [pair(n, "F4") for n in others if n not in ("LGB_SCORE", "LGB_SEL")] + [pair(n, "E0") for n in STRAT if n != "E0"] + \
       [pair("V3_TEJ", "V3_WF"), pair("V3_TEJ_A101", "V3_TEJ"), pair("LGB_SCORE_noCS", "LGB_SCORE")]
viewed = [pair(a, b, "viewed_2025_2026") for a, b in [("LGB_SCORE", "F4"), ("LGB_SEL", "F4"), ("LGB_SCORE", "V3_TEJ"), ("LGB_SEL", "V3_TEJ"),
                                                       ("V3_TEJ", "E0"), ("F4", "E0")]]
cost = [pair(a, b, "main_cost+0.3%", C) for a, b in [("LGB_SCORE", "F4"), ("LGB_SEL", "F4"), ("LGB_SCORE", "V3_TEJ"), ("LGB_SEL", "V3_TEJ")]]
PR = pd.DataFrame([dict(f, family="decision") for f in dec_fam] + [dict(f, family="research") for f in res_fam] +
                  [dict(f, family="descriptive") for f in desc] + [dict(f, family="viewed") for f in viewed] + [dict(f, family="cost+0.3%") for f in cost])
PR.to_csv(os.path.join(SEAL, "pairs.csv"), index=False, encoding="utf-8-sig")

S = D[D.window == "main_2020_2024"].groupby("strategy").agg(warns=("warns", "sum"), turnover=("turnover", "mean"), dq=("dq", "sum"),
                                                              invalid=("invalid", "sum"))
costd = {c["pair"]: c for c in cost}
def gate_decision(f):
    nm = f["pair"].split("-")[0]
    return dict(mean_ge_0_20=f["mean"] >= 0.002, holm_lt_0_05=f["p_holm"] < 0.05, p10_ge_m1=f["p10"] >= -0.010, worst_ge_m3=f["worst"] >= -0.03,
                warns_le_F4=bool(S.loc[nm, "warns"] <= S.loc["F4", "warns"]), turnover_le_1_5x=bool(S.loc[nm, "turnover"] <= 1.5 * S.loc["F4", "turnover"]),
                cost_mean_gt_0=costd[f["pair"]]["mean"] > 0)
def gate_research(f):
    return dict(mean_ge_0_20=f["mean"] >= 0.002, holm_lt_0_05=f["p_holm"] < 0.05, p10_ge_m1=f["p10"] >= -0.010)
dec = {}
for f, h in zip(dec_fam, ("H1", "H2")):
    g = gate_decision(f); dec[h] = dict(pair=f["pair"], pass_=all(g.values()), gates=g)
for f, h in zip(res_fam, ("H3", "H4")):
    g = gate_research(f); dec[h] = dict(pair=f["pair"], pass_=all(g.values()), gates=g)
dec["switch_to"] = ("LGB_SEL" if dec["H2"]["pass_"] else "LGB_SCORE" if dec["H1"]["pass_"] else "keep_F4")

# SPA (描述): 8 個非基準策略對 F4, 損失 = −季報酬差
try:
    from arch.bootstrap import SPA
    x = D[D.window == "main_2020_2024"].pivot(index="decision", columns="strategy", values="ret")
    cand = ["V3_TEJ", "V3_TEJ_A101", "LGB_SEL", "LGB_SCORE", "EN_SEL", "EN_SCORE", "ENS", "LGB_SCORE_noCS"]
    spa = SPA(-x["F4"].to_numpy(), -x[cand].to_numpy(), reps=10000, block_size=4, bootstrap="stationary", seed=20261018)
    spa.compute(); dec["SPA"] = dict(pvalues={k: float(v) for k, v in spa.pvalues.items()}, candidates=cand)
except Exception as e:
    dec["SPA"] = dict(error=repr(e))
json.dump(dec, open(os.path.join(SEAL, "decisions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
S[["warns", "dq", "invalid"]].to_csv(os.path.join(SEAL, "counts_main.csv"), encoding="utf-8-sig")   # 只含次數類 (A6 可讀)
PC.trial_log("S6", "SEALED", trial=args.trial, reason=f"{len(D)} season rows")
print(f"S6 sealed trial_{args.trial}: {len(D)} season rows, {len(PR)} pairs ({time.time() - t0:.0f}s)", flush=True)
