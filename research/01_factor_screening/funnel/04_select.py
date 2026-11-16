"""
Step 4: 篩選 + 去重 (只用 P1+P2 = 2018-07~2024 決定, P3 = 2025~ 只拿來檢查)

兩類:
  慢速 (SLOW): 看 20 日 IC。|IR20_SEL| >= 0.12, P1 與 P2 的 IC20 同號, AC5 >= 0.75 (換手低)
  快速 (FAST): 看 5 日 IC。 |IR5_SEL| >= 0.10, P1 與 P2 的 IC5 同號
    → 快速因子單獨拿來每週換股扣成本後都虧, 只建議當模型的輔助特徵 (搭配換手限制)

去重: 候選因子兩兩算截面 Spearman 相關 (每 5 日取樣、取絕對值平均), 依 |IR| 由高到低貪婪保留, |corr| >= 0.7 者剔除
偏誤旗標: 與 SIZE 或 VOL20 的平均截面相關 >= 0.5 → 可能被「固定 2026 名單」選樣偏誤放大
"""
import numpy as np, pandas as pd

R = pd.read_csv("factor_eval_all.csv")
from common import load_factors, load_meta
F = load_factors()
P = pd.read_pickle("panel.pkl")
age = P["listed"].cumsum()
from common import eligible
elig = eligible(P, next_day=False)

samp = F["SIZE"].index[(F["SIZE"].index >= "2018-07-01") & (F["SIZE"].index <= "2024-12-31")][::5]

def ranks(nm):
    return F[nm].astype(float).where(elig).loc[samp].rank(axis=1)

def avg_corr(a, b):
    a = a.sub(a.mean(1), axis=0); b = b.sub(b.mean(1), axis=0)
    c = (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))
    return float(c.mean())

same = lambda x, y: np.sign(x) == np.sign(y)
R["slow_ok"] = (R.IR20_SEL.abs() >= 0.12) & same(R.IC20_P1, R.IC20_P2) & (R.AC5 >= 0.75)
R["fast_ok"] = (R.IR5_SEL.abs() >= 0.10) & same(R.IC5_P1, R.IC5_P2) & ~R.slow_ok
R["P3_same_sign20"] = same(R.IC20_P3, R.IC20_SEL)
R["P3_same_sign5"] = same(R.IC5_P3, R.IC5_SEL)

cache = {}
def rk(nm):
    if nm not in cache: cache[nm] = ranks(nm)
    return cache[nm]

R["corr_SIZE"] = [avg_corr(rk(n), rk("SIZE")) for n in R.factor]
R["corr_VOL20"] = [avg_corr(rk(n), rk("VOL20")) for n in R.factor]
R["bias_flag"] = (R.corr_SIZE.abs() >= 0.5) | (R.corr_VOL20.abs() >= 0.5)

def greedy(df, key, thr=0.7):
    keep, dropped = [], {}
    for nm in df.sort_values(key, key=lambda s: -s.abs()).factor:
        hit = None
        for k in keep:
            c = avg_corr(rk(nm), rk(k))
            if abs(c) >= thr:
                hit = (k, round(c, 2)); break
        if hit: dropped[nm] = hit
        else: keep.append(nm)
    return keep, dropped

slow_keep, slow_drop = greedy(R[R.slow_ok], "IR20_SEL")
fast_keep, fast_drop = greedy(R[R.fast_ok], "IR5_SEL")
# 快速因子也要跟已選慢速因子去重
fast_keep2 = [f for f in fast_keep if all(abs(avg_corr(rk(f), rk(s))) < 0.7 for s in slow_keep)]

R["selected"] = ""
R.loc[R.factor.isin(slow_keep), "selected"] = "SLOW"
R.loc[R.factor.isin(fast_keep2), "selected"] = "FAST"
R["dup_of"] = R.factor.map(lambda n: f"{slow_drop.get(n, fast_drop.get(n, ('', '')))[0]}")
R.to_csv("factor_eval_all.csv", index=False, encoding="utf-8-sig")

# 已選因子間相關矩陣
sel = slow_keep + fast_keep2
M = pd.DataFrame([[avg_corr(rk(a), rk(b)) for b in sel] for a in sel], index=sel, columns=sel)
M.round(2).to_csv("selected_corr.csv", encoding="utf-8-sig")
print("SLOW", len(slow_keep), slow_keep)
print("FAST", len(fast_keep2), fast_keep2)
print("bias-flag among selected:", R[R.selected.ne("") & R.bias_flag].factor.tolist())
