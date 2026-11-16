#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字探勘「自評」：文章 → 事件，並把每個事件轉成分數 e ∈ [-1, 1]。

輸入：data/processed/extracted_events.csv（extract_numbers.py）
輸出：data/processed/event_scores.csv（一列一事件）、data/processed/event_score_audit.csv（一列一文章）
執行：python score_events.py

兩種分數，事件研究時二擇一（--score-col）：
  e_llm  = LLM 情緒分數 × 信心 × 實際/預估權重 × 原文數字一致性
  e_rule = tanh(YoY% / 30)，只用標題裡的原文數字，不經 LLM（歷史回測無 LLM 記憶偏誤）

新穎性：同股票、同類型，且 (a) 同一個可交易日，或 (b) 同期間（例如同一個 9 月營收），
或 (c) 標題相近且在 3 個交易日內 → 算同一事件。(a) 避免同一則營收公告因標題提到「9 月」或「Q3」被拆成好幾個事件而重複計算。
e_rule 優先用 YoY；事件日當天完全沒有 YoY 的文章才退而用 QoQ。
event_id = 股票_類型_期間（事件日當天文章最常見的期間）；當天沒有期間就用 股票_類型_可交易日。
只用事件日當天的資訊，所以之後的追蹤報導不會改變 ID（圖探勘可跨日 join）。
事件日 = 最早可交易日；事件分數只用「最早那天」可得的文章，避免後來的文章回填前一天。
"""
import argparse
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

import text_config as C
import text_time as TT


def truth(v):
    return str(v).strip().lower() in {"true", "1", "yes"}


def norm_title(t):
    t = str(t).lower()
    t = re.sub(r"(?:[-－—|｜]\s*)?(?:yahoo股市|yahoo奇摩新聞|ettoday財經雲|ettoday|udn|聯合新聞網|自由財經|工商時報|經濟日報|鉅亨網|中時新聞網)\s*$", "", t)
    return re.sub(r"[\W_]+", "", t)


def article_scores(df):
    nan = pd.Series(np.nan, index=df.index)
    s = pd.to_numeric(df.get("sentiment_score", nan), errors="coerce")      # 沒跑 Gemini 時整欄 NaN，e_llm 也就是 NaN
    c = pd.to_numeric(df.get("confidence", nan), errors="coerce").clip(0, 1)
    w_status = df["event_status"].map(C.STATUS_WEIGHT).fillna(C.STATUS_WEIGHT["uncertain"])
    num = pd.to_numeric(df["yoy_pct"], errors="coerce").fillna(pd.to_numeric(df["qoq_pct"], errors="coerce"))
    conflict = num.notna() & s.notna() & (np.sign(num) * np.sign(s) < 0)
    df["numeric_conflict"] = conflict
    df["e_llm_article"] = (s * c * w_status * np.where(conflict, C.NUMERIC_CONFLICT_WEIGHT, 1.0)).clip(-1, 1)
    usable = df["event_status"].isin(["actual", "mixed"])
    yoy = pd.to_numeric(df["yoy_pct"], errors="coerce")
    df["e_rule_yoy"] = np.where(usable & yoy.notna(), np.tanh(yoy / C.YOY_SCALE), np.nan)
    df["e_rule_article"] = np.where(usable & num.notna(), np.tanh(num / C.YOY_SCALE), np.nan)   # YoY，沒有才用 QoQ
    return df


def main():
    ap = argparse.ArgumentParser(description="事件分群與分數 e")
    ap.add_argument("--input", default="data/processed/extracted_events.csv")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--extend-to", default="2026-12-31")
    ap.add_argument("--type-col", default="event_type", help="event_type（LLM）或 rule_event_type（關鍵字）")
    ap.add_argument("--output", default="data/processed/event_scores.csv")
    ap.add_argument("--audit", default="data/processed/event_score_audit.csv")
    args = ap.parse_args()

    df = pd.read_csv(args.input, dtype={"stock_id": str}, encoding="utf-8-sig", keep_default_na=False)
    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)

    reasons = pd.Series("", index=df.index)
    def flag(mask, why):
        reasons.loc[mask] = reasons.loc[mask].where(reasons.loc[mask] == "", reasons.loc[mask] + ";") + why
    if "model_status" in df:
        flag(df["model_status"].astype(str).str.lower() != "ok", "model_not_ok")
    if "is_company_specific" in df:
        flag(~df["is_company_specific"].map(truth), "not_company_specific")
    df["etype"] = df[args.type_col].astype(str).str.strip()
    flag(df["etype"].isin(C.EXCLUDED_TYPES) | (df["etype"] == ""), "excluded_type")
    if "sentiment" in df:
        flag(df["sentiment"].astype(str) == "unclear", "unclear_sentiment")
    flag(df["tradable_date"].astype(str).isin(["", "NaT", "nan"]), "no_tradable_date")
    df["exclude_reason"] = reasons
    df = article_scores(df)

    ok = df[df["exclude_reason"] == ""].copy()
    ok["td"] = TT.td_index(ok["tradable_date"], cal)
    ok["ntitle"] = ok["title"].map(norm_title)
    ok = ok.sort_values(["stock_id", "etype", "td", "published_taipei"], kind="stable")

    df["event_id"] = ""
    clusters = []   # dict: stock, etype, first_td, last_td, period, titles, members
    open_by_key = {}
    for idx, r in ok.iterrows():
        key = (r["stock_id"], r["etype"])
        hit = None
        for cl in open_by_key.get(key, []):
            same_day = r["td"] == cl["first_td"]
            same_period = r["period_label"] and r["period_label"] == cl["period"] and r["td"] - cl["first_td"] <= 40
            close = r["td"] - cl["last_td"] <= C.CLUSTER_WINDOW_DAYS
            similar = close and any(
                SequenceMatcher(None, r["ntitle"], t).ratio() >= C.TITLE_SIMILARITY for t in cl["titles"])
            if same_day or same_period or similar:
                hit = cl
                break
        if hit is None:
            hit = {"stock_id": r["stock_id"], "etype": r["etype"], "first_td": r["td"], "last_td": r["td"],
                   "period": r["period_label"], "titles": [], "members": []}
            open_by_key.setdefault(key, []).append(hit)
            clusters.append(hit)
        hit["last_td"] = max(hit["last_td"], r["td"])
        if not hit["period"] and r["period_label"]:
            hit["period"] = r["period_label"]
        hit["titles"].append(r["ntitle"])
        hit["members"].append(idx)

    rows, used_ids = [], set()
    for cl in sorted(clusters, key=lambda c: c["first_td"]):
        mem = ok.loc[cl["members"]]
        first = mem[mem["td"] == cl["first_td"]]          # 只用事件日當天可得的文章
        aid = mem.get("article_id", pd.Series(mem.index.astype(str), index=mem.index)).astype(str)
        labels = first["period_label"][first["period_label"] != ""]
        period = labels.mode().iloc[0] if len(labels) else ""
        day = str(first["tradable_date"].iloc[0])
        eid = "_".join([cl["stock_id"], cl["etype"], period or day])
        if eid in used_ids:                               # 同一期間隔 40 個交易日以上又被報導 → 另一個事件
            eid += "_" + day
        used_ids.add(eid)
        df.loc[cl["members"], "event_id"] = eid
        rows.append({
            "event_id": eid, "stock_id": cl["stock_id"], "event_type": cl["etype"],
            "tradable_date": day, "period_label": period,
            "event_status": first["event_status"].mode().iloc[0],
            "e_llm": round(float(first["e_llm_article"].median()), 4) if first["e_llm_article"].notna().any() else np.nan,
            "e_rule": round(float(first["e_rule_yoy"].median()), 4) if first["e_rule_yoy"].notna().any() else
                      round(float(first["e_rule_article"].median()), 4) if first["e_rule_article"].notna().any() else np.nan,
            "yoy_pct": pd.to_numeric(first["yoy_pct"], errors="coerce").median(),
            "period_labels_seen": "|".join(sorted(set(first["period_label"]) - {""})),
            "n_articles_event_day": len(first), "n_followups": len(mem) - len(first),
            "numeric_conflict": bool(first["numeric_conflict"].any()),
            "review_required": bool(first["numeric_conflict"].any() or (first["event_status"] == "mixed").any()),
            "headline": str(first["title"].iloc[0])[:120],
            "article_ids": "|".join(aid.loc[first.index]),
            "time_precision": "|".join(sorted(set(first["time_precision"]))),
            "event_source": "news",
        })
    ev = pd.DataFrame(rows).sort_values(["tradable_date", "stock_id"]) if rows else pd.DataFrame()
    for path, data in ((args.output, ev), (args.audit, df)):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        data.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"文章 {len(df)} → 可用 {len(ok)} → 事件 {len(ev)}")
    print("排除原因：\n" + df.loc[df["exclude_reason"] != "", "exclude_reason"].value_counts().to_string())
    if len(ev):
        print("\n各類型事件數：\n" + ev["event_type"].value_counts().to_string())
        print(f"\n有 e_rule（有原文 YoY）的事件：{int(ev['e_rule'].notna().sum())}；需人工複核：{int(ev['review_required'].sum())}")


if __name__ == "__main__":
    main()
