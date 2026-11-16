"""
P10 事後自我檢驗 (計畫 v2 §7.3; 沿用 v1 A1–A13)。用法: python scripts/p10_audit_post.py --exp C|A --trial k
不讀 sealed/ 的績效欄位 (A4 只比對 E0、F4 基準)。輸出 outputs/p10/AUDIT_<exp>_trial_k.json / .md
"""
import argparse, glob, hashlib, json, os, re, subprocess, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p10_common as PC

ap = argparse.ArgumentParser(); ap.add_argument("--exp", required=True, choices=["C", "A"]); ap.add_argument("--trial", required=True, type=int)
args = ap.parse_args(); E = args.exp
SEAL = os.path.join(PC.OUT, "sealed", f"{E}_trial_{args.trial}"); A = {}
rc = subprocess.run([sys.executable, "scripts/p10_freeze_code.py", "--check", "--exp", E], cwd=RV, capture_output=True, text=True)
try:
    plan_ok = bool(PC.verify_plan())
except Exception:
    plan_ok = False
A["A1"] = dict(plan_ok=plan_ok, code=rc.stdout.strip()[:300], pass_=plan_ok and rc.returncode == 0)
K = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy"], encoding="utf-8-sig")
cnt = K.groupby(["window", "strategy"]).size().unstack(0); nstrat = 8 if E == "C" else 8
A["A2"] = dict(n_strategies=int(cnt.shape[0]), pass_=cnt.shape[0] == nstrat and (cnt["main_2020_2024"] == 48).all() and (cnt["viewed_2025_2026"] == 17).all())
from src.engine.data import load_market
md, _ = load_market("pit", "cash"); dates = md.dates
SC = pd.read_pickle(os.path.join(PC.OUT, "scores_c.pkl" if E == "C" else "scores_a.pkl"))["scores"]
FOLDS = [(str(y), f"{y}-01-01", f"{y}-12-31") for y in range(2020, 2025)] + [("2025-26_viewed", "2025-01-01", "2026-10-14")]
test = np.zeros(len(dates), bool)
for _, a, b in FOLDS: test |= (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))
el = md.eligible.copy(); el[el.sum(1) < 30] = False
a3 = {}
for k, S in SC.items():
    fin = ~np.isnan(S)
    a3[k] = dict(outside=int(fin[~test].sum()), cov=min(float(fin[(dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))].sum() /
                                                              max(el[(dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))].sum(), 1)) for _, a, b in FOLDS))
A["A3"] = dict(items=a3, pass_=all(v["outside"] == 0 and v["cov"] >= 0.95 for v in a3.values()))
X = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig")
X = X[X.strategy.isin(["E0", "F4"])]; X["decision"] = X.decision.astype(str)
O = pd.read_csv(os.path.join(RV, "outputs", "p5", "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig"); O["decision"] = O.decision.astype(str)
J = X.merge(O, on=["window", "strategy", "decision"], suffixes=("", "_p5"))
A["A4"] = dict(n=len(J), pass_=len(J) == 130 and float((J.ret - J.ret_p5).abs().max()) < 1e-9)
# A5 重現性: 抽一折重跑
rng = np.random.default_rng(args.trial); fi = int(rng.integers(0, 6))
if E == "C":
    from src.research import p10_c as CC
    env = CC.CEnv(); o = CC.run_fold(env, CC.FOLDS[fi]); new = o["S"]; key = "F4_EW"; tm = np.zeros(env.T, bool); tm[o["test"]] = True
else:
    from src.research import p9_models as MD, p10_a as PA
    D = PA.load_h20(MD.load_data(md, PC.feature_list("model235"))); Xr = MD.ranked_features(D); Y = MD.ranked_label(D["y20"], D["el"])
    from src.research.p9_funnel import FOLDS as FF
    o = PA.run_fold(Xr, Y, D, FF[fi]); new = o["scores"]["LGB_HL"]; key = "LGB_HL"
    tm = (dates >= pd.Timestamp(FF[fi][2])) & (dates <= pd.Timestamp(FF[fi][3]))
h = lambda S: hashlib.sha256(np.nan_to_num(S[tm], nan=-9e9).tobytes()).hexdigest()
A["A5"] = dict(fold=fi, pass_=h(new) == h(SC[key]))
src = open(os.path.join(RV, "scripts", "p10_evaluate.py"), encoding="utf-8").read()
A["A6"] = dict(pass_=all(s in src for s in ['dividend_mode="official"', "0.001425 + extra_cost", "0.004425 + extra_cost", "robust_sell_failures=1", "lam=1.0, n=22"]))
A["A9"] = dict(pass_=all(s in src for s in ["B=10000", "L=4", "seed=20261018"]))
TL = pd.read_csv(os.path.join(PC.OUT, "trial_log.csv"), encoding="utf-8"); A["A10"] = dict(n=len(TL), pass_=len(TL) > 0)
PRf = pd.read_csv(os.path.join(SEAL, "pairs.csv"), usecols=["family", "window"], encoding="utf-8-sig")
A["A11"] = dict(pass_=bool((PRf[PRf.family == "decision"].window == "main_2020_2024").all()))
logs = glob.glob(os.path.join(PC.OUT, "logs", f"{E}*_produce*.log")) + glob.glob(os.path.join(PC.OUT, "logs", f"{E}*_evaluate*.log"))
leak = {os.path.basename(p): re.findall(r"-?\d+\.\d+", open(p, encoding="utf-8", errors="replace").read())[:5] for p in logs}
leak = {k: v for k, v in leak.items() if v}
A["A13"] = dict(logs=[os.path.basename(p) for p in logs], decimals=leak, pass_=bool(logs) and not leak)
keys = ["A1", "A2", "A3", "A4", "A5", "A6", "A9", "A10", "A11", "A13"]
A["ALL_PASS"] = all(A[k]["pass_"] for k in keys)
PC.write_json(f"AUDIT_{E}_trial_{args.trial}.json", A)
open(os.path.join(PC.OUT, f"AUDIT_{E}_trial_{args.trial}.md"), "w", encoding="utf-8", newline="\n").write(
    f"# AUDIT {E} trial {args.trial}\n\n| 項目 | 結果 |\n|---|---|\n" + "".join(f"| {k} | {'PASS' if A[k]['pass_'] else 'FAIL'} |\n" for k in keys) +
    f"| A7 | 開封後 |\n| A12 | 報告後 |\n\nALL_PASS = {A['ALL_PASS']}\n")
PC.trial_log(f"{E}-S6", "PASS" if A["ALL_PASS"] else "FAIL", trial=args.trial, reason=";".join(k for k in keys if not A[k]["pass_"]))
print(E, "S6", {k: A[k]["pass_"] for k in keys}, "ALL_PASS", A["ALL_PASS"], flush=True)
sys.exit(0 if A["ALL_PASS"] else 1)
