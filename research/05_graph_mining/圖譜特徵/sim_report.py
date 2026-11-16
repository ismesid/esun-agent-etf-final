"""段 0 simulation report: false-positive rate of the IC tests and power over the trial window.

Writes 段0_模擬結果.md next to this file. Run: py -3.14 sim_report.py  (about a few minutes)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from graphfeat.evaluate import daily_rank_ic, forward_sum, lag_curve, nw_se, summarize
from graphfeat.propagate import neighbor_features, permute_nodes
from graphfeat.synth import make_world, noise_returns

EVAL = slice("2023-06-01", "2024-12-31")
H = 5
OUT = Path(__file__).with_name("段0_模擬結果.md")


def monthly_step(n_days, n, rng, month):
    """Each stock gets a new N(0,1) value once a month, on one of the first 8 business days."""
    pos = pd.Series(np.arange(n_days)).groupby(month).cumcount().to_numpy()
    X = np.empty((n_days, n))
    v = rng.standard_normal(n)
    for t in range(n_days):
        if pos[t] == 0:
            when = rng.integers(0, 8, n)
        hit = when == pos[t]
        v = v.copy()
        v[hit] = rng.standard_normal(hit.sum())
        X[t] = v
    return X


def tests(ic: pd.Series) -> dict:
    x = ic.dropna()
    naive = x.mean() / (x.std() / np.sqrt(len(x)))
    return {"naive": int(abs(naive) > 1.96),
            f"NW({H - 1})": int(abs(x.mean() / nw_se(x, H - 1)) > 1.96),
            "NW(20)": int(abs(x.mean() / nw_se(x, 20)) > 1.96),
            "monthly t": int(summarize(x)["p_month"] < 0.05)}


def false_positive_table(R=300):
    rows = []
    for monthly in (False, True):
        w = make_world(beta=0.0, monthly=monthly, seed=4)
        up = neighbor_features(w.edges, w.values, w.tradable)["up"].loc[EVAL]
        for drift in (0.0, 0.1):
            rng = np.random.default_rng(10)
            hits = None
            for _ in range(R):
                r = pd.DataFrame(noise_returns(*w.returns.shape, rng, drift), w.returns.index, w.returns.columns)
                h = tests(daily_rank_ic(up, forward_sum(r, H)))
                hits = h if hits is None else {k: hits[k] + h[k] for k in h}
            rows.append({"特徵": "月更新" if monthly else "每日", "報酬漂移 sd": drift,
                         **{k: v / R for k, v in hits.items()}})
    return pd.DataFrame(rows)


def power_table(R=200, ns=(50, 80, 150), sigmas=(0.0, 0.05, 0.10), ics=(0.02, 0.03, 0.04, 0.05, 0.07, 0.10)):
    """Planted IC = c + sigma * z_month: sigma is how much the true IC moves from month to month (real factors
    do; pure sampling noise alone makes the test look far stronger than it is)."""
    dates = pd.bdate_range("2023-06-01", "2025-01-10")  # trial window plus room for the 5-day label
    month = dates.year * 12 + dates.month
    _, mi = np.unique(month, return_inverse=True)
    rows = []
    for monthly in (False, True):
        for n in ns:
            for sigma in sigmas:
                for c in ics:
                    rng = np.random.default_rng(int(c * 1000) + n + int(sigma * 100) * 7 + monthly * 13)
                    hit, got = 0, []
                    for _ in range(R):
                        cm = np.clip(c + sigma * rng.standard_normal(mi.max() + 1), -0.9, 0.9)[mi]
                        # r[t+1] += b * f[t]; b chosen so corr(f[t], 5-day label) is about the month's IC
                        b = cm * np.sqrt(H) / np.sqrt(1 - cm**2) / (H if monthly else 1)
                        f = monthly_step(len(dates), n, rng, month) if monthly else rng.standard_normal((len(dates), n))
                        r = rng.standard_normal((len(dates), n))
                        r[1:] += b[:-1, None] * f[:-1]
                        F, Y = pd.DataFrame(f, dates), forward_sum(pd.DataFrame(r, dates), H)
                        s = summarize(daily_rank_ic(F.loc[EVAL], Y.loc[EVAL]))
                        hit += int(s["p_month"] < 0.05 and s["mean"] > 0)
                        got.append(s["mean"])
                    rows.append({"特徵": "月更新" if monthly else "每日", "截面檔數": n, "IC 逐月波動 σ": sigma,
                                 "植入 IC": c, "實測平均 Rank IC": np.mean(got), "檢定力": hit / R})
    return pd.DataFrame(rows)


def known_answer_summary():
    out = []
    w = make_world(beta=0.3, lag=3, seed=1)
    curve = lag_curve(neighbor_features(w.edges, w.values, w.tradable)["up"].loc[EVAL], w.returns, range(0, 9))
    out.append("落後 IC 曲線（植入落後 3 日）：" + "、".join(f"ℓ={k} {v:+.3f}" for k, v in curve["mean"].items()))
    w = make_world(beta=0.3, lag=1, turnover=0.5, seed=2)
    y = w.returns.shift(-1)
    pit = daily_rank_ic(neighbor_features(w.edges, w.values, w.tradable)["up"].loc[EVAL], y).mean()
    leak = daily_rank_ic(neighbor_features(w.edges_leaky, w.values, w.tradable)["up"].loc[EVAL], y).mean()
    oracle = daily_rank_ic(w.truth.loc[EVAL], y).mean()
    out.append(f"洩漏正向對照（每年換 50% 的邊）：時點正確 {pit:.3f}、用未上傳年報 {leak:.3f}、真實結構 {oracle:.3f}")
    w = make_world(beta=0.3, lag=1, seed=3)
    y = w.returns.shift(-1)
    real = daily_rank_ic(neighbor_features(w.edges, w.values, w.tradable)["up"].loc[EVAL], y).mean()
    shuf = daily_rank_ic(neighbor_features(w.edges, permute_nodes(w.values, np.random.default_rng(0)),
                                           w.tradable)["up"].loc[EVAL], y).mean()
    out.append(f"邊打亂對照：原本 {real:.3f}、打亂後 {shuf:.3f}")
    return out


def main():
    fp = false_positive_table()
    pw = power_table()
    keys = ["特徵", "截面檔數", "IC 逐月波動 σ"]
    mde = (pw[pw["檢定力"] >= 0.8].groupby(keys)["植入 IC"].min()
           .reindex(pd.MultiIndex.from_frame(pw[keys].drop_duplicates())).unstack("IC 逐月波動 σ"))
    mde.columns = [f"σ={s:.2f}" for s in mde.columns]
    lines = ["# 段 0 模擬結果（sim_report.py 產生，勿手改）", "",
             f"評估窗 {EVAL.start}～{EVAL.stop}（試跑窗）；標籤 {H} 日前瞻報酬（逐日重疊）；顯著水準 5%。", "",
             "## 已知答案", ""] + [f"- {s}" for s in known_answer_summary()] + [
             "", "## 偽陽性率（真實 IC＝0，越接近 0.05 越好）", "",
             fp.to_markdown(index=False, floatfmt=".3f"), "",
             "naive：把每日 IC 當獨立樣本；NW(k)：Newey-West k 期；monthly t：每月平均 IC 後做 t 檢定（自由度＝月數−1）。", "",
             "## 檢定力（monthly t，雙尾 5%，且平均 IC > 0）", "",
             pw.to_markdown(index=False, floatfmt=".3f"), "",
             "## 最小可偵測 IC（檢定力 ≥ 0.8 的最小格點；空白＝格點內都不到 0.8）", "",
             mde.reset_index().to_markdown(index=False, floatfmt=".2f"), "",
             "σ 是真實 IC 逐月的波動，要在段 1 用真實資料估；σ＝0 只有抽樣雜訊，是最樂觀的情況。", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
