"""
P10 實驗 A 的 S3 流程審查 (計畫 v2 §7.2: T1–T10、T12; 2022 與 2024 折)。重跑以 2 個行程平行。
T7、T7+ 的測試窗 IC 是安慰劑／正向對照, 不是候選策略的績效。
"""
from __future__ import annotations
import ast, glob, hashlib, os, re, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from . import p10_common as PC
from . import p9_models as MD
from . import p10_a as PA
from .p9_audit import single_factor_ic

FOLDS = {"2022": ("2022", "2021-12-31", "2022-01-01", "2022-12-31"), "2024": ("2024", "2023-12-31", "2024-01-01", "2024-12-31")}
N_T6, N_T7, WORKERS = 10, 20, 2
VARS = ["LGB_HL", "LGB_HL_fixed126", "LGB_HL_fixed252", "LGB_HL_fixed504", "LGB_HL_fixedinf"]
_W = {}


def prepare():
    from src.engine.data import load_market
    md, _ = load_market("pit", "cash")
    D = PA.load_h20(MD.load_data(md, PC.feature_list("model235")))
    return md, D, MD.ranked_features(D), MD.ranked_label(D["y20"], D["el"])


def _init():
    if "D" not in _W:
        md, D, X, Y = prepare(); _W.update(md=md, D=D, X=X, Y=Y)


def _sha(S):
    return hashlib.sha256(np.nan_to_num(S, nan=-9e9).astype("float64").tobytes()).hexdigest()


def _cut(ts):
    return (pd.Timestamp(ts) + pd.Timedelta(hours=23, minutes=59)).value


def leak_feature(y20, el, seed=7):
    r = MD.ranked_label(y20, el); rng = np.random.default_rng(seed)
    v = np.where(np.isnan(r), np.nan, r + rng.normal(0, 0.5, r.shape))
    return np.nan_to_num(MD.rank_map(v, el), nan=0.0)


def _variant(fold_key, kind, seed, leak):
    _init(); D, X = _W["D"], _W["X"]; fold = FOLDS[fold_key]
    y20 = D["y20"].copy(); Xv = X; rng = np.random.default_rng(1000 + seed)
    if kind in ("t5_nan", "t5_shuffle"):
        late = D["avail20"] > _cut(fold[1])
        if kind == "t5_nan": y20[late] = np.nan
        else: y20[late] = rng.permutation(y20[late])
    if kind.startswith("t6:"):
        t = int(kind.split(":")[1]); late = D["avail20"] > _cut(D["dates"][t])          # 資訊時間晚於 d 收盤 (含 d 及之前 20 日的標籤)
        y20[late] = rng.normal(0, 0.05, late.sum())
        Xv = X.copy(); Xv[t + 1:] = np.where(np.isnan(X[t + 1:]), np.nan, rng.uniform(-1, 1, X[t + 1:].shape))
    Y = MD.ranked_label(y20, D["el"])
    if kind == "t7":
        tr = MD.fold_days(D["dates"], fold[1]); Y = Y.copy()
        for t in tr:
            m = ~np.isnan(Y[t]); Y[t, m] = rng.permutation(Y[t, m])
    Dv = D
    if leak:
        Lf = leak_feature(y20, D["el"]); Lf[~D["el"]] = np.nan
        Xv = np.concatenate([Xv, Lf[:, :, None].astype("float32")], axis=2)
        Dv = {**D, "features": D["features"] + ["__LEAK__"]}
    out = PA.run_fold(Xv, Y, Dv, fold)
    res = {k: _sha(v) for k, v in out["scores"].items()}; res["_record"] = out["record"]
    if kind.startswith("t6:"):
        t = int(kind.split(":")[1]); res["_row"] = {k: v[t] for k, v in out["scores"].items()}
    if kind in ("base", "leak_base"):
        res["_scores"] = out["scores"]
    if kind in ("t7", "leak_base"):
        test = np.where((D["dates"] >= pd.Timestamp(fold[2])) & (D["dates"] <= pd.Timestamp(fold[3])))[0]
        S = out["scores"]["LGB_HL"]; ok = ~np.isnan(S[test]) & ~np.isnan(D["y20"][test])
        res["_test_ic"] = MD.daily_ic(S[test][ok], D["y20"][test][ok], np.repeat(test[:, None], S.shape[1], axis=1)[ok])
    return res


def _job(a):
    return a, _variant(*a)


def t6_dates(D, test, rng, n=N_T6):
    dates, el = D["dates"], D["el"]
    pick = [int(rng.choice(test[:10]))]
    aug = [t for t in test if dates[t].month == 8 and dates[t - 1].month == 7]
    if aug: pick.append(int(aug[0]))
    re_ = [t for t in test[1:] if ((~el[t - 1]) & el[t]).any() and t not in aug]
    if re_: pick.append(int(re_[len(re_) // 2]))
    rest = [t for t in test[:-1] if t not in pick]
    return sorted(pick + [int(x) for x in rng.choice(rest, n - len(pick), replace=False)])


def run_all(log=print):
    t0 = time.time(); R = {}
    md, D, X, Y = prepare(); dates = D["dates"]; feats = PC.feature_list("model235")
    files = [p for p in glob.glob(os.path.join(PC.RV, "scripts", "p10_*.py")) + glob.glob(os.path.join(PC.RV, "src", "research", "p10_*.py"))
             if not p.endswith("p10_audit_a.py")]
    dm = [p for p in files if "deployment_metadata" in "".join(n.value for n in ast.walk(ast.parse(open(p, encoding="utf-8").read()))
                                                               if isinstance(n, ast.Constant) and isinstance(n.value, str))]
    bad = [f for f in feats if re.search(r"^(label|SCORE)|official|fwd|_IN$", f) or f in PC.F4 and False]
    R["T1"] = dict(n=len(feats), reads_deployment_metadata=dm, pass_=len(feats) == 235 and D["features"] == feats and not dm and not bad
                   and not set(["A101_055", "A101_028"]) & set(feats))
    t2 = {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        tr = MD.fold_days(dates, cutoff); sub, val = MD.split_days(tr)
        test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
        lab = ~np.isnan(D["y20"][tr]) & D["el"][tr]
        t2[k] = dict(avail_ok=int(D["avail20"][tr][lab].max()) <= _cut(cutoff), start_ok=dates[tr[0]] >= MD.START,
                     test_after=bool(dates[test[0]] > pd.Timestamp(cutoff)), disjoint=not set(tr) & set(test), gap=int(val[0] - sub[-1]),
                     val_inside=set(val) <= set(tr))
    R["T2"] = dict(folds=t2, pass_=all(v["avail_ok"] and v["start_ok"] and v["test_after"] and v["disjoint"] for v in t2.values()))
    R["T4"] = dict(pass_=bool(np.array_equal(~np.isnan(X[:, :, 0]), D["el"])))
    sus = {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        tr = MD.fold_days(dates, cutoff); i5, i1 = single_factor_ic(D, X, tr, 5), single_factor_ic(D, X, tr, 1)
        for j, f in enumerate(feats):
            if abs(i5[j]) > 0.06 or abs(i1[j]) > 0.10: sus.setdefault(f, {})[k] = dict(ic5=float(i5[j]), ic1=float(i1[j]))
    R["T8"] = dict(suspects=sus, pass_=not sus)
    log(f"T1/T2/T4/T8 {time.time() - t0:.0f}s suspects {list(sus)}")
    rng = np.random.default_rng(20261021); jobs = []
    for k, (nm, cutoff, a, b) in FOLDS.items():
        test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
        jobs += [(k, "base", 0, False), (k, "base", 1, False), (k, "t5_nan", 0, False), (k, "t5_shuffle", 0, False)]
        jobs += [(k, f"t6:{t}", i, False) for i, t in enumerate(t6_dates(D, test, rng))]
        jobs += [(k, "t7", s, False) for s in range(N_T7)]
        tl = int(test[len(test) // 2]); jobs += [(k, "leak_base", 0, True), (k, "t5_nan", 0, True), (k, f"t6:{tl}", 0, True)]
    del X, Y
    done = {}
    with ProcessPoolExecutor(WORKERS, initializer=_init) as ex:
        for a_, res in ex.map(_job, jobs):
            done[a_] = res
            if len(done) % 5 == 0: log(f"reruns {len(done)}/{len(jobs)} {time.time() - t0:.0f}s")
    same = lambda u, v: bool(np.array_equal(np.nan_to_num(u, nan=-9e9), np.nan_to_num(v, nan=-9e9)))
    t3, t5, t6, t7, t9, t10, t12, tp = {}, {}, {}, {}, {}, {}, {}, {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        b0, b1 = done[(k, "base", 0, False)], done[(k, "base", 1, False)]; rec = b0["_record"]
        tr = MD.fold_days(dates, cutoff)
        t3[k] = dict(gap_ok=rec["gap_days"] >= MD.PURGE, refit_rows_le_tr=rec["refit_rows_max_day"] <= int(tr[-1]))
        t9[k] = {v: b0[v] == b1[v] for v in VARS}
        t5[k] = {kind: {v: done[(k, kind, 0, False)][v] == b0[v] for v in VARS} for kind in ("t5_nan", "t5_shuffle")}
        r6 = [(int(a_[1][3:]), r) for a_, r in done.items() if a_[0] == k and a_[1].startswith("t6:") and not a_[3]]
        t6[k] = dict(n=len(r6), all_equal={v: all(same(r["_row"][v], b0["_scores"][v][t]) for t, r in r6) for v in VARS})
        s7 = [done[(k, "t7", s, False)]["_test_ic"] for s in range(N_T7)]
        m7, sd7 = float(np.mean(s7)), float(np.std(s7, ddof=1))
        t7[k] = dict(mean=m7, sd=sd7, t=m7 / (sd7 / np.sqrt(N_T7)) if sd7 > 0 else 0.0, any_nan=bool(np.isnan(s7).any()))
        test = (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))
        t10[k] = {v: dict(outside=int(np.isfinite(S[~test]).sum()), coverage=float(np.isfinite(S[test]).sum() / max(D["el"][test].sum(), 1)))
                  for v, S in b0["_scores"].items()}
        hl = rec.get("hl"); t12[k] = dict(hl=hl, w_mean=rec.get("refit_w_mean"), w_last=rec.get("refit_w_last"),
                                          ok=(hl is None and rec.get("refit_w_mean") is None) or (hl is not None and abs(rec["refit_w_mean"] - 1) < 1e-9))
        lb = done[(k, "leak_base", 0, True)]; l5 = done[(k, "t5_nan", 0, True)]
        l6 = [(int(a_[1][3:]), r) for a_, r in done.items() if a_[0] == k and a_[1].startswith("t6:") and a_[3]][0]
        lf = leak_feature(D["y20"], D["el"])[:, :, None]; lf[~D["el"]] = np.nan
        ic_leak = float(single_factor_ic(D, lf, MD.fold_days(dates, cutoff), 5)[0])
        tp[k] = dict(a_t5=l5["LGB_HL"] != lb["LGB_HL"], b_t6=not same(l6[1]["_row"]["LGB_HL"], lb["_scores"]["LGB_HL"][l6[0]]),
                     c_t8=abs(ic_leak) > 0.06, leak_train_ic5=ic_leak, leak_test_ic20=lb["_test_ic"], c_ic_gt_0_3=bool(lb["_test_ic"] > 0.3))
    R["T3"] = dict(folds=t3, pass_=all(all(v.values()) for v in t3.values()))
    R["T5"] = dict(folds=t5, pass_=all(all(all(x.values()) for x in v.values()) for v in t5.values()))
    R["T6"] = dict(folds=t6, pass_=all(v["n"] == N_T6 and all(v["all_equal"].values()) for v in t6.values()))
    R["T7"] = dict(folds=t7, pass_=all(abs(v["t"]) < 2 and not v["any_nan"] for v in t7.values()), note="追查項; 安慰劑, 非候選績效")
    R["T7+"] = dict(folds=tp, pass_=all(v["a_t5"] and v["b_t6"] and v["c_t8"] and v["c_ic_gt_0_3"] for v in tp.values()))
    R["T9"] = dict(folds=t9, pass_=all(all(v.values()) for v in t9.values()))
    R["T10"] = dict(folds=t10, pass_=all(x["outside"] == 0 and x["coverage"] >= 0.95 for v in t10.values() for x in v.values()))
    R["T12"] = dict(folds=t12, pass_=all(v["ok"] for v in t12.values()))
    keys = ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T7+", "T8", "T9", "T10", "T12"]
    R["summary"] = {k: bool(R[k]["pass_"]) for k in keys}
    R["blocking_pass"] = all(R[k]["pass_"] for k in keys if k not in ("T7", "T8")); R["seconds"] = round(time.time() - t0); R["n_reruns"] = len(done)
    return R
