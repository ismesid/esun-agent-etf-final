"""
P9 S3: V3_TEJ 的流程審查 (計畫 §7 S3: T5、T6、T9 也適用 V3_TEJ)。每個模式獨立行程:
  --mode base       2022、2024 折各跑兩次 (T9 決定性); T6: 選擇固定下, 把 d 之後的因子排名換亂數, d 日分數不變 (20 個 d)
  --mode trunc2022  cutoff 2021-12-31 之後的 IC/Q/AC5/CORR/標籤/排名設 NaN → 2022 折的選擇須與 base 相同 (T5)
  --mode trunc2024  同上, cutoff 2023-12-31 → 2024 折
輸出 outputs/p9/audit_v3_<mode>.json (只含選擇、雜湊與比對結果; 不含績效)
"""
import argparse, hashlib, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import numpy as np, pandas as pd
from src.research import p9_common as PC
from src.research import p9_funnel as FN

ap = argparse.ArgumentParser(); ap.add_argument("--mode", required=True, choices=["base", "trunc2022", "trunc2024"]); args = ap.parse_args()
PC.verify_plan()
F = {f[0]: f for f in FN.FOLDS}
tej = PC.feature_list("tej237")
cut = {"trunc2022": "2021-12-31", "trunc2024": "2023-12-31"}.get(args.mode)
G = FN.load(pool=tej, truncate=cut)
# trunc 模式: 選擇在截斷資料上完成; 只比對選擇 (final/weights/gate4/main), 分數不比 (測試窗排名已遮蔽)
sha = lambda S: hashlib.sha256(np.nan_to_num(S, nan=-9e9).tobytes()).hexdigest()
out = {}
folds = ["2022", "2024"] if args.mode == "base" else [args.mode[-4:]]
for k in folds:
    runs = []
    for rep in range(2 if args.mode == "base" else 1):
        rec, gates, S = FN.run_folds(G, pool=tej, folds=[F[k]], log=lambda *_: None)
        runs.append((rec[0], gates[k], S))
    r0 = runs[0]
    out[k] = dict(final=r0[0]["final_factors"], weights=r0[0]["weights"], gate4=r0[0]["gate4_selected"], main=r0[0]["main_rule"],
                  score_sha=sha(r0[2]))
    if args.mode == "base":
        out[k]["T9_same"] = runs[1][0] == r0[0] and runs[1][1] == r0[1] and sha(runs[1][2]) == sha(r0[2])
        # T6: 選擇 (final, sign, weight) 已由訓練資料決定; 把 d 之後的 RK 換亂數後重算分數, d 日須不變
        a, b = F[k][2], F[k][3]; dates = G["dates"]; test = (dates >= a) & (dates <= b); ti = np.where(test)[0]
        fin = [x for x in r0[0]["final_factors"].split(";") if x]
        if fin:
            w = {x.split(":")[0]: float(x.split(":")[1]) for x in r0[0]["weights"].split(";")}
            train, _ = G["train_mask"](F[k][1]); g = G["run_gates"](train, detail=True, pool=tej)
            sg = g["sign"].copy(); sg[G["C"].MOM_NAME] = 1.0 if np.isnan(sg.get(G["C"].MOM_NAME, np.nan)) else sg[G["C"].MOM_NAME]
            base = G["score_from"](fin, sg, g["weight"], test)
            rng = np.random.default_rng(20261021); ok = []
            saved = {n: G["RK"][n].copy() for n in fin}
            for t in sorted(rng.choice(ti[:-1], 20, replace=False)):
                for n in fin:
                    R = saved[n].copy(); R[t + 1:] = np.where(np.isnan(R[t + 1:]), np.nan, rng.uniform(0, 1, R[t + 1:].shape)); G["RK"][n] = R
                S2 = G["score_from"](fin, sg, g["weight"], test)
                ok.append(bool(np.array_equal(np.nan_to_num(S2[t], nan=-9), np.nan_to_num(base[t], nan=-9))))
            for n in fin: G["RK"][n] = saved[n]
            out[k]["T6_n"] = len(ok); out[k]["T6_all_equal"] = all(ok)
        else:
            out[k]["T6_n"] = 0; out[k]["T6_all_equal"] = True; out[k]["T6_note"] = "空折 (無因子), 分數全 NaN"
PC.write_json(f"audit_v3_{args.mode}.json", out)
print(json.dumps({k: {kk: v[kk] for kk in v if kk != "weights"} for k, v in out.items()}, ensure_ascii=False), flush=True)
