"""Selection-leak demo: pick factors by IC on full sample vs. pre-validation sample.

Daily rank IC of each factor is simulated directly (not stocks): marginal sd 0.08,
5-day overlapping labels -> MA(5) autocorrelation. 260 factors, 7 years (1750 days).
Walk-forward validation covers the last 500 days; training >= first 1250 days.
"""
import numpy as np

rng = np.random.default_rng(0)
T, K_ALL, K_PICK = 1750, 260, 25
TRAIN_END = 1250          # days 0..1249 = initial 5y; 1250..1749 = validation years
SD, H = 0.08, 5
REPS = 1000


def sim(n_true, true_ic):
    out = {"leaky": [], "clean": [], "all": [], "leaky_true": [], "clean_true": []}
    for _ in range(REPS):
        e = rng.standard_normal((K_ALL, T + H - 1))
        ic = np.stack([np.convolve(r, np.ones(H), "valid") for r in e]) / np.sqrt(H) * SD
        mu = np.zeros(K_ALL)
        mu[:n_true] = true_ic
        ic += mu[:, None]

        def pick(sl):
            m = ic[:, sl].mean(axis=1)
            idx = np.argsort(-np.abs(m))[:K_PICK]
            return idx, np.sign(m[idx])

        val = ic[:, TRAIN_END:].mean(axis=1)
        for name, sl in (("leaky", slice(0, T)), ("clean", slice(0, TRAIN_END))):
            idx, sg = pick(sl)
            out[name].append((val[idx] * sg).mean())
            out[name + "_true"].append((idx < n_true).sum()) if n_true else None
        out["all"].append(val.mean())
    return {k: (np.mean(v) if v else None) for k, v in out.items()}


for n_true, true_ic, label in ((0, 0.0, "全部是純雜訊因子"), (20, 0.015, "20 個真因子(IC=0.015)＋240 個雜訊")):
    r = sim(n_true, true_ic)
    print(label)
    print(f"  驗證期平均 IC  全部260個: {r['all']:+.4f}")
    print(f"  驗證期平均 IC  挑出25個, 用全樣本挑(洩漏): {r['leaky']:+.4f}")
    print(f"  驗證期平均 IC  挑出25個, 只用驗證前資料挑: {r['clean']:+.4f}")
    if n_true:
        print(f"  挑出25個裡真因子數  洩漏版 {r['leaky_true']:.1f}  乾淨版 {r['clean_true']:.1f}")
