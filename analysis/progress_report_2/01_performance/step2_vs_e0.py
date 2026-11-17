"""01 比賽表現 — 步驟 2：跟基準比（標準 1-2）。

我們 − E0 ＝ 成本差 ＋ (β−1)×E0 ＋ 選股殘差；β 固定 1.14（預登記_F4_lambda2.md）。
σ：回測 viewed_2025_2026 窗口（17 期）F4−E0 每期超額的標準差（樣本，ddof=1）。
一期 ＝ 決策日收盤到第 24 個交易日收盤（24 個報酬日，見 competition/scripts/p5_run_experiments.py::seasons）。
σ₁₅ ＝ σ × √(比賽報酬日數 / 24)，假設每日超額彼此獨立。
需先跑 e0_rebuild.py。
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "outputs"
SEASONS = ROOT / "research/01_factor_screening/策略檢驗/outputs/seasons.csv"
SNAP = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/extra/platform_fetch_20261117/platform_snapshot.json"
BETA = 1.14
SEASON_DAYS = 24


def main():
    b = pd.read_csv(OUT / "benchmarks_daily.csv", parse_dates=["date"], index_col="date")
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    cap = snap["dashboard"]["baseline_capital"]
    cum = lambda r: float((1 + r).prod() - 1)
    R = {k: cum(b[f"ret_{k}"]) for k in ("ours", "e0", "capw150", "ew150")}
    days = len(b)

    s = pd.read_csv(SEASONS)
    v = s[s.window == "viewed_2025_2026"].pivot(index="decision", columns="strategy", values="ret")
    ex_bt = v["F4"] - v["E0"]
    sigma = float(ex_bt.std(ddof=1))
    sigma15 = sigma * np.sqrt(days / SEASON_DAYS)

    excess = R["ours"] - R["e0"]
    summ_tr = snap["trades"]["summary"]
    cost_ours = (summ_tr["fee"] + summ_tr["tax"]) / cap
    cost_e0 = float((b.e0_cost * b.nav_e0).sum() / cap)
    cost_term = -(cost_ours - cost_e0)
    expo_term = (BETA - 1) * R["e0"]
    resid = excess - cost_term - expo_term

    z = excess / sigma15
    verdict = ("超出回測下尾（< −2σ₁₅）：往模型以外找原因" if excess < -2 * sigma15
               else "超出回測上尾（> +2σ₁₅）" if excess > 2 * sigma15
               else "仍在回測預期範圍內（±2σ₁₅），不能說策略失靈")
    out = dict(
        return_days=days, cum_return=R, excess_vs_e0=excess,
        excess_vs_capw150=R["ours"] - R["capw150"], excess_vs_ew150=R["ours"] - R["ew150"],
        decomposition=dict(cost=cost_term, exposure_beta_minus_1_times_e0=expo_term, selection_residual=resid,
                           beta_fixed=BETA, cost_ours=cost_ours, cost_e0=cost_e0),
        criterion_1_2=dict(backtest_window="viewed_2025_2026", n_seasons=int(ex_bt.size), season_return_days=SEASON_DAYS,
                           sigma_season=sigma, mean_season=float(ex_bt.mean()), sigma_scaled=sigma15,
                           band=[-2 * sigma15, 2 * sigma15], z=z, verdict=verdict),
    )
    (OUT / "step2_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
