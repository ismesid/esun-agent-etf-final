"""
回歸基準 (離線首日模式, 用 data_live/raw 已錄製的官方資料): 事件層與引擎 overlay 加入後, 不開事件層時委託必須與改版前逐字相同。
基準來自 runs/registry.jsonl: 10/19 (rv1 修正前即固定)、10/20 一行指令、10/21 演練。
"""
import os, sys
import pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import daily as D, feeds as F

BASE = {"2026-10-19": "6ddb5d7843d06e09df9057cd47dbf2141f92874b867c69e2b8d1421155a87fe3",
        "2026-10-20": "9d87d0ae3135b2eed57a4447ae5417febfa9a4efe095e0872ea741d27a8b5b34",
        "2026-10-21": "5526a527eeae973c5d14f9c55d4427f464fda914339add375f5ef06d019c7d41"}


def _asof(t):
    TD = D.trading_days()
    import pandas as pd
    return str(TD[TD < pd.Timestamp(t)][-1].date())


@pytest.mark.parametrize("trade_date", sorted(BASE))
def test_first_day_orders_unchanged(trade_date, tmp_path):
    if not os.path.exists(os.path.join(F.RAW, "twse_quotes", _asof(trade_date) + ".raw")):
        pytest.skip(f"live cache missing for {_asof(trade_date)}")
    r = D.run(trade_date, first_day=True, offline=True, out_root=str(tmp_path / "runs"))
    assert r["status"] in ("OK", "DEGRADED"), r.get("notes")
    assert r["orders_sha256"] == BASE[trade_date]
