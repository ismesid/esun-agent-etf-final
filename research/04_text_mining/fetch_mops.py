#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MOPS（公開資訊觀測站）歷史重大訊息 → 規則分類 → 事件（給 event_study）。

查詢方式（10/17 由新版 MOPS 網頁 assets/t05st01.js 查得；舊版 /mops/web/ajax_t05st01 已 404）：
  清單 POST https://mops.twse.com.tw/mops/api/t05st01         JSON {"companyId","year"(民國),"month":"all","firstDay":"1","lastDay":"31"}
       → 一整年一次（2330 在 114 年有 248 則）；欄位：公司代號、名稱、發言日期(民國)、發言時間、主旨、詳細資料參數
  說明 POST https://mops.twse.com.tw/mops/api/t05st01_detail  JSON {"marketKind","companyId","serialNumber","enterDate"}
       → 一則一次；欄位多了 說明、符合條款、事實發生日
  當日 POST https://mops.twse.com.tw/mops/api/t05st02          JSON {"year"(民國),"month","day"}
       → 全市場一天一次（10/18 實測：「10/16」回傳 10/15 17:33 ～ 10/16 21:29 共 204 則）；每日（daily_run）用這個，
         查「上次查到的日期」到今天，前後兩天重疊的部分去重。
請求數：清單 = 檔數 × 年數（104 × 4 = 416）；說明 = 每則一次，所以預設只抓「要測的類型」（--detail selected）；
        --days 模式 = 每天 1 次（全市場）。
每次請求間隔 --sleep 秒（預設 3）加 0–1 秒隨機；網路錯誤／被擋（回傳非 JSON）等 60 秒重試，連續 10 次改等 5 分鐘（與 collect_news 共用）。

可交易日：MOPS 時間是台北時間；T 日 08:30 前發言才能用於 T 日（text_time.tradable_date）。
事件：同股票、同類型、同一可交易日 = 一個事件；e_one = 1（只看「發生」，不判斷好壞）。

執行
  測試：python fetch_mops.py --stocks 2330 --start 2026-09 --end 2026-09
  全部：python fetch_mops.py --stocks-file universe/ai_candidates_104.csv --start 2023-01
  只重算分類與事件（不連網）：python fetch_mops.py --no-fetch --stocks-file universe/ai_candidates_104.csv
  每日補最新（全市場當日重大訊息）：python fetch_mops.py --days 2026-10-26 2026-10-27 --detail none --stocks-file ...
"""
import argparse
import json
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import text_time as TT
from collect_news import classify_error, fetch_with_retry

API = "https://mops.twse.com.tw/mops/api/"
HEADERS = {"Content-Type": "application/json", "Referer": "https://mops.twse.com.tw/mops/",
           "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
TW = timezone(timedelta(hours=8))
LIST_COLS = ["stock_id", "company", "announce_date", "announce_time", "subject", "market_kind", "serial", "enter_date"]
DETAIL_COLS = ["stock_id", "enter_date", "serial", "description", "clause", "fact_date"]

# 主旨規則分類：由上往下第一個符合的類型（較具體的放前面；「董事會決議」放後面，因為很多主旨都帶「董事會決議」）
MOPS_TYPES = [
    ("clarify_media", r"澄清|媒體報導|報導之說明|報載|新聞報導"),
    ("disposition_attention", r"處置|注意交易|注意股票|列為注意|交易異常|異常.*說明"),
    ("buyback", r"買回.*(?:股份|股票)|庫藏股"),
    ("litigation", r"訴訟|判決|仲裁|起訴|侵權|專利.*(?:爭議|糾紛)|裁罰|罰鍰"),
    ("guarantee_loan", r"背書保證|資金貸與"),
    # 有價證券買賣（多為子公司例行資金操作，如 TSMC Global 取得固定收益證券）與實體資產交易分開，前者不列入檢定
    ("securities_trading", r"(?:取得|處分|買賣).*(?:有價證券|固定收益|債券|普通股|特別股|股票|基金|受益憑證|商業本票)"),
    ("asset_transaction", r"取得或處分(?:資產)?|(?:取得|處分|出售|購置).*(?:資產|設備|不動產|使用權|機器|土地|廠房|廠房|股權)"),
    ("dividend", r"股利|配息|除息|除權|盈餘分配|盈餘分派"),
    ("earnings_report", r"自結|財務報告|財報|每股盈餘|損益"),
    ("investor_conference", r"法人說明會|法說會|說明會"),
    ("monthly_revenue", r"\d{1,2}\s*月(?:份)?\s*(?:合併)?(?:營收|營業額|營業收入)|營收報告"),
    ("board_resolution", r"董事會.*(?:決議|通過|核准)"),
]
# 預先登記要測的類型（README「MOPS 事件研究」trial 6）；--detail selected 只對這些抓說明
REGISTERED_TYPES = ["buyback", "clarify_media", "asset_transaction", "board_resolution", "guarantee_loan",
                    "litigation", "disposition_attention"]


def classify(subject):
    s = re.sub(r"\s+", "", str(subject))              # 主旨常含換行（「公告\n董事會決議增資」）
    for name, pat in MOPS_TYPES:
        if re.search(pat, s):
            return name
    return "other"


def roc_to_iso(s):
    """'115/09/01' 或 '1150901' → '2026-09-01'。"""
    d = re.sub(r"\D", "", str(s))
    if len(d) < 7:
        return ""
    y, m, dd = int(d[:-4]) + 1911, int(d[-4:-2]), int(d[-2:])
    return f"{y:04d}-{m:02d}-{dd:02d}"


def _post(session, api_name, body):
    r = session.post(API + api_name, data=json.dumps(body), headers=HEADERS, timeout=60)
    r.raise_for_status()
    payload = r.json()                       # 被擋時回傳 HTML → JSONDecodeError → classify_error 視為網路錯誤、等待重試
    if not isinstance(payload, dict):
        raise ValueError(f"MOPS 回傳格式不正確：{str(payload)[:200]}")
    return payload


def fetch_list(sid, roc_year, session):
    payload = _post(session, "t05st01", {"companyId": sid, "year": str(roc_year), "month": "all",
                                         "firstDay": "1", "lastDay": "31"})
    msg = str(payload.get("message", ""))
    if str(payload.get("code")) != "200":
        if "查無" in msg:
            return []
        raise ValueError(f"MOPS t05st01 {sid} {roc_year}：{payload.get('code')} {msg}")
    rows = []
    for row in (payload.get("result") or {}).get("data", []) or []:
        p = (row[5] or {}).get("parameters", {}) if len(row) > 5 and isinstance(row[5], dict) else {}
        rows.append({"stock_id": str(row[0]).strip(), "company": str(row[1]).strip(),
                     "announce_date": roc_to_iso(row[2]), "announce_time": str(row[3]).strip(),
                     "subject": str(row[4]).strip(), "market_kind": p.get("marketKind", ""),
                     "serial": str(p.get("serialNumber", "")), "enter_date": str(p.get("enterDate", ""))})
    return rows


def fetch_day(day, session):
    """全市場某一「MOPS 日」的重大訊息（t05st02）。day = 'YYYY-MM-DD'。"""
    y, m, d = day.split("-")
    payload = _post(session, "t05st02", {"year": str(int(y) - 1911), "month": str(int(m)), "day": str(int(d))})
    msg = str(payload.get("message", ""))
    if str(payload.get("code")) != "200":
        if "查無" in msg:
            return []
        raise ValueError(f"MOPS t05st02 {day}：{payload.get('code')} {msg}")
    rows = []
    for row in (payload.get("result") or {}).get("data", []) or []:
        p = (row[5] or {}).get("parameters", {}) if len(row) > 5 and isinstance(row[5], dict) else {}
        rows.append({"stock_id": str(row[2]).strip(), "company": str(row[3]).strip(),
                     "announce_date": roc_to_iso(row[0]), "announce_time": str(row[1]).strip(),
                     "subject": str(row[4]).strip(), "market_kind": p.get("marketKind", ""),
                     "serial": str(p.get("serialNumber", "")), "enter_date": str(p.get("enterDate", ""))})
    return rows


def fetch_days(args, stocks, raw_dir):
    """--days 模式：逐日查全市場（t05st02），只留名單內股票，併進 mops_list.csv（去重）。"""
    list_path = raw_dir / "mops_list.csv"
    days = pd.date_range(args.days[0], args.days[1]).strftime("%Y-%m-%d").tolist()
    ok_days = []
    with requests.Session() as session:
        run = Runner(args, session)
        print(f"當日重大訊息：{len(days)} 次請求（{days[0]} ～ {days[-1]}，全市場）", flush=True)
        new = []
        for day in days:
            rows = run.call(f"t05st02 {day}", lambda s, day=day: fetch_day(day, s))
            if rows is None:
                continue
            ok_days.append(day)
            keep = [r for r in rows if r["stock_id"] in set(stocks)]
            new += keep
            print(f"  {day}: 全市場 {len(rows)} 則，名單內 {len(keep)} 則", flush=True)
    old = _read(list_path, LIST_COLS)
    allr = pd.concat([old, pd.DataFrame(new, columns=LIST_COLS)], ignore_index=True) if new else old
    allr["_k"] = allr["subject"].str.replace(r"\s+", "", regex=True)          # t05st02 用 \r\n、t05st01 用 \n
    allr = allr.drop_duplicates(["stock_id", "announce_date", "announce_time", "_k"], keep="first").drop(columns="_k")
    allr.to_csv(list_path, index=False, encoding="utf-8-sig")
    print(f"mops_list.csv 新增 {len(allr) - len(old)} 則；總請求 {run.n} 次")
    return ok_days


def fetch_detail(row, session):
    payload = _post(session, "t05st01_detail", {"marketKind": row["market_kind"], "companyId": row["stock_id"],
                                                "serialNumber": row["serial"], "enterDate": row["enter_date"]})
    if str(payload.get("code")) != "200":
        raise ValueError(f"MOPS t05st01_detail {row['stock_id']} {row['enter_date']}：{payload.get('message')}")
    res = payload.get("result") or {}
    titles = [t.get("main", "") for t in res.get("titles", [])]
    data = (res.get("data") or [[]])[0]
    get = lambda name: str(data[titles.index(name)]).strip() if name in titles and titles.index(name) < len(data) else ""
    return {"stock_id": row["stock_id"], "enter_date": row["enter_date"], "serial": row["serial"],
            "description": get("說明"), "clause": get("符合條款"), "fact_date": roc_to_iso(get("事實發生日"))}


def _append(path, rows, cols):
    if rows:
        pd.DataFrame(rows, columns=cols).to_csv(path, mode="a", header=not path.exists(), index=False,
                                                encoding="utf-8-sig")


def _read(path, cols):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig") if path.exists() \
        else pd.DataFrame(columns=cols)


class Runner:
    """依序送請求：間隔、網路重試（collect_news.fetch_with_retry）、資料錯誤跳過、程式錯誤停止。"""

    def __init__(self, args, session):
        self.args, self.session, self.n = args, session, 0

    def call(self, label, fn):
        if self.n:
            time.sleep(self.args.sleep + random.random())
        self.n += 1
        try:
            return fetch_with_retry(label, "", self.session, wait=self.args.net_wait, long_wait=self.args.net_long_wait,
                                    fetch=lambda _s, _d, session: fn(session))
        except Exception as exc:
            if classify_error(exc) == "bug":
                raise
            print(f"{label}: 資料錯誤，跳過（重跑會再試）：{exc}", file=sys.stderr)
            return None


def fetch_all(args, stocks, raw_dir):
    list_path, done_path, det_path = raw_dir / "mops_list.csv", raw_dir / "mops_list.done.csv", raw_dir / "mops_detail.csv"
    this_year = datetime.now(TW).year
    y0, y1 = int(args.start[:4]), int(args.end[:4])
    done = set(map(tuple, _read(done_path, ["stock_id", "year"])[["stock_id", "year"]].values.tolist()))
    jobs = [(s, y) for s in stocks for y in range(y0, y1 + 1) if (s, str(y)) not in done]
    with requests.Session() as session:
        run = Runner(args, session)
        print(f"清單：{len(jobs)} 次請求（{len(stocks)} 檔 × {y1 - y0 + 1} 年，已完成 {len(done)} 組跳過）", flush=True)
        try:
            for k, (sid, y) in enumerate(jobs, 1):
                rows = run.call(f"{sid} {y}", lambda s, sid=sid, y=y: fetch_list(sid, y - 1911, s))
                if rows is None:
                    continue
                old = _read(list_path, LIST_COLS)
                if len(old):                                   # 同一 (股票, 年) 重抓時以新的為準
                    old = old[~((old["stock_id"] == sid) & old["announce_date"].str.startswith(str(y)))]
                    old.to_csv(list_path, index=False, encoding="utf-8-sig")
                _append(list_path, rows, LIST_COLS)
                if y < this_year:                              # 今年還會有新公告，不標完成
                    _append(done_path, [{"stock_id": sid, "year": y}], ["stock_id", "year"])
                print(f"[清單 {k}/{len(jobs)}] {sid} {y}: {len(rows)} 則", flush=True)

            lst = _read(list_path, LIST_COLS)
            lst = lst[lst["stock_id"].isin(stocks) & (lst["announce_date"] >= args.start)
                      & (lst["announce_date"] <= args.end + "-31")]
            if args.detail != "none":
                if args.detail == "selected":
                    lst = lst[lst["subject"].map(classify).isin(REGISTERED_TYPES)]
                have = _read(det_path, DETAIL_COLS)
                key = set(zip(have["stock_id"], have["enter_date"], have["serial"]))
                todo = [r for _, r in lst.iterrows() if (r["stock_id"], r["enter_date"], r["serial"]) not in key]
                print(f"說明：{len(todo)} 次請求（--detail {args.detail}；已有 {len(key)} 則跳過）", flush=True)
                for k, r in enumerate(todo, 1):
                    d = run.call(f"{r['stock_id']} {r['enter_date']}#{r['serial']}", lambda s, r=r: fetch_detail(r, s))
                    if d is not None:
                        _append(det_path, [d], DETAIL_COLS)
                    if k % 25 == 0 or k == len(todo):
                        print(f"[說明 {k}/{len(todo)}]", flush=True)
        except KeyboardInterrupt:
            print("\n手動中斷；已存的不會遺失，重跑同一指令會從斷點繼續。")
    print(f"總請求 {run.n} 次")


def build(raw_dir, stocks, start, end, cal):
    """清單 + 說明 → 公告表（含類型、可交易日）與事件表。"""
    lst = _read(raw_dir / "mops_list.csv", LIST_COLS)
    lst = lst[lst["stock_id"].isin(stocks) & (lst["announce_date"] >= start) & (lst["announce_date"] <= end + "-31")]
    lst = lst.assign(_k=lst["subject"].str.replace(r"\s+", "", regex=True)) \
        .drop_duplicates(["stock_id", "announce_date", "announce_time", "_k"]).drop(columns="_k")
    det = _read(raw_dir / "mops_detail.csv", DETAIL_COLS).drop_duplicates(["stock_id", "enter_date", "serial"], keep="last")
    ann = lst.merge(det, on=["stock_id", "enter_date", "serial"], how="left")
    for c in ("description", "clause", "fact_date"):
        ann[c] = ann[c].fillna("")
    ann["mops_type"] = ann["subject"].map(classify)
    ts = pd.to_datetime(ann["announce_date"] + " " + ann["announce_time"].replace("", "23:59:59"), errors="coerce")
    pub = ts.dt.tz_localize("Asia/Taipei")                                      # MOPS 是台北時間
    ann["tradable_date"] = TT.tradable_date(pub, pd.Series(False, index=ann.index), cal).dt.strftime("%Y-%m-%d")
    ann = ann.sort_values(["stock_id", "announce_date", "announce_time"], ignore_index=True)

    ok = ann[ann["tradable_date"].notna() & (ann["tradable_date"] != "NaT")]
    rows = []
    for (sid, typ, td), g in ok.groupby(["stock_id", "mops_type", "tradable_date"], sort=True):
        rows.append({"event_id": f"{sid}_mops_{typ}_{td}", "stock_id": sid, "event_type": f"mops_{typ}",
                     "tradable_date": td, "e_one": 1.0, "n_announcements": len(g),
                     "headline": g["subject"].iloc[0][:120], "announce_times": "|".join(g["announce_date"] + " " + g["announce_time"]),
                     "clauses": "|".join(sorted(set(g["clause"]) - {""})), "event_source": "mops"})
    ev = pd.DataFrame(rows, columns=["event_id", "stock_id", "event_type", "tradable_date", "e_one", "n_announcements",
                                     "headline", "announce_times", "clauses", "event_source"])
    return ann, ev


def main():
    ap = argparse.ArgumentParser(description="MOPS 重大訊息 → 規則分類 → 事件")
    ap.add_argument("--stocks", nargs="+", default=["2330"])
    ap.add_argument("--stocks-file")
    ap.add_argument("--start", default="2023-01", help="YYYY-MM（清單以整年抓，輸出再依月份篩）")
    ap.add_argument("--end", default=datetime.now(TW).strftime("%Y-%m"))
    ap.add_argument("--detail", default="selected", choices=["selected", "all", "none"],
                    help="要不要抓「說明」：selected = 只抓預先登記要測的類型（省請求）")
    ap.add_argument("--no-fetch", action="store_true", help="不連網，只用已抓的資料重算分類與事件")
    ap.add_argument("--days", nargs=2, metavar=("START", "END"),
                    help="每日模式：用全市場當日重大訊息（t05st02）逐日補 START～END（YYYY-MM-DD），一天一次請求")
    ap.add_argument("--state-out", help="--days 成功時把最後一天寫進這個檔（daily_run 用來決定下次從哪天查）")
    ap.add_argument("--raw-dir", default="data/raw")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--extend-to", default="2026-12-31")
    ap.add_argument("--announcements-out", default="data/processed/mops_announcements.csv")
    ap.add_argument("--events-out", default="data/processed/mops_events.csv")
    ap.add_argument("--sleep", type=float, default=3.0, help="每次請求至少間隔秒數（另加 0–1 秒隨機）")
    ap.add_argument("--net-wait", type=int, default=60)
    ap.add_argument("--net-long-wait", type=int, default=300)
    args = ap.parse_args()

    stocks = args.stocks
    if args.stocks_file:
        from universe import load_stock_list
        stocks = load_stock_list(args.stocks_file)
    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    if args.no_fetch:
        print("--no-fetch：不連網")
    elif args.days:
        ok_days = fetch_days(args, stocks, raw_dir)
        if args.state_out and ok_days and ok_days[-1] == args.days[1]:
            Path(args.state_out).write_text(args.days[1])
        if not ok_days:
            raise SystemExit("當日重大訊息全部查詢失敗")
    else:
        fetch_all(args, stocks, raw_dir)

    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)
    ann, ev = build(raw_dir, stocks, args.start, args.end, cal)
    for path, df in ((args.announcements_out, ann), (args.events_out, ev)):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"公告 {len(ann)} 則（有說明 {int((ann['description'] != '').sum())}）→ 事件 {len(ev)}；已儲存 {args.announcements_out}、{args.events_out}")
    if len(ann):
        print("類型：", ann["mops_type"].value_counts().to_dict())


if __name__ == "__main__":
    main()
