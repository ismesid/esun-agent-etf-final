"""
交易所注意／處置股 (方案 A, 2026-10-21): 只寫進 D-Plan 的事實與反方證據, 不進 decide、不改委託 (委託雜湊與沒有清單時相同)。
定義沿用 TZZ/風險旗標檢驗/預登記_F4_風險旗標.md §3 (該檢定未執行; 這裡只揭露, 不做績效判斷):
  注意 = 公告日落在決策資料日 d 往前 NOTICE_DAYS 個交易日內 (d−4 ～ d, 含 d)
  處置 = 處置期間涵蓋交易日 T, 或公告日 = d
來源: 證交所 notice/punish、櫃買 attention/disposal (feeds; key = d)。任一來源缺 → FeedMissing/FeedError 往上拋, 呼叫端整份不揭露
(不把「沒抓到」寫成「沒有」)。
"""
from __future__ import annotations
import pandas as pd
from . import feeds as F

SOURCES = ("twse_notice", "twse_disposal", "tpex_notice", "tpex_disposal")
NOTICE_DAYS = 5


def exchange_flags(asof, trade_date, td, codes, *, offline=False):
    """回傳 (flags, provs, latest_notice)。flags = {代號: [公告 dict(kind, market, name, date, n_cum, info, disp_start, disp_end); 日期為字串]},
    只含 codes 內被標記的股票; latest_notice = 全市場注意公告 ≤ d 的最新公告日 (早於 d → 可能抓得太早, d 日清單還沒公布)"""
    d, t = pd.Timestamp(asof), pd.Timestamp(trade_date)
    got = [F.get(s, str(d.date()), offline=offline) for s in SOURCES]
    frames = [g[0] for g in got if len(g[0])]
    E = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=F.FLAG_COLS)
    E = E[E.announce_date <= d]
    notice = E.kind == "notice"
    latest = str(E.loc[notice, "announce_date"].max().date()) if notice.any() else None
    td = pd.DatetimeIndex(td)
    win0 = td[td <= d][-NOTICE_DAYS]
    hit = (notice & (E.announce_date >= win0)) | (~notice & (((E.disp_start <= t) & (E.disp_end >= t)) | (E.announce_date == d)))
    s = lambda x: "" if pd.isna(x) else str(pd.Timestamp(x).date())
    flags = {}
    for r in E[hit & E.code.isin(set(codes))].sort_values(["code", "announce_date"]).to_dict("records"):
        flags.setdefault(r["code"], []).append(dict(kind=r["kind"], market=r["market"], name=r["name"], date=s(r["announce_date"]), n_cum=r["n_cum"],
                                                    info=r["info"], disp_start=s(r["disp_start"]), disp_end=s(r["disp_end"])))
    return flags, [g[1] for g in got], latest
