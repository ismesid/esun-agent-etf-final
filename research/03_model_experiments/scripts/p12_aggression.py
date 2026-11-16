"""
P12 激進程度分析 (描述性, 非預註冊實驗; 供隊伍決策)。F4 分數不變, 只改引擎的傾斜強度 λ 與持股檔數 N。
對 2020–24 主要窗 48 季與 2025–26 診斷窗 17 季, 統計每季報酬分布的上檔 (勝大盤 E0 多少) 與下檔 (輸大盤、絕對虧損) 機率。
λ、N 當初由 V3 研究者看過全期資料後選定, 本分析等於再看一次, 帶有事後選擇偏誤; 只作風險／報酬取捨的參考。
輸出 outputs/p12/aggression_seasons.csv、aggression_summary.csv
"""
import os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig
from src.research.p10_common import seasons

OUT = os.path.join(RV, "outputs", "p12"); os.makedirs(OUT, exist_ok=True)
t0 = time.time()
md, _ = load_market("pit", "cash")
F4 = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
E0S = np.where(md.eligible, 0.0, np.nan)
CONF = [("E0", E0S, 0.0, 22)] + [(f"F4_lam{l}_N{n}", F4, float(l), n) for l in (1, 2, 3, 5, 8) for n in (22, 20)]
rows = []
for tag, win in (("main_2020_2024", seasons(md.dates, "2019-12-31", "2024-12-31")), ("viewed_2025_2026", seasons(md.dates, "2024-12-31", "2026-10-14"))):
    for name, S, lam, n in CONF:
        cfg = EngineConfig(lam=lam, n=n, robust_sell_failures=1, buy_cost=0.001425, sell_cost=0.004425)
        for a, b in win:
            o, _, st = simulate(md, S, a, b, cfg, dividend_mode="official", stop_on_dq=True, keep_weights=True)
            wmax = max((max(w.values()) for w in o.weights if w), default=np.nan)
            top8 = np.nanmean([sum(sorted(w.values(), reverse=True)[:8]) for w in o.weights if w])
            rows.append(dict(window=tag, config=name, lam=lam, n=n, decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1,
                             warns=int(o.warns.max()), dq=bool(st.disqualified), turnover=o.turnover.sum(), cost=o.cost.sum(),
                             max_weight=wmax, top8_share=top8, mean_n=o.n.mean()))
        print(f"{tag} {name} ({time.time() - t0:.0f}s)", flush=True)
D = pd.DataFrame(rows); D.to_csv(os.path.join(OUT, "aggression_seasons.csv"), index=False, encoding="utf-8-sig")
e0 = D[D.config == "E0"].set_index(["window", "decision"]).ret
D["excess"] = D.ret - D.set_index(["window", "decision"]).index.map(e0).values
summ = []
for (w, c), g in D.groupby(["window", "config"]):
    x, r = g.excess, g.ret
    summ.append(dict(window=w, config=c, lam=g.lam.iloc[0], n=g.n.iloc[0], seasons=len(g), mean_ret=r.mean(), median_ret=r.median(), sd_ret=r.std(),
                     mean_excess=x.mean(), sd_excess=x.std(),
                     p_ex_gt_3=(x > 0.03).mean(), p_ex_gt_5=(x > 0.05).mean(), p_ex_gt_8=(x > 0.08).mean(),
                     p_ex_lt_m3=(x < -0.03).mean(), p_ex_lt_m5=(x < -0.05).mean(), p_ex_lt_m8=(x < -0.08).mean(),
                     p_ret_lt_m10=(r < -0.10).mean(), worst_ret=r.min(), worst_excess=x.min(), best_excess=x.max(),
                     warns=int(g.warns.sum()), dq=int(g.dq.sum()), turnover=g.turnover.mean(), cost=g.cost.mean(),
                     max_weight=g.max_weight.max(), top8_share=g.top8_share.mean()))
pd.DataFrame(summ).to_csv(os.path.join(OUT, "aggression_summary.csv"), index=False, encoding="utf-8-sig")
print(f"done ({time.time() - t0:.0f}s)", flush=True)
