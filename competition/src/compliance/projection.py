"""
合法性投影 (RM-52): 給定目標權重 (占 NAV) 與 ETF 快照, 聯合檢查 檔數 20–30、單股上限 (2330 25% / 其他 10%; 內部目標 23.5%/9%)、
現金 [0, 25%)、AS ≥ 內部緩衝 (預設 0.20; 官方 0.15) — 對「所有」ETF 與指定算法 (預設三算法取最嚴)。
修正規則 (事前、可重現):
  重複: 找 AS 最低的 (ETF, 算法); 在我方前 K 大中, 取與該 ETF 重疊權重 min(wp, wb) 最大的股票 j (2330 除外, 除非只剩它),
        把 j 的權重減少 step (不低於 min_w), 移到「不在任何 ETF 前 K 大、分數最高、未達內部上限、可交易」的股票 (已持有者優先, 其次新增至 30 檔內)
        重新計算所有 ETF; 直到全部 ≥ 緩衝或達最大迭代
  不可行 → 回傳 feasible=False 與原因 (不放寬官方規則)
"""
from __future__ import annotations
import numpy as np
from .active_share import active_share, METHODS


def project(w: dict, benches: dict, scores: dict, eligible: set, *, k=15, buffer=0.20, methods=METHODS,
            cap_2330=0.235, cap_other=0.09, min_w=0.01, n_max=30, step=0.005, max_iter=400):
    w = {c: x for c, x in w.items() if x > 0}
    cap = lambda c: cap_2330 if c == "2330" else cap_other
    def worst():
        best = (np.inf, None, None)
        for e, b in benches.items():
            for m in methods:
                a = active_share(w, b, m, k)
                if np.isfinite(a) and a < best[0]: best = (a, e, m)
        return best
    log = []
    a0 = worst()
    it = 0
    while it < max_iter:
        a, e, m = worst()
        if a >= buffer: return dict(feasible=True, weights=w, min_as=a, binding=(e, m), iterations=it, initial_min_as=a0[0], log=log)
        b = benches[e]
        top_p = sorted(w, key=lambda c: (-w[c], c))[:k]
        top_b = set(sorted(b, key=lambda c: (-b[c], c))[:k])
        ov = sorted([c for c in top_p if c in top_b and w[c] > min_w + 1e-12], key=lambda c: (-min(w[c], b[c]), c))
        ov = [c for c in ov if c != "2330"] or ov
        if not ov:
            return dict(feasible=False, weights=w, min_as=a, binding=(e, m), iterations=it, initial_min_as=a0[0], reason="no_reducible_overlap", log=log)
        j = ov[0]
        all_top = set().union(*[set(sorted(bb, key=lambda c: (-bb[c], c))[:k]) for bb in benches.values()])
        cand = [c for c in eligible if c not in all_top and w.get(c, 0) < cap(c) - 1e-12 and (c in w or len(w) < n_max)]
        if not cand:
            return dict(feasible=False, weights=w, min_as=a, binding=(e, m), iterations=it, initial_min_as=a0[0], reason="no_receiver", log=log)
        r = max(cand, key=lambda c: (c in w, scores.get(c, -np.inf), c))
        d = min(step, w[j] - min_w, cap(r) - w.get(r, 0.0))
        if d <= 1e-12:
            return dict(feasible=False, weights=w, min_as=a, binding=(e, m), iterations=it, initial_min_as=a0[0], reason="step_exhausted", log=log)
        w[j] -= d; w[r] = w.get(r, 0.0) + d; log.append((j, r, d, e, m, a)); it += 1
    a, e, m = worst()
    return dict(feasible=a >= buffer, weights=w, min_as=a, binding=(e, m), iterations=it, initial_min_as=a0[0], reason="max_iter", log=log)
