#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""檢查別名表：每檔股票「標題/描述沒提到本股」（mentions_stock=False）的比例，找出異常股票。

比例高 → 可能是別名不夠（例如媒體慣用簡稱沒列進 universe/aliases.csv），或 FinMind 把不相干新聞掛到這檔。
執行（不要直接讀正在寫入的 news.csv，先複製）：
  cp data/raw/news.csv data/raw/news_snapshot.csv
  python clean_news.py --input data/raw/news_snapshot.csv --out-dir data/processed/mention_check
  python extract_numbers.py --input data/processed/mention_check/clean_news.csv --output data/processed/mention_check/extracted.csv
  python check_mentions.py --input data/processed/mention_check/extracted.csv
"""
import argparse

import pandas as pd

from universe import load_stock_list


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="extract_numbers.py 的輸出（含 mentions_stock）")
    ap.add_argument("--universe", default="universe/ai_candidates_104.csv")
    ap.add_argument("--threshold", type=float, default=0.2, help="未提及比例高於此值視為異常")
    ap.add_argument("--examples", type=int, default=3, help="每檔異常股票列出幾個標題")
    args = ap.parse_args()

    x = pd.read_csv(args.input, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    x["miss"] = x["mentions_stock"].str.lower() != "true"
    g = x.groupby("stock_id").agg(n=("miss", "size"), n_miss=("miss", "sum"))
    g["miss_rate"] = (g["n_miss"] / g["n"]).round(3)
    uni = load_stock_list(args.universe)
    g = g.reindex(sorted(set(uni) | set(g.index))).fillna({"n": 0, "n_miss": 0})
    names = pd.read_csv(args.universe, dtype=str, encoding="utf-8-sig").set_index("code")["name"]
    g.insert(0, "name", g.index.map(names).fillna(""))

    print(f"文章 {len(x)}；整體未提及比例 {x['miss'].mean():.1%}；股票 {int((g['n'] > 0).sum())}/{len(uni)} 檔有新聞")
    bad = g[g["miss_rate"] > args.threshold].sort_values("miss_rate", ascending=False)
    none = g[g["n"] == 0]
    if len(bad):
        print(f"\n=== 未提及比例 > {args.threshold:.0%} ===")
        print(bad.to_string())
        for sid in bad.index:
            print(f"\n{sid} {g.at[sid, 'name']} 範例：")
            for t in x.loc[(x["stock_id"] == sid) & x["miss"], "title"].head(args.examples):
                print("   ", t[:90])
    else:
        print(f"\n沒有股票的未提及比例 > {args.threshold:.0%}")
    if len(none):
        print(f"\n沒有任何新聞（{len(none)} 檔）：", " ".join(f"{i}{g.at[i, 'name']}" for i in none.index))


if __name__ == "__main__":
    main()
