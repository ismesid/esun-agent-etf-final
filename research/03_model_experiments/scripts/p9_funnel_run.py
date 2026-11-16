"""
P9 原漏斗執行 (每個變體獨立行程)。用途:
  S2 R3a : --variant full          完整候選、不傳 pool → 須重現 outputs/p3/fold_manifest.csv
  S2 R3b : --variant tej_pool      237 個, pool= 介面
           --variant tej_subset    237 個, 依位置同步取子集 (並抽查 Q/CORR 子矩陣與 RK 重算一致)
  S2 R3c : --variant tej_a101 --check-only   A101 覆寫生效 (ROLE、TT)
  S4     : --variant tej / tej_a101           正式產出 (分數只寫入 outputs/p9/, 不印任何績效)
輸出 outputs/p9/funnel_<variant>.pkl
"""
import argparse, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.research import p9_funnel as FN

ap = argparse.ArgumentParser()
ap.add_argument("--variant", required=True, choices=["full", "tej_pool", "tej_subset", "tej", "tej_a101"])
ap.add_argument("--check-only", action="store_true")
args = ap.parse_args()
PC.verify_plan()
t0 = time.time()
tej = PC.feature_list("tej237")
pool = None if args.variant == "full" else tej
G = FN.load(pool=pool, subset=args.variant == "tej_subset", a101_main=args.variant == "tej_a101")
md = G["md"]
print(f"loaded {args.variant} in {time.time() - t0:.0f}s; names {len(G['names'])} MAINC {len(G['MAINC'])}", flush=True)

# EL_SEL 與引擎可選池一致 (計畫 §5.6)
start = int(np.searchsorted(G["dates"].values, np.datetime64("2018-08-01")))
assert np.array_equal(G["EL_SEL"][start:], md.eligible[start:]), "EL_SEL != md.eligible"
checks = {"el_sel_equals_engine": True}

if args.variant == "tej_a101":
    a101 = [n for n in G["names"] if n.startswith("A101_") and n in set(tej)]
    bad_role = [n for n in a101 if not (G["ROLE"][n][2] == "主要候選" and G["ROLE"][n][3])]
    bad_tt = [n for n in a101 if (n, 1) not in G["TT"] or np.all(np.isnan(G["TT"][(n, 1)]))]
    checks.update(a101_n=len(a101), a101_bad_role=bad_role, a101_bad_tt=bad_tt, a101_in_mainc=sum(n in G["MAINC"] for n in a101))
    assert not bad_role and not bad_tt, checks
    print("R3c", checks, flush=True)

if args.variant == "tej_subset":                    # 抽查: 子集後的 Q / CORR 與由原始因子重算一致 (位置對齊)
    from common import eligible
    P, F = G["P"], G["F"]; el = eligible(P, universe=G["C"].UNIVERSE)
    lab5 = (P["avwap"].shift(-1 - G["C"].H_MAIN) / P["avwap"].shift(-1) - 1).where(el)
    rng = np.random.default_rng(20261021); pick = list(rng.choice(G["names"], 5, replace=False))
    CD = G["CD"]; ks = [len(CD) // 3, 2 * len(CD) // 3]; days = [ks[0] * 5, ks[1] * 5]
    err = 0.0
    R = {n: F[n].astype(float).where(el).rank(axis=1, pct=True) for n in pick}
    for n in pick:
        j = G["names"].index(n); g = np.ceil(R[n] * 5).clip(1, 5)
        for d in days:
            q = np.array([lab5.iloc[d].where(g.iloc[d] == k).mean() for k in range(1, 6)])
            err = max(err, float(np.nanmax(np.abs(q - G["Q"][d, j, :]))))
    for k, d in zip(ks, days):
        M = np.vstack([R[n].iloc[d].to_numpy() for n in pick]); ok = ~np.isnan(M)
        Mc = np.where(ok, M - np.nanmean(M, 1, keepdims=True), 0.0); cov = Mc @ Mc.T; nrm = np.sqrt(np.diag(cov))
        Cm = cov / np.outer(nrm, nrm); ix = [G["names"].index(n) for n in pick]
        err = max(err, float(np.nanmax(np.abs(Cm - G["CORR"][k][np.ix_(ix, ix)]))))
    checks.update(subset_spotcheck_factors=pick, subset_spotcheck_maxerr=err)
    print("R3b spot-check max err", err, flush=True)
    assert err < 1e-5, err

if args.check_only:
    pd.to_pickle(dict(variant=args.variant, checks=checks), os.path.join(PC.OUT, f"funnel_{args.variant}_check.pkl"))
    sys.exit(0)

run_pool = tej if args.variant in ("tej_pool", "tej", "tej_a101") else None
rec, gates, S = FN.run_folds(G, pool=run_pool)
pd.to_pickle(dict(variant=args.variant, folds=rec, gates=gates, scores=S, dates=G["dates"], codes=G["codes"], checks=checks,
                  plan_sha256=PC.verify_plan()), os.path.join(PC.OUT, f"funnel_{args.variant}.pkl"))
print(f"done {args.variant} {time.time() - t0:.0f}s", flush=True)
