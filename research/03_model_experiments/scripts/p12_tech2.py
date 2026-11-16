"""
P12 (續) 描述性分析, 供隊伍決策:
 (1) 事件研究: 科技股 (GICS 半導體＋技術硬體) 市值加權指數 10 日跌幅 ≤ 門檻時, 之後 24 日科技相對大盤 (時點正確池市值加權) 的表現。
     事件不重疊 (觸發後跳過 24 日)。樣本極少, 只作參考。
 (2) 方案 (b) 部分押注: 可選池 = 科技股 ∪ 當日 F4 分數前 X% 的非科技股 (X = 30%、50%), λ=1。指標同 p12_tech。
輸出 outputs/p12/tech_events.csv、tech_partial_summary.csv、tech_partial_active_share.csv
"""
import copy, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig
from src.research.p10_common import seasons, ROOT
from src.compliance.active_share import active_share, benchmarks_from_snapshot, METHODS

OUT = os.path.join(RV, "outputs", "p12"); t0 = time.time()
ind = pd.read_csv(os.path.join(ROOT, "Yushan_Project_1017", "examination", "audit_inlcude_bloombreg", "repro", "factor_research", "inlcude_bloombreg",
                               "v3_比賽回測", "industry.csv"), dtype=str, encoding="utf-8-sig")
TECH = set(ind[(ind.sector == "資訊技術") & ind.group.isin(["半導體產品與設備", "技術硬體與設備"])].code)
md, P = load_market("pit", "cash"); tmask = np.array([c in TECH for c in md.codes])
# ---------------- (1) 事件研究
ac = P["aclose"].reindex(columns=md.codes).to_numpy(float); r = ac[1:] / ac[:-1] - 1
mc = np.nan_to_num(md.mcap[:-1]); el = md.eligible[:-1] & np.isfinite(r) & (mc > 0)
def idx_ret(mask):
    w = np.where(mask, mc, 0.0); s = w.sum(1)
    return np.where(s > 0, (w * np.nan_to_num(r)).sum(1) / np.where(s > 0, s, 1), np.nan)
mkt, tec = idx_ret(el), idx_ret(el & tmask[None, :])
dates = md.dates[1:]; start = int(np.searchsorted(dates.values, np.datetime64("2018-08-01")))
cm, ct = np.cumprod(1 + np.nan_to_num(mkt)), np.cumprod(1 + np.nan_to_num(tec))
ev = []
for thr in (-0.05, -0.06, -0.08):
    i, last = start + 10, -10 ** 9
    while i < len(dates) - 1:
        t10 = ct[i] / ct[i - 10] - 1; m10 = cm[i] / cm[i - 10] - 1
        if t10 <= thr and i - last >= 24:
            j = min(i + 24, len(dates) - 1)
            ev.append(dict(threshold=thr, date=str(dates[i].date()), tech_10d=t10, mkt_10d=m10, rel_10d=t10 - m10,
                           fwd_days=j - i, tech_fwd=ct[j] / ct[i] - 1, mkt_fwd=cm[j] / cm[i] - 1, rel_fwd=(ct[j] / ct[i]) - (cm[j] / cm[i])))
            last = i; i += 24
        else:
            i += 1
E = pd.DataFrame(ev); E.to_csv(os.path.join(OUT, "tech_events.csv"), index=False, encoding="utf-8-sig")
print(f"events done ({time.time() - t0:.0f}s)", flush=True)
# ---------------- (2) 部分押注
F4 = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
pct = pd.DataFrame(np.where(md.eligible & ~tmask[None, :], F4, np.nan)).rank(axis=1, pct=True).to_numpy()
CONF = [("E0", md, np.where(md.eligible, 0.0, np.nan), 0.0), ("F4_lam1", md, F4, 1.0)]
for X in (0.30, 0.50):
    m2 = copy.copy(md); keep = tmask[None, :] | (np.nan_to_num(pct, nan=0.0) >= 1 - X)
    m2.eligible = md.eligible & keep; CONF.append((f"TECH_plus_top{int(X * 100)}_F4_lam1", m2, F4, 1.0))
mT = copy.copy(md); mT.eligible = md.eligible & tmask[None, :]; CONF.append(("TECH_F4_lam1", mT, F4, 1.0))
rows = []
for tag, win in (("main_2020_2024", seasons(md.dates, "2019-12-31", "2024-12-31")), ("viewed_2025_2026", seasons(md.dates, "2024-12-31", "2026-10-14"))):
    for name, M, S, lam in CONF:
        cfg = EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425)
        for a, b in win:
            o, _, s_ = simulate(M, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(window=tag, config=name, decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                             dq=bool(s_.disqualified), turnover=o.turnover.sum(), reasons=";".join(sorted(set(x for x in o.reasons if x)))))
D = pd.DataFrame(rows)
e0 = D[D.config == "E0"].set_index(["window", "decision"]).ret
D["excess"] = D.ret - D.set_index(["window", "decision"]).index.map(e0).values
summ = []
for (w, c), g in D.groupby(["window", "config"]):
    x, rr = g.excess, g.ret
    summ.append(dict(window=w, config=c, mean_excess=x.mean(), sd_excess=x.std(), p_ex_gt_3=(x > .03).mean(), p_ex_gt_5=(x > .05).mean(),
                     p_ex_lt_m3=(x < -.03).mean(), p_ex_lt_m5=(x < -.05).mean(), p_ret_lt_m10=(rr < -.10).mean(), worst_excess=x.min(),
                     best_excess=x.max(), warns=int(g.warns.sum()), dq=int(g.dq.sum()), turnover=g.turnover.mean(),
                     warn_reasons=";".join(sorted(set(";".join(g.reasons).split(";")) - {""}))))
pd.DataFrame(summ).to_csv(os.path.join(OUT, "tech_partial_summary.csv"), index=False, encoding="utf-8-sig")
snap = pd.read_csv(os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv"), dtype={"code": str}, encoding="utf-8-sig")
benches, _ = benchmarks_from_snapshot(snap, "2026-10-16"); asr = []
for name, M, S, lam in CONF[2:4]:
    o, _, _ = simulate(M, S, "2026-09-15", "2026-10-14", EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425),
                       dividend_mode="official", keep_weights=True)
    w = o.weights.iloc[-1]
    asr += [dict(config=name, method=m, min_as=float(np.nanmin([active_share(w, b, m, 15) for b in benches.values()])),
                 tech_weight=sum(v for c, v in w.items() if c in TECH), n_hold=len(w)) for m in METHODS]
pd.DataFrame(asr).to_csv(os.path.join(OUT, "tech_partial_active_share.csv"), index=False, encoding="utf-8-sig")
print(f"done ({time.time() - t0:.0f}s)", flush=True)
