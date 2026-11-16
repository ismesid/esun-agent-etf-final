"""
DataPack v4.3 (官方資料包) ↔ 引擎帳本狀態 (Phase 6.2)。規格: evidence/official_1018/DataPack_規格書_v4.3.md
 - to_state: 每日從官方結算狀態開始 (不自行推算持股); prev_settlement 缺 → DataPackBlocked
 - consistency: nav_tradable = cash + Σ shares × close_price (close_price null → 0); 差超過 1% → DataPackBlocked
 - synthesize: 回放用, 由引擎結算結果產生同格式 DataPack (標 synthetic=True, 只供演練)
"""
from __future__ import annotations
import json, hashlib
import numpy as np, pandas as pd
from ..engine.decide import LedgerState

NAV_GAP_BLOCK = 0.01            # nav_tradable 與 現金+持股×收盤 相差超過此比例 → BLOCKED_DATAPACK


class DataPackBlocked(RuntimeError):
    pass


class DataPackInvalid(ValueError):
    pass


def load(path):
    b = open(path, "rb").read()
    dp = json.loads(b.decode("utf-8-sig"))                  # 從平台下載後經編輯器另存可能帶 BOM; 雜湊仍算原始位元組
    return dp, "sha256:" + hashlib.sha256(b).hexdigest()


def validate(dp, team_id=None, trade_date=None):
    if dp.get("doc_type") != "DataPack": raise DataPackInvalid("doc_type != DataPack")
    for k in ("team_id", "trade_date", "as_of_date", "missing", "prev_day_orders", "account", "holdings", "compliance"):
        if k not in dp: raise DataPackInvalid(f"missing field {k}")
    if team_id and dp["team_id"] != team_id: raise DataPackInvalid(f"team_id {dp['team_id']} != {team_id}")
    if trade_date and dp["trade_date"] != trade_date: raise DataPackInvalid(f"trade_date {dp['trade_date']} != {trade_date} (資料包已指向其他交易日)")
    if "prev_settlement" in (dp.get("missing") or []) or dp.get("account") is None:
        raise DataPackBlocked("前一交易日結算尚未產生 (missing prev_settlement); 請於結算後重新下載, 不得自行建倉")
    if dp["holdings"] is None: raise DataPackBlocked("holdings is null")
    acc = dp["account"]; hold = dp["holdings"]
    calc = acc["cash"] + sum((h["shares"] or 0) * (h["close_price"] or 0.0) for h in hold)
    issues = []
    if abs(calc - acc["nav_tradable"]) > NAV_GAP_BLOCK * acc["nav_tradable"]:     # 持股清單可能不完整: 照常下單會把漏列的股票再買一次 (10/24 稽核)
        raise DataPackBlocked(f"nav_tradable {acc['nav_tradable']:.2f} 與 現金+Σ持股×收盤 {calc:.2f} 差超過 {NAV_GAP_BLOCK:.0%}: 資料包持股可能不完整, 請重新下載")
    if abs(calc - acc["nav_tradable"]) > max(1.0, 1e-9 * acc["nav_tradable"]):
        issues.append(f"nav_tradable {acc['nav_tradable']:.2f} != cash+Σshares×close {calc:.2f}")
    if acc.get("holdings_count") is not None and acc["holdings_count"] != sum(1 for h in hold if (h["shares"] or 0) > 0):
        issues.append("holdings_count != count(shares>0)")
    if any((h["shares"] or 0) % 1 for h in hold): issues.append("non-integer shares")
    if any(h.get("close_price") is None and (h["shares"] or 0) > 0 for h in hold):
        issues.append("holding without close_price (系統以 0 計入 nav_tradable)")
    return issues


def to_state(dp):
    acc = dp["account"]
    st = LedgerState(shares={h["code"]: float(h["shares"]) for h in dp["holdings"] if (h["shares"] or 0) > 0},
                     cash=float(acc["cash"]), warns=int(dp["compliance"].get("violations", 0)),
                     pot_dividend=float(acc.get("receivable_cash") or 0.0),
                     receivable_shares={h["code"]: float(h["receivable_shares"]) for h in dp["holdings"] if (h.get("receivable_shares") or 0) > 0},
                     nav_tradable=float(acc["nav_tradable"]))
    st.disqualified = st.warns >= 3
    return st


def synthesize(state: LedgerState, team_id, trade_date, as_of_date, close: dict, outcome="executed", excluded=(), generated_at=None, schema="3.0"):
    """回放用: 由引擎狀態產生 DataPack (synthetic)"""
    hold = []
    for c in sorted(set(state.shares) | set(state.receivable_shares)):
        q = float(state.shares.get(c, 0)); rq = float(state.receivable_shares.get(c, 0))
        px = close.get(c); px = None if px is None or not np.isfinite(px) else float(px)
        hold.append(dict(code=c, shares=int(round(q)), receivable_shares=int(round(rq)), close_price=px, tradable_weight=None))
    nav = state.cash + sum(h["shares"] * (h["close_price"] or 0.0) for h in hold)
    for h in hold:
        h["tradable_weight"] = round(h["shares"] * h["close_price"] / nav, 6) if h["close_price"] and h["shares"] else None
    recv_val = sum(h["receivable_shares"] * (h["close_price"] or 0.0) for h in hold)
    return {"schema_version": schema, "doc_type": "DataPack", "team_id": team_id, "trade_date": trade_date, "as_of_date": as_of_date,
            "generated_at": generated_at or f"{as_of_date or trade_date}T18:58:00+08:00", "missing": [],
            "prev_day_orders": {"outcome": outcome, "void_reasons": [], "excluded_codes": list(excluded)},
            "account": {"cash": round(state.cash, 2), "cash_ratio_tradable": round(state.cash / nav, 6), "nav_tradable": round(nav, 2),
                        "aum": round(nav + state.pot_dividend + recv_val, 2), "receivable_cash": round(state.pot_dividend, 2),
                        "holdings_count": sum(1 for h in hold if h["shares"] > 0)},
            "holdings": hold, "compliance": {"violations": state.warns, "notices": 0, "incidents": []}, "_synthetic": True}
