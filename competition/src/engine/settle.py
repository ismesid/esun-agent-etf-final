"""
settle(state, frozen, md, i1, ...) -> (new_state, record)
只有這一層讀 d+1 (=i1) 的成交均價、收盤、公司行動。順序:
 1. 公司行動 (開盤前, 對有效持股, 只處理一次): 現金股利 → official: 累積 pot (期末加回) / research_total_return: 入現金;
    股數倍數 (配股/減資) → 股數 × ratio (產生零股)
 2. 成交 (fill_policy):
    official_full_fill : 有 VWAP → VWAP; 無 VWAP → 以「最近收盤」成交並記 fill_assumed (規則未定, 標記)
    no_vwap_no_fill    : 無 VWAP → 不成交
    先賣後買; 不允許超賣 (賣量 > 持有整張 → 視為 D-Plan 拒收 → 當日未繳交 → 警告)
 3. 驗證 (REG 六(十四) + 註3): 現金<0 或 ≥25% NAV、檔數∉[20,30]、加碼造成超限、價格超限第 6 日、非 150 檔
    無效 → 回到「公司行動後、交易前」狀態, 費用回沖, 警告 +1 (一日一次); 第 3 次 → disqualified
 4. 估值: d+1 收盤; 無收盤 → 最近收盤 (stale 計數, 不填 0)
"""
from __future__ import annotations
import numpy as np
from .decide import LedgerState, LOT


def settle(state: LedgerState, fo, md, i1, *, fill_policy="no_vwap_no_fill", dividend_mode="official", missing_close="auto",
           universe_mask=None, cap_2330=0.25, cap_other=0.10, buy_cost=0.001425, sell_cost=0.004425,
           n_min=20, n_max=30, cash_max=0.25, grace=5, submitted=True, diagnostic_after_dq=False):
    codes = md.codes; cidx = {c: k for k, c in enumerate(codes)}
    s0 = state.copy(); rec = {"date": str(md.dates[i1].date()), "orders_sha256": fo.sha256 if fo else None}
    if s0.disqualified and not diagnostic_after_dq:          # 官方: 取消資格後不再有有效績效
        rec.update(status="DISQUALIFIED", valid=False, reasons="disqualified", warns=s0.warns, disqualified=True); return s0, rec
    # ---- 1. 公司行動
    ca_cash = ca_pos = 0.0; ca_events = []
    for c, q in list(s0.shares.items()):
        j = cidx[c]
        if md.ca_cash[i1, j] > 0:
            amt = q * md.ca_cash[i1, j]
            if dividend_mode == "official": s0.pot_dividend += amt
            else: s0.cash += amt
            ca_cash += amt; ca_events.append((c, "cash", md.ca_cash[i1, j]))
        r = md.ca_ratio[i1, j]
        if r != 1.0:
            if r > 1 and dividend_mode == "official":       # 配股 → 應收配股 (DataPack §2.5: 賽期內不可賣、不計檔數與權重)
                s0.receivable_shares[c] = s0.receivable_shares.get(c, 0) + q * (r - 1)
            else:                                           # 研究總報酬模式, 或減資 (r<1; 官方處理未定 → 直接調股數, 標記)
                s0.shares[c] = q * r
            ca_pos += 1; ca_events.append((c, "ratio", r))
    rec.update(ca_cash=ca_cash, ca_ratio_events=ca_pos, ca_unclassified=int(sum(md.ca_unclassified[i1, cidx[c]] for c in s0.shares)))
    pre = s0.copy()                                     # 無效日回到此狀態
    # ---- 2. 成交
    t = s0.copy(); cost = traded = 0.0; bought = set(); reasons = []; assumed = 0; unfilled = 0
    if not submitted: reasons.append("no_submission")
    orders = fo.orders if fo else []
    for o in sorted(orders, key=lambda o: (o["side"] != "SELL", o["ticker"])):
        c, q = o["ticker"], o["shares"]; j = cidx[c]
        if q % LOT != 0: reasons.append("odd_lot_order"); continue
        if o["side"] == "SELL" and q > np.floor(t.shares.get(c, 0) / LOT) * LOT + 1e-9:
            reasons.append("oversell_rejected"); continue
        v = md.vwap[i1, j]
        if not (np.isfinite(v) and v > 0):
            if fill_policy == "no_vwap_no_fill": unfilled += 1; continue
            v = md.close_ff[i1, j]; assumed += 1
        amt = q * v; traded += amt
        if o["side"] == "SELL":
            t.cash += amt * (1 - sell_cost); cost += amt * sell_cost
            t.shares[c] -= q
            if t.shares[c] <= 1e-9: t.shares.pop(c)
        else:
            t.cash -= amt * (1 + buy_cost); cost += amt * buy_cost
            t.shares[c] = t.shares.get(c, 0) + q; bought.add(c)
    if "oversell_rejected" in reasons or "odd_lot_order" in reasons:      # GUIDE C13: 整份 D-Plan 拒收
        t = pre.copy(); cost = traded = 0.0; bought = set(); reasons.append("no_submission")
    # ---- 3. 驗證  (DataPack §2.5: 查無收盤價的持股在 nav_tradable 以 0 計; research 模式用最近收盤)
    zero_missing = (missing_close == "zero") or (missing_close == "auto" and dividend_mode == "official")
    def price(c):
        v = md.close[i1, cidx[c]]
        return v if np.isfinite(v) else (0.0 if zero_missing else md.close_ff[i1, cidx[c]])
    px = {c: price(c) for c in t.shares}
    stale = sum(1 for c in t.shares if not np.isfinite(md.close[i1, cidx[c]]))
    val = {c: q * px[c] for c, q in t.shares.items()}; nav = t.cash + sum(val.values())
    w = {c: v / nav for c, v in val.items()}
    cap = lambda c: cap_2330 if c == "2330" else cap_other
    over = [c for c, x in w.items() if x > cap(c) + 1e-12]
    nh = sum(1 for q in t.shares.values() if q > 0)
    if t.cash < 0: reasons.append("neg_cash")
    if t.cash / nav >= cash_max: reasons.append("cash_ge25")
    if not (n_min <= nh <= n_max): reasons.append(f"n_holdings={nh}")
    if [c for c in over if c in bought]: reasons.append("cap_by_buy")
    day = s0.day_no + 1
    if [c for c in over if c not in bought and s0.over_since.get(c, day) <= day - grace]: reasons.append("cap_px_day6")
    if universe_mask is not None and any(not universe_mask[cidx[c]] for c in t.shares): reasons.append("outside_universe")
    valid = not reasons
    if valid:
        new = t
    else:
        new = pre.copy(); new.warns += 1; cost = traded = 0.0
        if new.warns >= 3 and not new.disqualified: new.disqualified = True; new.dq_date = rec["date"]
    new.day_no = day
    # 超限計時 (以當日有效持股估值)
    pxn = {c: price(c) for c in new.shares}
    vn = {c: q * pxn[c] for c, q in new.shares.items()}; navn = new.cash + sum(vn.values())
    for c, v in vn.items():
        if v / navn > cap(c) + 1e-12: new.over_since.setdefault(c, day)
        else: new.over_since.pop(c, None)
    for c in list(new.over_since):
        if c not in vn: new.over_since.pop(c)
    rec.update(valid=valid, reasons=";".join(reasons), warns=new.warns, disqualified=new.disqualified,
               nav=navn, nav_plus_pot=navn + new.pot_dividend + sum(q * md.close_ff[i1, cidx[c]] for c, q in new.receivable_shares.items()),
               receivable_shares_value=sum(q * md.close_ff[i1, cidx[c]] for c, q in new.receivable_shares.items()), cash_ratio=new.cash / navn, n=sum(1 for q in new.shares.values() if q > 0),
               odd_lot_positions=sum(1 for q in new.shares.values() if q % LOT), turnover=traded / navn, cost=cost / navn,
               fill_assumed=assumed, unfilled=unfilled, stale_valuations=stale, max_w_other=max([v / navn for c, v in vn.items() if c != "2330"], default=0),
               w2330=vn.get("2330", 0) / navn, n_orders=len(orders))
    return new, rec
