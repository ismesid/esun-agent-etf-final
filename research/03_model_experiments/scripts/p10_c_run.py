"""
P10 實驗 C。--mode audit  : S3 流程審查 (T1–T4、T5c、T6c、T7c+、T9、T10、T12) → outputs/p10/audit_c_pre.json
            --mode produce: S4 正式產出 (C 與 5 個固定版本, 6 折) → outputs/p10/scores_c.pkl、c_folds.csv、c_weights.csv、c_tuning.csv
不輸出任何測試窗 IC 或報酬。
"""
import argparse, hashlib, json, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p10_common as PC
from src.research import p10_c as CC

ap = argparse.ArgumentParser(); ap.add_argument("--mode", required=True, choices=["audit", "produce"]); args = ap.parse_args()
PC.verify_plan(); t0 = time.time()
env = CC.CEnv(); dates = env.dates
FOLDS = [(f[0], f[1], f[2], f[3]) for f in CC.FOLDS]
sha = lambda S: hashlib.sha256(np.nan_to_num(S, nan=-9e9).tobytes()).hexdigest()
same = lambda a, b: bool(np.array_equal(np.nan_to_num(a, nan=-9e9), np.nan_to_num(b, nan=-9e9)))
print(f"env ready {time.time() - t0:.0f}s", flush=True)

if args.mode == "produce":
    S = {"F4_EW": np.full((env.T, len(env.codes)), np.nan)}
    for hl in PC.HL_C: S[f"F4_EW_fixed{'inf' if hl is None else hl}"] = np.full((env.T, len(env.codes)), np.nan)
    folds, wrec, tun = [], [], []
    for f in FOLDS:
        o = CC.run_fold(env, f)
        S["F4_EW"][o["test"]] = o["S"][o["test"]]
        folds.append(dict(fold=f[0], hl=o["hl"], **o["info"], n_fallback=sum(r["fallback"] for r in o["recs"])))
        wrec += [dict(r, variant="F4_EW") for r in o["recs"]]; tun += [dict(t, fold=f[0]) for t in o["tuning"]]
        for hl in PC.HL_C:
            o2 = CC.run_fold(env, f, fixed_hl=hl); k = f"F4_EW_fixed{'inf' if hl is None else hl}"
            S[k][o2["test"]] = o2["S"][o2["test"]]; wrec += [dict(r, variant=k) for r in o2["recs"]]
        print(f"[{f[0]}] done ({time.time() - t0:.0f}s)", flush=True)
    pd.to_pickle(dict(scores=S, dates=dates, codes=env.codes, plan_sha256=PC.verify_plan()), os.path.join(PC.OUT, "scores_c.pkl"))
    pd.DataFrame(folds).to_csv(os.path.join(PC.OUT, "c_folds.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(wrec).to_csv(os.path.join(PC.OUT, "c_weights.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(tun).to_csv(os.path.join(PC.OUT, "c_tuning.csv"), index=False, encoding="utf-8-sig")
    PC.trial_log("C-S4", "DONE"); print(f"C produce done ({time.time() - t0:.0f}s)", flush=True); sys.exit(0)

# ------------------------------------------------------------------ S3 審查
R = {}; AF = {"2022": FOLDS[2], "2024": FOLDS[4]}
R["T1"] = dict(factors=list(env.ic20.columns), pass_=list(env.ic20.columns) == PC.F4)
t2 = {}
for k, f in AF.items():
    train, ci = env.G["train_mask"](f[1]); tr = np.where(train)[0]
    test = np.where((dates >= pd.Timestamp(f[2])) & (dates <= pd.Timestamp(f[3])))[0]
    t2[k] = dict(start_ok=dates[tr[0]] >= CC.START, purge_ok=int(tr[-1]) <= ci - 21, test_after=bool(dates[test[0]] > pd.Timestamp(f[1])),
                 disjoint=not set(tr) & set(test))
R["T2"] = dict(folds=t2, pass_=all(all(v.values()) for v in t2.values()))
base = {k: CC.run_fold(env, f) for k, f in AF.items()}
t3 = {k: dict(sel_max_row_le_tr_last=o["info"]["max_row_used"] <= o["info"]["tr_last"],
              test_last_row_eq_k_minus_21=all(r["last_row"] == r["k_idx"] - 21 for r in o["recs"])) for k, o in base.items()}
R["T3"] = dict(folds=t3, pass_=all(all(v.values()) for v in t3.values()))
el = env.G["EL_SEL"]
R["T4"] = dict(pass_=all(not np.isfinite(o["S"][~el]).any() for o in base.values()) and
               bool(np.array_equal(el[env.start:], env.md.eligible[env.start:])))
print(f"T1-T4 ({time.time() - t0:.0f}s)", flush=True)

rng = np.random.default_rng(20261021)
# T5c: 每個更新日 k, 遮蔽 t > k−21 的 IC20 列 → kt==k 那些日的分數逐位相同
t5 = {}
for k_, f in AF.items():
    o = base[k_]; res = []
    for k in np.unique(o["kt"]):
        days = o["test"][o["kt"] == k]
        for kind in ("nan", "shuffle"):
            ic = env.ic20.copy(); rows = np.arange(env.T) > k - 21
            if kind == "nan":
                ic.iloc[rows] = np.nan
            else:
                for c in ic.columns: ic.loc[rows, c] = rng.permutation(ic.loc[rows, c].to_numpy())
            o2 = CC.run_fold(env, f, ic20=ic); res.append(same(o2["S"][days], o["S"][days]))
    t5[k_] = dict(n=len(res), all_equal=all(res))
R["T5c"] = dict(folds=t5, pass_=all(v["all_equal"] for v in t5.values()))
print(f"T5c ({time.time() - t0:.0f}s)", flush=True)


def t6_dates(test, n=10):
    """分層: 測試窗前 10 日內 1 個、8/1 換池後 1 個、重新進入可選池日 1 個, 其餘隨機"""
    pick = [int(rng.choice(test[:10]))]
    aug = [t for t in test if dates[t].month == 8 and dates[t - 1].month == 7]
    if aug: pick.append(int(aug[0]))
    re_ = [t for t in test[1:] if ((~el[t - 1]) & el[t] & env.md.member[t - 1]).any() and t not in aug]
    if re_: pick.append(int(re_[len(re_) // 2]))
    rest = [t for t in test[:-1] if t not in pick]
    pick += [int(x) for x in rng.choice(rest, n - len(pick), replace=False)]
    return sorted(pick)


def perturb_after(d, ic_src=None):
    ic = (env.ic20 if ic_src is None else ic_src).copy(); rows = np.arange(env.T) > d - 21
    ic.iloc[rows] = rng.normal(0, 0.05, (rows.sum(), 4))
    saved = {n: env.G["RK"][n].copy() for n in PC.F4}
    for n in PC.F4:
        Rk = env.G["RK"][n].copy(); Rk[d + 1:] = np.where(np.isnan(Rk[d + 1:]), np.nan, rng.uniform(0, 1, Rk[d + 1:].shape)).astype(Rk.dtype)
        env.G["RK"][n] = Rk
    return ic, saved


t6 = {}
for k_, f in AF.items():
    o = base[k_]; res = []
    for d in t6_dates(o["test"]):
        ic, saved = perturb_after(d)
        try:
            o2 = CC.run_fold(env, f, ic20=ic)
        finally:
            for n in PC.F4: env.G["RK"][n] = saved[n]
        res.append(same(o2["S"][d], o["S"][d]))
    t6[k_] = dict(n=len(res), all_equal=all(res))
R["T6c"] = dict(folds=t6, pass_=all(v["n"] == 10 and v["all_equal"] for v in t6.values()))
print(f"T6c ({time.time() - t0:.0f}s)", flush=True)

# T7c+: 故意納入 purge 區 (purge=0) → T5c 或 T6c 至少一項須偵測到
tp = {}
for k_, f in AF.items():
    ob = CC.run_fold(env, f, purge=0); ks = np.unique(ob["kt"]); k = int(ks[len(ks) // 2]); days = ob["test"][ob["kt"] == k]
    ic = env.ic20.copy(); ic.iloc[np.arange(env.T) > k - 21] = np.nan
    det5 = not same(CC.run_fold(env, f, ic20=ic, purge=0)["S"][days], ob["S"][days])
    d = int(days[0]); ic6, saved = perturb_after(d)
    try:
        det6 = not same(CC.run_fold(env, f, ic20=ic6, purge=0)["S"][d], ob["S"][d])
    finally:
        for n in PC.F4: env.G["RK"][n] = saved[n]
    tp[k_] = dict(t5c_detects=det5, t6c_detects=det6)
R["T7c+"] = dict(folds=tp, pass_=all(v["t5c_detects"] or v["t6c_detects"] for v in tp.values()))
# T9 決定性
R["T9"] = dict(folds={k_: sha(CC.run_fold(env, f)["S"]) == sha(base[k_]["S"]) for k_, f in AF.items()})
R["T9"]["pass_"] = all(R["T9"]["folds"].values())
# T10 分數範圍與涵蓋率
t10 = {}
for k_, f in AF.items():
    S = base[k_]["S"]; tm = np.zeros(env.T, bool); tm[base[k_]["test"]] = True
    t10[k_] = dict(outside=int(np.isfinite(S[~tm]).sum()), coverage=float(np.isfinite(S[tm]).sum() / max(el[tm].sum(), 1)))
R["T10"] = dict(folds=t10, pass_=all(v["outside"] == 0 and v["coverage"] >= 0.95 for v in t10.values()))
# T12 權重
w = [r for o in base.values() for r in o["recs"]]
R["T12"] = dict(n=len(w), n_fallback=sum(r["fallback"] for r in w),
                pass_=all(all(np.isfinite(r[f"w_{f}"]) and r[f"w_{f}"] >= 0 for f in PC.F4) and r["last_row"] == r["k_idx"] - 21 for r in w))
keys = ["T1", "T2", "T3", "T4", "T5c", "T6c", "T7c+", "T9", "T10", "T12"]
R["summary"] = {k: bool(R[k]["pass_"]) for k in keys}; R["ALL_PASS"] = all(R["summary"].values()); R["seconds"] = round(time.time() - t0)
PC.write_json("audit_c_pre.json", R); PC.trial_log("C-S3", "PASS" if R["ALL_PASS"] else "FAIL", reason=";".join(k for k in keys if not R["summary"][k]))
print("C S3", R["summary"], "ALL_PASS", R["ALL_PASS"], flush=True)
sys.exit(0 if R["ALL_PASS"] else 1)
