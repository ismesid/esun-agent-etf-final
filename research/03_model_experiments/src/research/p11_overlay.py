"""
P11 (計畫 v3 r2): LightGBM 短期訊號作為 F4 的交易時機疊加。
以字串插樁載入正式引擎 decide.py (不修改原檔): 在 want 決定之後、tradable/build 之前插入一行, 依 CTX["defer"] 移除被延後的項目。
simulate 為 src/engine/run.simulate 的複本, 外加: 每日訊號列唯讀副本、延後計數、以引擎 evidence 為護欄的逐筆延後迴圈 (§1.2–1.3)。
"""
from __future__ import annotations
import os, sys, types
import numpy as np, pandas as pd
from src.engine import decide as _D
from src.engine.snapshot import build_asof_snapshot
from src.engine.settle import settle

_SRC = os.path.join(os.path.dirname(_D.__file__), "decide.py")
_ANCHOR = "    tradable = lambda j: (not snap.halt[j]) and snap.bounds_from[j] < 2 and np.isfinite(close[j]) and not snap.close_stale[j]\n"
_INSERT = "    want = _p11_hook(snap, state, cfg, want, cw, tw, trig)\n"
N_MIN_G, N_MAX_G, CASH_G = 21, 28, 0.10
CTX = {"defer": set(), "last": None}


def _hook(snap, state, cfg, want, cw, tw, trig):
    CTX["last"] = dict(want=dict(want), cw=dict(cw), tw_none=tw is None, trig=trig)
    d = CTX["defer"]
    return {j: t for j, t in want.items() if j not in d} if d else want


def _load():
    src = open(_SRC, encoding="utf-8").read()
    assert src.count(_ANCHOR) == 1
    patched = src.replace(_ANCHOR, _INSERT + _ANCHOR)
    mod = types.ModuleType("p11_decide"); mod._p11_hook = _hook
    sys.modules["p11_decide"] = mod
    exec(compile(patched, _SRC + " (p11)", "exec"), mod.__dict__)
    return mod.__dict__, src, patched


NS, ORIG_SRC, PATCHED_SRC = _load()


def r1c_source_ok():
    """R1c: 插樁後原始碼 = 原檔 + 一行"""
    return PATCHED_SRC == ORIG_SRC.replace(_ANCHOR, _INSERT + _ANCHOR) and len(PATCHED_SRC) - len(ORIG_SRC) == len(_INSERT)


def _pct(row, mask):
    v = np.where(mask & np.isfinite(row), row, np.nan)
    return pd.Series(v).rank(pct=True, method="average").to_numpy()


def _guard_ok(fo, base):
    """延後不得比 F4 基準更差 (§1.2 第 7 步)"""
    ev, b = fo.evidence, base.evidence
    return (ev["n_after_if_new_buys_fail"] >= min(N_MIN_G, b["n_after_if_new_buys_fail"])
            and ev["n_after_if_exits_fail"] <= max(N_MAX_G, b["n_after_if_exits_fail"])
            and ev["est_cash_ratio"] <= max(CASH_G, b["est_cash_ratio"]))


def decide_day(snap, st, cfg, sig_row, counters, q, D):
    """回傳 (FrozenOrders, 當日延後的 keys, 當日方向 {code: dir}, 紀錄)"""
    dec = NS["decide"]
    CTX["defer"] = set(); fo0 = dec(snap, st, cfg); info = CTX["last"]
    ev0 = fo0.evidence
    rec = dict(n_want=len(info["want"]), deferred=0, forced=0, revoked=0, compliance=0, first_or_fallback=False, defer_notional=0.0,
               base_out_of_band=bool(ev0.get("n_after_if_new_buys_fail", 99) < N_MIN_G or ev0.get("n_after_if_exits_fail", 0) > N_MAX_G))
    held = {c for c, x in st.shares.items() if x > 0}
    codes = snap.codes; close = snap.close; want, cw, trig = info["want"], info["cw"], info["trig"]
    dirs = {}
    for j, t0 in want.items():
        c0 = cw.get(j, 0.0)
        if t0 != c0: dirs[codes[j]] = "buy" if t0 > c0 else "sell"
    if q <= 0 or not held or info["tw_none"]:
        rec["first_or_fallback"] = bool(not held or info["tw_none"]); return fo0, set(), dirs, rec
    pct = _pct(sig_row, snap.eligible & np.isfinite(sig_row))
    base_tk = {o["ticker"] for o in fo0.orders}; nav0 = ev0["nav_prev"]
    tradable = lambda j: (not snap.halt[j]) and snap.bounds_from[j] < 2 and np.isfinite(close[j]) and not snap.close_stale[j]
    sells, buys = [], []
    for j, t0 in want.items():
        c0 = cw.get(j, 0.0)
        if c0 > trig(j) or not snap.eligible[j]:
            rec["compliance"] += 1; continue
        if not tradable(j) or t0 == c0 or not np.isfinite(pct[j]) or codes[j] not in base_tk: continue
        d = "buy" if t0 > c0 else "sell"; s = pct[j]
        if (d == "buy" and s < q) or (d == "sell" and s > 1 - q):
            if counters.get((codes[j], d), 0) >= D:
                rec["forced"] += 1; continue
            (buys if d == "buy" else sells).append((s, codes[j], j, abs(t0 - c0)))
    order = sorted(sells, key=lambda x: (-x[0], x[1])) + sorted(buys, key=lambda x: (x[0], x[1]))
    if not order:
        return fo0, set(), dirs, rec
    cur, fo = set(), fo0; keys = set()
    for s, code, j, dw in order:
        CTX["defer"] = cur | {j}; f2 = dec(snap, st, cfg)
        if _guard_ok(f2, fo0):
            cur.add(j); fo = f2; keys.add((code, dirs[code])); rec["deferred"] += 1; rec["defer_notional"] += dw * nav0
        else:
            rec["revoked"] += 1
    CTX["defer"] = set()
    assert not ({c for c, _ in keys} & {o["ticker"] for o in fo.orders}), "R1d: 被延後的代號出現在委託中"
    return fo, keys, dirs, rec


def simulate(md, scores, sig, start, end, cfg, *, q=0.3, D=5, fill_policy="no_vwap_no_fill", dividend_mode="official",
             start_cash=1_000_000_000.0, stop_on_dq=True, perturb=None, keep_sha=False):
    """同 run.simulate; d 日只把 sig[d] 的唯讀副本交給疊加層。perturb(i, row) 可替換列 (檢驗用)。"""
    days = np.where((md.dates >= pd.Timestamp(start)) & (md.dates <= pd.Timestamp(end)))[0]
    st = _D.LedgerState(cash=float(start_cash)); rows, logs, shas = [], [], []
    counters = {}; max_pending = 0
    for i in days[:-1]:
        i1 = i + 1
        snap = build_asof_snapshot(md, i, scores, trade_date=str(md.dates[i1].date()))
        row = np.array(sig[i] if perturb is None else perturb(i, sig[i]), dtype=float); row.setflags(write=False)
        fo, keys, dirs, lg = decide_day(snap, st, cfg, row, counters, q, D)
        was_dq = st.disqualified
        st, rec = settle(st, fo, md, i1, fill_policy=fill_policy, dividend_mode=dividend_mode,
                         universe_mask=md.member[i1] if getattr(md, "member", None) is not None else None,
                         cap_2330=cfg.cap_2330, cap_other=cfg.cap_other, buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost,
                         n_min=cfg.n_min, n_max=cfg.n_max, diagnostic_after_dq=not stop_on_dq)
        rec.update(budget_scale=fo.evidence.get("budget_scale"))
        # 計數 (§1.3)
        for code, d in dirs.items():                                       # 方向反轉 → 另一方向歸零
            counters.pop((code, "sell" if d == "buy" else "buy"), None)
        if rec.get("valid", True):
            for o in fo.orders:
                counters.pop((o["ticker"], "buy" if o["side"] == "BUY" else "sell"), None)
        for k in keys:
            counters[k] = counters.get(k, 0) + 1
            assert counters[k] <= D, ("T6", k, counters[k])
            max_pending = max(max_pending, counters[k])
        lg.update(date=str(md.dates[i1].date()), n_hold=rec.get("n"), cash_ratio=rec.get("cash_ratio"), max_pending=max_pending)
        logs.append(lg); rows.append(rec)
        if keep_sha: shas.append(fo.sha256)
        if st.disqualified and stop_on_dq and not was_dq:
            break
    out = pd.DataFrame(rows).set_index("date"); out.index = pd.to_datetime(out.index)
    base = out.nav_plus_pot if dividend_mode == "official" else out.nav
    out["ret"] = base.pct_change().fillna(base.iloc[0] / start_cash - 1)
    return out, shas, st, logs


def lag_signal(sig, lag=60):
    """安慰劑: LGB_SCORE 落後 lag 個交易日 (前 lag 日為 NaN)"""
    S = np.full_like(sig, np.nan); S[lag:] = sig[:-lag]
    return S
