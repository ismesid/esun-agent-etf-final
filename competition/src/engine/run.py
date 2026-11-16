"""
simulate(md, scores, start, end, cfg, ...): 每日 snapshot → decide → settle。
  start = 第一個決策日 d (資料截止), 結算 d+1 … end。
  stop_on_dq=True: 取消資格後停止 (官方可完賽績效); False: 診斷續跑, 之後列標 post_dq=True, 不可混入統計。
回傳 (DataFrame 每日紀錄, list FrozenOrders)
"""
from __future__ import annotations
import numpy as np, pandas as pd
from .decide import decide, LedgerState, EngineConfig
from .snapshot import build_asof_snapshot
from .settle import settle


def simulate(md, scores, start, end, cfg: EngineConfig, *, fill_policy="no_vwap_no_fill", dividend_mode="official",
             start_cash=1_000_000_000.0, stop_on_dq=True, keep_orders=False, state=None, keep_weights=False):
    days = np.where((md.dates >= pd.Timestamp(start)) & (md.dates <= pd.Timestamp(end)))[0]
    st = state or LedgerState(cash=float(start_cash))
    rows, fos = [], []
    for i in days[:-1]:
        i1 = i + 1
        snap = build_asof_snapshot(md, i, scores, trade_date=str(md.dates[i1].date()))
        fo = decide(snap, st, cfg)
        was_dq = st.disqualified
        st, rec = settle(st, fo, md, i1, fill_policy=fill_policy, dividend_mode=dividend_mode,
                         universe_mask=md.member[i1] if getattr(md, "member", None) is not None else None,
                         cap_2330=cfg.cap_2330, cap_other=cfg.cap_other, buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost,
                         n_min=cfg.n_min, n_max=cfg.n_max, diagnostic_after_dq=not stop_on_dq)
        rec.update(post_dq=was_dq, budget_scale=fo.evidence.get("budget_scale"), budget_feasible=fo.evidence.get("budget_feasible"),
                   posture=fo.evidence.get("posture"), est_cash_ratio=fo.evidence.get("est_cash_ratio"),
                   n_if_new_buys_fail=fo.evidence.get("n_after_if_new_buys_fail"), fallback=fo.evidence.get("fallback", ""),
                   score_missing=fo.evidence.get("score_missing_in_pool"))
        if keep_weights:                                    # 收盤後有效持股權重 (分母 = nav_tradable)
            px = {c: (md.close[i1, md.codes.index(c)] if np.isfinite(md.close[i1, md.codes.index(c)]) else 0.0) for c in st.shares}
            nv = st.cash + sum(q * px[c] for c, q in st.shares.items())
            rec["weights"] = {c: q * px[c] / nv for c, q in st.shares.items() if q > 0}
        rows.append(rec)
        if keep_orders: fos.append(fo)
        if st.disqualified and stop_on_dq and not was_dq:
            break
    out = pd.DataFrame(rows).set_index("date"); out.index = pd.to_datetime(out.index)
    base = out.nav_plus_pot if dividend_mode == "official" else out.nav
    out["ret"] = base.pct_change().fillna(base.iloc[0] / start_cash - 1)
    return out, fos, st
