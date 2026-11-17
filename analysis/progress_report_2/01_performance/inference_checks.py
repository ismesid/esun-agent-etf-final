"""01 比賽表現 — 推論用的探索性查核（看過步驟 1～5 的結果之後才做，不屬於事先寫死的判斷標準）。

1. 合成分數五分位的比賽期平均報酬（可選池、等權、含息、不扣成本）。
2. 分數前 22 名等權 vs 可選池等權 vs E0 vs 我們。
3. 有持有（我們或 E0）的每檔：四因子與分數在可選池內的百分位、比賽期報酬、相對 E0 主動貢獻。
需先跑 step3.py、step45.py。只讀 outputs/。
"""
import json
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "outputs"
FACS = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60", "score"]


def main():
    F = pd.read_csv(OUT / "step3_factors_returns.csv", dtype={"code": str}).set_index("code")
    P = F[F.eligible.astype(bool)].copy()
    for k in FACS:
        P["pct_" + k] = P[k].rank(pct=True)
    q = P.groupby(pd.qcut(P.score, 5, labels=[1, 2, 3, 4, 5])).ret_period.agg(["mean", "count"])
    s2 = json.loads((OUT / "step2_summary.json").read_text(encoding="utf-8"))["cum_return"]
    top22 = P.sort_values("score", ascending=False).head(22)
    A = pd.read_csv(OUT / "step5_active_by_stock.csv", dtype={"code": str, "industry": str}).set_index("code")
    X = A.join(P[["pct_" + k for k in FACS]])
    X.to_csv(OUT / "inference_held_stocks.csv", encoding="utf-8-sig", index_label="code")
    losers = X.sort_values("ret_cum").head(6)
    out = dict(
        note="探索性，看過結果後才做；不用於任何標準判定",
        score_quintile_mean_ret={int(k): float(v) for k, v in q["mean"].items()},
        score_quintile_n={int(k): int(v) for k, v in q["count"].items()},
        top22_score_ew=float(top22.ret_period.mean()), pool_ew=float(P.ret_period.mean()),
        e0=s2["e0"], ours=s2["ours"], top22_codes=list(top22.index),
        top22_overlap_with_ours=int(len(set(top22.index) & set(A[A.wp_avg > 0].index))),
        worst_held=losers[["ret_cum", "wp_avg", "wb_avg", "pct_REV_YOY_Z", "pct_F_HOLD", "pct_score"]].round(3).to_dict(orient="index"),
    )
    (OUT / "inference_checks.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
