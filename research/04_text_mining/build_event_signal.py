#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字探勘最終產物：每日事件因子（交給因子篩選）+ 事件影響值（交給圖探勘）。

text_event_alpha(i, T) = Σ_事件  G[type] × e × w(age)
  age = T 與事件可交易日相差的交易日數；w 在 TAU_MAIN 天內由 1 線性降到 0。
  只用 tradable_date ≤ T 的事件 → T 日 08:30 前一定已可得。
數值意義：預期在接下來持有期間、相對大盤的超額 log 報酬（例如 0.004 = +0.4%）。
g_in_sample：date ≤ G 的估計期（train_end）時為 True。這些日子的因子是用「估 G 的同一批事件」算的，
  因子篩選評估 IC / 回測時只能看 g_in_sample = False 的日期，否則會高估。

輸出
  data/processed/daily_text_signal.csv       stock_id, date, text_event_alpha, n_active_events, top_headline
  data/processed/event_impacts_for_graph.csv 每個仍有效事件一列，給圖探勘沿供應鏈傳遞
執行
  歷史：python build_event_signal.py --start 2025-01-01 --end 2026-10-23
  初賽每天早上：python build_event_signal.py --as-of 2026-10-27
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import text_config as C
import text_time as TT


def main():
    ap = argparse.ArgumentParser(description="每日事件因子")
    ap.add_argument("--events", default="data/processed/event_scores.csv")
    ap.add_argument("--g-table", default="data/processed/G_by_type.csv")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--extend-to", default="2026-12-31")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--as-of", help="只輸出這一天（初賽每日用）")
    ap.add_argument("--universe", help="股票名單 CSV（stock_id 或 code）；給了就補 0，輸出完整面板")
    ap.add_argument("--out-dir", default="data/processed")
    args = ap.parse_args()

    G = pd.read_csv(args.g_table, encoding="utf-8-sig")
    score_col = G["score_col"].iloc[0]
    tau = int(G["tau"].iloc[0])
    train_end = str(G["train_end"].iloc[0]) if "train_end" in G else ""
    gmap = dict(zip(G["event_type"], G["G"]))
    ev = pd.read_csv(args.events, dtype={"stock_id": str}, encoding="utf-8-sig")
    source = str(G["source"].iloc[0]) if "source" in G else "all"
    if source != "all":                                  # G 是只用某來源估的 → 也只套用到該來源的事件
        src = ev["event_source"].fillna("news") if "event_source" in ev else pd.Series("news", index=ev.index)
        ev = ev[src == source]
    ev = ev[ev[score_col].notna()].copy()
    ev["G"] = ev["event_type"].map(gmap).fillna(0.0)
    ev = ev[ev["G"] != 0]

    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)
    ev["t"] = TT.td_index(ev["tradable_date"], cal)
    ev = ev[ev["t"] >= 0]

    if args.as_of:
        days = pd.DatetimeIndex([pd.Timestamp(args.as_of)])
        if TT.td_index(days, cal)[0] < 0:
            raise SystemExit(f"{args.as_of} 不是交易日（依價格檔/假日表）")
    else:
        lo = pd.Timestamp(args.start) if args.start else cal[0]
        hi = pd.Timestamp(args.end) if args.end else cal[-1]
        days = cal[(cal >= lo) & (cal <= hi)]

    impacts = []
    for d, T in zip(days, TT.td_index(days, cal)):
        act = ev[(ev["t"] <= T) & (T - ev["t"] < tau)].copy()
        if act.empty:
            continue
        act["age"] = T - act["t"]
        act["weight"] = 1 - act["age"] / tau if C.DECAY == "linear" else np.exp(-act["age"] / tau)
        act["impact"] = act["G"] * act[score_col] * act["weight"]
        act["date"] = d.strftime("%Y-%m-%d")
        impacts.append(act)
    cols = ["date", "stock_id", "event_id", "event_type", "tradable_date", "age", score_col, "G", "weight", "impact", "headline"]
    imp = pd.concat(impacts)[cols] if impacts else pd.DataFrame(columns=cols)

    if len(imp):
        imp["abs"] = imp["impact"].abs()
        top = imp.sort_values("abs", ascending=False).groupby(["date", "stock_id"])["headline"].first()
        daily = imp.groupby(["date", "stock_id"]).agg(text_event_alpha=("impact", "sum"),
                                                    n_active_events=("event_id", "count"))
        daily = daily.join(top.rename("top_headline")).reset_index()
        imp = imp.drop(columns="abs")
    else:
        daily = pd.DataFrame(columns=["date", "stock_id", "text_event_alpha", "n_active_events", "top_headline"])
    if args.universe:
        from universe import load_stock_list
        uni = load_stock_list(args.universe)
        full = pd.MultiIndex.from_product([days.strftime("%Y-%m-%d"), uni], names=["date", "stock_id"])
        daily = daily.set_index(["date", "stock_id"]).reindex(full).reset_index()
        daily["text_event_alpha"] = daily["text_event_alpha"].fillna(0.0)
        daily["n_active_events"] = daily["n_active_events"].fillna(0).astype(int)
    daily["text_event_alpha"] = daily["text_event_alpha"].astype(float).round(6)
    daily["g_in_sample"] = daily["date"].astype(str) <= train_end if train_end else False
    daily["signal_source"] = f"{score_col}|tau{tau}|train_end{train_end}" + (f"|source={source}" if source != "all" else "")

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    suffix = f"_{args.as_of}" if args.as_of else ""
    daily.to_csv(out / f"daily_text_signal{suffix}.csv", index=False, encoding="utf-8-sig")
    imp.round(6).to_csv(out / f"event_impacts_for_graph{suffix}.csv", index=False, encoding="utf-8-sig")
    print(f"交易日 {len(days)}；有訊號的 股票×日 {int((daily['text_event_alpha'] != 0).sum())}；有效事件列 {len(imp)}")
    print("G[type]：", {k: round(v * 100, 3) for k, v in gmap.items()}, "（% / 每單位 e）")
    if train_end:
        print(f"注意：{train_end} 以前（g_in_sample=True）是估 G 的樣本內，評估因子只能用之後的日期")
    if args.as_of and len(daily):
        print(daily[daily["text_event_alpha"] != 0].sort_values("text_event_alpha").to_string(index=False))


if __name__ == "__main__":
    main()
