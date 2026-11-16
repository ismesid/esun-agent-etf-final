"""
P12 科技硬體集中分析 (描述性; 供隊伍決策)。標的限制為 GICS 資訊技術 → 半導體產品與設備 + 技術硬體與設備 (現況分類, 依業務別非依績效)。
版本: TECH_E0 (科技股內市值加權, λ=0), TECH_F4_lam1, TECH_F4_lam2; 對照: 全市場 E0、F4 λ1、F4 λ2。
指標同 p12_aggression (上檔／下檔機率, 對全市場 E0 的超額)。另以 2026-10-16 ETF 快照檢查期末持股的主動比率 (AS, 三算法)。
輸出 outputs/p12/tech_seasons.csv、tech_summary.csv、tech_active_share.csv
"""
import copy, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig
from src.research.p10_common import seasons, ROOT
from src.compliance.active_share import active_share, benchmarks_from_snapshot, METHODS

OUT = os.path.join(RV, "outputs", "p12"); os.makedirs(OUT, exist_ok=True); t0 = time.time()
IND = os.path.join(ROOT, "Yushan_Project_1017", "examination", "audit_inlcude_bloombreg", "repro", "factor_research", "inlcude_bloombreg", "v3_比賽回測", "industry.csv")
ind = pd.read_csv(IND, dtype=str, encoding="utf-8-sig")
TECH = set(ind[(ind.sector == "資訊技術") & ind.group.isin(["半導體產品與設備", "技術硬體與設備"])].code)
md, _ = load_market("pit", "cash")
tmask = np.array([c in TECH for c in md.codes])
mdT = copy.copy(md); mdT.eligible = md.eligible & tmask[None, :]
cnt = mdT.eligible.sum(1); st = int(np.searchsorted(md.dates.values, np.datetime64("2019-12-31")))
print(f"tech codes {len(TECH)}; eligible tech per day min {int(cnt[st:].min())} median {int(np.median(cnt[st:]))}", flush=True)
F4 = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
CONF = [("E0", md, np.where(md.eligible, 0.0, np.nan), 0.0), ("F4_lam1", md, F4, 1.0), ("F4_lam2", md, F4, 2.0),
        ("TECH_E0", mdT, np.where(mdT.eligible, 0.0, np.nan), 0.0), ("TECH_F4_lam1", mdT, F4, 1.0), ("TECH_F4_lam2", mdT, F4, 2.0)]
rows = []
for tag, win in (("main_2020_2024", seasons(md.dates, "2019-12-31", "2024-12-31")), ("viewed_2025_2026", seasons(md.dates, "2024-12-31", "2026-10-14"))):
    for name, M, S, lam in CONF:
        cfg = EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425)
        for a, b in win:
            o, _, s_ = simulate(M, S, a, b, cfg, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(window=tag, config=name, decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                             dq=bool(s_.disqualified), turnover=o.turnover.sum(), mean_n=o.n.mean(), fallback_days=int((o.fallback != "").sum())))
        print(f"{tag} {name} ({time.time() - t0:.0f}s)", flush=True)
D = pd.DataFrame(rows); D.to_csv(os.path.join(OUT, "tech_seasons.csv"), index=False, encoding="utf-8-sig")
e0 = D[D.config == "E0"].set_index(["window", "decision"]).ret
D["excess"] = D.ret - D.set_index(["window", "decision"]).index.map(e0).values
summ = []
for (w, c), g in D.groupby(["window", "config"]):
    x, r = g.excess, g.ret
    summ.append(dict(window=w, config=c, seasons=len(g), mean_ret=r.mean(), median_ret=r.median(), sd_ret=r.std(), mean_excess=x.mean(), sd_excess=x.std(),
                     p_ex_gt_3=(x > .03).mean(), p_ex_gt_5=(x > .05).mean(), p_ex_gt_8=(x > .08).mean(), p_ex_lt_m3=(x < -.03).mean(),
                     p_ex_lt_m5=(x < -.05).mean(), p_ex_lt_m8=(x < -.08).mean(), p_ret_lt_m10=(r < -.10).mean(), worst_ret=r.min(),
                     worst_excess=x.min(), best_excess=x.max(), warns=int(g.warns.sum()), dq=int(g.dq.sum()), turnover=g.turnover.mean(),
                     mean_n=g.mean_n.mean(), fallback_days=int(g.fallback_days.sum())))
pd.DataFrame(summ).to_csv(os.path.join(OUT, "tech_summary.csv"), index=False, encoding="utf-8-sig")
# 主動比率: 以 2026-09-15..10-14 建倉後的期末權重 vs 2026-10-16 ETF 快照
snap = pd.read_csv(os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv"), dtype={"code": str}, encoding="utf-8-sig")
benches, q = benchmarks_from_snapshot(snap, "2026-10-16")
asr = []
for name, M, S, lam in CONF[1:]:
    cfg = EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425)
    o, _, _ = simulate(M, S, "2026-09-15", "2026-10-14", cfg, dividend_mode="official", keep_weights=True)
    w = o.weights.iloc[-1]
    for m in METHODS:
        vals = [active_share(w, b, m, 15) for b in benches.values()]
        asr.append(dict(config=name, method=m, min_as=float(np.nanmin(vals)), n_etf=len(vals), weight_tsmc=w.get("2330", 0.0),
                        n_hold=len(w)))
pd.DataFrame(asr).to_csv(os.path.join(OUT, "tech_active_share.csv"), index=False, encoding="utf-8-sig")
print(f"done ({time.time() - t0:.0f}s)", flush=True)
