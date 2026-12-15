"""E5 大跌時 22 檔還剩多少分散效果（PLAN_E5.md）。
python e5_diversification.py dev|val|selftest     （沒有 test：E5 不看 2026）
輸出 data/derived/final_report/e5/{stage}_*.csv
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
import bridge as B, common as C

NB, SEED = 10000, 20261216


# ---------------------------------------------------------------- 估計量
def day_stats(w, r):
    """w：股票權重（合計 1）；r：當日報酬。回傳抵銷率的分子分母與等權統計。"""
    n = len(r); rb = r.mean(); r2 = (r ** 2).mean()
    return dict(net=abs((w * r).sum()), gross=(w * np.abs(r)).sum(), net_eq=abs(rb), gross_eq=np.abs(r).mean(),
                rb2=rb ** 2, r2=r2, pair=(n * rb ** 2 - r2) / (n - 1), n=n, hhi=(w ** 2).sum())


def b_A(m, D, thr):
    k = (np.abs(m) >= thr) & np.isfinite(D)
    dn = m[k] < 0
    if dn.sum() < 5 or (~dn).sum() < 5:
        return np.nan
    X = np.column_stack([np.ones(k.sum()), dn, np.abs(m[k])])
    return np.linalg.lstsq(X, D[k], rcond=None)[0][1]


def gaps(m, r, beta, thr):
    out = {}
    for s, k in (("dn", m <= -thr), ("up", m >= thr)):
        k = k & np.isfinite(r) & np.isfinite(beta); M = m[k].sum()
        out["K_" + s] = r[k].sum() / M if k.any() else np.nan
        out["exp_" + s] = (beta[k] * m[k]).sum() / M if k.any() else np.nan
        out["gap_" + s] = out["K_" + s] - out["exp_" + s]
    out["b_B"] = out["gap_dn"] - out["gap_up"]
    return out


def boot(f, n, sign, L=10):
    """f(idx) → 估計量。sign=-1 檢定 <0；+1 檢定 >0。回傳點估計、單尾 p、basic 90% 區間。"""
    rng = np.random.default_rng(SEED); th = f(np.arange(n)); ts = []
    k = int(np.ceil(n / L))
    while len(ts) < NB:
        st = rng.integers(0, n - L + 1, k)
        v = f((st[:, None] + np.arange(L)).ravel()[:n])
        if np.isfinite(v):
            ts.append(v)
    ts = np.array(ts)
    p = (1 + np.sum(sign * (ts - th) >= sign * th)) / (NB + 1)
    return th, p, 2 * th - np.quantile(ts, .95), 2 * th - np.quantile(ts, .05)


def selftest():
    """已知答案：對稱的單因子世界 → 兩個估計量應約 0；下跌日 β 加大 → 應抓得到。"""
    rng = np.random.default_rng(1); T, N = 6000, 22
    m = rng.standard_t(4, T) * 0.008; thr = np.quantile(np.abs(m), .8); w = np.full(N, 1 / N)
    for name, extra in (("對稱", 0.0), ("下跌 β +0.4", 0.4)):
        beta = rng.uniform(.5, 1.2, N); bt = beta + extra * (m < 0)[:, None]
        r = bt * m[:, None] + rng.normal(0, .015, (T, N))
        D = np.array([(lambda s: 1 - s["net"] / s["gross"])(day_stats(w, x)) for x in r])
        g = gaps(m, r.mean(1), np.full(T, beta.mean()), thr)
        print(f"{name}: b_A={b_A(m, D, thr):+.4f}  b_B={g['b_B']:+.4f}  gap_dn={g['gap_dn']:+.4f}")


# ---------------------------------------------------------------- 主流程
def holdings(md, S, win, kw, ov):
    """重跑引擎，攔截 settle 取得每日收盤後的股數（不改引擎）。回傳 [(季, i, {代號: 股數})] 與日報酬。"""
    rec, orig, cur = [], B.settle, {}

    def tap(st, fo, md_, i1, **k):
        st2, r = orig(st, fo, md_, i1, **k)
        rec.append((cur["s"], i1, {c: q for c, q in st2.shares.items() if q > 0}))
        return st2, r
    B.settle = tap
    try:
        rets = []
        for s, (a, b) in enumerate(win):
            cur["s"] = s
            o, st = B.simulate(md, S, a, b, B.cfg(**kw), overlay_fn=ov)
            assert not st.disqualified and len(o) == 24, (s, len(o))
            rets.append(pd.DataFrame(dict(season=s, date=o.index, r=o["ret"].to_numpy())))
    finally:
        B.settle = orig
    return rec, pd.concat(rets, ignore_index=True)


def main(stage):
    B.set_stage(stage)
    out = os.path.join(B.OUT, "e5"); os.makedirs(out, exist_ok=True)
    md, P = B.load_market("pit"); W = B.load_wf_scores()
    F4 = B.align_scores(W, "F4", md); zero = np.where(md.eligible, 0.0, np.nan)
    m = C.e0_continuous(md).reindex(md.dates); U = C.universe(md); risk = C.own_risk(P, m)
    R = P["ret_adj"].reindex(index=md.dates, columns=md.codes)
    codes = np.array(md.codes); ci = {c: j for j, c in enumerate(codes)}
    Rv, mv = R.to_numpy(), m.to_numpy(); close = np.asarray(md.close, float)

    thr_f = os.path.join(out, "thresholds.json")
    if stage == "dev":
        a = np.abs(m.dropna())
        thr = {str(q): float(a.quantile(q / 100)) for q in (40, 70, 80, 90)}
        json.dump(thr, open(thr_f, "w"))
    else:
        thr = json.load(open(thr_f))
    t80, t40 = thr["80"], thr["40"]
    print(stage, "門檻", {k: round(v, 5) for k, v in thr.items()})

    # 安全分數與閘門（同 e3e4_strategies.py）
    r_vol = (-risk["VOL60"]).where(U).rank(axis=1, pct=True)
    r_db = (-risk["DBETA120"]).where(U & risk["VOL60"].notna()).rank(axis=1, pct=True)
    safety = (0.5 * r_vol + 0.5 * r_db).where(r_db.notna(), r_vol).to_numpy()
    Uv = U.to_numpy(); blocked = np.zeros_like(Uv)
    for i in range(len(md.dates)):
        idx = np.where(Uv[i] & np.isfinite(safety[i]))[0]
        order = sorted(idx, key=lambda j: (safety[i, j], codes[j]))[:int(np.floor(.2 * len(idx)))]
        blocked[i, order] = True
        blocked[i] |= Uv[i] & ~np.isfinite(safety[i])
    gate = lambda i: B.Overlay(no_add=frozenset(codes[blocked[i]]))

    first = {"dev": md.dates[md.dates >= pd.Timestamp("2020-01-01")][0], "val": pd.Timestamp("2024-12-31")}[stage]
    win = B.seasons(md, first, {"dev": B.DEV[1], "val": B.VAL[1]}[stage])
    print("seasons", len(win), win[0][0].date(), "→", win[-1][1].date())

    # ---------------- A
    tabs, desc, pca = {}, [], []
    for nm, (S, kw, ov) in {"F4": (F4, {}, None), "P1": (F4, {}, gate), "E0": (zero, dict(lam=0.0), None)}.items():
        rec, rets = holdings(md, S, win, kw, ov)
        ref = os.path.join(B.OUT, "e3e4", f"{stage}_daily.csv")
        if os.path.exists(ref):
            q = pd.read_csv(ref, parse_dates=["date"]); q = q[q.strategy == nm]
            print(nm, "與 e3e4 日報酬最大差", float(np.abs(q.r.to_numpy() - rets.r.to_numpy()).max()))
        rows, held = [], {}
        for (s0, i0, sh), (s1, i1, _) in zip(rec[:-1], rec[1:]):
            if s0 != s1 or not sh:
                continue
            assert i1 == i0 + 1
            j = np.array([ci[c] for c in sh]); v = np.array(list(sh.values()), float) * close[i0, j]
            r = np.nan_to_num(Rv[i1, j]); ok = np.isfinite(v); j, v, r = j[ok], v[ok], r[ok]
            rows.append(dict(season=s1, date=md.dates[i1], m=mv[i1], missing=int((~ok).sum()), **day_stats(v / v.sum(), r)))
            held[i1] = j
        T = pd.DataFrame(rows); T["D"] = 1 - T.net / T.gross; T["D_eq"] = 1 - T.net_eq / T.gross_eq
        tabs[nm] = T; T.to_csv(os.path.join(out, f"{stage}_A_daily_{nm}.csv"), index=False)
        for c, k in (("大跌", T.m <= -t80), ("大漲", T.m >= t80), ("平常", T.m.abs() <= t40)):
            x = T[k]
            desc.append(dict(strategy=nm, 日子=c, 天數=len(x), 平均m=x.m.mean(), 抵銷率=1 - x.net.sum() / x.gross.sum(),
                             抵銷率_等權=1 - x.net_eq.sum() / x.gross_eq.sum(), 等效獨立檔數=x.r2.sum() / x.rb2.sum(),
                             平均共動=x.pair.sum() / x.r2.sum(), 檔數=x.n.mean(), 權重等效檔數=(1 / x.hhi).mean(), 缺價=int(x.missing.sum())))
        for y, x in T.groupby(T.date.dt.year):                       # 第一主成分：每年、天數相同
            ii = md.dates.get_indexer(x.date); cnt = np.bincount(np.concatenate([held[i] for i in ii]), minlength=len(codes))
            j = np.where((cnt >= .5 * len(ii)) & (np.isfinite(Rv[ii]).all(0)))[0]
            o = ii[np.argsort(mv[ii])]; q = len(o) // 4; mid = (len(o) - q) // 2
            for c, k in (("跌 25%", o[:q]), ("中間 25%", o[mid:mid + q]), ("漲 25%", o[-q:])):
                sv = np.linalg.svd(Rv[np.ix_(k, j)], compute_uv=False) ** 2
                pca.append(dict(strategy=nm, year=y, 日子=c, 天數=q, 股票數=len(j), PC1=sv[0] / sv.sum()))
    print(pd.DataFrame(desc).round(4).to_string())
    pd.DataFrame(desc).to_csv(os.path.join(out, f"{stage}_A_desc.csv"), index=False, encoding="utf-8-sig")
    pca = pd.DataFrame(pca); pca.to_csv(os.path.join(out, f"{stage}_A_pca.csv"), index=False, encoding="utf-8-sig")
    print(pca.pivot_table(index=["strategy", "year"], columns="日子", values="PC1").round(3).to_string())

    # ---------------- B（t−1 日已知的 β、池、閘門 → t 日報酬）
    bt = risk["BETA120"].where(U); q5 = np.ceil(bt.rank(axis=1, pct=True) * 5).shift(1).to_numpy()
    b1 = bt.shift(1).to_numpy(); bl1 = np.vstack([np.zeros((1, len(codes)), bool), blocked[:-1]]); u1 = np.isfinite(b1)
    lo_d, hi_d = (pd.Timestamp(B.DEV[0]), pd.Timestamp(B.DEV[1])) if stage == "dev" else (pd.Timestamp(B.VAL[0]), pd.Timestamp(B.VAL[1]))
    days = np.where((md.dates >= lo_d) & (md.dates <= hi_d) & np.isfinite(mv) & u1.any(1))[0]
    print("B 期間", md.dates[days[0]].date(), "→", md.dates[days[-1]].date(), len(days), "天")
    grp = {f"β第{g}組": q5 == g for g in range(1, 6)}
    grp["閘門擋掉"] = u1 & bl1; grp["閘門放行"] = u1 & ~bl1
    ser, rows = {}, []
    for nm, G in grp.items():
        G = G & np.isfinite(Rv) & u1
        with np.errstate(invalid="ignore"):
            n = G.sum(1); r = np.where(G, Rv, 0).sum(1) / np.where(n, n, np.nan); be = np.where(G, b1, 0).sum(1) / np.where(n, n, np.nan)
        ser[nm] = (r[days], be[days]); rows.append(dict(組=nm, 平均檔數=n[days].mean(), 平均β=np.nanmean(be[days]), **gaps(mv[days], r[days], be[days], t80)))
    tb = pd.DataFrame(rows); tb.to_csv(os.path.join(out, f"{stage}_B_groups.csv"), index=False, encoding="utf-8-sig")
    print("大跌日", int((mv[days] <= -t80).sum()), "大漲日", int((mv[days] >= t80).sum())); print(tb.round(3).to_string())
    low = (q5 == 1)[days]; print("最低 β 組被閘門擋掉的比例", round(float((low & bl1[days]).sum() / low.sum()), 4))

    # ---------------- 檢定與敏感度
    T = tabs["F4"]; mA, D, De = T.m.to_numpy(), T.D.to_numpy(), T.D_eq.to_numpy(); dA = T.date.to_numpy()
    mB = mv[days]; r1, be1 = ser["β第1組"]; dB = md.dates[days].to_numpy()
    crash = lambda d: ~((d >= np.datetime64("2020-01-01")) & (d < np.datetime64("2020-05-01")))
    res = []
    for lab, q, L, eq, exc in (("主", "80", 10, 0, 0), ("門檻70", "70", 10, 0, 0), ("門檻90", "90", 10, 0, 0), ("L=20", "80", 20, 0, 0),
                               ("排除2020/1–4", "80", 10, 0, 1), ("A等權", "80", 10, 1, 0)):
        ka, kb = (crash(dA), crash(dB)) if exc else (np.ones(len(dA), bool), np.ones(len(dB), bool))
        x, y = mA[ka], (De if eq else D)[ka]
        res.append(("A", lab) + boot(lambda ix: b_A(x[ix], y[ix], thr[q]), len(x), -1, L))
        if not eq:
            x2, r2, e2 = mB[kb], r1[kb], be1[kb]
            res.append(("B", lab) + boot(lambda ix: gaps(x2[ix], r2[ix], e2[ix], thr[q])["b_B"], len(x2), +1, L))
    Z = pd.DataFrame(res, columns=["檢定", "設定", "估計", "p單尾", "lo90", "hi90"]).sort_values(["檢定"], kind="stable")
    k = Z.設定 == "主"; ps = Z[k].set_index("檢定")["p單尾"].sort_values()
    h1 = min(1, 2 * ps.iloc[0]); hol = {ps.index[0]: h1, ps.index[1]: max(h1, ps.iloc[1])}
    Z["p_holm"] = np.where(k, Z.檢定.map(hol), np.nan)
    Z.to_csv(os.path.join(out, f"{stage}_tests.csv"), index=False, encoding="utf-8-sig"); print(Z.round(4).to_string(index=False))

    # ---------------- 事後（看過開發期主結果才加，只描述；PLAN_E5 偏離紀錄）：兩組相減，共同的大盤不對稱會消掉
    post = []
    allr = [np.nanmean(np.vstack([ser[f"β第{g}組"][i] for g in range(2, 6)]), axis=0) for i in (0, 1)]
    for lab, X, Y in (("最低 β 組 − 其他四組", ser["β第1組"], allr), ("閘門擋掉 − 放行", ser["閘門擋掉"], ser["閘門放行"])):
        for key in ("b_B", "K_dn", "K_up"):
            f = lambda ix: gaps(mB[ix], X[0][ix], X[1][ix], t80)[key] - gaps(mB[ix], Y[0][ix], Y[1][ix], t80)[key]
            th, _, lo, hi = boot(f, len(mB), +1); post.append((lab, key, th, lo, hi))
    post = pd.DataFrame(post, columns=["比較", "量", "差", "lo90", "hi90"])
    post.to_csv(os.path.join(out, f"{stage}_posthoc.csv"), index=False, encoding="utf-8-sig"); print("事後\n" + post.round(4).to_string(index=False))


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else ""
    assert a in ("dev", "val", "selftest"), "用法：e5_diversification.py dev|val|selftest（E5 不看 2026）"
    selftest() if a == "selftest" else main(a)
