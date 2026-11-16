#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Continue Gemini event tagging without re-charging for successful rows.
Python 3.9+, requests, pandas. Run: python batch_classify.py --limit 10
"""
import argparse
import getpass
import hashlib
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from classify_events import prompt_for, EVENT_TYPES

REQUIRED = ["is_company_specific", "event_type", "sentiment", "sentiment_score", "confidence", "evidence", "explanation"]
SENTIMENTS = {"positive", "negative", "neutral", "unclear"}


def text_value(value):
    return "" if pd.isna(value) else str(value).strip()


def identity(record):
    # Prefer collector's stable identifier, otherwise derive one from article metadata.
    aid = text_value(record.get("article_id", ""))
    if aid:
        return "id:" + aid
    fields = [text_value(record.get(k, "")) for k in ("stock_id", "published_at_source", "url", "title")]
    return "hash:" + hashlib.sha256("|".join(fields).encode("utf-8")).hexdigest()


def request_analysis(key, model, prompt):
    url = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent".format(model)
    body = {"contents": [{"parts": [{"text": prompt + '\n僅輸出含指定七個欄位的 JSON 物件，不要 Markdown。'}]}]}
    for attempt in range(3):
        try:
            r = requests.post(url, headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body, timeout=90)
            if r.status_code != 200:
                try:
                    msg = r.json().get("error", {}).get("message", r.text[:400])
                except ValueError:
                    msg = r.text[:400]
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(4 * (attempt + 1))
                    continue
                raise RuntimeError("HTTP {}: {}".format(r.status_code, str(msg)[:400]))
            payload = r.json()
            candidates = payload.get("candidates", [])
            if not candidates:
                raise RuntimeError("沒有 candidates；可能被安全機制阻擋")
            answer = "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
            answer = answer.strip()
            if answer.startswith("```"):
                answer = answer.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            obj = json.loads(answer)
            if not isinstance(obj, dict) or any(k not in obj for k in REQUIRED):
                raise ValueError("JSON 欄位不完整")
            if obj["event_type"] not in EVENT_TYPES or obj["sentiment"] not in SENTIMENTS:
                raise ValueError("事件或情緒類別不在允許清單")
            if not isinstance(obj["is_company_specific"], bool):
                raise ValueError("is_company_specific 必須為布林值")
            for k, lo, hi in [("sentiment_score", -1, 1), ("confidence", 0, 1)]:
                v = float(obj[k])
                if not lo <= v <= hi:
                    raise ValueError(k + " 超出允許範圍")
                obj[k] = v
            return obj
        except (requests.RequestException, ValueError, json.JSONDecodeError) as e:
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(str(e))


def save_atomic(records, path):
    target = path.with_suffix(path.suffix + ".tmp")
    pd.DataFrame(records).to_csv(target, index=False, encoding="utf-8-sig")
    os.replace(str(target), str(path))


def main():
    ap = argparse.ArgumentParser(description="Gemini 增量新聞分類（安全續跑）")
    ap.add_argument("--input", default="data/processed/event_candidates.csv")
    ap.add_argument("--output", default="data/processed/classified_events.csv")
    ap.add_argument("--model", default="gemini-3.8-flash")
    ap.add_argument("--limit", type=int, default=10, help="本次最多新增成功分析幾筆")
    ap.add_argument("--dry-run", action="store_true", help="只顯示待分析分布，不呼叫 API")
    args = ap.parse_args()
    if args.limit < 1:
        ap.error("--limit 必須大於 0")
    src, out = Path(args.input), Path(args.output)
    if not src.exists():
        ap.error("找不到 " + str(src))
    input_df = pd.read_csv(src, dtype={"stock_id": str}, encoding="utf-8-sig").fillna("")
    if not {"stock_id", "title"}.issubset(input_df.columns):
        ap.error("候選新聞缺少 stock_id 或 title")
    input_df = input_df.drop_duplicates(subset=["article_id"] if "article_id" in input_df.columns else ["stock_id", "published_at_source", "title"])
    previous = []
    if out.exists():
        old = pd.read_csv(out, dtype={"stock_id": str}, encoding="utf-8-sig").fillna("")
        previous = old.to_dict("records")
    succeeded = {identity(r) for r in previous if text_value(r.get("model_status", "")) == "ok"}
    pending = [r for r in input_df.to_dict("records") if identity(r) not in succeeded]
    # Alternate stocks so first batch samples more than one company.
    buckets = {}
    for r in pending:
        buckets.setdefault(text_value(r["stock_id"]), []).append(r)
    ordered = []
    while any(buckets.values()):
        for sid in sorted(buckets):
            if buckets[sid]:
                ordered.append(buckets[sid].pop(0))
    print("候選：{}；歷史成功：{}；待處理：{}".format(len(input_df), len(succeeded), len(ordered)))
    print("本次預計分析：{} 筆".format(min(args.limit, len(ordered))))
    if args.dry_run or not ordered:
        print("待分析各股票數量：", pd.Series([r["stock_id"] for r in ordered]).value_counts().to_dict())
        return
    key = os.getenv("GEMINI_API_KEY", "").strip() or getpass.getpass("請輸入 Gemini API Key（不顯示）：").strip()
    if not key:
        ap.error("沒有 API Key")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Preserve an immutable snapshot before first update.
    if out.exists():
        backup = out.with_name(out.stem + ".backup_" + datetime.now().strftime("%Y%m%d_%H%M%S") + out.suffix)
        shutil.copy2(out, backup)
        print("舊結果備份：", backup)
    # Do not retain earlier error rows when retry succeeds.
    records = [r for r in previous if text_value(r.get("model_status", "")) == "ok"]
    newly_ok = 0
    for i, row in enumerate(ordered[:args.limit], 1):
        print("[{}/{}] {}：{}".format(i, min(args.limit, len(ordered)), row["stock_id"], str(row["title"])[:40]), flush=True)
        try:
            result = request_analysis(key, args.model, prompt_for(row))
        except Exception as exc:
            print("停止：{}。已成功的結果保留，稍後可重跑。".format(str(exc)[:450]))
            break
        merged = dict(row)
        merged["rule_event_type"] = merged.pop("event_type", "")
        merged.update(result)
        merged["model_used"] = args.model
        merged["model_status"] = "ok"
        merged["classified_at_taipei"] = datetime.now().astimezone().isoformat()
        records.append(merged)
        succeeded.add(identity(row))
        newly_ok += 1
        save_atomic(records, out)
        print("  -> {} / {} / {} (已存檔)".format(result["event_type"], result["sentiment"], result["sentiment_score"]))
    print("新增成功：{}；總成功：{}；剩餘約：{}".format(newly_ok, len(succeeded), max(0, len(ordered) - newly_ok)))
    print("儲存：", out)
    print("研究用途：未驗證新聞發布時區及可得時間，不可直接當作交易訊號。")


if __name__ == "__main__":
    main()
