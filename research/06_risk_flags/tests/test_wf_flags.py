"""wf_flags 的純函式：旗標矩陣的日期對齊、委託過濾的底線（不碰真實報酬）。"""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from wf_flags import build_block, filter_orders

D = pd.bdate_range("2024-01-01", periods=12)          # 01-01(一) … 01-16(二)
CODES = ["1101", "2330", "3008"]


def _ev(**k):
    base = dict(market="twse", kind="notice", code="2330", name="", announce_date="", disp_start="", disp_end="", n_cum="1", info="")
    return pd.DataFrame([base | k])


def test_notice_flags_the_announce_day_and_the_next_four_decisions():
    B = build_block(_ev(announce_date="2024-01-03"), D, CODES)
    assert np.where(B[:, 1])[0].tolist() == [2, 3, 4, 5, 6]      # 決策日 01-03 … 01-09 (d-4 ~ d 涵蓋 01-03)
    assert not B[:, [0, 2]].any()


def test_disposal_flags_decisions_whose_trade_day_is_in_the_period_and_the_announce_day():
    B = build_block(_ev(kind="disposal", announce_date="2024-01-04", disp_start="2024-01-05", disp_end="2024-01-11"), D, CODES)
    # 交易日 T = 01-05、08、09、10、11 (索引 4 … 8) → 決策日 d = 01-04 … 01-10 (索引 3 … 7); 公告日 01-04 = 索引 3
    assert np.where(B[:, 1])[0].tolist() == [3, 4, 5, 6, 7]


def test_non_stock_codes_and_unknown_codes_are_ignored():
    ev = pd.concat([_ev(code="035741", announce_date="2024-01-03"), _ev(code="9999", announce_date="2024-01-03")])
    assert not build_block(ev, D, CODES).any()


CFG = SimpleNamespace(n_min=20, buy_cost=0.001425, sell_cost=0.004425)


def _orders(n_new, flagged_weights, new_shares=4500, flag_shares=1000):
    """收盤價都是 100、淨值 1,000 萬: 每筆新建倉 4,500 股 = 45 萬; 被標記的每筆 10 萬"""
    o = [dict(ticker=f"N{k:02d}", side="BUY", shares=new_shares, target_weight=0.045, action="BUY") for k in range(n_new)]
    o += [dict(ticker=f"F{k:02d}", side="BUY", shares=flag_shares, target_weight=w, action="BUY") for k, w in enumerate(flagged_weights)]
    return o


def test_flagged_buys_are_dropped_and_others_kept():
    o = _orders(20, [0.03, 0.05]) + [dict(ticker="S00", side="SELL", shares=1000, target_weight=0.0, action="SELL_ALL")]
    close = {x["ticker"]: 100.0 for x in o}
    keep, drop = filter_orders(o, {"S00": 1000}, close, 1e7, 1e7, {"F00", "F01", "S00"}, CFG)
    assert [x["ticker"] for x in drop] == ["F00", "F01"] and any(x["ticker"] == "S00" for x in keep)   # 賣出照常


def test_holdings_floor_puts_back_the_largest_flagged_buy():
    o = _orders(19, [0.03, 0.05])                       # 刪光會只剩 19 檔 → 補回目標權重最大的 F01
    close = {x["ticker"]: 100.0 for x in o}
    keep, drop = filter_orders(o, {}, close, 1e7, 1e7, {"F00", "F01"}, CFG)
    assert [x["ticker"] for x in drop] == ["F00"] and "F01" in [x["ticker"] for x in keep]


def test_cash_ceiling_puts_back_buys():
    o = _orders(20, [0.40], new_shares=2500, flag_shares=40_000)   # 新建倉共 500 萬; 被標記的 400 萬, 刪掉 → 現金 50% ≥ 25%
    close = {x["ticker"]: 100.0 for x in o}
    keep, drop = filter_orders(o, {}, close, 1e7, 1e7, {"F00"}, CFG)
    assert drop == [] and len(keep) == 21
