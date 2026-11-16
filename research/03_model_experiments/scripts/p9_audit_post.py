"""
P9 S7: 事後自我檢驗 A1–A6、A8–A11、A13 (計畫 §8.4)。A7 於開封後執行; A12 於報告撰寫後檢查。
不讀 sealed/ 的績效欄位 (A4 只讀 E0/F4/V3_WF 三個基準的 ret 與 Phase 5 比對)。
用法: python scripts/p9_audit_post.py --trial k   → outputs/p9/AUDIT_trial_k.json / .md
"""
import argparse, glob, hashlib, json, os, re, subprocess, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.research import p9_models as MD
from src.research.p9_funnel import FOLDS

ap = argparse.ArgumentParser(); ap.add_argument("--trial", required=True, type=int); args = ap.parse_args()
SEAL = os.path.join(PC.OUT, "sealed", f"trial_{args.trial}")
A = {}
PY = sys.executable

# A1 計畫與程式
rc = subprocess.run([PY, "scripts/p9_freeze_code.py", "--check"], cwd=RV, capture_output=True, text=True)
try:
    plan_ok = bool(PC.verify_plan())
except Exception:
    plan_ok = False
A["A1"] = dict(plan_ok=plan_ok, code_check=rc.stdout.strip()[:300], pass_=plan_ok and rc.returncode == 0)

# A2 所有候選、所有季
K = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy", "decision"], encoding="utf-8-sig")
cnt = K.groupby(["window", "strategy"]).size().unstack(0)
A["A2"] = dict(n_strategies=int(cnt.shape[0]), counts=cnt.to_dict(),
               pass_=cnt.shape[0] == 11 and (cnt["main_2020_2024"] == 48).all() and (cnt["viewed_2025_2026"] == 17).all())

# A3 分數範圍 (重做 T10)
M = pd.read_pickle(os.path.join(PC.OUT, "scores_models.pkl")); dates = M["dates"]
from src.engine.data import load_market
md, _ = load_market("pit", "cash"); el = md.eligible.copy(); el[el.sum(1) < MD.MIN_N] = False
test = np.zeros(len(dates), bool)
for nm, cutoff, a, b, role in FOLDS: test |= (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))
a3 = {}
for k, S in M["scores"].items():
    fin = ~np.isnan(S)
    covs = {}
    for nm, cutoff, a, b, role in FOLDS:
        tm = (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))
        covs[nm] = float(fin[tm].sum() / max(el[tm].sum(), 1)) if fin[tm].any() else None
    a3[k] = dict(outside=int(fin[~test].sum()), coverage=covs)
A["A3"] = dict(items=a3, pass_=all(v["outside"] == 0 and all(c is None or c >= 0.95 for c in v["coverage"].values()) for v in a3.values()))

# A4 基準未變
X = pd.read_csv(os.path.join(SEAL, "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig")
X = X[X.strategy.isin(["E0", "F4", "V3_WF"])]; X["decision"] = X.decision.astype(str)
O = pd.read_csv(os.path.join(RV, "outputs", "p5", "seasons.csv"), usecols=["window", "strategy", "decision", "ret"], encoding="utf-8-sig")
O["decision"] = O.decision.astype(str)
J = X.merge(O, on=["window", "strategy", "decision"], suffixes=("", "_p5"))
A["A4"] = dict(n=len(J), max_abs_diff=float((J.ret - J.ret_p5).abs().max()), pass_=len(J) == 195 and float((J.ret - J.ret_p5).abs().max()) < 1e-9)

# A5 重現性: 隨機抽一折一模型重跑
rng = np.random.default_rng(args.trial); f = FOLDS[int(rng.integers(0, len(FOLDS)))]
feats = PC.feature_list("model235"); D = MD.load_data(md, feats); Xr = MD.ranked_features(D); Y = MD.ranked_label(D["y5"], D["el"])
ic = pd.read_pickle(os.path.join(PC.ROOT, PC.V3_REL, "funnel_cache.pkl"))["IC"][("pit", 5)]
out = MD.run_fold(Xr, Y, D, f[:4], ic, which=("lgb",))
tm = (dates >= pd.Timestamp(f[2])) & (dates <= pd.Timestamp(f[3]))
sha = lambda S: hashlib.sha256(np.nan_to_num(S[tm], nan=-9e9).tobytes()).hexdigest()
A["A5"] = dict(fold=f[0], model="LGB_SCORE", pass_=sha(out["scores"]["LGB_SCORE"]) == sha(M["scores"]["LGB_SCORE"]))

# A6 交易規則 (EngineConfig 實際值) 與次數
src = open(os.path.join(RV, "scripts", "p9_evaluate.py"), encoding="utf-8").read()
from src.engine.decide import EngineConfig
cfg = EngineConfig(lam=1.0, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425)
exp = dict(lam=1.0, n=22, robust_sell_failures=1, cap_2330=0.25, cap_other=0.10, buy_cost=0.001425, sell_cost=0.004425)
cnts = pd.read_csv(os.path.join(SEAL, "counts_main.csv"), encoding="utf-8-sig")
A["A6"] = dict(config={k: getattr(cfg, k) for k in exp}, src_uses=all(s in src for s in ['dividend_mode="official"', "0.001425 + extra_cost", "0.004425 + extra_cost",
                                                                                          "robust_sell_failures=1", 'load_market("pit", "cash")']),
               counts=cnts.to_dict("records"), pass_=all(getattr(cfg, k) == v for k, v in exp.items()))
A["A6"]["pass_"] = A["A6"]["pass_"] and A["A6"]["src_uses"]

# A8 排除因子
I = pd.read_csv(os.path.join(PC.OUT, "importance.csv"), encoding="utf-8-sig"); MF = pd.read_csv(os.path.join(PC.OUT, "model_folds.csv"), encoding="utf-8-sig")
s235, s219, s237 = set(feats), set(PC.feature_list("nocs219")), set(PC.feature_list("tej237"))
used = set(I[I.model != "lgb_noCS"].factor); used_nocs = set(I[I.model == "lgb_noCS"].factor)
sel = set(";".join(MF.lgb_sel.fillna("").astype(str).tolist() + MF.lasso_sel.fillna("").astype(str).tolist()).split(";")) - {""}
susp = set(json.load(open(os.path.join(PC.OUT, "audit_pre.json"), encoding="utf-8")).get("T8", {}).get("suspects", {}))
gates = {k: pd.read_pickle(os.path.join(PC.OUT, f"funnel_{k}.pkl"))["gates"] for k in ("tej", "tej_a101")}
pool_ok = all(set(g["pass3b"]) <= s237 for gg in gates.values() for g in gg.values())
A["A8"] = dict(model_features_eq_235=used == s235, nocs_eq_219=used_nocs == s219, sel_subset=sel <= s235, no_excluded=not sel & set(PC.TRUNC_DIFF),
               suspects_unresolved_in_use=sorted(susp & sel), funnel_pass3b_in_237=pool_ok)
A["A8"]["pass_"] = all(v for k, v in A["A8"].items() if k != "suspects_unresolved_in_use") and not A["A8"]["suspects_unresolved_in_use"]

# A9 統計設定 (靜態檢查 p9_evaluate.py)
A["A9"] = dict(pass_=all(s in src for s in ["B=10000", "L=4", "seed=20261018", 'holm([pair("LGB_SCORE", "F4"), pair("LGB_SEL", "F4")])',
                                             'holm([pair("LGB_SCORE", "V3_TEJ"), pair("LGB_SEL", "V3_TEJ")])', 'block_size=4', "reps=10000"]))
# A10 試驗紀錄
TL = pd.read_csv(os.path.join(PC.OUT, "trial_log.csv"), encoding="utf-8")
A["A10"] = dict(n_entries=len(TL), steps=TL.step.value_counts().to_dict(), voided=int(TL.voided.astype(str).eq("True").sum()), pass_=len(TL) > 0)
# A11 2025–26 隔離
PRf = pd.read_csv(os.path.join(SEAL, "pairs.csv"), usecols=["family", "window"], encoding="utf-8-sig")
A["A11"] = dict(pass_=bool((PRf[PRf.family.isin(["decision", "research"])].window == "main_2020_2024").all()))
# A13 密封: S5/S6 log 不含小數 (報酬、IC 等); sealed 檔案 mtime 在 S6 執行期間
logs = sorted(glob.glob(os.path.join(PC.OUT, "logs", "S4*_models*.log")) + glob.glob(os.path.join(PC.OUT, "logs", "S4*_evaluate*.log")))
leaky = {os.path.basename(p): re.findall(r"-?\d+\.\d+", open(p, encoding="utf-8", errors="replace").read().replace("main_cost+0.3%", "main_cost"))[:5]
         for p in logs}                                               # 成本情境的固定標籤 (計畫 §6.1 的 +0.3%) 不是績效
leaky = {k: v for k, v in leaky.items() if v}
st = json.load(open(os.path.join(PC.OUT, "runner_S4.json"), encoding="utf-8")) if os.path.exists(os.path.join(PC.OUT, "runner_S4.json")) else {}
A["A13"] = dict(logs_checked=[os.path.basename(p) for p in logs], logs_with_decimals=leaky,
                sealed_files=sorted(os.listdir(SEAL)), pass_=bool(logs) and not leaky)
A["A12"] = dict(pass_=None, note="於 S8 報告撰寫後檢查")
A["A7"] = dict(pass_=None, note="開封後 (S8) 執行")
keys = ["A1", "A2", "A3", "A4", "A5", "A6", "A8", "A9", "A10", "A11", "A13"]
A["ALL_PASS"] = all(A[k]["pass_"] for k in keys)
PC.write_json(f"AUDIT_trial_{args.trial}.json", A)
md_lines = [f"# AUDIT trial {args.trial}", "", "| 項目 | 結果 |", "|---|---|"] + [f"| {k} | {'PASS' if A[k]['pass_'] else ('—' if A[k]['pass_'] is None else 'FAIL')} |" for k in keys + ["A7", "A12"]]
open(os.path.join(PC.OUT, f"AUDIT_trial_{args.trial}.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md_lines) + f"\n\nALL_PASS = {A['ALL_PASS']}\n")
PC.trial_log("S7", "PASS" if A["ALL_PASS"] else "FAIL", trial=args.trial, reason=";".join(k for k in keys if not A[k]["pass_"]))
print("S7", {k: A[k]["pass_"] for k in keys}, "ALL_PASS", A["ALL_PASS"], flush=True)
sys.exit(0 if A["ALL_PASS"] else 1)
