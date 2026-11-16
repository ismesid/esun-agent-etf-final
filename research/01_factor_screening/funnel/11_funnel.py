"""
Step 11: 因子篩選漏斗第 3–6 關 (骨架 M3 §3c) — 設定全部在 funnel_config.py, 事前寫死

第 3a 關  IC 衰減與換手預篩
第 3b 關  Newey-West t (h=5, lag 4)、五分組; 先驗族 Holm 5% (且方向符合文獻)、探勘族 BH 10%
第 4 關   因子截面 rank 相關聚類 (≥0.7 同群, 每群留 |t| 最大) → 依序檢查控制已入選因子後的殘差 IC (NW t ≥ 1.96)
第 5 關   開發期 7 個年分塊折內重跑 3–4 關, 統計入選次數與方向一致性
第 6 關   折外 (年分塊 purged CV) + 終審窗 (月 walk-forward) 的組合績效; 對照: 漏斗 vs 全部候選 vs 先驗族;
          兩個基準: 受限市值加權 (2330 ≤25%、其他 ≤10%)、市值前 25 大等權; 滾動 24 日窗口; Deflated Sharpe
主要因子  程式規則 (見 pick_main), 不手挑
回測修正  選股只用 d 日資訊; d+1 停牌買不到 → 該部位留現金; 出場日停牌 → 用最後可成交價
"""
import time, json, numpy as np, pandas as pd
from scipy.stats import norm, skew, kurtosis
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
from common import load_factors, eligible, load_meta
import funnel_config as C

t0 = time.time()
K = pd.read_pickle("funnel_cache.pkl")
names, dates = K["names"], K["dates"]; IC, AC5, Q, CD, CORR = K["IC"], K["AC5"], K["Q"], K["CORR_DATES"], K["CORR"]
P = pd.read_pickle("panel.pkl"); F = load_factors()
codes = list(P["close"].columns); T, N = len(dates), len(codes)
EL_SEL = eligible(P, next_day=False, universe=C.UNIVERSE).to_numpy()
AV = P["avwap"].to_numpy(); AVF = P["avwap"].ffill().to_numpy()
MC = P["mcap_m"].to_numpy()
LAB5 = (P["avwap"].shift(-1 - C.H_MAIN) / P["avwap"].shift(-1) - 1).to_numpy()
L5R = pd.DataFrame(np.where(EL_SEL & ~np.isnan(LAB5), LAB5, np.nan)).rank(axis=1, pct=True).to_numpy()
RK = {n: F[n].astype(float).where(pd.DataFrame(EL_SEL, index=dates, columns=codes)).rank(axis=1, pct=True).to_numpy().astype("float32") for n in names}
PRIOR = C.PRIOR; prior_names = [n for n in names if n in PRIOR]; explore_names = [n for n in names if n not in PRIOR]
didx = pd.Series(np.arange(T), index=dates)
print("loaded", round(time.time() - t0), "s", flush=True)


# ------------------------------------------------------------------ 統計工具
def nw_t(x, lag):
    x = np.asarray(x, float); x = x[~np.isnan(x)]; n = len(x)
    if n < 50: return np.nan
    m = x.mean(); e = x - m
    v = e @ e / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return m / np.sqrt(v / n)


def holm(p, alpha):
    p = np.asarray(p); o = np.argsort(p); m = len(p); ok = np.zeros(m, bool)
    for r, i in enumerate(o):
        if p[i] <= alpha / (m - r): ok[i] = True
        else: break
    return ok


def bh(p, q):
    p = np.asarray(p); m = len(p); o = np.argsort(p)
    pass_ = p[o] <= q * np.arange(1, m + 1) / m
    ok = np.zeros(m, bool)
    if pass_.any(): ok[o[: np.where(pass_)[0].max() + 1]] = True
    return ok


def row_corr(a, b, mask):
    a = np.where(mask, a, np.nan); b = np.where(mask, b, np.nan)
    a = a - np.nanmean(a, 1, keepdims=True); b = b - np.nanmean(b, 1, keepdims=True)
    num = np.nansum(a * b, 1); den = np.sqrt(np.nansum(a * a, 1) * np.nansum(b * b, 1))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = num / den
    r[mask.sum(1) < 30] = np.nan
    return r


# ------------------------------------------------------------------ 第 3–4 關 (給定訓練日)
def run_gates(train, detail=False):
    """train: bool array (T,) 訓練日. 回傳 dict(selected, sign, weight, table)"""
    ic = {h: IC[(C.UNIVERSE, h)][train] for h in C.HORIZONS}
    m = {h: ic[h].mean() for h in C.HORIZONS}
    t5 = pd.Series({n: nw_t(ic[C.H_MAIN][n].to_numpy(), C.NW_LAG) for n in names})
    p5 = pd.Series(2 * norm.sf(t5.abs()), index=names).fillna(1.0)
    ac5 = AC5[train].mean()
    qm = np.nanmean(Q[train], axis=0)                                      # factors × 5
    sign = pd.Series(np.sign(m[C.H_MAIN]), index=names).replace(0, 1.0)
    for n in prior_names: sign[n] = PRIOR[n][0]
    spread = pd.Series((qm[:, 4] - qm[:, 0]), index=names) * sign
    mono = pd.Series([pd.Series(qm[j]).corr(pd.Series(range(5)), method="spearman") for j in range(len(names))], index=names) * sign
    rej3a = ((m[5].abs() < C.GATE3A_IC_MIN) & (m[10].abs() < C.GATE3A_IC_MIN)) | (ac5 < C.GATE3A_AC5_MIN)
    pp = p5.where(~rej3a, 1.0)
    ok_prior = pd.Series(holm(pp[prior_names].to_numpy(), C.HOLM_ALPHA), index=prior_names)
    ok_prior &= pd.Series({n: np.sign(m[C.H_MAIN][n]) == PRIOR[n][0] for n in prior_names})
    ok_exp = pd.Series(bh(pp[explore_names].to_numpy(), C.BH_Q), index=explore_names)
    pass3b = pd.concat([ok_prior, ok_exp]).reindex(names).fillna(False) & (spread > 0) & ~rej3a
    cand = [n for n in names if pass3b[n]]
    kept, cluster_of, marg_t = [], {}, {}
    if cand:
        cidx = [names.index(n) for n in cand]
        sel_dates = np.isin(CD, dates[train])
        Cm = np.nanmean(CORR[sel_dates][:, cidx][:, :, cidx], axis=0)
        Cm = np.nan_to_num(Cm, nan=0.0)
        if len(cand) > 1:
            D = 1 - np.abs(Cm); np.fill_diagonal(D, 0); D = np.clip((D + D.T) / 2, 0, 2)
            lab = fcluster(linkage(squareform(D, checks=False), "average"), t=1 - C.GATE4_CORR, criterion="distance")
        else:
            lab = np.array([1])
        reps = []
        for c in np.unique(lab):
            mem = [cand[i] for i in np.where(lab == c)[0]]
            best = max(mem, key=lambda n: abs(t5[n]))
            for n in mem: cluster_of[n] = best
            reps.append(best)
        reps.sort(key=lambda n: -abs(t5[n]))
        tr = np.where(train)[0]
        Ly = L5R[tr]
        for n in reps:
            y = sign[n] * (RK[n][tr] - 0.5)
            if kept:
                X = np.stack([np.nan_to_num(sign[a] * (RK[a][tr] - 0.5)) for a in kept], axis=2)   # T,N,k
                msk = ~np.isnan(y) & ~np.isnan(Ly)
                yz = np.where(msk, y, 0.0); Xz = X * msk[..., None]
                XtX = np.einsum("tnk,tnj->tkj", Xz, Xz) + 1e-6 * np.eye(len(kept))
                Xty = np.einsum("tnk,tn->tk", Xz, yz)
                beta = np.linalg.solve(XtX, Xty[..., None])[..., 0]
                res = yz - np.einsum("tnk,tk->tn", Xz, beta)
                r = row_corr(res, Ly, msk)
                mt = nw_t(r, C.NW_LAG)
            else:
                mt = t5[n] * sign[n]
            marg_t[n] = mt
            if not kept or mt >= C.GATE4_MARGINAL_T:
                kept.append(n)
    out = dict(selected=kept, sign=sign, weight=m[C.H_MAIN].abs())
    if detail:
        out["table"] = pd.DataFrame({
            "IC1": m[1], "IC5": m[5], "IC10": m[10], "IC20": m[20],
            "ICIR5": m[5] / ic[5].std(), "t5_NW": t5, "t20_NW": pd.Series({n: nw_t(ic[20][n].to_numpy(), 19) for n in names}),
            "p5": p5, "AC5": ac5, "Q1": qm[:, 0], "Q5": qm[:, 4], "spread_Q5_Q1_signed": spread, "monotonic_signed": mono,
            "sign_used": sign, "gate3a_reject": rej3a, "gate3b_pass": pass3b,
            "gate4_cluster_rep": pd.Series(cluster_of), "gate4_marginal_t": pd.Series(marg_t),
            "gate4_kept": pd.Series({n: n in kept for n in names})})
    return out


# ------------------------------------------------------------------ 分數與回測
def score_from(sel, sign, weight, days):
    """rank-z 加權: z = (pct rank - 0.5)/0.2887, 權重 = 訓練期 |IC5|"""
    S = np.full((T, N), np.nan)
    if not sel: return S
    w = np.array([weight[n] for n in sel], float); w = w / w.sum() if w.sum() > 0 else np.ones(len(sel)) / len(sel)
    acc = np.zeros((days.sum(), N)); cnt = np.zeros((days.sum(), N))
    for n, wi in zip(sel, w):
        z = (RK[n][days] - 0.5) / 0.2887 * sign[n]
        acc += np.nan_to_num(z) * wi; cnt += (~np.isnan(z)) * wi
    with np.errstate(invalid="ignore"):
        S[days] = np.where(cnt >= 0.5, acc / np.where(cnt > 0, cnt, 1), np.nan)
    S[~EL_SEL] = np.nan
    return S


def capped_weights(w, caps):
    w = w / w.sum()
    for _ in range(50):
        over = w > caps
        if not over.any(): break
        excess = (w[over] - caps[over]).sum(); w[over] = caps[over]
        free = ~over & (w < caps)
        if not free.any(): break
        w[free] += excess * w[free] / w[free].sum()
    return w


i2330 = codes.index("2330")


def backtest(score, a, b):
    """日頻 NAV (成交均價到成交均價). 每 STEP 日在 d 日收盤後依分數選股, d+1 成交"""
    days = np.where((dates >= a) & (dates <= b))[0]
    held = set(); rows = []
    for k, i in enumerate(days[::C.STEP]):
        if i + 1 >= T: break
        end = min(i + 1 + C.STEP, T - 1)
        s = score[i]; ok = EL_SEL[i] & ~np.isnan(s)
        if ok.sum() < 60: continue
        order = np.argsort(-np.where(ok, s, -np.inf))[: ok.sum()]
        top_buf = set(order[: C.BUFFER])
        keep = [j for j in held if j in top_buf]
        new = [j for j in order if j not in keep][: C.TOP_N - len(keep)]
        bought = [j for j in new if not np.isnan(AV[i + 1, j])]          # d+1 停牌 → 買不到, 留現金
        sold = [j for j in held if j not in keep]
        pick = keep + bought
        cost = (len(sold) * C.SELL_COST + len(bought) * C.BUY_COST) / C.TOP_N
        base = AVF[i + 1]
        path = AVF[i + 1: end + 1] / base                                  # 用最後可成交價 (出場停牌也適用)
        port = (np.nansum(path[:, pick], 1) + (C.TOP_N - len(pick))) / C.TOP_N if pick else np.ones(len(path))
        uni = np.where(ok)[0]
        ew = np.nanmean(path[:, uni], 1)
        mc = np.nan_to_num(MC[i, uni]); caps = np.where(uni == i2330, 0.25, 0.10)
        wc = capped_weights(mc.copy(), caps)
        capw = np.nansum(path[:, uni] * wc, 1) / np.nansum(np.where(np.isnan(path[:, uni]), 0, 1) * wc, 1)
        t25 = uni[np.argsort(-mc)[:25]]
        top25 = np.nanmean(path[:, t25], 1)
        for q in range(1, len(path)):
            r = lambda v: v[q] / v[q - 1] - 1
            rows.append((dates[i + 1 + q], r(port) - (cost if q == 1 else 0), r(ew), r(capw), r(top25),
                         (len(sold) / C.TOP_N if held else 1.0) if q == 1 else np.nan))
        held = set(pick)
    return pd.DataFrame(rows, columns=["date", "port", "ew", "capw", "top25", "turnover"]).set_index("date")


def metrics(bt, a, b, label):
    x = bt.loc[a:b]
    if len(x) < 20: return {}
    out = {"strategy": label, "from": a, "to": b, "days": len(x),
           "組合年化": (1 + x.port).prod() ** (252 / len(x)) - 1, "每週換手": x.turnover.mean()}
    nav = (1 + x.port).cumprod(); out["最大回撤"] = float((nav / nav.cummax() - 1).min())
    for bn, bl in [("ew", "等權"), ("capw", "受限市值加權"), ("top25", "前25大等權")]:
        ex = x.port - x[bn]
        out[f"{bl}年化"] = (1 + x[bn]).prod() ** (252 / len(x)) - 1
        out[f"超額_{bl}"] = ex.mean() * 252
        out[f"IR_{bl}"] = ex.mean() / ex.std() * np.sqrt(252)
        roll = (1 + x.port).rolling(24).apply(np.prod, raw=True) - (1 + x[bn]).rolling(24).apply(np.prod, raw=True)
        roll = roll.dropna()
        out[f"24日勝率_{bl}"] = (roll > 0).mean(); out[f"24日P5_{bl}"] = roll.quantile(0.05); out[f"24日中位數_{bl}"] = roll.median()
    return out


def score_ic(S, days):
    r = row_corr(pd.DataFrame(S).rank(axis=1, pct=True).to_numpy(), L5R, ~np.isnan(S) & ~np.isnan(L5R))
    r = np.where(days, r, np.nan)
    return np.nanmean(r), nw_t(r, C.NW_LAG)


# ------------------------------------------------------------------ 開發期: 全期 + 7 個年分塊折
dev = (dates >= C.DEV[0]) & (dates <= C.DEV[1])
full = run_gates(dev, detail=True)
print("full-dev gates", round(time.time() - t0), "s; selected", full["selected"], flush=True)

folds = [("2018H2", "2018-07-01", "2018-12-31")] + [(str(y), f"{y}-01-01", f"{y}-12-31") for y in range(2019, 2025)]
fold_sel, S_funnel, S_all = {}, np.full((T, N), np.nan), np.full((T, N), np.nan)
S_main_cv, fold_main = np.full((T, N), np.nan), {}
ROLE = {n: C.logic_of(n) for n in names}
MAIN_OK = [n for n in names if ROLE[n][2] == "主要候選" and ROLE[n][3]]


def pick_main_fold(g):
    """折內版主要因子規則 (沒有第 5 關, 因為第 5 關要跨折): 第 4 關入選的主要候選 → 不足 3 個用第 3b 關通過者依 |t| 補 (不同群)"""
    tb = g["table"]
    main = [n for n in g["selected"] if n in MAIN_OK]
    main.sort(key=lambda n: -abs(tb.t5_NW[n])); main = main[: C.N_MAIN[1]]
    extra = sorted([n for n in MAIN_OK if tb.gate3b_pass[n] and n not in main], key=lambda n: -abs(tb.t5_NW[n]))
    for n in extra:
        if len(main) >= C.N_MAIN[0]: break
        if all(tb.gate4_cluster_rep.get(n) != tb.gate4_cluster_rep.get(m) for m in main): main.append(n)
    return main
for nm, a, b in folds:
    test = (dates >= a) & (dates <= b)
    ti = np.where(test)[0]
    lo, hi = max(ti[0] - C.PURGE, 0), min(ti[-1] + C.EMBARGO, T - 1)
    blocked = np.zeros(T, bool); blocked[lo: hi + 1] = True
    train = dev & ~blocked
    g = run_gates(train, detail=True)
    fold_sel[nm] = {n: int(g["sign"][n]) for n in g["selected"]}
    fm = pick_main_fold(g); fold_main[nm] = fm
    S_main_cv[test] = score_from(fm, g["sign"], pd.Series(1.0, index=names), test)[test]
    S_funnel[test] = score_from(g["selected"], g["sign"], g["weight"], test)[test]
    S_all[test] = score_from(names, g["sign"], g["weight"], test)[test]
    print("fold", nm, len(g["selected"]), g["selected"], "main:", fm, round(time.time() - t0), "s", flush=True)

freq = pd.Series({n: sum(n in s for s in fold_sel.values()) for n in names})
signc = pd.Series({n: len({s[n] for s in fold_sel.values() if n in s}) <= 1 for n in names})


# ------------------------------------------------------------------ 主要因子 (程式規則)
def pick_main(tab):
    role = {n: C.logic_of(n) for n in names}
    elig = [n for n in names if role[n][2] == "主要候選" and role[n][3]]
    rule = [n for n in full["selected"] if n in elig and freq[n] >= C.GATE5_MIN_FOLDS and signc[n]]
    rule.sort(key=lambda n: -abs(tab.t5_NW[n]))
    main, how = rule[: C.N_MAIN[1]], {n: "規則: 第4關入選+主要候選+可核對+第5關穩定" for n in rule[: C.N_MAIN[1]]}
    if len(main) < C.N_MAIN[0]:          # 備援 (事前寫好): 用第 3b 關通過的主要候選, 依 |t| 補到 3 個, 但不與已選者同一群
        extra = [n for n in names if n in elig and tab.gate3b_pass[n] and n not in main and freq[n] >= 1]
        extra.sort(key=lambda n: -abs(tab.t5_NW[n]))
        for n in extra:
            if len(main) >= C.N_MAIN[0]: break
            if all(tab.gate4_cluster_rep.get(n) != tab.gate4_cluster_rep.get(m) for m in main):
                main.append(n); how[n] = "備援: 第3b關通過、第4關或第5關未過"
    return main, how


tab = full["table"]
main, how = pick_main(tab)
print("main factors:", main, flush=True)

# 先驗族 (純文獻, 不看資料) 與主要因子組合: 等權、方向固定
w1 = pd.Series(1.0, index=names)
prior_sign = pd.Series({n: PRIOR[n][0] for n in prior_names})
alldays = np.ones(T, bool)
S_prior = score_from(prior_names, prior_sign, w1, alldays)
S_main = score_from(main, full["sign"], w1, alldays)

# ------------------------------------------------------------------ 終審窗: 月 walk-forward (因子清單凍結, 權重逐月用擴張窗重估) — 已看過
fin = (dates >= C.FINAL[0]) & (dates <= C.FINAL[1])
months = sorted(set(dates[fin].to_period("M")))
S_wf_funnel, S_wf_all = np.full((T, N), np.nan), np.full((T, N), np.nan)
for mth in months:
    test = (dates.to_period("M") == mth)
    ti = np.where(test)[0]
    train = (np.arange(T) < ti[0] - C.PURGE) & (dates >= C.DEV[0])
    ic5 = IC[(C.UNIVERSE, 5)][train].mean()
    sg = np.sign(ic5).replace(0, 1.0)
    sg_frozen = full["sign"]
    S_wf_funnel[test] = score_from(full["selected"], sg_frozen, ic5.abs(), test)[test]
    S_wf_all[test] = score_from(names, sg, ic5.abs(), test)[test]
print("walk-forward done", round(time.time() - t0), "s", flush=True)

# ------------------------------------------------------------------ 回測與指標
res, curves = [], {}
DEVR, FINR = ("2018-07-01", "2024-12-31"), ("2025-01-01", "2026-12-31")
for label, S, (a, b) in [("漏斗 (折外)", S_funnel, DEVR), ("全部候選 (折外)", S_all, DEVR),
                         ("先驗族 10 個 (純文獻)", S_prior, DEVR), ("主要因子規則 (折外)", S_main_cv, DEVR), ("主要因子 (樣本內選出)", S_main, DEVR),
                         ("漏斗 (終審窗, 已看過)", S_wf_funnel, FINR), ("全部候選 (終審窗, 已看過)", S_wf_all, FINR),
                         ("先驗族 10 個 (終審窗, 已看過)", S_prior, FINR), ("主要因子 (終審窗, 已看過)", S_main, FINR)]:
    bt = backtest(S, a, b); curves[label] = bt
    mt = metrics(bt, a, b, label)
    days = (dates >= a) & (dates <= b)
    mt["分數IC5"], mt["分數IC5_t"] = score_ic(S, days)
    res.append(mt)
    print(label, {k: round(v, 3) for k, v in mt.items() if isinstance(v, float)}, flush=True)
R = pd.DataFrame(res)

# 單因子選股 (開發期, 用開發期方向) → Deflated Sharpe 的試驗間變異 + 第 3b 關扣成本報酬
single = {}
for n in names:
    s = full["sign"][n] * (RK[n].astype(float) - 0.5)
    s[~EL_SEL] = np.nan
    bt = backtest(s, *DEVR)
    ex = bt.port - bt.ew
    single[n] = (ex.mean() * 252, ex.mean() / ex.std() * np.sqrt(252) if ex.std() > 0 else np.nan)
print("single-factor backtests", round(time.time() - t0), "s", flush=True)
tab["單因子選股超額_開發期"] = pd.Series({n: v[0] for n, v in single.items()})
tab["單因子選股IR_開發期"] = pd.Series({n: v[1] for n, v in single.items()})


def dsr(ex, sr_trials, n_trials):
    ex = ex.dropna(); Tn = len(ex)
    sr = ex.mean() / ex.std()
    v = np.nanvar(np.asarray(sr_trials) / np.sqrt(252))
    g = 0.5772156649
    sr0 = np.sqrt(v) * ((1 - g) * norm.ppf(1 - 1 / n_trials) + g * norm.ppf(1 - 1 / (n_trials * np.e)))
    sk, ku = skew(ex), kurtosis(ex, fisher=False)
    z = (sr - sr0) * np.sqrt(Tn - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(norm.cdf(z)), float(sr * np.sqrt(252)), float(sr0 * np.sqrt(252))


sr_trials = [v[1] for v in single.values() if np.isfinite(v[1])]
D = []
for label in curves:
    bt = curves[label]
    for ntr in [50, C.N_STRATEGY_TRIALS]:
        p, sr, sr0 = dsr(bt.port - bt.ew, sr_trials, ntr)
        D.append({"strategy": label, "N_trials": ntr, "年化Sharpe(超額)": sr, "門檻SR0(年化)": sr0, "DSR機率": p})
D = pd.DataFrame(D)

# ------------------------------------------------------------------ 對照欄: 時點正確池、AI 硬體近似池 (只報告, 不參與篩選)
devmask = dev
for u in C.CHECK_UNIVERSES:
    for h in [5, 20]:
        tab[f"IC{h}_{u}"] = IC[(u, h)][devmask].mean()
    tab[f"t5_{u}"] = pd.Series({n: nw_t(IC[(u, 5)][devmask][n].to_numpy(), C.NW_LAG) for n in names})
for u in C.CHECK_UNIVERSES:
    tab[f"換池IC5掉一半以上_{u}"] = (np.sign(tab[f"IC5_{u}"]) != np.sign(tab.IC5)) | (tab[f"IC5_{u}"].abs() < 0.5 * tab.IC5.abs())
fin_ic = IC[(C.UNIVERSE, 5)][fin].mean()
tab["IC5_終審窗_已看過"] = fin_ic
tab["終審窗方向一致_已看過"] = np.sign(fin_ic) == tab.sign_used

# 經濟邏輯、先驗族、折內統計
lg = pd.DataFrame([C.logic_of(n) for n in names], index=names, columns=["家族", "經濟邏輯", "角色", "可核對"])
tab = lg.join(tab)
tab["先驗族"] = [n in PRIOR for n in names]
tab["文獻預期方向"] = [PRIOR[n][0] if n in PRIOR else np.nan for n in names]
tab["文獻來源"] = [PRIOR[n][2] if n in PRIOR else "" for n in names]
tab["第5關_入選折數(7)"] = freq; tab["第5關_方向一致"] = signc
tab["主要因子"] = [n in main for n in names]; tab["主要因子_產生方式"] = pd.Series(how)
meta = load_meta().set_index("factor")["note"]
tab["說明"] = meta.reindex(names)
tab.index.name = "factor"
tab.to_csv("funnel_factor_table.csv", encoding="utf-8-sig")
R.to_csv("funnel_strategies.csv", index=False, encoding="utf-8-sig")
D.to_csv("funnel_dsr.csv", index=False, encoding="utf-8-sig")
pd.DataFrame([(f, n, s) for f, d in fold_sel.items() for n, s in d.items()], columns=["fold", "factor", "sign"]).to_csv("funnel_folds.csv", index=False, encoding="utf-8-sig")
pd.DataFrame([(f, i + 1, n) for f, l in fold_main.items() for i, n in enumerate(l)], columns=["fold", "order", "factor"]).to_csv("funnel_folds_main.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(C.TRIALS, columns=["輪次", "項目", "數量"]).to_csv("funnel_trials.csv", index=False, encoding="utf-8-sig")
pd.to_pickle({"S_main": S_main, "S_prior": S_prior, "S_funnel_cv": S_funnel, "main": main, "full_selected": full["selected"],
              "full_sign": full["sign"], "curves": curves}, "funnel_result.pkl")
json.dump({"version": C.VERSION, "main": main, "full_selected": full["selected"], "fold_selected": fold_sel},
          open("funnel_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done", round(time.time() - t0), "s")
