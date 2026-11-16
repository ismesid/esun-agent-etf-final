#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""產生人工標註表 eval/label_sheet.csv（LLM 與關鍵字規則評測用）。

抽樣：依 clean_news 關鍵字規則的事件類型分層隨機抽樣，總數 --n（預設 200），每類至少 --min-per-type（預設 15，
該類不足就全取），剩下的名額依各類大小比例分配；固定亂數種子。
標註表只放標題等原始資料，**不放任何模型或規則的預測**（分層用的規則類型也不放，避免影響標註）；
分層與抽樣權重另存 eval/sample_design.csv（row_id 對應），run_eval.py 用它把指標加權回母體。
標註表已存在時不覆蓋（避免蓋掉已標好的內容），要重抽請加 --force。

執行：python eval/make_label_sheet.py
"""
import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import text_time as TT                      # noqa: E402
from clean_news import classify_event, normalize_text   # noqa: E402

SHEET_COLS = ["row_id", "stock_id", "stock_name", "title", "published", "gold_company_specific", "gold_event_type",
              "gold_sentiment", "note"]
SEED = 20261018


def allocate(sizes, n, floor):
    """每類 min(大小, floor)，剩餘名額依大小比例（最大餘數法）分配，不超過該類大小。"""
    alloc = {k: min(v, floor) for k, v in sizes.items()}
    left = n - sum(alloc.values())
    while left > 0:
        room = {k: sizes[k] - alloc[k] for k in sizes if sizes[k] > alloc[k]}
        if not room:
            break
        total = sum(sizes[k] for k in room)
        quota = {k: left * sizes[k] / total for k in room}
        add = {k: min(room[k], int(np.floor(q))) for k, q in quota.items()}
        if sum(add.values()) == 0:                       # 剩的名額太少：給餘數最大的
            k = max(room, key=lambda k: (quota[k] - np.floor(quota[k]), sizes[k], k))
            add = {k: 1}
        for k, a in add.items():
            alloc[k] += a
        left = n - sum(alloc.values())
    return alloc


def main():
    ap = argparse.ArgumentParser(description="產生分層抽樣的人工標註表")
    ap.add_argument("--news", default=str(ROOT / "data/raw/news.csv"))
    ap.add_argument("--universe", default=str(ROOT / "universe/ai_candidates_104.csv"))
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--min-per-type", type=int, default=15)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out-dir", default=str(ROOT / "eval"))
    ap.add_argument("--force", action="store_true", help="標註表已存在也重抽（會覆蓋！）")
    args = ap.parse_args()

    out = Path(args.out_dir)
    sheet_path, design_path = out / "label_sheet.csv", out / "sample_design.csv"
    if sheet_path.exists() and not args.force:
        raise SystemExit(f"{sheet_path} 已存在，不覆蓋（可能已有標註）。要重抽請加 --force。")
    out.mkdir(parents=True, exist_ok=True)

    snap = out / "news_snapshot_for_sampling.csv"            # news.csv 可能正被 collect_news 寫入：先複製
    shutil.copyfile(args.news, snap)
    df = pd.read_csv(snap, dtype=str, keep_default_na=False, encoding="utf-8-sig", on_bad_lines="skip")
    snap.unlink()
    for c in ("stock_id", "title", "description", "published_at_source"):
        df[c] = df.get(c, "").map(normalize_text) if c in df else ""
    df = df[(df["title"] != "") & (df["stock_id"] != "")]
    df = df.drop_duplicates(["stock_id", "title"]).reset_index(drop=True)   # 同股票同標題只留一則（轉載）
    df["stratum"] = df.apply(classify_event, axis=1)
    sizes = df["stratum"].value_counts().to_dict()
    alloc = allocate(sizes, args.n, args.min_per_type)

    rng = np.random.default_rng(args.seed)
    picks = []
    for k in sorted(alloc):
        idx = df.index[df["stratum"] == k].to_numpy()
        picks.append(df.loc[rng.choice(idx, size=alloc[k], replace=False)])
    smp = pd.concat(picks).sample(frac=1, random_state=args.seed).reset_index(drop=True)   # 打散順序，類型不連在一起
    smp["row_id"] = [f"E{i + 1:03d}" for i in range(len(smp))]

    u = pd.read_csv(args.universe, dtype=str, encoding="utf-8-sig")
    names = dict(zip(u["code" if "code" in u else "stock_id"], u.get("name", pd.Series("", index=u.index))))
    pub, _ = TT.parse_published(smp["published_at_source"])
    sheet = pd.DataFrame({"row_id": smp["row_id"], "stock_id": smp["stock_id"],
                          "stock_name": smp["stock_id"].map(names).fillna(""), "title": smp["title"],
                          "published": pub.dt.strftime("%Y-%m-%d %H:%M").fillna(""),
                          "gold_company_specific": "", "gold_event_type": "", "gold_sentiment": "", "note": ""})[SHEET_COLS]
    sheet.to_csv(sheet_path, index=False, encoding="utf-8-sig")
    design = pd.DataFrame({"row_id": smp["row_id"], "stratum": smp["stratum"],
                           "stratum_size": smp["stratum"].map(sizes), "stratum_n": smp["stratum"].map(alloc)})
    design["weight"] = design["stratum_size"] / design["stratum_n"]
    design.to_csv(design_path, index=False, encoding="utf-8-sig")

    print(f"母體 {len(df)} 則（去重後）→ 抽 {len(sheet)} 則，種子 {args.seed}")
    print(pd.DataFrame({"母體": pd.Series(sizes), "抽樣": pd.Series(alloc)}).sort_values("母體", ascending=False).to_string())
    print(f"已儲存：{sheet_path}（gold_ 欄位留空待標）、{design_path}（分層與權重，標註時不要看）")
    print("標註值：gold_company_specific = true/false；gold_event_type = revenue/earnings/orders/capacity/"
          "corporate_action/policy_risk/market_price/other；gold_sentiment = positive/negative/neutral/unclear")


if __name__ == "__main__":
    main()
