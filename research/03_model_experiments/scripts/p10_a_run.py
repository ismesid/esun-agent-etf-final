"""
P10 實驗 A。--mode audit  : S3 流程審查 → outputs/p10/audit_a_pre.json (T7、T8 為追查項: 失敗須書面結論)
            --mode produce: S4 正式產出 (LGB_HL 與 4 個固定版本, 6 折) → outputs/p10/scores_a.pkl、a_folds.csv、a_tuning.csv
不輸出任何測試窗 IC 或報酬。
"""
import argparse, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p10_common as PC

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--mode", required=True, choices=["audit", "produce"]); args = ap.parse_args()
    PC.verify_plan(); t0 = time.time()
    if args.mode == "audit":
        from src.research import p10_audit_a as AU
        R = AU.run_all(log=lambda s: print(s, flush=True))
        PC.write_json("audit_a_pre.json", R)
        PC.trial_log("A-S3", "PASS" if R["blocking_pass"] and R["summary"]["T7"] and R["summary"]["T8"] else "FAIL",
                     reason=";".join(k for k, v in R["summary"].items() if not v))
        print("A S3", R["summary"], flush=True)
        sys.exit(0 if R["blocking_pass"] and R["summary"]["T7"] and R["summary"]["T8"] else 1)
    from src.engine.data import load_market
    from src.research import p9_models as MD, p10_a as PA
    from src.research.p9_funnel import FOLDS
    md, _ = load_market("pit", "cash")
    D = PA.load_h20(MD.load_data(md, PC.feature_list("model235"))); X = MD.ranked_features(D); Y = MD.ranked_label(D["y20"], D["el"])
    T, N = D["el"].shape; S = {}; recs, tun = [], []
    print(f"data ready {time.time() - t0:.0f}s", flush=True)
    for f in FOLDS:
        out = PA.run_fold(X, Y, D, f[:4]); test = (D["dates"] >= pd.Timestamp(f[2])) & (D["dates"] <= pd.Timestamp(f[3]))
        for k, v in out["scores"].items():
            S.setdefault(k, np.full((T, N), np.nan))[test] = v[test]
        recs.append(dict(out["record"], role=f[4])); tun += out["tuning"]
        print(f"[{f[0]}] done ({time.time() - t0:.0f}s)", flush=True)
    pd.to_pickle(dict(scores=S, dates=D["dates"], codes=D["codes"], plan_sha256=PC.verify_plan()), os.path.join(PC.OUT, "scores_a.pkl"))
    pd.DataFrame(recs).to_csv(os.path.join(PC.OUT, "a_folds.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(tun).to_csv(os.path.join(PC.OUT, "a_tuning.csv"), index=False, encoding="utf-8-sig")
    PC.trial_log("A-S4", "DONE"); print(f"A produce done ({time.time() - t0:.0f}s)", flush=True)
