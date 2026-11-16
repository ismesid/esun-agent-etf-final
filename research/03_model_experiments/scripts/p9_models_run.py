"""
P9 S5: 新模型正式產出 (計畫 §4、§5)。6 折 × {LGB_SCORE, LGB_SEL, EN_SCORE, EN_SEL} + LGB_SCORE_noCS + ENS。
輸出 outputs/p9/: scores_models.pkl, model_folds.csv (不含任何測試窗 IC), tuning.csv (只含驗證 IC), importance.csv
畫面與 log 不印任何測試窗統計量 (A13)。
"""
import os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.research import p9_models as MD
from src.research.p9_funnel import FOLDS
from src.engine.data import load_market

PC.verify_plan(); t0 = time.time()
md, _ = load_market("pit", "cash")
feats = PC.feature_list("model235"); nocs = PC.feature_list("nocs219")
D = MD.load_data(md, feats); X = MD.ranked_features(D); Y = MD.ranked_label(D["y5"], D["el"])
ic = pd.read_pickle(os.path.join(PC.ROOT, PC.V3_REL, "funnel_cache.pkl"))["IC"][("pit", 5)]
dates = D["dates"]; T, N = D["el"].shape
print(f"data ready {time.time() - t0:.0f}s", flush=True)


def check_fold(fold):
    """T1–T4 每折斷言 (計畫 §8.3); 失敗即中止"""
    nm, cutoff, a, b = fold
    assert D["features"] == feats and len(feats) == 235 and not set(PC.TRUNC_DIFF) & set(feats)
    tr = MD.fold_days(dates, cutoff); sub, val = MD.split_days(tr)
    test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
    cut = (pd.Timestamp(cutoff) + pd.Timedelta(hours=23, minutes=59)).value
    lab = ~np.isnan(D["y5"][tr]) & D["el"][tr]
    assert D["avail5"][tr][lab].max() <= cut, "未成熟標籤進入訓練"
    assert dates[tr[0]] >= MD.START and dates[test[0]] > pd.Timestamp(cutoff) and not set(tr) & set(test)
    assert set(val) <= set(tr) and set(sub) <= set(tr) and val[0] - sub[-1] >= MD.PURGE
    assert np.array_equal(~np.isnan(X[:, :, 0]), D["el"])


S = {k: np.full((T, N), np.nan) for k in ["LGB_SCORE", "LGB_SEL", "EN_SCORE", "EN_SEL", "LGB_SCORE_noCS"]}
recs, tun, imp = [], [], []
nidx = [feats.index(f) for f in nocs]
for nm, cutoff, a, b, role in FOLDS:
    fold = (nm, cutoff, a, b); check_fold(fold); t1 = time.time()
    out = MD.run_fold(X, Y, D, fold, ic)
    test = (dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b))
    for k, v in out["scores"].items(): S[k][test] = v[test]
    o2 = MD.run_fold(X, Y, D, fold, ic, which=("lgb",), feature_idx=nidx)
    S["LGB_SCORE_noCS"][test] = o2["scores"]["LGB_SCORE"][test]
    rec = {**out["record"], "role": role, **{f"noCS_{k}": v for k, v in o2["record"].items() if k.startswith("lgb_")}}
    recs.append(rec); tun += out["tuning"] + [dict(t, model="lgb_noCS") for t in o2["tuning"]]
    for m, d in out["importance"].items():
        imp += [dict(fold=nm, model=m, factor=f, value=v) for f, v in d.items()]
    imp += [dict(fold=nm, model="lgb_noCS", factor=f, value=v) for f, v in o2["importance"]["lgb"].items()]
    print(f"[{nm}] done {time.time() - t1:.0f}s (total {time.time() - t0:.0f}s)", flush=True)

# ENS: F4 與 LGB_SCORE 的當日百分位平均 (一方缺 → 另一方; 皆缺 → NaN)
F4 = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]["F4"]
pct = lambda A: pd.DataFrame(np.where(md.eligible, A, np.nan)).rank(axis=1, pct=True).to_numpy()
p1, p2 = pct(F4), pct(S["LGB_SCORE"])
with np.errstate(invalid="ignore"):
    S["ENS"] = np.where(np.isnan(p1) & np.isnan(p2), np.nan, np.nanmean(np.stack([p1, p2]), axis=0))
S["ENS"][~np.isfinite(S["LGB_SCORE"]).any(axis=1)] = np.nan             # 只在模型有分數的日期 (測試窗) 內

pd.to_pickle(dict(scores=S, dates=dates, codes=D["codes"], plan_sha256=PC.verify_plan()), os.path.join(PC.OUT, "scores_models.pkl"))
pd.DataFrame(recs).to_csv(os.path.join(PC.OUT, "model_folds.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(tun).to_csv(os.path.join(PC.OUT, "tuning.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(imp).to_csv(os.path.join(PC.OUT, "importance.csv"), index=False, encoding="utf-8-sig")
PC.trial_log("S5", "DONE")
print(f"S5 done {time.time() - t0:.0f}s", flush=True)
