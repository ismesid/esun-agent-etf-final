#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字探勘「抽取」：類型・方向・原文數字・期間・實際/預估，加上可交易日。

輸入：batch_classify.py 的 data/processed/classified_events.csv
輸出：data/processed/extracted_events.csv
執行：python extract_numbers.py --prices data/raw/prices.csv

規則式抽取（不呼叫 LLM）：可稽核、可在歷史資料重現，也沒有 LLM 記得歷史股價的前視問題。
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

import text_time as TT
from universe import load_aliases

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "兩": 2}
NUM = r"([+-]?\d+(?:\.\d+)?)"
PCT = r"\s*(%|％|成)"
FORECAST_WORDS = ["預估", "預期", "預測", "有望", "上看", "挑戰", "可望", "估計", "目標", "展望", "法人估", "財測", "看好"]
ACTUAL_WORDS = ["公布", "公告", "實際", "繳出", "達到", "寫下", "創新高", "創同期新高", "超越財測", "自結", "出爐", "年增", "年減", "月增", "月減", "季增", "季減"]


def _pct(value, unit):
    v = float(value)
    return v * 10 if unit == "成" else v


REVENUE_KW = re.compile(r"營收|業績|營業收入")
OTHER_METRIC_KW = re.compile(r"獲利|淨利|稅後|純益|EPS|每股盈餘|盈餘|毛利|營益|營業利益|股利|股價")
CUMULATIVE_KW = re.compile(r"前[一二三四五六七八九十兩\d]+[季月]|累計|累積|全年|上半年|下半年|今年以來|年初至今")
CLAUSE_SEP = re.compile(r"[，,、；;／/！!？?｜|]|\s-\s")


def _valid_context(text, start):
    """數字前文是否在講『營收』：同一子句有累計期間 → 否；往前最近的指標詞是獲利等 → 否。"""
    clause = CLAUSE_SEP.split(text[:start])[-1]
    if CUMULATIVE_KW.search(clause):
        return False                                  # 「前三季年增逾4成」是累計，不是單月
    last = lambda pat: max([m.end() for m in pat.finditer(text[:start])], default=-1)
    return last(OTHER_METRIC_KW) <= last(REVENUE_KW)  # 「南電8月獲利年增664%」→ 最近的是「獲利」


def find_change(text, up_words, down_words):
    """年增 12.3% → 12.3；年增率-34.05% → -34.05（數字自帶負號要保留）；年減 5% → -5；年增逾三成 → 30。
    同一段文字有多個時取最前面、且前文確實在講營收的那個。"""
    hits = []
    for words, down in ((up_words, False), (down_words, True)):
        kw = "|".join(words)
        for m in re.finditer(r"(?:%s)(?:率)?\s*(?:達|約|逾|超過|近|為|高達)?\s*%s%s" % (kw, NUM, PCT), text):
            v = _pct(m.group(1), m.group(2))
            hits.append((m.start(), -abs(v) if down else v))
        # 中文數字：「年增逾三成」→ 30
        for m in re.finditer(r"(?:%s)(?:率)?\s*(?:達|約|逾|超過|近|高達)?\s*([一二兩三四五六七八九十])成" % kw, text):
            v = CN_NUM[m.group(1)] * 10.0
            hits.append((m.start(), -v if down else v))
    for start, v in sorted(hits):
        if _valid_context(text, start):
            return v
    return np.nan


def extract(text):
    out = {
        "yoy_pct": find_change(text, ["年增", "年成長", "年增長", "YoY"], ["年減", "年衰退"]),
        "mom_pct": find_change(text, ["月增", "月成長", "MoM"], ["月減", "月衰退"]),
        "qoq_pct": find_change(text, ["季增", "季成長", "QoQ"], ["季減", "季衰退"]),
        "amount_yi": np.nan, "amount_currency": "", "eps": np.nan, "gross_margin_pct": np.nan,
        "record_high": bool(re.search(r"創(?:同期|歷史|單月|單季)?新高", text)),
        "record_low": bool(re.search(r"創(?:同期|歷史|單月|單季)?新低", text)),
    }
    m = re.search(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*億\s*(美元|美金)?", text)
    if m:
        out["amount_yi"] = float(m.group(1).replace(",", ""))
        out["amount_currency"] = "USD" if m.group(2) else "TWD"
    m = re.search(r"(?:EPS|每股(?:稅後)?(?:純益|盈餘))\s*(?:為|達|約)?\s*" + NUM + r"\s*元", text, flags=re.I)
    if m:
        out["eps"] = float(m.group(1))
    m = re.search(r"毛利率\s*(?:為|達|約|升至|降至)?\s*" + NUM + r"\s*(?:%|％)", text)
    if m:
        out["gross_margin_pct"] = float(m.group(1))
    return out


def _spans(text, alias):
    # 數字代號前後不能接數字（「2330」不該在「12330」或股價「2330.5」裡）
    if alias.startswith("re:"):               # aliases.csv 的 regex_aliases（看上下文的名稱）
        pat = alias[3:]
    else:
        pat = r"(?<!\d)%s(?![\d.])" % re.escape(alias) if alias.isdigit() else re.escape(alias)
    return [(m.start(), m.end()) for m in re.finditer(pat, text)]


def own_segment(text, sid, aliases):
    """回傳從本股第一次出現處開始的文字；沒提到本股回傳 None。
    例：掛在萬潤底下的「台積電9月營收年增54%，供應鏈萬潤受惠」→「萬潤受惠」，不會把台積電的 54% 算給萬潤。
    aliases：universe.load_aliases() 的結果；別名落在別檔較長別名之內（南亞 ⊂ 南亞科）時不算。"""
    first = None
    for item in aliases.get(sid, [sid]):
        a, blockers = (item, ()) if isinstance(item, str) else item
        blocked = [sp for b in blockers for sp in _spans(text, b)]
        for s, e in _spans(text, a):
            if not any(bs <= s and e <= be for bs, be in blocked):
                first = s if first is None else min(first, s)
                break
    return None if first is None else text[first:]


def event_status(title):
    f = any(w in title for w in FORECAST_WORDS)
    a = any(w in title for w in ACTUAL_WORDS)
    return "mixed" if f and a else "forecast" if f else "actual" if a else "uncertain"


def infer_period(title, published):
    """回傳 (period_kind, period_label)。年份修正：1 月看到「12 月營收」屬於去年。"""
    if pd.isna(published):
        return "", ""
    pub = published
    year = pub.year
    y = re.search(r"(20\d{2})\s*年|(1\d{2})\s*年", title)   # 西元或民國年
    explicit_year = None
    if y:
        explicit_year = int(y.group(1)) if y.group(1) else int(y.group(2)) + 1911
    # 「N月營收」優先：月營收公告標題常順帶提到「第三季」「Q4展望」，那不是這篇的期間。
    # 「10月14日」是日期不是期間，需排除
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*月(?!\s*\d+\s*日)(?:份)?\s*(?:合併)?(?:營收|業績|營業收入)", title)
    if m:
        mn = int(m.group(1))
        yr = explicit_year or (year if mn <= pub.month else year - 1)
        return "monthly", f"{yr}-{mn:02d}"
    q = re.search(r"第\s*([一二三四1-4])\s*季|(?<![A-Za-z])Q([1-4])(?!\d)|([一二三四1-4])\s*季度", title, flags=re.I)
    if q:
        g = next(x for x in q.groups() if x)
        qn = CN_NUM.get(g, None) or int(g)
        # 季的第一個月還沒到 → 一定是去年（例：2 月談 Q4）；否則視為今年
        yr = explicit_year or (year if qn * 3 - 2 <= pub.month else year - 1)
        return "quarterly", f"{yr}-Q{qn}"
    return "", ""


def main():
    ap = argparse.ArgumentParser(description="抽取原文數字、期間、實際/預估、可交易日")
    ap.add_argument("--input", default="data/processed/classified_events.csv")
    ap.add_argument("--prices", default="data/raw/prices.csv", help="含 date 欄位的價格檔，用來建立交易日曆")
    ap.add_argument("--extend-to", default="2026-12-31", help="價格檔之後用平日+假日表延伸日曆")
    ap.add_argument("--universe", default="universe/ai_candidates_104.csv", help="股票名單（code/stock_id + name），判斷數字屬於哪檔股票")
    ap.add_argument("--aliases", default="universe/aliases.csv", help="別名表（省略字、常用詞名稱、被包含的短名稱）")
    ap.add_argument("--output", default="data/processed/extracted_events.csv")
    args = ap.parse_args()

    df = pd.read_csv(args.input, dtype={"stock_id": str}, encoding="utf-8-sig", keep_default_na=False)
    for col in ("title", "description", "published_at_source"):
        if col not in df.columns:
            df[col] = ""
    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    if price_dates is None:
        print("警告：找不到價格檔，交易日曆只用平日扣假日表推算")
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)

    pub, date_only = TT.parse_published(df["published_at_source"])
    df["published_taipei"] = pub.astype(str)
    df["time_precision"] = np.where(date_only, "date_only", "datetime")
    df["tradable_date"] = TT.tradable_date(pub, date_only, cal).dt.strftime("%Y-%m-%d")

    aliases = load_aliases(args.universe, args.aliases)
    rows = []
    for (_, r), p in zip(df.iterrows(), pub):
        title, desc = str(r["title"]), str(r["description"])
        seg_t, seg_d = own_segment(title, str(r["stock_id"]), aliases), own_segment(desc, str(r["stock_id"]), aliases)
        nums_t, nums_d = extract(seg_t or ""), extract(seg_d or "")
        merged = {}
        for k in nums_t:
            vt, vd = nums_t[k], nums_d[k]
            if isinstance(vt, bool):
                merged[k] = vt or vd
            elif isinstance(vt, str):
                merged[k] = vt or vd
            else:
                merged[k] = vt if not pd.isna(vt) else vd     # 標題優先，描述補缺
        merged["numbers_from"] = "title" if any(not pd.isna(v) for k, v in nums_t.items() if isinstance(v, float)) else \
            ("description" if any(not pd.isna(v) for k, v in nums_d.items() if isinstance(v, float)) else "")
        merged["mentions_stock"] = seg_t is not None or seg_d is not None
        merged["event_status"] = event_status(title)
        merged["period_kind"], merged["period_label"] = infer_period(title, p)
        rows.append(merged)
    df = pd.concat([df.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print("已寫入：", out, "筆數：", len(df))
    print("有可交易日：", int(df["tradable_date"].notna().sum()), "；只有日期精度：", int(date_only.sum()))
    print("抓到 YoY：", int(df["yoy_pct"].notna().sum()), "；抓到期間：", int((df["period_label"] != "").sum()),
          "；標題/描述沒提到本股（數字不採用）：", int((~df["mentions_stock"]).sum()))
    print(df["event_status"].value_counts().to_string())


if __name__ == "__main__":
    main()
