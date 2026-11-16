"""
build_asof_snapshot(md, i, scores): 只複製 ≤ i 的資料列並設為唯讀。decide() 只能拿到 Snapshot。
Snapshot 不保留 MarketData 參照 (不會經由屬性鏈觸及 i+1 之後)。
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from .market import MarketData, limit_prices_from_ref


def _ro(a):
    a = np.array(a, copy=True)
    a.flags.writeable = False
    return a


@dataclass(frozen=True)
class Snapshot:
    asof: str                 # 決策資料截止日 d (YYYY-MM-DD)
    trade_date: str           # 結算日 d+1 (由日曆給定, 不含 d+1 任何行情)
    codes: tuple
    close: np.ndarray         # d 收盤 (停牌者用最近收盤, 另有 stale 旗標)
    close_stale: np.ndarray   # bool: d 無收盤, 用舊價
    halt: np.ndarray          # d 停牌
    mcap: np.ndarray          # d 市值
    eligible: np.ndarray      # d 可選
    score: np.ndarray         # d 的分數 (NaN = 缺)
    up: np.ndarray            # d+1 漲停價 (d 收盤後已知)
    dn: np.ndarray            # d+1 跌停價
    bounds_from: np.ndarray   # 0 = TEJ 次日漲跌停, 1 = 由參考價推算, 2 = 無 (不可下單)
    i2330: int


def build_asof_snapshot(md: MarketData, i: int, scores: np.ndarray, trade_date: str) -> Snapshot:
    assert 0 <= i < md.T
    last = md.close_ff[i]                                            # 最近一個有效收盤 (≤ d; ffill 只用過去)
    stale = md.close_stale[i]
    up, dn = md.next_up[i].astype(float).copy(), md.next_dn[i].astype(float).copy()
    src = np.zeros(len(up), int)
    miss = ~(np.isfinite(up) & np.isfinite(dn))
    ref = md.next_ref[i]
    u2, d2 = limit_prices_from_ref(np.where(np.isfinite(ref), ref, last))
    up = np.where(miss, u2, up); dn = np.where(miss, d2, dn); src[miss] = 1
    src[~(np.isfinite(up) & np.isfinite(dn))] = 2
    return Snapshot(asof=str(md.dates[i].date()), trade_date=trade_date, codes=tuple(md.codes),
                    close=_ro(last), close_stale=_ro(stale), halt=_ro(md.halt[i]), mcap=_ro(md.mcap[i]),
                    eligible=_ro(md.eligible[i]), score=_ro(scores[i]), up=_ro(up), dn=_ro(dn),
                    bounds_from=_ro(src), i2330=md.codes.index("2330"))
