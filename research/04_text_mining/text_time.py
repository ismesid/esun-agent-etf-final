# -*- coding: utf-8 -*-
"""時間對齊：把新聞發布時間對到「第一個能用它下單的交易日 T」。

競賽規則：T 日決策須在 T 日 08:55 前繳交，成交價為 T 日成交均價。
所以新聞若在 T 日 AGENT_RUN_TIME（預設 08:30）之前發布，才可用於 T 日；
之後發布的只能用於下一個交易日。舊版用 published 的日期當 source_date，
盤中新聞會被算進當天，等於偷看了當天的資訊（前視偏誤）。
"""
from datetime import time as dtime

import numpy as np
import pandas as pd

import text_config as C

TZ = "Asia/Taipei"


def _run_time():
    h, m = C.AGENT_RUN_TIME.split(":")
    return dtime(int(h), int(m))


def parse_published(values):
    """回傳 (台北時間 Timestamp Series, 是否只有日期精度 Series)。無法解析者為 NaT。"""
    raw = pd.Series(values).astype(str).str.strip()
    out = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns, Asia/Taipei]")
    date_only = pd.Series(False, index=raw.index)
    for i, s in raw.items():
        ts = pd.to_datetime(s, errors="coerce")
        if pd.isna(ts):
            continue
        has_time = bool(pd.Series([s]).str.contains(r"\d{1,2}:\d{2}").iloc[0])
        # 「只有日期」要用原始時間判斷（UTC 00:00 換成台北是 08:00，換完就看不出來了）
        raw_midnight = ts.hour == 0 and ts.minute == 0 and ts.second == 0
        if ts.tzinfo is None:
            ts = ts.tz_localize(C.SOURCE_TZ)
        ts = ts.tz_convert(TZ)
        if not has_time or (C.MIDNIGHT_MEANS_DATE_ONLY and raw_midnight):
            date_only.at[i] = True
            # 只有日期：以「來源日期」的台北時間 23:59 計，保守地延到隔一個交易日才可用
            ts = pd.Timestamp(str(pd.to_datetime(s).date()) + " 23:59").tz_localize(TZ)
        out.at[i] = ts
    return out, date_only


def build_calendar(price_dates=None, extend_to=None):
    """交易日曆：價格檔裡出現過的日期 + （價格檔之後）平日扣除 HOLIDAYS。"""
    days = set()
    last = None
    if price_dates is not None and len(price_dates):
        d = pd.to_datetime(pd.Series(price_dates)).dt.normalize()
        days |= set(d)
        last = d.max()
    if extend_to is not None:
        start = (last + pd.Timedelta(days=1)) if last is not None else pd.Timestamp("2020-01-01")
        hol = set(pd.to_datetime(C.HOLIDAYS))
        for day in pd.bdate_range(start, pd.Timestamp(extend_to)):
            if day not in hol:
                days.add(day)
    cal = pd.DatetimeIndex(sorted(days))
    if cal.empty:
        raise ValueError("交易日曆是空的：請提供價格檔或 extend_to")
    return cal


def tradable_date(published, date_only, calendar):
    """第一個 T，使得新聞在 T 日 AGENT_RUN_TIME 之前已可得。超出日曆者為 NaT。
    早於日曆開始（價格檔第一天）者也是 NaT：那之前哪天是交易日不知道，不能硬塞到日曆第一天。"""
    rt = _run_time()
    res = []
    for ts, d_only in zip(published, date_only):
        if pd.isna(ts):
            res.append(pd.NaT)
            continue
        day = pd.Timestamp(ts.date())
        if d_only or ts.time() >= rt:
            day = day + pd.Timedelta(days=1)
        pos = calendar.searchsorted(day)
        res.append(calendar[pos] if 0 < pos < len(calendar) or (pos == 0 and day == calendar[0]) else pd.NaT)
    return pd.Series(pd.to_datetime(res), index=getattr(published, "index", None))


def td_index(dates, calendar):
    """交易日序號（用於算「事件已過幾個交易日」）。非交易日回傳 -1。"""
    d = pd.to_datetime(pd.Series(dates)).dt.normalize()
    pos = calendar.searchsorted(d)
    ok = (pos < len(calendar)) & (calendar[np.minimum(pos, len(calendar) - 1)] == d.values)
    return np.where(ok, pos, -1)


if __name__ == "__main__":
    cal = build_calendar(extend_to="2026-11-30")
    print("SOURCE_TZ =", C.SOURCE_TZ)
    tests = ["2026-10-14 07:59:00", "2026-10-14 08:31:00", "2026-10-14 13:30:00",
             "2026-10-16 20:00:00", "2026-10-14 00:00:00", "2026-10-08 22:00:00",
             "2026-10-23 18:00:00"]
    pub, d_only = parse_published(tests)
    for s, t, flag in zip(tests, tradable_date(pub, d_only, cal), d_only):
        print(f"{s} -> 可用於 {t.date()} 的決策{'（只有日期，保守處理）' if flag else ''}")
