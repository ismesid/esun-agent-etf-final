"""
事件層每日額度帳本與事件 ID。
  額度 (data_live/events/quota/<mode>/<trade_date>.json) 跨多次執行累計, 重跑不重置:
    A_codes   第一層影響過的不同股票 (上限 layer_A.max_codes_per_trade_date)
  跨日的限制與「同一事件不重複處分」由 restrict.py 的持久限制負責 (guaisme 版的 lifecycle.json 已移除)。
"""
from __future__ import annotations
import json, os
from . import config as C

QDIR = os.path.join(C.EV_ROOT, "quota")


def _qpath(mode, trade_date, root=None):
    return os.path.join(root or QDIR, mode, f"{trade_date}.json")


def load_quota(mode, trade_date, root=None):
    p = _qpath(mode, trade_date, root)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else dict(A_codes=[], runs=[])


def save_quota(q, mode, trade_date, root=None):
    p = _qpath(mode, trade_date, root); os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(q, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def event_id(ticker, docs):
    """事件 ID = 代號 + 最早的一手文件 (沒有則最早的新聞文件) 的 source_id; 多來源/重跑同一事件得到同一 ID"""
    if not docs: return None
    key = sorted(docs, key=lambda d: (d["source_type"] != "primary_official", d.get("published_at") or "9999", d["source_id"]))[0]
    return f"{ticker}:{key['source_id']}"
