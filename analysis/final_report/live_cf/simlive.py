"""純策略逐日模擬（事件層關閉）：當日已知資料 → daily.build_inputs() → make_snapshot() → decide(…, overlay) → AS 檢查 → settle()。
F4_sim＝overlay 無；P1_sim＝Overlay(no_add=blocked(d))，接在 decide() 之前。"""
from __future__ import annotations
import json, os, pickle
import numpy as np, pandas as pd
import livewire as L
import paths as PT

_INP = {}


def inputs(asof, td, tag):
    """build_inputs 只依賴日期與官方存檔（與帳本無關）→ 依 tag（資料版本）快取。"""
    k = (str(asof), str(td))
    if k not in _INP:
        f = os.path.join(PT.OUT, "cache", f"inp_{tag}_{k[0]}_{k[1]}.pkl")
        if os.path.exists(f):
            _INP[k] = pickle.load(open(f, "rb"))
        else:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            _INP[k] = L.D.build_inputs(pd.Timestamp(str(asof)), str(td), offline=True)   # 字串 → us 單位（pandas 3：由 date 建會是 s，merge_asof 不相容）
            pickle.dump(_INP[k], open(f, "wb"))
    return _INP[k]


def decide_day(asof, td, st, tag, overlay=None):
    inp = inputs(asof, td, tag)
    snap = L.D.make_snapshot(inp, pd.Timestamp(asof), str(td), state_codes=st.shares.keys())
    fo = L.decide(snap, st, L.CFG, overlay=overlay)
    close = {c: float(snap.close[k]) for k, c in enumerate(snap.codes) if np.isfinite(snap.close[k])}
    nav = st.nav_tradable or (st.cash + sum(q * close.get(c, 0) for c, q in st.shares.items()))
    asr = L.D.active_share(fo, st, close, nav, str(td))
    fo.evidence["_as_level"] = asr["level"]; fo.evidence["_as_min"] = min(asr["mins"].values()) if asr["mins"] else None
    fo.evidence["_missing"] = ";".join(inp["missing"])
    return fo, inp


def run_path(md, start_cash, tag, overlay_fn=None, log=None):
    """md 第 0 列＝第一個決策日（10/22）；從現金起跑到 md 最後一日。overlay_fn(asof) -> Overlay|None。"""
    st = L.LedgerState(cash=float(start_cash))
    extra = []

    def dec(i, s):
        asof, td = md.dates[i].date(), md.dates[i + 1].date()
        ov = overlay_fn(pd.Timestamp(asof)) if overlay_fn else None
        fo, inp = decide_day(asof, td, s, tag, ov)
        extra.append(dict(date=str(td), as_level=fo.evidence["_as_level"], as_min=fo.evidence["_as_min"], missing=fo.evidence["_missing"],
                          est_cash=fo.evidence.get("est_cash_ratio"), orders=json.dumps(fo.orders, ensure_ascii=False)))
        if log: print(td, len(fo.orders), "orders", flush=True)
        return fo
    o, st, fos = L.run_from(md, st, 0, md.T - 1, dec, nav0=start_cash)
    X = pd.DataFrame(extra).set_index("date"); X.index = pd.to_datetime(X.index)
    return o.join(X), st, fos
