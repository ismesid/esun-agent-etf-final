"""
P10 實驗 A (LGB_HL; 計畫 v2 §3): LightGBM 直接打分, h=20 標籤, 樣本時間衰減權重 (正規化平均 1), 選定後全訓練日重訓 (best_iteration),
分數 5 日 EMA (接續狀態)。v1 模式 (R6): h=5、HL=∞ 不傳 weight、不重訓、不平滑、6 組網格、v1 同分規則 → 須逐位重現 v1。
"""
from __future__ import annotations
import os
import numpy as np, pandas as pd
from . import p10_common as PC
from . import p9_models as MD

H = os.path.join(PC.RV, "outputs", "p3", "handoff")
GRID_DL = [(d, lr) for d in (1, 2, 3) for lr in (0.01, 0.1)]
WARMUP = 10
ALPHA = 1.0 / 3.0


def load_h20(D):
    """在 load_data 的結果上加入 y20 與 avail20 (label_available_at, ns)"""
    L = pd.read_parquet(os.path.join(H, "labels.parquet")); L = L[L.horizon == 20]
    di = pd.Index(D["dates"]); ci = pd.Index(D["codes"])
    t = di.get_indexer(L.date); i = ci.get_indexer(L.code.astype(str)); ok = (t >= 0) & (i >= 0)
    T, N = D["el"].shape
    y = np.full((T, N), np.nan); y[t[ok], i[ok]] = L.label.to_numpy()[ok]
    av = np.full((T, N), np.iinfo("int64").max, dtype="int64")
    av[t[ok], i[ok]] = L.label_available_at.dt.tz_convert("Asia/Taipei").dt.tz_localize(None).to_numpy("datetime64[ns]").astype("int64")[ok]
    D["y20"], D["avail20"] = y, av
    return D


def _rows_w(X, Y, days, hl, last_day):
    Xr, yr, g = MD.rows(X, Y, days)
    if hl is None:
        return Xr, yr, g, None
    w = 0.5 ** ((last_day - g).astype(float) / hl); w = w / w.mean()
    return Xr, yr, g, w


def _train(prm, Xs, ys, ws, Xv=None, yv=None, gv=None, rounds=1000, ref=None):
    import lightgbm as lgb
    dtr = ref if ref is not None else lgb.Dataset(Xs, ys, weight=ws, free_raw_data=False, params={"max_bin": 63})
    if Xv is None:
        return lgb.train(prm, dtr, num_boost_round=rounds), dtr
    dic = MD.DailyIC(yv, gv); dv = lgb.Dataset(Xv, yv, reference=dtr)
    bst = lgb.train(prm, dtr, num_boost_round=rounds, valid_sets=[dv], feval=lambda p, d: ("ic", dic(p), True),
                    callbacks=[lgb.early_stopping(100, first_metric_only=True, verbose=False)])
    return bst, dtr


def run_fold(X, Y, D, fold, v1_mode=False, hls=None):
    """回傳 dict(scores={LGB_HL, LGB_HL_fixed*}, record, tuning, refit_rows_max)。不計算任何測試窗 IC。"""
    import lightgbm as lgb
    nm, cutoff, a, b = fold[:4]
    dates = D["dates"]
    tr = MD.fold_days(dates, cutoff); sub, val = MD.split_days(tr)
    test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
    hls = [None] if v1_mode else (hls or PC.HL_A)
    Xv, yv, gv = MD.rows(X, Y, val)
    fits = []
    for hl in hls:
        Xs, ys, gs, ws = _rows_w(X, Y, sub, hl, sub[-1])
        dtr = None
        for depth, lr in GRID_DL:
            prm = {**MD.LGB_FIXED, "max_depth": depth, "num_leaves": 2 ** depth, "learning_rate": lr}
            bst, dtr = _train(prm, Xs, ys, ws, Xv, yv, gv, ref=dtr)
            fits.append(dict(hl=hl, depth=depth, lr=lr, best_iter=int(bst.best_iteration), val_ic=float(bst.best_score["valid_0"]["ic"]),
                             model=bst, prm=prm))
    hlkey = lambda h: 10 ** 9 if h is None else h
    pick = lambda F: sorted(F, key=lambda r: (-round(r["val_ic"], 12), -hlkey(r["hl"]), r["depth"], -r["lr"]))[0]
    out = dict(scores={}, record=dict(fold=nm, cutoff=cutoff, n_train_days=len(tr), n_sub_days=len(sub), n_val_days=len(val),
                                      sub_last=str(dates[sub[-1]].date()), val_first=str(dates[val[0]].date()),
                                      gap_days=int(val[0] - sub[-1]), test_first=str(dates[test[0]].date())),
               tuning=[{k: v for k, v in f.items() if k not in ("model", "prm")} | {"fold": nm} for f in fits])
    if v1_mode:
        best = pick(fits)
        out["scores"]["LGB_SCORE_v1mode"] = MD.predict_days(best["model"], X, test, "lgb", best["best_iter"])
        out["record"].update(depth=best["depth"], lr=best["lr"], iter=best["best_iter"], val_ic=best["val_ic"])
        return out
    # 重訓 (全部訓練日, 固定 best_iteration) + 平滑; 決策版本與固定版本
    variants = {"LGB_HL": pick(fits)}
    for hl in hls:
        variants[f"LGB_HL_fixed{'inf' if hl is None else hl}"] = pick([f for f in fits if f["hl"] == hl])
    refit_cache = {}
    for name, best in variants.items():
        key = (best["hl"], best["depth"], best["lr"])
        if key not in refit_cache:
            Xa, ya, ga, wa = _rows_w(X, Y, tr, best["hl"], tr[-1])
            bst, _ = _train(best["prm"], Xa, ya, wa, rounds=max(best["best_iter"], 1))
            refit_cache[key] = (bst, int(ga.max()) if len(ga) else -1, wa)
        bst, gmax, wa = refit_cache[key]
        out["scores"][name] = smooth_scores(bst, X, D["el"], test)
        if name == "LGB_HL":
            out["record"].update(hl=best["hl"], depth=best["depth"], lr=best["lr"], iter=best["best_iter"], val_ic=best["val_ic"],
                                 refit_rows_max_day=gmax, refit_w_mean=None if wa is None else float(wa.mean()),
                                 refit_w_last=None if wa is None else float(wa[-1]))
            out["model"] = bst
    return out


def smooth_scores(bst, X, el, test):
    """測試窗前 WARMUP 日起逐日打分; S_t = α p_t + (1−α) S_prev (在池才更新), 第一次出現 S = p; 只輸出測試窗"""
    T, N, _ = X.shape
    days = np.arange(max(test[0] - WARMUP, 0), test[-1] + 1)
    state = np.full(N, np.nan); out = np.full((T, N), np.nan)
    for t in days:
        m = ~np.isnan(X[t, :, 0])
        if m.sum() < MD.MIN_N:
            continue
        p = np.full(N, np.nan); p[m] = bst.predict(X[t][m])
        new = m & np.isnan(state); old = m & ~np.isnan(state)
        state[new] = p[new]; state[old] = ALPHA * p[old] + (1 - ALPHA) * state[old]
        if t >= test[0]:
            out[t, m] = state[m]
    return out
