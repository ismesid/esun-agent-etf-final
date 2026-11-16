"""Same IC simulation, but selection = Bonferroni-style cutoff (|t| > 3.7, ~ 0.05/260 two-sided)
instead of 'top 25', to mimic Holm in funnel step 3b. t uses long-run variance = H * var (MA(H) overlap)."""
import numpy as np

rng = np.random.default_rng(1)
T, K_ALL = 1750, 260
TRAIN_END, SD, H, REPS, CUT = 1250, 0.08, 5, 1000, 3.7


def tstat(x):
    n = x.shape[1]
    return x.mean(axis=1) / (x.std(axis=1, ddof=1) * np.sqrt(H) / np.sqrt(n))


def run(n_true, true_ic):
    res = {k: {"n": [], "true": [], "val": []} for k in ("leaky", "clean")}
    for _ in range(REPS):
        e = rng.standard_normal((K_ALL, T + H - 1))
        ic = np.stack([np.convolve(r, np.ones(H), "valid") for r in e]) / np.sqrt(H) * SD
        ic[:n_true] += true_ic
        val = ic[:, TRAIN_END:].mean(axis=1)
        for name, sl in (("leaky", slice(0, T)), ("clean", slice(0, TRAIN_END))):
            t = tstat(ic[:, sl])
            idx = np.where(np.abs(t) > CUT)[0]
            res[name]["n"].append(len(idx))
            res[name]["true"].append((idx < n_true).sum())
            if len(idx):
                res[name]["val"].append((val[idx] * np.sign(t[idx])).mean())
    return res


for n_true, ic0, label in ((0, 0.0, "全雜訊"), (20, 0.015, "20 真因子 IC=0.015 + 240 雜訊"), (20, 0.025, "20 真因子 IC=0.025 + 240 雜訊")):
    r = run(n_true, ic0)
    print(label)
    for name, tag in (("leaky", "全樣本檢定(洩漏)"), ("clean", "只用驗證前資料檢定")):
        d = r[name]
        print(f"  {tag}: 平均通過 {np.mean(d['n']):.1f} 個(其中真因子 {np.mean(d['true']):.1f})，"
              f"有通過時驗證期平均IC {np.mean(d['val']) if d['val'] else float('nan'):+.4f}")
