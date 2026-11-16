"""段 1 trial on the development window (建邊計畫 §7): wire the whole chain on real data and check timing.

Pre-registered use of the numbers: they only show that the chain runs and the timing is right; they are
NOT used to keep or drop a feature (19 months cannot detect the expected IC, 段0_模擬結果.md). Every
feature x label evaluated here counts toward N_trials.

    py -3.14 trial.py            (after nodedata.build has written raw/nodedata/values/)
Writes 段1_試跑結果.md next to this file.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from graphfeat.edges import load_edges
from graphfeat.evaluate import daily_rank_ic, lag_curve, summarize
from graphfeat.propagate import neighbor_features, permute_nodes
from nodedata.joyce import HttpClient
from nodedata.tw import tw_daily, tw_ex_rights
from nodedata.values import adjustment_factor, avgprice_label

HERE = Path(__file__).parent
DATA = HERE.parent / "圖譜資料"
VALUES = DATA / "raw" / "nodedata" / "values"
WINDOW = slice("2023-06-01", "2024-12-31")
HS = (5, 10)
SHUFFLES = 20


def main() -> None:
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    t0 = sorted(src.loc[src["category"] == "T0_150", "node_id"])
    edges = load_edges(DATA / "edges.csv")
    panels = {"殘差報酬": pd.read_parquet(VALUES / "residual_return.parquet"),
              "營收驚喜": pd.read_parquet(VALUES / "revenue_surprise.parquet")}
    decisions = panels["殘差報酬"].index

    http = HttpClient(DATA / "raw" / "nodedata" / "http", interval=2)
    span = (decisions[0], decisions[-1])
    close = tw_daily(pd.bdate_range(*span), t0, http, "close")
    vwap = tw_daily(pd.bdate_range(*span), t0, http, "vwap")
    factor = adjustment_factor(close, tw_ex_rights(*span, http))
    labels = {h: avgprice_label(vwap, factor, h) for h in HS}
    daily = (close * factor) / (close * factor).shift(1) - 1  # single-day return for the lag curve

    lines = ["# 段 1 試跑結果（trial.py 產生，勿手改）", "",
             f"評估窗 {WINDOW.start}～{WINDOW.stop}；只在 150 檔上算 IC；標籤＝決策日均價買、h 日後均價賣（除權息還原）。",
             "**這些數字只用來確認流程接通、時點正確，不拿來決定特徵去留**（建邊計畫 §7）。", ""]

    # coverage
    feats = {}
    for name, panel in panels.items():
        out = neighbor_features(edges, panel, t0)
        for side, label in (("up", "上游"), ("down", "下游")):
            feats[f"{name}・{label}"] = out[side].loc[WINDOW]
    lines += ["## 覆蓋：每天有特徵值的 150 檔檔數", "", "| 特徵 | 中位數 | 最少 | 最多 |", "|---|---|---|---|"]
    for k, f in feats.items():
        n = f.notna().sum(axis=1)
        lines.append(f"| {k} | {n.median():.0f} | {n.min()} | {n.max()} |")

    # IC table
    lines += ["", "## IC（每月平均 IC 的 t 檢定；N_trials 記 %d）" % (len(feats) * len(HS)), "",
              "| 特徵 | 標籤 | 平均 Rank IC | ICIR | 月數 | t | p | 平均截面 |", "|---|---|---|---|---|---|---|---|"]
    for k, f in feats.items():
        for h in HS:
            ic = daily_rank_ic(f, labels[h].loc[WINDOW], universe=t0)
            s = summarize(ic)
            n = (f.notna() & labels[h].loc[WINDOW].reindex_like(f).notna()).sum(axis=1)[ic.notna()].mean()
            lines.append(f"| {k} | {h} 日 | {s['mean']:+.4f} | {s['icir']:+.3f} | {s['n_months']} | "
                         f"{s['t_month']:+.2f} | {s['p_month']:.3f} | {n:.0f} |")

    # lag curve for the daily channel
    lines += ["", "## 落後 IC 曲線（殘差報酬通道，對單日報酬）", "", "| 特徵 | " + " | ".join(f"ℓ={l}" for l in range(0, 11)) + " |",
              "|---|" + "---|" * 11]
    for k in ("殘差報酬・上游", "殘差報酬・下游"):
        c = lag_curve(feats[k], daily, range(0, 11), universe=t0)
        lines.append(f"| {k} | " + " | ".join(f"{v:+.3f}" for v in c["mean"]) + " |")

    # edge shuffle control: node values relabelled within category
    groups = dict(zip(src["node_id"], src["category"]))
    rng = np.random.default_rng(0)
    lines += ["", f"## 邊打亂對照（節點值在同一 category 內隨機重指派，{SHUFFLES} 次；5 日標籤）", "",
              "| 特徵 | 原本 IC | 打亂後平均 | 打亂後最大 | 原本 ≥ 打亂的比例 |", "|---|---|---|---|---|"]
    for name, panel in panels.items():
        base = {side: daily_rank_ic(neighbor_features(edges, panel, t0)[side].loc[WINDOW], labels[5].loc[WINDOW], t0).mean()
                for side in ("up", "down")}
        null = {side: [] for side in base}
        for _ in range(SHUFFLES):
            out = neighbor_features(edges, permute_nodes(panel, rng, groups), t0)
            for side in base:
                null[side].append(daily_rank_ic(out[side].loc[WINDOW], labels[5].loc[WINDOW], t0).mean())
        for side, label in (("up", "上游"), ("down", "下游")):
            z = np.array(null[side])
            lines.append(f"| {name}・{label} | {base[side]:+.4f} | {z.mean():+.4f} | {z.max():+.4f} | {(base[side] >= z).mean():.2f} |")

    # timing checks
    lines +=["", "## 時點檢查", "",
              f"- 邊：決策日 t 只用 valid_from < t ≤ valid_to 的列（graphfeat.edges.active_mask，單元測試涵蓋）。",
              f"- 殘差報酬：t 的值＝t 以前最後一個交易時段（台股為 t−1）的殘差，β 只用之前 120 個時段。",
              f"- 營收驚喜：台股月營收在次月 10 日之後的決策日才出現；SEC 季營收在申報日之後。",
              f"- 標籤：決策日當天均價買入，與特徵使用的資訊（t−1 以前）不重疊。"]
    out = HERE / "段1_試跑結果.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
