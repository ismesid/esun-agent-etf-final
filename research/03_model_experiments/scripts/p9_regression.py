"""
P9 S2 回歸檢驗 (計畫 §8.1)。
  --part r2         R2: 以既有 wf_scores 重跑 E0/F4/V3_WF 的 48+17 季, ret 與 outputs/p5/seasons.csv 逐季差 < 1e-9
  --part summarize  彙整 R1 (pytest log)、R2、R3a/R3b/R3c (funnel_*.pkl)、R4 (inputs_manifest)、R5 → outputs/p9/regression.json
"""
import argparse, glob, json, os, re, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC

ap = argparse.ArgumentParser(); ap.add_argument("--part", required=True, choices=["r2", "summarize"]); args = ap.parse_args()
PC.verify_plan()
SEAS = os.path.join(RV, "outputs", "p5", "seasons.csv")


def seasons(dates, first_decision, last_end):
    td = dates[dates >= pd.Timestamp(first_decision)]; out = []
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end): break
        out.append((td[s], td[s + 24]))
    return out


if args.part == "r2":
    from src.engine.data import load_market
    from src.engine.run import simulate
    from src.engine.decide import EngineConfig
    md, _ = load_market("pit", "cash")
    W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
    STRAT = {"E0": (np.where(md.eligible, 0.0, np.nan), dict(lam=0.0)), "F4": (W["F4"], {}), "V3_WF": (W["V3_WF"], {})}
    rows = []
    for tag, win in (("main_2020_2024", seasons(md.dates, "2019-12-31", "2024-12-31")),
                     ("viewed_2025_2026", seasons(md.dates, "2024-12-31", "2026-10-14"))):
        for nm, (S, kw) in STRAT.items():
            cfg = EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **kw, "buy_cost": 0.001425, "sell_cost": 0.004425})
            for a, b in win:
                o, _, st = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
                rows.append(dict(window=tag, strategy=nm, decision=str(a.date()), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1))
    R = pd.DataFrame(rows)
    O = pd.read_csv(SEAS, encoding="utf-8-sig"); O["decision"] = O["decision"].astype(str)
    M = R.merge(O[["window", "strategy", "decision", "ret"]], on=["window", "strategy", "decision"], how="left", suffixes=("", "_p5"))
    diff = (M.ret - M.ret_p5).abs()
    res = dict(n=len(M), n_main=int((M.window == "main_2020_2024").sum() / 3), n_viewed=int((M.window == "viewed_2025_2026").sum() / 3),
               missing_in_p5=int(M.ret_p5.isna().sum()), max_abs_diff=float(diff.max()), pass_=bool(M.ret_p5.notna().all() and diff.max() < 1e-9))
    PC.write_json("regression_r2.json", res)                  # 只含差異, 不含報酬值
    print("R2", {k: v for k, v in res.items()}, flush=True)
    sys.exit(0 if res["pass_"] else 1)

# ---------------- summarize
out = {}
# R1 pytest
logp = max(glob.glob(os.path.join(PC.OUT, "logs", "S2*_pytest.log")), key=os.path.getmtime, default="")
txt = open(logp, encoding="utf-8", errors="replace").read() if os.path.exists(logp) else ""
m = re.findall(r"(\d+) (passed|failed|skipped|error|errors)", txt.splitlines()[-1] if txt.strip() else "")
cnt = {k.rstrip("s") if k != "passed" else k: int(v) for v, k in m}
skips = re.findall(r"SKIPPED \[\d+\] ([^:]+)", txt)
bad_skip = [s for s in skips if "test_live.py" not in s.replace("\\", "/")]
out["R1"] = dict(counts=cnt, skipped_files=sorted(set(skips)), pass_=bool(cnt.get("passed", 0) >= 62 and not cnt.get("failed")
                                                                        and not cnt.get("error") and not bad_skip))
# R2
p = os.path.join(PC.OUT, "regression_r2.json")
out["R2"] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else dict(pass_=False, note="missing")
# R3a: full 變體重現 fold_manifest
def fm(path):
    return pd.read_pickle(path) if os.path.exists(path) else None
full, tp, ts, a101 = (fm(os.path.join(PC.OUT, f"funnel_{v}.pkl")) for v in ("full", "tej_pool", "tej_subset", "tej_a101_check"))
FMN = pd.read_csv(os.path.join(RV, "outputs", "p3", "fold_manifest.csv"), encoding="utf-8-sig").fillna("")
if full:
    got = pd.DataFrame(full["folds"]).fillna("")
    cmp = {c: bool((got[c].astype(str).values == FMN[c].astype(str).values).all()) for c in ("fold", "gate4_selected", "final_factors", "weights")}
    out["R3a"] = dict(columns_equal=cmp, pass_=all(cmp.values()))
else:
    out["R3a"] = dict(pass_=False, note="missing")
# R3b: pool 介面 vs 位置子集
if tp and ts:
    A, B = pd.DataFrame(tp["folds"]).fillna(""), pd.DataFrame(ts["folds"]).fillna("")
    cols = ["gate4_selected", "main_rule", "mom_keep", "final_factors", "weights"]
    eq_folds = {c: bool((A[c].astype(str).values == B[c].astype(str).values).all()) for c in cols}
    eq_gates = {k: tp["gates"][k] == ts["gates"][k] for k in tp["gates"]}
    eq_scores = bool(np.array_equal(np.nan_to_num(tp["scores"], nan=-9e9), np.nan_to_num(ts["scores"], nan=-9e9)))
    out["R3b"] = dict(folds_equal=eq_folds, gates_equal=eq_gates, scores_equal=eq_scores,
                      spotcheck=ts["checks"].get("subset_spotcheck_maxerr"),
                      pass_=all(eq_folds.values()) and all(eq_gates.values()) and eq_scores and ts["checks"].get("subset_spotcheck_maxerr", 1) < 1e-5)
else:
    out["R3b"] = dict(pass_=False, note="missing")
out["R3c"] = dict(checks=a101["checks"], pass_=True) if a101 else dict(pass_=False, note="missing")
# R4
im = json.load(open(os.path.join(PC.OUT, "inputs_manifest.json"), encoding="utf-8"))
out["R4"] = dict(problems=im["problems"], n_files=len(im["files"]), pass_=not im["problems"])
out["R5"] = dict(plan_sha256=PC.verify_plan(), pass_=True)
ok = all(v["pass_"] for v in out.values())
out["ALL_PASS"] = ok
PC.write_json("regression.json", out)
PC.trial_log("S2", "PASS" if ok else "FAIL", reason=";".join(k for k, v in out.items() if isinstance(v, dict) and not v["pass_"]))
print(json.dumps({k: (v["pass_"] if isinstance(v, dict) else v) for k, v in out.items()}, ensure_ascii=False), flush=True)
sys.exit(0 if ok else 1)
