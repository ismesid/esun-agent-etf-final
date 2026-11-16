"""
MarketData: 全期行情 (只有 snapshot.build_asof_snapshot 與 settle 可以讀)。
decide() 不得匯入或接收本類別 (tests/test_engine.py::test_decide_module_isolation 以 AST 檢查)。
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np, pandas as pd


@dataclass
class MarketData:
    dates: pd.DatetimeIndex
    codes: list
    close: np.ndarray          # 未調整收盤 (停牌 NaN)
    vwap: np.ndarray           # 成交均價 = 成交值/成交量 (停牌 NaN)
    halt: np.ndarray           # bool, 當日停牌/無成交
    mcap: np.ndarray           # 市值 (百萬)
    eligible: np.ndarray       # bool, 當日可選 (只用 d 日資訊: 時點池、上市滿 120 日、d 未停牌)
    next_ref: np.ndarray       # d 收盤後公布之 d+1 參考價
    next_up: np.ndarray        # d+1 漲停價
    next_dn: np.ndarray        # d+1 跌停價
    ca_cash: np.ndarray        # 在 t 日 (除息日) 每股現金股利 (已分類); 0 = 無
    ca_ratio: np.ndarray       # 在 t 日股數調整倍數 (股票股利/減資等, 已分類或依敏感度設定); 1 = 無
    ca_unclassified: np.ndarray  # bool, 事件無法分類 (敏感度用)
    in_official150: np.ndarray = field(default=None)  # bool 列向量 (部署限制/診斷, 非訓練特徵)

    def __post_init__(self):
        # 前向填補收盤 (每列只依賴 ≤ 該列; 因果) — 供 snapshot 取 d 的「最近有效收盤」
        self.close_ff = pd.DataFrame(self.close).ffill().to_numpy()
        self.close_stale = ~np.isfinite(self.close)

    @property
    def T(self):
        return len(self.dates)

    def idx(self, d):
        return int(np.searchsorted(self.dates.values, np.datetime64(pd.Timestamp(d)), side="left"))


def tick_size(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def limit_prices_from_ref(ref, pct=0.10):
    """參考價 → 漲/跌停價 (fallback; 正常情況直接用 TEJ 次日漲跌停價)。漲停向下取 tick、跌停向上取 tick"""
    ref = np.asarray(ref, float)
    up_raw, dn_raw = ref * (1 + pct), ref * (1 - pct)
    tu, td = tick_size(up_raw), tick_size(dn_raw)
    up = np.floor(up_raw / tu + 1e-9) * tu
    dn = np.ceil(dn_raw / td - 1e-9) * td
    return up, dn
