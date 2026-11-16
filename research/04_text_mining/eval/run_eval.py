#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用人工標註（eval/label_sheet.csv）評測 Gemini 與關鍵字規則。

兩種方法跑同一批標題（只給標題，不給描述，兩者條件相同）：
  keyword：事件類型 = clean_news.classify_event；公司相關 = 標題提到本股（universe 別名表）；
           情緒 = 標題中本股之後的 YoY 正負（沒有數字 → unclear）
  gemini ：batch_classify.request_analysis + classify_events.prompt_for（與 batch_classify 同一個 prompt）
           結果快取在 eval/results/gemini_predictions.csv，重跑不會重複計費
輸出（eval/results/）
  metrics_<方法>.csv      各事件類型 precision / recall / F1 / support（樣本、與依抽樣權重加權回母體兩種）
  confusion_<方法>.csv    事件類型混淆矩陣（列 = 人工標註，欄 = 預測；樣本筆數）
  predictions.csv         每一列的標註與兩種預測
  summary.csv             各方法的 accuracy、macro F1、公司相關與情緒的正確率
執行
  python eval/run_eval.py                       # 兩種都跑（Gemini 需 GEMINI_API_KEY 或互動輸入）
  python eval/run_eval.py --methods keyword     # 只跑規則（不連網）
"""
import argparse
import getpass
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from classify_events import EVENT_TYPES, prompt_for          # noqa: E402
from clean_news import classify_event                        # noqa: E402
from extract_numbers import extract, own_segment             # noqa: E402
from universe import load_aliases                            # noqa: E402

SENTIMENTS = ["positive", "negative", "neutral", "unclear"]
TRUE_WORDS, FALSE_WORDS = {"true", "1", "yes", "y", "是", "t"}, {"false", "0", "no", "n", "否", "f"}


def load_gold(sheet_path, allow_partial=False):
    g = pd.read_csv(sheet_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    for c in ("gold_company_specific", "gold_event_type", "gold_sentiment"):
        g[c] = g[c].str.strip().str.lower()
    labeled = (g["gold_event_type"] != "")
    if not labeled.all():
        if not allow_partial:
            raise SystemExit(f"還有 {int((~labeled).sum())} 列沒標 gold_event_type（要先評測已標的部分請加 --allow-partial）")
        g = g[labeled].copy()
    bad = []
    bad += [f"{r}: event_type={v}" for r, v in zip(g["row_id"], g["gold_event_type"]) if v not in EVENT_TYPES]
    bad += [f"{r}: sentiment={v}" for r, v in zip(g["row_id"], g["gold_sentiment"]) if v and v not in SENTIMENTS]
    bad += [f"{r}: company_specific={v}" for r, v in zip(g["row_id"], g["gold_company_specific"])
            if v and v not in TRUE_WORDS | FALSE_WORDS]
    if bad:
        raise SystemExit("標註值不在允許清單：\n  " + "\n  ".join(bad[:30]))
    g["gold_company_specific"] = g["gold_company_specific"].map(lambda v: True if v in TRUE_WORDS else False if v in FALSE_WORDS else None)
    return g


def predict_keyword(g, aliases):
    out = []
    for _, r in g.iterrows():
        seg = own_segment(r["title"], r["stock_id"], aliases)
        yoy = extract(seg or "")["yoy_pct"]
        out.append({"row_id": r["row_id"],
                    "event_type": classify_event({"title": r["title"], "description": ""}),
                    "company_specific": seg is not None,
                    "sentiment": "unclear" if pd.isna(yoy) else "positive" if yoy > 0 else "negative" if yoy < 0 else "neutral"})
    return pd.DataFrame(out)


def predict_gemini(g, cache_path, model, key, sleep=1.0, analyze=None):
    """analyze(key, model, prompt) → dict；預設 batch_classify.request_analysis。測試時可換成假的。"""
    if analyze is None:
        from batch_classify import request_analysis as analyze
    cache = pd.read_csv(cache_path, dtype=str, keep_default_na=False, encoding="utf-8-sig") if cache_path.exists() \
        else pd.DataFrame(columns=["row_id", "model", "event_type", "company_specific", "sentiment", "sentiment_score",
                                   "confidence", "evidence"])
    done = set(cache.loc[cache["model"] == model, "row_id"])
    todo = g[~g["row_id"].isin(done)]
    print(f"Gemini（{model}）：快取 {len(done)} 列，待呼叫 {len(todo)} 次", flush=True)
    for i, (_, r) in enumerate(todo.iterrows(), 1):
        row = {"stock_id": r["stock_id"], "published_at_source": r["published"], "title": r["title"],
               "description": "", "source": ""}
        try:
            res = analyze(key, model, prompt_for(row))
        except Exception as exc:
            print(f"停止：{str(exc)[:300]}。已完成的已存檔，重跑會從這裡繼續。", file=sys.stderr)
            break
        rec = {"row_id": r["row_id"], "model": model, "event_type": res["event_type"],
               "company_specific": str(bool(res["is_company_specific"])), "sentiment": res["sentiment"],
               "sentiment_score": res["sentiment_score"], "confidence": res["confidence"], "evidence": res.get("evidence", "")}
        cache = pd.DataFrame([rec]) if cache.empty else pd.concat([cache, pd.DataFrame([rec])], ignore_index=True)
        cache.to_csv(cache_path, index=False, encoding="utf-8-sig")
        if i % 20 == 0 or i == len(todo):
            print(f"  [{i}/{len(todo)}]", flush=True)
        if sleep and i < len(todo):
            time.sleep(sleep)
    p = cache[cache["model"] == model][["row_id", "event_type", "company_specific", "sentiment"]].copy()
    p["company_specific"] = p["company_specific"].str.lower() == "true"
    return p


def class_metrics(gold, pred, labels, w=None):
    w = np.ones(len(gold)) if w is None else np.asarray(w, float)
    gold, pred = np.asarray(gold), np.asarray(pred)
    rows = []
    for c in labels:
        tp = w[(gold == c) & (pred == c)].sum()
        fp = w[(gold != c) & (pred == c)].sum()
        fn = w[(gold == c) & (pred != c)].sum()
        p = tp / (tp + fp) if tp + fp > 0 else np.nan
        r = tp / (tp + fn) if tp + fn > 0 else np.nan
        f = 2 * p * r / (p + r) if p == p and r == r and p + r > 0 else (0.0 if (tp + fp > 0 and tp + fn > 0) else np.nan)
        rows.append({"label": c, "precision": p, "recall": r, "f1": f, "support": int(((gold == c)).sum()),
                     "n_pred": int((pred == c).sum())})
    m = pd.DataFrame(rows)
    acc = float(w[gold == pred].sum() / w.sum()) if len(gold) else np.nan
    return m, acc, float(m.loc[m["support"] > 0, "f1"].mean())


def confusion(gold, pred, labels):
    cm = pd.crosstab(pd.Categorical(gold, categories=labels), pd.Categorical(pred, categories=labels),
                     rownames=["gold"], colnames=["pred"], dropna=False)
    return cm.reindex(index=labels, columns=labels, fill_value=0)


def evaluate(g, pred, weights, name, out_dir):
    d = g.merge(pred, on="row_id", how="inner", suffixes=("", "_pred"))
    missing = len(g) - len(d)
    w = d["row_id"].map(weights).fillna(1.0).to_numpy() if weights is not None else None
    m, acc, mf1 = class_metrics(d["gold_event_type"], d["event_type"], EVENT_TYPES)
    mw, accw, mf1w = class_metrics(d["gold_event_type"], d["event_type"], EVENT_TYPES, w)
    m = m.merge(mw[["label", "precision", "recall", "f1"]].rename(columns=lambda c: c if c == "label" else c + "_weighted"),
                on="label")
    m.round(4).to_csv(out_dir / f"metrics_{name}.csv", index=False, encoding="utf-8-sig")
    cm = confusion(d["gold_event_type"], d["event_type"], EVENT_TYPES)
    cm.to_csv(out_dir / f"confusion_{name}.csv", encoding="utf-8-sig")

    cs = d[d["gold_company_specific"].notna()]
    se = d[d["gold_sentiment"] != ""]
    summary = {"method": name, "n_evaluated": len(d), "n_missing_pred": missing,
               "event_accuracy": acc, "event_macro_f1": mf1, "event_accuracy_weighted": accw, "event_macro_f1_weighted": mf1w,
               "company_specific_accuracy": float((cs["gold_company_specific"] == cs["company_specific"]).mean()) if len(cs) else np.nan,
               "sentiment_accuracy": float((se["gold_sentiment"] == se["sentiment"]).mean()) if len(se) else np.nan}
    pd.set_option("display.width", 200)
    print(f"\n===== {name}（{len(d)} 列{f'，缺預測 {missing} 列' if missing else ''}）=====")
    print(m[["label", "precision", "recall", "f1", "support", "n_pred", "f1_weighted"]].round(3).to_string(index=False))
    print(f"accuracy {acc:.3f}（加權 {accw:.3f}）；macro F1 {mf1:.3f}（加權 {mf1w:.3f}）；"
          f"公司相關正確率 {summary['company_specific_accuracy']:.3f}；情緒正確率 {summary['sentiment_accuracy']:.3f}")
    print("混淆矩陣（列 = 人工標註，欄 = 預測）：")
    print(cm.to_string())
    return summary, d.add_prefix(f"{name}_").rename(columns={f"{name}_row_id": "row_id"})


def main():
    ap = argparse.ArgumentParser(description="Gemini vs 關鍵字規則評測")
    ap.add_argument("--sheet", default=str(ROOT / "eval/label_sheet.csv"))
    ap.add_argument("--design", default=str(ROOT / "eval/sample_design.csv"), help="分層權重（make_label_sheet 產生）")
    ap.add_argument("--methods", nargs="+", default=["keyword", "gemini"], choices=["keyword", "gemini"])
    ap.add_argument("--model", default="gemini-3.8-flash", help="與 batch_classify 預設相同")
    ap.add_argument("--sleep", type=float, default=1.0, help="Gemini 每次呼叫間隔秒數")
    ap.add_argument("--allow-partial", action="store_true", help="只評測已標註的列")
    ap.add_argument("--universe", default=str(ROOT / "universe/ai_candidates_104.csv"))
    ap.add_argument("--aliases", default=str(ROOT / "universe/aliases.csv"))
    ap.add_argument("--out-dir", default=str(ROOT / "eval/results"))
    args = ap.parse_args()

    g = load_gold(args.sheet, args.allow_partial)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    weights = None
    if Path(args.design).exists():
        d = pd.read_csv(args.design, dtype={"row_id": str}, encoding="utf-8-sig")
        weights = dict(zip(d["row_id"], d["weight"]))
    else:
        print("⚠ 找不到 sample_design.csv：加權指標等於未加權")
    print(f"人工標註 {len(g)} 列")

    summaries, merged = [], g.copy()
    for name in args.methods:
        if name == "keyword":
            pred = predict_keyword(g, load_aliases(args.universe, args.aliases))
        else:
            key = os.getenv("GEMINI_API_KEY", "").strip() or getpass.getpass("請輸入 Gemini API Key（不顯示）：").strip()
            if not key:
                raise SystemExit("沒有 Gemini API Key")
            pred = predict_gemini(g, out / "gemini_predictions.csv", args.model, key, args.sleep)
        s, d = evaluate(g, pred, weights, name, out)
        summaries.append(s)
        merged = merged.merge(d[["row_id", f"{name}_event_type", f"{name}_company_specific", f"{name}_sentiment"]],
                              on="row_id", how="left")
    pd.DataFrame(summaries).round(4).to_csv(out / "summary.csv", index=False, encoding="utf-8-sig")
    merged.to_csv(out / "predictions.csv", index=False, encoding="utf-8-sig")
    print(f"\n已儲存：{out}/summary.csv、metrics_*.csv、confusion_*.csv、predictions.csv")
    print("註：加權指標用分層抽樣權重還原母體比例；樣本指標的小類型被超抽，recall/accuracy 不代表全體新聞。")


if __name__ == "__main__":
    main()
