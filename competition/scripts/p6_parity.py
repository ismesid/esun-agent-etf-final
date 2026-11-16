"""
Phase 6.3 資料源驗收: 官方日資料 vs TEJ (2026-09-01..2026-10-14, 官方 150 檔)。門檻 (提案 §6.3, 跑前寫定):
  收盤 |差| < 0.005 的比例 ≥ 99.5%;  均價相對差 < 0.1% 的比例 ≥ 99%;  報酬方向一致 ≥ 99.5%
  DY、F_HOLD、市值 每日截面 Spearman 中位 ≥ 0.99;  次日漲跌停價相同比例 ≥ 99%
  月營收年增率 |差| < 0.1 個百分點 比例 ≥ 95%
  F4 分數 (live_from=2026-09-01 全程官方資料) vs 研究分數: 每日 Spearman 中位 ≥ 0.97, 前 22 名重疊中位 ≥ 20
輸出 outputs/p6/parity_summary.json, parity_daily.csv
"""
import os, sys, json, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import factors as FX, daily as D, feeds as F
OUT = os.path.join(RV, "outputs", "p6")
P = D._panel(); TD = D.trading_days(); codes = D.official150()
W2 = pd.read_pickle(os.path.join(RV, "outputs", "p2_market_extra.pkl"))
days = TD[(TD >= "2026-09-01") & (TD <= "2026-10-14")]
rows = []; live = {}
for d in days:
    df, ex, pv, ms = FX.live_day(d.strftime("%Y-%m-%d"), offline=True); live[d] = (df, ex)
for k, d in enumerate(days):
    df, ex = live[d]; c = [x for x in codes if x in df.index]
    tc = P["close"].loc[d, c]; lc = df.close.reindex(c)
    tv = P["vwap"].loc[d, c]; lv = df.vwap.reindex(c)
    r = dict(date=d.date(), n=len(c), close_eq=float(((tc - lc).abs() < 0.005)[tc.notna() & lc.notna()].mean()),
             vwap_rel=float(((tv - lv).abs() / tv < 0.001)[tv.notna() & lv.notna()].mean()))
    if k:
        pdf, pex = live[days[k - 1]]
        ref_t, up_t, dn_t = FX.twse_next_limits(pdf.close.reindex(c), pex, d)
        ref = pdf.next_ref.reindex(c).where(pdf.next_ref.reindex(c).notna(), ref_t)
        lr = lc / ref - 1; tr = P["ret_adj"].loc[d, c]; m = lr.notna() & tr.notna() & (lc.notna())
        r["ret_sign"] = float((np.sign(lr[m].round(6)) == np.sign(tr[m].round(6))).mean()); r["ret_absdiff_med"] = float((lr[m] - tr[m]).abs().median())
        up = pdf.next_up.reindex(c).where(pdf.next_up.reindex(c).notna(), up_t); dn = pdf.next_dn.reindex(c).where(pdf.next_dn.reindex(c).notna(), dn_t)
        tu, td_ = W2["next_up"].loc[days[k - 1]].reindex(c), W2["next_dn"].loc[days[k - 1]].reindex(c)
        mm = tu.notna() & up.notna(); r["limits_eq"] = float((((tu - up).abs() < 1e-6) & ((td_ - dn).abs() < 1e-6))[mm].mean())
    for n, tej, lv_ in (("DY", P["dy"].loc[d, c], df.dy.reindex(c)), ("F_HOLD", D._tej_fhold().loc[d].reindex(c), df.f_hold.reindex(c)),
                        ("MCAP", P["mcap_m"].loc[d, c], df.mcap_m.reindex(c))):
        m = tej.notna() & lv_.notna()
        r[f"{n}_spearman"] = float(tej[m].rank().corr(lv_[m].rank())); r[f"{n}_absdiff_med"] = float((tej[m] - lv_[m]).abs().median()); r[f"{n}_n"] = int(m.sum())
    rows.append(r)
R = pd.DataFrame(rows)
# 月營收
rev = FX.load_tej_revenue_yoy()           # 官方來源 = OpenAPI 每日快照 (2026-10-20 起; 只有最新一期, 先前的 mopsov 對照已停用)
mops, _ = FX.official_revenue(pd.date_range("2026-10-15", pd.Timestamp.today().normalize()), offline=True)
mg = mops.merge(rev, on=["code", "ym"], suffixes=("_mops", "_tej")); mg = mg[mg.code.isin(codes)]
revd = (mg.yoy_mops - mg.yoy_tej).abs()
# F4 分數: 全程官方資料
sc = []
Wsc = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl")); dl = list(Wsc["dates"])
for d in days[days >= "2026-09-15"]:
    i = dl.index(d); nxt = str(TD[TD > d][0].date())
    inp = D.build_inputs(d, nxt, live_from="2026-09-01", offline=True)
    a = pd.Series(Wsc["scores"]["F4"][i], index=Wsc["codes"]).reindex(codes); b = inp["score"].reindex(codes)
    m = a.notna() & b.notna()
    sc.append(dict(date=d.date(), spearman=float(a[m].rank().corr(b[m].rank())), top22_overlap=len(set(a.nlargest(22).index) & set(b.nlargest(22).index)),
                   n_live=int(b.notna().sum()), n_research=int(a.notna().sum()),
                   **{f"{k}_sp": float(pd.Series(inp["factors"][k]).reindex(codes)[m].rank().corr(_r)) for k, _r in []}))
SC = pd.DataFrame(sc)
R.to_csv(os.path.join(OUT, "parity_daily.csv"), index=False); SC.to_csv(os.path.join(OUT, "parity_score_daily.csv"), index=False)
# DY 錨定法 (部署採用): 以 2026-08-31 TEJ 每股股利 ÷ 官方收盤
anc = pd.Timestamp("2026-08-31"); dps = (P["dy"].loc[anc] * P["close"].loc[anc] / 100)
R["DY_anchored_spearman"] = [float((dps.reindex(codes) / live[d][0].close.reindex(codes) * 100).pipe(lambda e: e[e.notna() & P["dy"].loc[d].reindex(codes).notna()]).rank()
                                   .corr(P["dy"].loc[d].reindex(codes).pipe(lambda t: t[t.notna() & (dps.reindex(codes) / live[d][0].close.reindex(codes)).notna()]).rank())) for d in days]
TH = dict(DY_anchored_spearman=0.99, close_eq=0.995, vwap_rel=0.99, ret_sign=0.995, DY_spearman=0.99, F_HOLD_spearman=0.99, MCAP_spearman=0.99, limits_eq=0.99)
summ = {k: dict(median=float(R[k].median()), min=float(R[k].min()), threshold=v, pass_=bool(R[k].median() >= v)) for k, v in TH.items()}
summ["DY_absdiff_median"] = float(R.DY_absdiff_med.median()); summ["F_HOLD_absdiff_median"] = float(R.F_HOLD_absdiff_med.median())
summ["revenue_yoy"] = dict(n=int(len(revd)), share_absdiff_lt_0_1pp=float((revd < 0.1).mean()), threshold=0.95, pass_=bool((revd < 0.1).mean() >= 0.95),
                           worst=mg.assign(d=revd).nlargest(5, "d")[["code", "ym", "yoy_mops", "yoy_tej"]].astype(str).values.tolist())
summ["F4_score_live_vs_research"] = dict(days=len(SC), spearman_median=float(SC.spearman.median()), spearman_min=float(SC.spearman.min()),
                                         top22_overlap_median=float(SC.top22_overlap.median()), top22_overlap_min=int(SC.top22_overlap.min()),
                                         pass_=bool(SC.spearman.median() >= 0.97 and SC.top22_overlap.median() >= 20))
json.dump(summ, open(os.path.join(OUT, "parity_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))
