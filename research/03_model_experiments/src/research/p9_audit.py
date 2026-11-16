"""
P9 S3 流程審查 (計畫 §8.2 T1–T11)。以 2022 折與 2024 折實測; 結果寫入 outputs/p9/audit_pre.json。
重的重跑 (T5/T6/T7/T7+/T9) 用多個行程平行; 每個行程自行載入資料 (Windows spawn)。
本模組只計算流程檢驗所需的量; T7、T7+ 的測試窗 IC 是安慰劑／正向對照, 不是候選策略的績效。
"""
from __future__ import annotations
import ast, glob, hashlib, json, os, re, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from . import p9_common as PC
from . import p9_models as MD

FOLDS = {"2022": ("2022", "2021-12-31", "2022-01-01", "2022-12-31"), "2024": ("2024", "2023-12-31", "2024-01-01", "2024-12-31")}
N_T6, N_T7, WORKERS = 20, 20, 2
_W = {}                                         # 行程內快取


def _ic_cache():
    K = pd.read_pickle(os.path.join(PC.ROOT, PC.V3_REL, "funnel_cache.pkl"))
    return K["IC"][("pit", 5)]


def prepare(features_name="model235"):
    from src.engine.data import load_market
    md, _ = load_market("pit", "cash")
    D = MD.load_data(md, PC.feature_list(features_name))
    X = MD.ranked_features(D); Y = MD.ranked_label(D["y5"], D["el"])
    return md, D, X, Y


def _init():
    if "D" not in _W:
        md, D, X, Y = prepare(); _W.update(md=md, D=D, X=X, Y=Y, ic=_ic_cache())


def _sha(S):
    return hashlib.sha256(np.nan_to_num(S, nan=-9e9).astype("float64").tobytes()).hexdigest()


def _cut_ns(cutoff):
    return (pd.Timestamp(cutoff) + pd.Timedelta(hours=23, minutes=59)).value


def leak_feature(y5, el, seed=7):
    """T7+ 正向對照: 當列 h=5 標籤排名 + N(0, 0.5²) 雜訊, 再映射到 [-1,1]"""
    r = MD.ranked_label(y5, el); rng = np.random.default_rng(seed)
    v = np.where(np.isnan(r), np.nan, r + rng.normal(0, 0.5, r.shape))
    return np.nan_to_num(MD.rank_map(v, el), nan=0.0)


def _variant(fold_key, kind, seed=0, which=("lgb", "en", "lasso"), leak=False):
    """在行程內重跑一折。kind: base | t5_nan | t5_shuffle | t6:<t> | t7 。回傳 {score_name: sha 或 (T,N) 子集}"""
    _init(); D, X, Y, ic = _W["D"], _W["X"], _W["Y"], _W["ic"]
    fold = FOLDS[fold_key]; y5 = D["y5"].copy(); Xv = X
    rng = np.random.default_rng(1000 + seed)
    if kind in ("t5_nan", "t5_shuffle"):
        late = D["avail5"] > _cut_ns(fold[1])
        if kind == "t5_nan":
            y5[late] = np.nan
        else:
            v = y5[late]; y5[late] = rng.permutation(v)
    if kind.startswith("t6:"):
        t = int(kind.split(":")[1])
        y5[t:] = rng.normal(0, 0.05, y5[t:].shape)           # label_start_date > d ⇔ 列日期 ≥ d (含 d 列本身)
        Xv = X.copy(); Xv[t + 1:] = np.where(np.isnan(X[t + 1:]), np.nan, rng.uniform(-1, 1, X[t + 1:].shape))
    Yv = MD.ranked_label(y5, D["el"])
    if kind == "t7":
        tr = MD.fold_days(D["dates"], fold[1]); Yv = Yv.copy()
        for t in tr:
            m = ~np.isnan(Yv[t]); Yv[t, m] = rng.permutation(Yv[t, m])
    if leak:
        Lf = leak_feature(y5, D["el"]); Lf[~D["el"]] = np.nan
        Xv = np.concatenate([Xv, Lf[:, :, None].astype("float32")], axis=2)
        D = {**D, "features": D["features"] + ["__LEAK__"], "raw": np.concatenate([D["raw"], Lf[:, :, None].astype("float32")], axis=2)}
    out = MD.run_fold(Xv, Yv, D, fold, ic, which=which)
    res = {k: _sha(v) for k, v in out["scores"].items()}
    res["_record"] = out["record"]
    if kind.startswith("t6:"):
        t = int(kind.split(":")[1]); res["_row"] = {k: v[t] for k, v in out["scores"].items()}
    if kind in ("base", "leak_base"):
        res["_scores"] = out["scores"]
    if kind in ("t7", "leak_base") or leak:
        test = np.where((D["dates"] >= pd.Timestamp(fold[2])) & (D["dates"] <= pd.Timestamp(fold[3])))[0]
        S = out["scores"].get("LGB_SCORE")
        if S is not None:
            ok = ~np.isnan(S[test]) & ~np.isnan(D["y5"][test])                 # 修正: 也排除缺標籤的列
            gid = np.repeat(test[:, None], S.shape[1], axis=1)[ok]
            res["_test_ic"] = MD.daily_ic(S[test][ok], D["y5"][test][ok], gid)
        else:
            res["_test_ic"] = None
    if leak:
        res["_lgb_gain_leak"] = out["importance"].get("lgb", {}).get("__LEAK__")
    return res


def _job(args):
    return args, _variant(*args)


def single_factor_ic(D, X, days, h):
    """T8: 每日 Spearman (X 已是可選池內排名) 對 h 日標籤排名的平均"""
    Yr = MD.ranked_label(D[f"y{h}"], D["el"]); acc, n = np.zeros(X.shape[2]), 0
    for t in days:
        m = ~np.isnan(Yr[t]) & ~np.isnan(X[t, :, 0])
        if m.sum() < MD.MIN_N: continue
        x = X[t][m]; y = pd.Series(Yr[t][m]).rank().to_numpy()
        xr = pd.DataFrame(x).rank().to_numpy()
        xc = xr - xr.mean(0); yc = y - y.mean()
        with np.errstate(invalid="ignore", divide="ignore"):
            c = (xc * yc[:, None]).sum(0) / np.sqrt((xc ** 2).sum(0) * (yc ** 2).sum())
        acc += np.nan_to_num(c); n += 1
    return acc / max(n, 1)


def run_all(log=print):
    t0 = time.time(); R = {}
    md, D, X, Y = prepare(); ic = _ic_cache(); dates = D["dates"]
    feats235 = PC.feature_list("model235"); feats237 = PC.feature_list("tej237"); feats219 = PC.feature_list("nocs219")

    # T1 欄位
    forbid = re.compile(r"^(label|SCORE)|official|fwd|_IN$")
    bad = [f for f in feats235 + feats237 + feats219 if forbid.search(f) or f in PC.BBG + PC.NEWS]
    src_files = [p for p in glob.glob(os.path.join(PC.RV, "scripts", "p9_*.py")) + glob.glob(os.path.join(PC.RV, "src", "research", "p9_*.py"))
                 if not p.endswith("p9_audit.py")]                          # 檢查器本身含搜尋字串, 另行確認只出現在此檢查
    own = open(os.path.join(PC.RV, "src", "research", "p9_audit.py"), encoding="utf-8").read().count("deployment_metadata")
    dm = [p for p in src_files if "deployment_metadata" in "".join(
        n.value for n in ast.walk(ast.parse(open(p, encoding="utf-8").read())) if isinstance(n, ast.Constant) and isinstance(n.value, str))]
    R["T1"] = dict(n235=len(feats235), n237=len(feats237), n219=len(feats219), forbidden=bad, reads_deployment_metadata=dm, checker_self_mentions=own,
                   excluded_absent=not set(PC.TRUNC_DIFF) & set(feats235), pass_=not bad and not dm and len(feats235) == 235
                   and len(feats237) == 237 and len(feats219) == 219 and D["features"] == feats235)

    # T2 / T3 時間與切分
    t2 = {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        tr = MD.fold_days(dates, cutoff); sub, val = MD.split_days(tr)
        test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
        lab_ok = ~np.isnan(D["y5"][tr]) & D["el"][tr]
        av_max = int(D["avail5"][tr][lab_ok].max())
        t2[k] = dict(train_first=str(dates[tr[0]].date()), train_last=str(dates[tr[-1]].date()), max_label_avail=str(pd.Timestamp(av_max)),
                     avail_le_cutoff=av_max <= _cut_ns(cutoff), start_ok=dates[tr[0]] >= MD.START, test_after_cutoff=bool(dates[test[0]] > pd.Timestamp(cutoff)),
                     disjoint=not set(tr) & set(test), val_inside=set(val) <= set(tr), sub_inside=set(sub) <= set(tr),
                     gap=int(val[0] - sub[-1]), gap_ok=int(val[0] - sub[-1]) >= MD.PURGE)
    R["T2"] = dict(folds=t2, pass_=all(v["avail_le_cutoff"] and v["start_ok"] and v["test_after_cutoff"] and v["disjoint"] for v in t2.values()))
    R["T3"] = dict(pass_=all(v["val_inside"] and v["sub_inside"] and v["gap_ok"] for v in t2.values()))

    # T4 可選池: 排名列 = md.eligible (且當日 ≥ 30 檔); 不在池為 NaN; 排名函式不接收標籤
    import inspect
    finite = ~np.isnan(X[:, :, 0])
    R["T4"] = dict(rank_rows_equal_el=bool(np.array_equal(finite, D["el"])), el_subset_engine=bool((D["el"] <= md.eligible).all()),
                   ranked_features_args=list(inspect.signature(MD.ranked_features).parameters),
                   pass_=bool(np.array_equal(finite, D["el"]) and (D["el"] <= md.eligible).all()))
    log(f"T1-T4 done {time.time() - t0:.0f}s")

    # T8 單因子異常 (訓練期)
    sus = {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        tr = MD.fold_days(dates, cutoff)
        i5, i1 = single_factor_ic(D, X, tr, 5), single_factor_ic(D, X, tr, 1)
        for j, f in enumerate(feats235):
            if abs(i5[j]) > 0.06 or abs(i1[j]) > 0.10: sus.setdefault(f, {})[k] = dict(ic5=float(i5[j]), ic1=float(i1[j]))
    R["T8"] = dict(suspects=sus, pass_=not sus, note="非空 → 追查並寫 outputs/p9/suspects.md")
    log(f"T8 done {time.time() - t0:.0f}s suspects {list(sus)}")
    del X, Y

    # 平行重跑 (job = (fold, kind, seed, which, leak)): base×2 (T9)、T5×2、T6×20、T7×20 (LGB)、T7+ (LGB + 洩漏特徵)
    rng = np.random.default_rng(20261021); jobs = []; ALL = ("lgb", "en", "lasso"); L = ("lgb",)
    for k, (nm, cutoff, a, b) in FOLDS.items():
        test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
        jobs += [(k, "base", 0, ALL, False), (k, "base", 1, ALL, False), (k, "t5_nan", 0, ALL, False), (k, "t5_shuffle", 0, ALL, False)]
        jobs += [(k, f"t6:{int(t)}", i, ALL, False) for i, t in enumerate(sorted(rng.choice(test[:-1], N_T6, replace=False)))]
        jobs += [(k, "t7", s, L, False) for s in range(N_T7)]
        tl = int(test[len(test) // 2])
        jobs += [(k, "leak_base", 0, L, True), (k, "t5_nan", 0, L, True), (k, f"t6:{tl}", 0, L, True)]
    done = {}
    with ProcessPoolExecutor(WORKERS, initializer=_init) as ex:
        for args, res in ex.map(_job, jobs):
            done[args] = res
            if len(done) % 10 == 0: log(f"reruns {len(done)}/{len(jobs)} {time.time() - t0:.0f}s")
    names = ["LGB_SCORE", "LGB_SEL", "EN_SCORE", "EN_SEL"]
    same_row = lambda u, v: bool(np.array_equal(np.nan_to_num(u, nan=-9e9), np.nan_to_num(v, nan=-9e9)))
    t5, t6, t9, t7, tp = {}, {}, {}, {}, {}
    for k in FOLDS:
        b0, b1 = done[(k, "base", 0, ALL, False)], done[(k, "base", 1, ALL, False)]
        t9[k] = {n: b0[n] == b1[n] for n in names}
        t5[k] = {kind: {n: done[(k, kind, 0, ALL, False)][n] == b0[n] for n in names} for kind in ("t5_nan", "t5_shuffle")}
        r6 = [(int(a_[1][3:]), r) for a_, r in done.items() if a_[0] == k and a_[1].startswith("t6:") and not a_[4]]
        t6[k] = dict(n=len(r6), all_equal={n: all(same_row(r["_row"][n], b0["_scores"][n][t]) for t, r in r6) for n in names})
        s7 = [done[(k, "t7", s, L, False)]["_test_ic"] for s in range(N_T7)]
        m7, sd7 = float(np.mean(s7)), float(np.std(s7, ddof=1))
        t7[k] = dict(mean=m7, sd=sd7, t=m7 / (sd7 / np.sqrt(N_T7)) if sd7 > 0 else 0.0)
        lb = done[(k, "leak_base", 0, L, True)]; l5 = done[(k, "t5_nan", 0, L, True)]
        l6 = [(int(a_[1][3:]), r) for a_, r in done.items() if a_[0] == k and a_[1].startswith("t6:") and a_[4]][0]
        lf = leak_feature(D["y5"], D["el"])[:, :, None]; lf[~D["el"]] = np.nan
        ic_leak = float(single_factor_ic(D, lf, MD.fold_days(dates, FOLDS[k][1]), 5)[0])
        tp[k] = dict(a_t5_detects=l5["LGB_SCORE"] != lb["LGB_SCORE"],
                     b_t6_detects=not same_row(l6[1]["_row"]["LGB_SCORE"], lb["_scores"]["LGB_SCORE"][l6[0]]),
                     c_t8_flags=abs(ic_leak) > 0.06, leak_train_ic5=ic_leak, leak_test_ic=lb["_test_ic"],
                     c_test_ic_gt_0_3=bool(lb["_test_ic"] is not None and lb["_test_ic"] > 0.3), leak_gain=lb.get("_lgb_gain_leak"))
    R["T9"] = dict(folds=t9, pass_=all(all(v.values()) for v in t9.values()))
    R["T5"] = dict(folds=t5, pass_=all(all(all(x.values()) for x in v.values()) for v in t5.values()))
    R["T6"] = dict(folds=t6, pass_=all(v["n"] == N_T6 and all(v["all_equal"].values()) for v in t6.values()))
    R["T7"] = dict(folds=t7, pass_=all(abs(v["t"]) < 2 for v in t7.values()), note="追查項; IC 為安慰劑, 非候選績效")
    R["T7+"] = dict(folds=tp, pass_=all(v["a_t5_detects"] and v["b_t6_detects"] and v["c_t8_flags"] and v["c_test_ic_gt_0_3"] for v in tp.values()))
    # T10: 正式 base 分數只在測試窗、非空折涵蓋率 ≥ 95%
    t10 = {}
    for k, (nm, cutoff, a, b) in FOLDS.items():
        test = (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)); el = D["el"]
        for n, S in done[(k, "base", 0, ALL, False)]["_scores"].items():
            fin = ~np.isnan(S); cov = fin[test].sum() / max(el[test].sum(), 1)
            t10[f"{k}:{n}"] = dict(outside=int(fin[~test].sum()), coverage=float(cov), empty=bool(fin.sum() == 0))
    R["T10"] = dict(items=t10, pass_=all(v["outside"] == 0 and (v["empty"] or v["coverage"] >= 0.95) for v in t10.values()))
    R["T11"] = dict(pass_=R["T5"]["pass_"] and R["T6"]["pass_"], note="選擇只讀子訓練、驗證與訓練期快取: 由 T5、T6 實證")
    R["records"] = {k: done[(k, "base", 0, ALL, False)]["_record"] for k in FOLDS}
    R["n_reruns"] = len(done); R["seconds"] = round(time.time() - t0)
    return R


def rerun_partial(log=print):
    """修正 T1 (自我比對) 與 T7/T7+ 測試窗 IC (缺標籤列) 後, 只重跑受影響項並併入 audit_pre_raw.pkl"""
    t0 = time.time(); R = pd.read_pickle(os.path.join(PC.OUT, "audit_pre_raw.pkl"))
    md, D, X, Y = prepare(); dates = D["dates"]
    feats235 = PC.feature_list("model235"); feats237 = PC.feature_list("tej237"); feats219 = PC.feature_list("nocs219")
    forbid = re.compile(r"^(label|SCORE)|official|fwd|_IN$")
    bad = [f for f in feats235 + feats237 + feats219 if forbid.search(f) or f in PC.BBG + PC.NEWS]
    src_files = [p for p in glob.glob(os.path.join(PC.RV, "scripts", "p9_*.py")) + glob.glob(os.path.join(PC.RV, "src", "research", "p9_*.py"))
                 if not p.endswith("p9_audit.py")]
    dm = [p for p in src_files if "deployment_metadata" in "".join(
        n.value for n in ast.walk(ast.parse(open(p, encoding="utf-8").read())) if isinstance(n, ast.Constant) and isinstance(n.value, str))]
    own = open(os.path.join(PC.RV, "src", "research", "p9_audit.py"), encoding="utf-8").read().count("deployment_metadata")
    R["T1"] = dict(n235=len(feats235), n237=len(feats237), n219=len(feats219), forbidden=bad, reads_deployment_metadata=dm,
                   checker_self_mentions=own, excluded_absent=not set(PC.TRUNC_DIFF) & set(feats235),
                   pass_=not bad and not dm and len(feats235) == 235 and len(feats237) == 237 and len(feats219) == 219
                   and D["features"] == feats235)
    del X, Y
    L = ("lgb",); jobs = []
    for k, (nm, cutoff, a, b) in FOLDS.items():
        test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]; tl = int(test[len(test) // 2])
        jobs += [(k, "t7", s_, L, False) for s_ in range(N_T7)]
        jobs += [(k, "leak_base", 0, L, True), (k, "t5_nan", 0, L, True), (k, f"t6:{tl}", 0, L, True)]
    done = {}
    with ProcessPoolExecutor(WORKERS, initializer=_init) as ex:
        for args, res in ex.map(_job, jobs):
            done[args] = res
            if len(done) % 10 == 0: log(f"partial reruns {len(done)}/{len(jobs)} {time.time() - t0:.0f}s")
    same_row = lambda u, v: bool(np.array_equal(np.nan_to_num(u, nan=-9e9), np.nan_to_num(v, nan=-9e9)))
    t7, tp = {}, {}
    for k in FOLDS:
        s7 = [done[(k, "t7", s_, L, False)]["_test_ic"] for s_ in range(N_T7)]
        m7, sd7 = float(np.mean(s7)), float(np.std(s7, ddof=1))
        t7[k] = dict(mean=m7, sd=sd7, t=m7 / (sd7 / np.sqrt(N_T7)) if sd7 > 0 else 0.0, n=len(s7), any_nan=bool(np.isnan(s7).any()))
        lb = done[(k, "leak_base", 0, L, True)]; l5 = done[(k, "t5_nan", 0, L, True)]
        l6 = [(int(a_[1][3:]), r) for a_, r in done.items() if a_[0] == k and a_[1].startswith("t6:") and a_[4]][0]
        lf = leak_feature(D["y5"], D["el"])[:, :, None]; lf[~D["el"]] = np.nan
        ic_leak = float(single_factor_ic(D, lf, MD.fold_days(dates, FOLDS[k][1]), 5)[0])
        tp[k] = dict(a_t5_detects=l5["LGB_SCORE"] != lb["LGB_SCORE"],
                     b_t6_detects=not same_row(l6[1]["_row"]["LGB_SCORE"], lb["_scores"]["LGB_SCORE"][l6[0]]),
                     c_t8_flags=abs(ic_leak) > 0.06, leak_train_ic5=ic_leak, leak_test_ic=lb["_test_ic"],
                     c_test_ic_gt_0_3=bool(lb["_test_ic"] is not None and lb["_test_ic"] > 0.3), leak_gain=lb.get("_lgb_gain_leak"))
    R["T7"] = dict(folds=t7, pass_=all(abs(v["t"]) < 2 and not v["any_nan"] for v in t7.values()), note="追查項; IC 為安慰劑, 非候選績效")
    R["T7+"] = dict(folds=tp, pass_=all(v["a_t5_detects"] and v["b_t6_detects"] and v["c_t8_flags"] and v["c_test_ic_gt_0_3"] for v in tp.values()))
    R["partial_rerun"] = dict(items=["T1", "T7", "T7+"], n_reruns=len(done), seconds=round(time.time() - t0))
    return R
