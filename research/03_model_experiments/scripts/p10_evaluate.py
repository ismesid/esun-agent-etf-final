"""
P10 引擎評估 (計畫 v2 §5; 引擎、賽季、成本、bootstrap 同 v1)。用法: python scripts/p10_evaluate.py --exp C|A --trial k
只寫入 outputs/p10/sealed/<exp>_trial_k/; 畫面只印進度與筆數。
"""
import argparse, json, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p10_common as PC
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig

ap = argparse.ArgumentParser(); ap.add_argument("--exp", required=True, choices=["C", "A"]); ap.add_argument("--trial", required=True, type=int)
args = ap.parse_args(); PC.verify_plan(); t0 = time.time()
SEAL = os.path.join(PC.OUT, "sealed", f"{args.exp}_trial_{args.trial}"); assert not os.path.exists(SEAL), SEAL; os.makedirs(SEAL)
md, _ = load_market("pit", "cash")
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
STRAT = {"E0": (np.where(md.eligible, 0.0, np.nan), dict(lam=0.0)), "F4": (W["F4"], {})}
if args.exp == "C":
    M = pd.read_pickle(os.path.join(PC.OUT, "scores_c.pkl"))["scores"]; DEC = "F4_EW"
else:
    M = pd.read_pickle(os.path.join(PC.OUT, "scores_a.pkl"))["scores"]; DEC = "LGB_HL"
    M["LGB_SCORE_v1"] = pd.read_pickle(os.path.join(RV, "outputs", "p9", "scores_models.pkl"))["scores"]["LGB_SCORE"]
STRAT.update({k: (v, {}) for k, v in M.items()})
CFG = lambda **kw: EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **kw})


def run_seasons(win, tag, extra_cost=0.0):
    rows = []
    for nm, (S, kw) in STRAT.items():
        cfg = CFG(**kw, buy_cost=0.001425 + extra_cost, sell_cost=0.004425 + extra_cost)
        for a, b in win:
            o, _, st = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(window=tag, strategy=nm, decision=a.date(), end=b.date(), days=len(o), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1,
                             warns=int(o.warns.max()), invalid=int((~o.valid.astype(bool)).sum()), dq=bool(st.disqualified),
                             turnover=o.turnover.sum(), cost=o.cost.sum(), mean_cash=o.cash_ratio.mean(), mean_n=o.n.mean(), unfilled=int(o.unfilled.sum())))
        print(f"{tag} {nm} seasons {len(win)} ({time.time() - t0:.0f}s)", flush=True)
    return pd.DataFrame(rows)


def block_boot(d, B=10000, L=4, seed=20261018):
    d = np.asarray(d, float); n = len(d); rng = np.random.default_rng(seed); k = int(np.ceil(n / L)); m = np.empty(B)
    for b in range(B):
        st = rng.integers(0, n - L + 1, k); idx = (st[:, None] + np.arange(L)[None, :]).ravel()[:n]; m[b] = d[idx].mean()
    return m


MAIN = PC.seasons(md.dates, "2019-12-31", "2024-12-31"); VIEW = PC.seasons(md.dates, "2024-12-31", "2026-10-14")
D = pd.concat([run_seasons(MAIN, "main_2020_2024"), run_seasons(VIEW, "viewed_2025_2026")], ignore_index=True)
C = run_seasons(MAIN, "main_cost", extra_cost=0.003)
D.to_csv(os.path.join(SEAL, "seasons.csv"), index=False, encoding="utf-8-sig"); C.to_csv(os.path.join(SEAL, "cost_sensitivity.csv"), index=False, encoding="utf-8-sig")


def pair(a, b, win="main_2020_2024", data=D):
    x = data[data.window == win].pivot(index="decision", columns="strategy", values="ret")
    d = (x[a] - x[b]).dropna(); bs = block_boot(d.values)
    return dict(pair=f"{a}-{b}", window=win, n=len(d), mean=d.mean(), median=d.median(), sd=d.std(), p10=d.quantile(.1), p90=d.quantile(.9),
                worst=d.min(), win_rate=(d > 0).mean(), ci95_lo=np.quantile(bs, .025), ci95_hi=np.quantile(bs, .975),
                p_one_sided=float((bs <= 0).mean()))


dec = pair(DEC, "F4"); others = [k for k in M if k != DEC]
desc = [pair(k, "F4") for k in others] + [pair(k, "E0") for k in [DEC, "F4"] + others]
if args.exp == "C":
    desc += [pair("F4_EW", "F4_EW_fixedinf")]
else:
    desc += [pair("LGB_HL", "LGB_HL_fixedinf"), pair("LGB_HL_fixedinf", "LGB_SCORE_v1")]
viewed = [pair(DEC, "F4", "viewed_2025_2026"), pair(DEC, "E0", "viewed_2025_2026")]
cost = [pair(DEC, "F4", "main_cost", C)]
PR = pd.DataFrame([dict(dec, family="decision")] + [dict(f, family="descriptive") for f in desc] + [dict(f, family="viewed") for f in viewed] +
                  [dict(f, family="cost") for f in cost])
PR.to_csv(os.path.join(SEAL, "pairs.csv"), index=False, encoding="utf-8-sig")
S = D[D.window == "main_2020_2024"].groupby("strategy").agg(warns=("warns", "sum"), turnover=("turnover", "mean"), dq=("dq", "sum"), invalid=("invalid", "sum"))
common = dict(p10_ge_m1=dec["p10"] >= -0.010, worst_ge_m3=dec["worst"] >= -0.03, warns_le_F4=bool(S.loc[DEC, "warns"] <= S.loc["F4", "warns"]),
              turnover_le_1_5x=bool(S.loc[DEC, "turnover"] <= 1.5 * S.loc["F4", "turnover"]), cost_mean_gt_0=cost[0]["mean"] > 0)
if args.exp == "C":
    gates = dict(mean_ge_0_10=dec["mean"] >= 0.001, ci95_lo_ge_m0_10=dec["ci95_lo"] >= -0.001, **common)
else:
    gates = dict(mean_ge_0_20=dec["mean"] >= 0.002, p_lt_0_025=dec["p_one_sided"] < 0.025, **common)
decision = dict(exp=args.exp, candidate=DEC, pass_=all(gates.values()), gates=gates)
json.dump(decision, open(os.path.join(SEAL, "decisions.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
          default=lambda o: o.item() if hasattr(o, "item") else str(o))
S[["warns", "dq", "invalid"]].to_csv(os.path.join(SEAL, "counts_main.csv"), encoding="utf-8-sig")
PC.trial_log(f"{args.exp}-S5", "SEALED", trial=args.trial, reason=f"{len(D)} season rows")
print(f"sealed {args.exp}_trial_{args.trial}: {len(D)} season rows, {len(PR)} pairs ({time.time() - t0:.0f}s)", flush=True)
