"""
Active Share (辦法六(十三); 1005 更新: 前 15 大、<15% 連續 2 交易日)。權重口徑未定 → 三算法並列 (RM-51):
  A  "raw_topk_union"   : 我方前 K 大 (占 nav_tradable) vs ETF 前 K 大個股 (占基金淨值), 聯集上 1/2 Σ|wp − wb|
  B  "renorm_topk"      : 兩邊前 K 大各自正規化為 100% 後計算 (= 1 − Σ min)
  C  "raw_full"         : 我方全部持股 vs ETF 全部揭露個股 (占淨值), 聯集上 1/2 Σ|wp − wb| (參考口徑)
ETF 前 K 大只計「個股」(排除期貨/現金, is_stock=True); 外國股票保留 (與我方無交集)。
同權重第 K 名: 依代號排序取前 K (穩定)。
"""
from __future__ import annotations
import numpy as np, pandas as pd

METHODS = ("A_raw_topk_union", "B_renorm_topk", "C_raw_full")


def topk(w: dict, k: int) -> dict:
    items = sorted(((c, x) for c, x in w.items() if x > 0), key=lambda t: (-t[1], t[0]))
    return dict(items[:k])


def active_share(port: dict, bench: dict, method: str, k: int = 15) -> float:
    if method == "A_raw_topk_union":
        p, b = topk(port, k), topk(bench, k)
    elif method == "B_renorm_topk":
        p, b = topk(port, k), topk(bench, k)
        sp, sb = sum(p.values()), sum(b.values())
        if sp <= 0 or sb <= 0: return float("nan")
        p = {c: x / sp for c, x in p.items()}; b = {c: x / sb for c, x in b.items()}
    elif method == "C_raw_full":
        p, b = dict(port), dict(bench)
    else:
        raise ValueError(method)
    u = set(p) | set(b)
    return 0.5 * sum(abs(p.get(c, 0.0) - b.get(c, 0.0)) for c in u)


def benchmarks_from_snapshot(snap: pd.DataFrame, asof, max_age_days=7, min_weight_sum=0.5, max_weight_sum=1.2):
    """snapshot → {etf: {code: weight}} 只含個股; 回傳 (dict, 品質表)。過期/未來/權重異常 → 排除並記錄"""
    out, q = {}, []
    asof = pd.Timestamp(asof)
    for etf, g in snap.groupby("etf"):
        d = pd.Timestamp(g.content_as_of.iloc[0]) if pd.notna(g.content_as_of.iloc[0]) else pd.NaT
        s = g.weight.sum(); ok, why = True, ""
        if pd.isna(d): ok, why = False, "no_date"
        elif d > asof: ok, why = False, "future"
        elif (asof - d).days > max_age_days: ok, why = False, "stale"
        elif not (min_weight_sum <= s <= max_weight_sum): ok, why = False, f"weight_sum={s:.3f}"
        if ok:
            st = g[g.is_stock.astype(str) == "True"]
            out[etf] = dict(zip(st.code.astype(str), st.weight.astype(float)))
        q.append(dict(etf=etf, content_as_of=d, weight_sum=s, used=ok, reason=why))
    return out, pd.DataFrame(q)


def as_table(port: dict, benches: dict, k=15):
    rows = [dict(etf=e, **{m: active_share(port, b, m, k) for m in METHODS}) for e, b in benches.items()]
    return pd.DataFrame(rows)


def consecutive_breach(series_min: pd.Series, thr=0.15, days=2):
    """每日最小 AS 序列 → 連續 < thr 的天數; 回傳 (最大連續天數, 是否觸發)"""
    run = mx = 0
    for v in series_min:
        run = run + 1 if (np.isfinite(v) and v < thr) else 0; mx = max(mx, run)
    return mx, mx >= days
