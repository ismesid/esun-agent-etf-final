"""
對帳與提交紀錄 (Phase 6.6)。
expected_settlement: 以凍結委託 + 當日官方成交均價/收盤/除權息, 用共用引擎 settle 試算結算後狀態
reconcile: 試算 vs 隔日 DataPack (官方結算) → 股數、現金、作廢/排除代號差異; 不一致 → MISMATCH (下一次決策仍以 DataPack 為準)
submissions: 人工上傳送出後記錄 (每日 ≤25 次; 不確定是否送出成功時禁止盲目重送)
"""
from __future__ import annotations
import datetime as dt, json, os
import numpy as np, pandas as pd
from ..engine.market import MarketData
from ..engine.settle import settle
from ..engine.decide import FrozenOrders, LedgerState
from . import factors as FX, feeds as F


def market_two_days(asof, trade_date, codes, offline=True):
    a, _, _, _ = FX.live_day(asof, offline=offline)
    t, ex, _, _ = FX.live_day(trade_date, offline=offline)
    rows = []
    for df in (a, t):
        rows.append({k: df[k].reindex(codes).to_numpy(float) for k in ("close", "vwap", "volume", "mcap_m", "next_ref", "next_up", "next_dn")})
    ca_cash = np.zeros((2, len(codes))); ca_ratio = np.ones((2, len(codes)))
    if len(ex):
        e = ex[ex.ex_date == pd.Timestamp(trade_date)].drop_duplicates("code").set_index("code")
        for k, c in enumerate(codes):
            if c in e.index:
                ca_cash[1, k] = e.at[c, "cash"] if np.isfinite(e.at[c, "cash"]) else 0.0
                sr = e.at[c, "stock_ratio"]; ca_ratio[1, k] = 1 + (sr if np.isfinite(sr) else 0.0)
    st = lambda k: np.vstack([r[k] for r in rows])
    halt = ~(st("volume") > 0)
    md = MarketData(dates=pd.DatetimeIndex([asof, trade_date]), codes=list(codes), close=st("close"), vwap=st("vwap"), halt=halt,
                    mcap=st("mcap_m"), eligible=~halt, next_ref=st("next_ref"), next_up=st("next_up"), next_dn=st("next_dn"),
                    ca_cash=ca_cash, ca_ratio=ca_ratio, ca_unclassified=np.zeros((2, len(codes)), bool))
    md.member = np.ones((2, len(codes)), bool)
    return md


def expected_settlement(state: LedgerState, frozen: dict, asof, trade_date, offline=True, official150=None):
    codes = sorted(set(official150 or []) | set(state.shares) | {o["ticker"] for o in frozen["orders"]})
    md = market_two_days(asof, trade_date, codes, offline=offline)
    fo = FrozenOrders(frozen["asof"], frozen["trade_date"], frozen["orders"], {}, {}, sha256=frozen.get("sha256", ""))
    mask = np.array([c in set(official150) for c in codes]) if official150 else None
    new, rec = settle(state, fo, md, 1, fill_policy="no_vwap_no_fill", dividend_mode="official", universe_mask=mask)
    return new, rec


def reconcile(expected: LedgerState, rec: dict, dp_next: dict, cash_tol=None):
    out = dict(status="MATCH", diffs=[])
    acc = dp_next.get("account")
    if acc is None:
        return dict(status="PENDING", diffs=["next DataPack has no settlement yet"])
    off = {h["code"]: h["shares"] for h in dp_next["holdings"] if h["shares"]}
    exp = {c: int(round(q)) for c, q in expected.shares.items() if q > 0}
    for c in sorted(set(off) | set(exp)):
        if off.get(c, 0) != exp.get(c, 0):
            out["diffs"].append(f"shares {c}: expected {exp.get(c, 0)} official {off.get(c, 0)}")
    n_orders = rec.get("n_orders", 0) or 0
    tol = cash_tol if cash_tol is not None else max(1.0, 2.0 * n_orders)      # 費用取整未確認 (Q5): 每筆容忍 2 元
    if abs(expected.cash - acc["cash"]) > tol:
        out["diffs"].append(f"cash: expected {expected.cash:,.2f} official {acc['cash']:,.2f} (tol {tol})")
    pdo = dp_next.get("prev_day_orders", {})
    if pdo.get("outcome") == "voided" and rec.get("valid", True):
        out["diffs"].append(f"official voided {pdo.get('void_reasons')} but engine expected valid")
    if pdo.get("outcome") == "executed" and rec.get("valid") is False:
        out["diffs"].append(f"engine expected invalid ({rec.get('reasons')}) but official executed")
    if set(pdo.get("excluded_codes") or []) and not rec.get("unfilled"):
        out["diffs"].append(f"official excluded {pdo['excluded_codes']} but engine filled all")
    if out["diffs"]: out["status"] = "MISMATCH"
    return out


SUB = lambda root: os.path.join(root, "submissions.jsonl")


def record_submission(root, trade_date, decision_id, file_sha256, submitted_at, platform_status="sent"):
    os.makedirs(root, exist_ok=True)
    n = sum(1 for r in read_submissions(root) if r["trade_date"] == trade_date)
    if n >= 25: raise RuntimeError("每日送出上限 25 次已達")
    rec = dict(trade_date=trade_date, decision_id=decision_id, file_sha256=file_sha256, submitted_at=submitted_at,
               platform_status=platform_status, seq=n + 1, logged_at=dt.datetime.now(F.TZ).isoformat())
    open(SUB(root), "a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_jsonl(p):
    """逐行讀 jsonl → (rows, 無法解析的行號); 空行、BOM 略過, 寫到一半的行不讓整個 run 崩潰 (10/24 稽核 B3)"""
    rows, bad = [], []
    if os.path.exists(p):
        for k, l in enumerate(open(p, encoding="utf-8"), 1):
            l = l.strip().lstrip("﻿")
            if not l: continue
            try: rows.append(json.loads(l))
            except json.JSONDecodeError: bad.append(k)
    return rows, bad


def read_submissions(root):
    """有效的送出紀錄: 平台查證沒收到 (not_received) 的不算"""
    return [r for r in read_jsonl(SUB(root))[0] if r.get("platform_status") != "not_received"]


def resolve_unknown(root, trade_date, received, at=None):
    """這天最後一筆送出是 unknown (按了送出但沒等到收件確認) → 依平台查詢結果就地改成 confirmed / not_received (10/25 紙上演練 A1)。
    留 resolved_from/resolved_at; not_received 之後不算送出 (不擋重送、不進持久限制)"""
    rows, _ = read_jsonl(SUB(root))
    idx = [k for k, r in enumerate(rows) if r["trade_date"] == trade_date]
    if not idx or rows[idx[-1]]["platform_status"] != "unknown": raise ValueError(f"{trade_date} 最後一筆送出紀錄不是 unknown, 不需處理")
    r = rows[idx[-1]]
    r.update(platform_status="confirmed" if received else "not_received", resolved_from="unknown", resolved_at=at or dt.datetime.now(F.TZ).isoformat())
    with open(SUB(root) + ".tmp", "w", encoding="utf-8") as f: f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    os.replace(SUB(root) + ".tmp", SUB(root))
    return r


def resubmit_allowed(root, trade_date, new_decision_id):
    """未確認前一次是否成功 (platform_status=unknown) → 不得盲目重送; 同一決策重送無必要"""
    subs = [r for r in read_submissions(root) if r["trade_date"] == trade_date]
    if not subs: return True, "first submission"
    last = subs[-1]
    if last["platform_status"] == "unknown": return False, "上一次送出狀態未確認: 先到平台『繳交狀態』查詢再決定"
    if last["decision_id"] == new_decision_id: return False, "同一決策已送出"
    if len(subs) >= 25: return False, "已達 25 次"
    return True, "新決策 (截止前最後一次送出為準)"
