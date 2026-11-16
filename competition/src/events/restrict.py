"""
事件層持久限制 (擋「事件賣掉, 隔天被 F4 買回」)。股數全由本模組依規則計算; AI 只提供代號與動作類別。
  種類  NO_ADD (第一層 A): 不得新增/加碼, 持有中不因此被賣
        CAP    (第二層 REDUCE): 持股上限 = 設定日整張持股 − floor(整張持股 × reduce_max_fraction) (賣出最多一半, 取整張); 超過就賣, 不得加碼
        EXIT   (第二層 EXIT_REVIEW): 目標 0, 不得被選入; 在每日額度內分天賣完
  不存可變狀態: 每次 run 寫 event_overlay/restrictions_delta.json (當天新增/解除; 含原始事實快照)。
  生效中限制 = 正式期間 (cfg.start 起) 每個過去交易日「最後一次送件紀錄的 run」的 delta 依序累加, 去掉到期者。
  該日沒有送件紀錄 → 用該日最新一次 run, 並回傳註記。shadow 與非 enabled 的 delta 不累加。
  到期: 設定日算第 1 個交易日, 第 cfg.days 個交易日後失效。
  今日股數: 最終股數 = max(min(純 F4 委託後股數, 限制目標), min(純 F4 委託後股數, 整張持股) − 今日額度內可多賣的整張數);
           事件增量賣出 (相對純 F4) 以次日漲停價估值, 每日合計 ≤ nav × daily_event_sell_cap_nav, 舊限制先用。
"""
from __future__ import annotations
import json, math, os
import pandas as pd
from ..engine.decide import Overlay, LOT

KINDS = ("NO_ADD", "CAP", "EXIT")


def expiry(set_on, TD, days):
    """設定日起第 days 個交易日 (含設定日)"""
    tds = [str(d.date()) for d in TD]
    k = next(i for i, d in enumerate(tds) if d >= set_on)
    return tds[min(k + days - 1, len(tds) - 1)]


def fold(deltas, trade_date, TD, cfg):
    """deltas: [(交易日, delta)] (交易日遞增, 皆 < trade_date) → trade_date 當天仍生效的限制 (依代號排序)"""
    act = {}
    for d, x in deltas:
        if d >= trade_date or d < cfg["start"] or x.get("mode") != "enabled": continue
        for t in x.get("lifted", []): act.pop(t, None)
        for r in x.get("new", []):
            if r.get("persist", True): act[r["ticker"]] = r
    return [r for _, r in sorted(act.items()) if r["expires_on"] >= trade_date]


def load_deltas(out_root, trade_date, cfg):
    """讀 runs 根目錄的 registry.jsonl + submissions.jsonl → ([(交易日, delta)], 註記)"""
    from ..live import reconcile as RC
    from ..live.daily import RV, trading_days
    runs, bad_r = RC.read_jsonl(os.path.join(out_root, "registry.jsonl"))
    subs, bad_s = RC.read_jsonl(RC.SUB(out_root))
    nr = {s["trade_date"] for s in subs if s.get("platform_status") == "not_received"}
    subs = [s for s in subs if s.get("platform_status") != "not_received"]              # 平台查證沒收到 → 不算送出
    nothing = nr - {s["trade_date"] for s in subs}                                     # 這天平台確認一份都沒收到 (≠ 忘了 -Record)
    open_days = {str(d.date()) for d in trading_days()}
    days = sorted({r["trade_date"] for r in runs if r.get("run_dir") and cfg["start"] <= r["trade_date"] < trade_date})
    out, notes = [], [f"{f} 第 {b} 行無法解析, 已略過 (檔案可能寫到一半)" for f, b in (("registry.jsonl", bad_r), ("submissions.jsonl", bad_s)) if b]
    notes += [f"{d} 為臨時休市日: 當日送件已作廢, 限制不計" for d in days if d not in open_days]
    notes += [f"{d} 平台確認沒有收到送件: 限制不計" for d in days if d in nothing]
    days = [d for d in days if d in open_days and d not in nothing]
    for d in days:
        sub = [s for s in subs if s["trade_date"] == d]
        did = sub[-1]["decision_id"] if sub else None
        cands = [r for r in runs if r["trade_date"] == d and r.get("run_dir") and r.get("status") in ("OK", "DEGRADED")]   # BLOCKED 不可送件
        if not cands: continue
        pick = next((r for r in reversed(cands) if r["decision_id"] == did), None) if did else None
        if pick is None:
            pick = cands[-1]
            notes.append(f"{d} 沒有送件紀錄 (-Record): 限制改用該日最新一次 run {pick['decision_id']}")
        p = os.path.join(RV, pick["run_dir"], "event_overlay", "restrictions_delta.json")
        if os.path.exists(p): out.append((d, json.load(open(p, encoding="utf-8"))))
    return out, notes


def plan_day(restrictions, *, held, base_after, up, nav, cfg):
    """restrictions: 生效中 + 今日新核准 (每檔至多一筆) → (Overlay, plan {代號: 明細})。
    held: 現有持股; base_after: 純 F4 委託後股數; up: 次日漲停價"""
    no_add, exclude, force, plan = set(), set(), [], {}
    room = cfg["daily_event_sell_cap_nav"] * nav
    for r in sorted(restrictions, key=lambda r: (r["set_on"], r["ticker"])):   # 舊限制先用額度
        c, kind = r["ticker"], r["kind"]
        if kind == "EXIT": exclude.add(c)
        else: no_add.add(c)
        whole = math.floor(held.get(c, 0) / LOT) * LOT
        if kind == "NO_ADD" or whole == 0: continue
        b = min(int(base_after.get(c, 0)), whole)                    # 純 F4 會賣到的位置 (不含買進)
        target = 0 if kind == "EXIT" else int(r["target_shares"])
        desired = min(b, target)
        px = float(up.get(c, float("nan")))
        extra = math.floor(room / px / LOT) * LOT if px > 0 else 0
        final = max(desired, b - extra)
        room -= (b - final) * px if px > 0 else 0
        force.append((c, final))
        plan[c] = dict(kind=kind, held=whole, base_after=b, target=target, final=final, event_sell=b - final, partial=final > target)
    return Overlay(no_add=frozenset(no_add), exclude=frozenset(exclude), force_shares=tuple(sorted(force))), plan


def new_restriction(item, kind, *, trade_date, TD, cfg, held, facts):
    """核准的 A/B → 限制 (目標股數由程式算)。item: dict(ticker, card_id, event_id)"""
    c = item["ticker"]; whole = math.floor(held.get(c, 0) / LOT) * LOT
    target = None if kind == "NO_ADD" else (0 if kind == "EXIT" else whole - math.floor(whole * cfg["reduce_max_fraction"] / LOT) * LOT)
    return dict(ticker=c, kind=kind, set_on=trade_date, expires_on=expiry(trade_date, TD, cfg["days"]), event_id=item.get("event_id"),
                card_id=item.get("card_id"), origin="A" if kind == "NO_ADD" else "B", target_shares=target, facts=facts, persist=True)


def facts_snapshot(card, pack):
    """限制的原始事實快照 (只存程式欄位與已逐字驗證的引文; 不存 AI 的解讀文字)"""
    docs = {d["source_id"]: d for x in pack["companies"] for d in x["documents"]}
    out = []
    for f in card.get("facts", []):
        d = docs.get(f.get("source_id"))
        if d: out.append(dict(source_id=d["source_id"], source_type=d["source_type"], publisher=d["publisher"], url=d["url"],
                              published_at=d.get("published_at"), first_seen_at=d["first_seen_at"], title=d.get("title", "")[:200], quote=f["quote"][:200]))
    return out
