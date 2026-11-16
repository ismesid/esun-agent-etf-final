"""
P10 (模型實驗 v2) 共用: 輸出目錄、計畫雜湊驗證、試驗紀錄。其餘共用函式直接匯入 p9 (不修改 p9)。
計畫: reports/MODEL_EXPERIMENT_PLAN_v2.md (凍結 sha256 見 outputs/p10/PLAN_SHA256.txt)
"""
from __future__ import annotations
import csv, json, os
from .p9_common import RV, ROOT, V3_REL, REPRO_REL, sha256_file, sha256_raw, now_tw, feature_list   # noqa: F401 (再匯出)

OUT = os.path.join(RV, "outputs", "p10")
PLAN = os.path.join(RV, "reports", "MODEL_EXPERIMENT_PLAN_v2.md")
F4 = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60"]
PURGE = 21
HL_C = [21, 63, 126, 252, None]          # None = ∞ (不衰減)
HL_A = [126, 252, 504, None]


def verify_plan():
    want = open(os.path.join(OUT, "PLAN_SHA256.txt"), encoding="utf-8").read().split()[0]
    got = sha256_file(PLAN)
    if got != want:
        raise RuntimeError(f"v2 計畫雜湊不符: {got} != {want}")
    return got


def trial_log(step, result, *, trial="", voided=False, reason=""):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "trial_log.csv"); new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new: w.writerow(["time", "step", "trial", "result", "voided", "reason"])
        w.writerow([now_tw(), step, trial, result, voided, reason])


def write_json(name, obj):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def seasons(dates, first_decision, last_end):
    """同 p5_run_experiments.seasons"""
    import pandas as pd
    td = dates[dates >= pd.Timestamp(first_decision)]; out = []
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end): break
        out.append((td[s], td[s + 24]))
    return out
