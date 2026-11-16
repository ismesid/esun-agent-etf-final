"""
P9 S8: 開封 (只有 AUDIT_trial_k ALL_PASS 才允許)、A7 過擬合訊號、§6.5 診斷。用法: python scripts/p9_unseal.py --trial k
輸出 outputs/p9/results_trial_k.json、diagnostics_trial_k.csv、a7_trial_k.csv
"""
import argparse, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.research import p9_models as MD
from src.research.p9_funnel import FOLDS
from src.engine.data import load_market

ap = argparse.ArgumentParser(); ap.add_argument("--trial", required=True, type=int); args = ap.parse_args()
PC.verify_plan()
A = json.load(open(os.path.join(PC.OUT, f"AUDIT_trial_{args.trial}.json"), encoding="utf-8"))
assert A["ALL_PASS"] is True, "S7 未全過, 不得開封"
SEAL = os.path.join(PC.OUT, "sealed", f"trial_{args.trial}")
PC.trial_log("S8", "UNSEALED", trial=args.trial)

dec = json.load(open(os.path.join(SEAL, "decisions.json"), encoding="utf-8"))
PR = pd.read_csv(os.path.join(SEAL, "pairs.csv"), encoding="utf-8-sig")
D = pd.read_csv(os.path.join(SEAL, "seasons.csv"), encoding="utf-8-sig")
summ = D.groupby(["window", "strategy"]).agg(n=("ret", "size"), mean=("ret", "mean"), median=("ret", "median"), sd=("ret", "std"),
                                             p10=("ret", lambda v: v.quantile(.1)), worst=("ret", "min"), warns=("warns", "sum"),
                                             dq=("dq", "sum"), turnover=("turnover", "mean"), cost=("cost", "mean")).reset_index()

# ---- 診斷 (§6.5): 逐年測試 IC5、前 22 檔對全池 5 日超額 (每 5 日不重疊)、分數 5 日排名自相關
md, _ = load_market("pit", "cash")
feats = PC.feature_list("model235"); Dd = MD.load_data(md, feats); dates = Dd["dates"]; y5 = Dd["y5"]; el = Dd["el"]
M = pd.read_pickle(os.path.join(PC.OUT, "scores_models.pkl"))["scores"]
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
V = {k: pd.read_pickle(os.path.join(PC.OUT, f"funnel_{k}.pkl"))["scores"] for k in ("tej", "tej_a101")}
SC = {"F4": W["F4"], "V3_WF": W["V3_WF"], "V3_TEJ": V["tej"], "V3_TEJ_A101": V["tej_a101"], **M}
rows = []
for nm, S in SC.items():
    S = np.where(el, S, np.nan)
    for yr in sorted(set(dates.year)):
        if yr < 2020: continue
        days = np.where(dates.year == yr)[0]
        ics, ex = [], []
        for j, t in enumerate(days):
            m = ~np.isnan(S[t]) & ~np.isnan(y5[t])
            if m.sum() < 30: continue
            ics.append(pd.Series(S[t][m]).rank().corr(pd.Series(y5[t][m]).rank()))
            if j % 5 == 0:
                top = np.argsort(-S[t][m])[:22]; ex.append(y5[t][m][top].mean() - y5[t][m].mean())
        ac = []
        for t in days[::5]:
            if t + 5 >= len(dates): continue
            a_, b_ = S[t], S[t + 5]; m = ~np.isnan(a_) & ~np.isnan(b_)
            if m.sum() >= 30: ac.append(pd.Series(a_[m]).rank().corr(pd.Series(b_[m]).rank()))
        rows.append(dict(strategy=nm, year=yr, n_days=len(ics), ic5=np.mean(ics) if ics else np.nan,
                         top22_excess5=np.mean(ex) if ex else np.nan, rank_ac5=np.mean(ac) if ac else np.nan))
DG = pd.DataFrame(rows); DG.to_csv(os.path.join(PC.OUT, f"diagnostics_trial_{args.trial}.csv"), index=False, encoding="utf-8-sig")

# ---- A7: 每折 LightGBM 子訓練 / 驗證 / 測試 IC (重訓同設定, 決定性 → 同一模型)
X = MD.ranked_features(Dd); Y = MD.ranked_label(Dd["y5"], Dd["el"])
ic = pd.read_pickle(os.path.join(PC.ROOT, PC.V3_REL, "funnel_cache.pkl"))["IC"][("pit", 5)]
a7 = []
for nm, cutoff, a, b, role in FOLDS:
    out = MD.run_fold(X, Y, Dd, (nm, cutoff, a, b), ic, which=("lgb",))
    bst, it = out["model_lgb"], out["record"]["lgb_iter"]
    tr = MD.fold_days(dates, cutoff); sub, val = MD.split_days(tr)
    test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
    def ic_on(days, lab):
        Xr, yr, g = MD.rows(X, lab, days)
        return MD.daily_ic(bst.predict(Xr, num_iteration=it), yr, g) if len(yr) else np.nan
    sub_ic, val_ic, test_ic = ic_on(sub, Y), ic_on(val, Y), ic_on(test, Y)
    a7.append(dict(fold=nm, role=role, sub_ic=sub_ic, val_ic=val_ic, test_ic=test_ic,
                   flag=bool(sub_ic - test_ic > 0.03 or test_ic <= 0), sha_match=bool(np.array_equal(
                       np.nan_to_num(out["scores"]["LGB_SCORE"][test], nan=-9), np.nan_to_num(M["LGB_SCORE"][test], nan=-9)))))
A7 = pd.DataFrame(a7); A7.to_csv(os.path.join(PC.OUT, f"a7_trial_{args.trial}.csv"), index=False, encoding="utf-8-sig")

MF = pd.read_csv(os.path.join(PC.OUT, "model_folds.csv"), encoding="utf-8-sig")
VT = {k: pd.DataFrame(pd.read_pickle(os.path.join(PC.OUT, f"funnel_{k}.pkl"))["folds"])[["fold", "final_factors", "weights", "mom_keep"]]
      for k in ("tej", "tej_a101")}
VW = pd.read_csv(os.path.join(RV, "outputs", "p3", "fold_manifest.csv"), encoding="utf-8-sig")[["fold", "final_factors", "weights"]]
res = dict(trial=args.trial, decisions=dec, season_summary=summ.to_dict("records"), pairs=PR.to_dict("records"), a7=a7,
           selections=dict(V3_WF=VW.to_dict("records"), V3_TEJ=VT["tej"].to_dict("records"), V3_TEJ_A101=VT["tej_a101"].to_dict("records"),
                           LGB_SEL=MF[["fold", "lgb_sel", "lgb_depth", "lgb_lr", "lgb_iter", "lgb_val_ic"]].to_dict("records"),
                           EN_SEL=MF[["fold", "lasso_sel", "lasso_alpha", "lasso_nnz"]].to_dict("records"),
                           EN=MF[["fold", "en_alpha", "en_nnz", "en_conv_warn"]].to_dict("records")))
PC.write_json(f"results_trial_{args.trial}.json", res)
print("unsealed", args.trial, flush=True)
