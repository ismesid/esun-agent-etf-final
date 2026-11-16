"""
P9 S3 流程審查 (計畫 §8.2)。重: 會重跑 2022、2024 兩折約 100 次 → 只在 S3 執行 (S2 以 --ignore 排除)。
先由 runner 執行 scripts/p9_audit_v3.py 三個模式 (V3_TEJ 部分), 本檔再執行新模型部分並彙整 outputs/p9/audit_pre.json。
"""
import json, os, sys
import pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p9_common as PC


@pytest.fixture(scope="session")
def R():
    import pandas as pd
    PC.verify_plan()
    R = pd.read_pickle(os.path.join(PC.OUT, "audit_pre_raw.pkl"))          # 由 scripts/p9_audit_pre.py 產生
    v3 = {m: json.load(open(os.path.join(PC.OUT, f"audit_v3_{m}.json"), encoding="utf-8")) for m in ("base", "trunc2022", "trunc2024")}
    b = v3["base"]; sel = lambda d: {k: d[k] for k in ("final", "weights", "gate4", "main")}
    R["V3_TEJ"] = dict(
        T9={k: b[k]["T9_same"] for k in b},
        T5={"2022": sel(v3["trunc2022"]["2022"]) == sel(b["2022"]), "2024": sel(v3["trunc2024"]["2024"]) == sel(b["2024"])},
        T6={k: (b[k]["T6_n"], b[k]["T6_all_equal"]) for k in b})
    R["V3_TEJ"]["pass_"] = all(R["V3_TEJ"]["T9"].values()) and all(R["V3_TEJ"]["T5"].values()) and all(v[1] for v in R["V3_TEJ"]["T6"].values())
    keys = ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T7+", "T8", "T9", "T10", "T11", "V3_TEJ"]
    R["summary"] = {k: R[k]["pass_"] for k in keys}
    R["blocking_pass"] = all(R[k]["pass_"] for k in keys if k not in ("T7", "T8"))       # T7、T8 為追查項
    PC.write_json("audit_pre.json", R)
    return R


@pytest.mark.parametrize("item", ["T1", "T2", "T3", "T4", "T5", "T6", "T7+", "T9", "T10", "T11", "V3_TEJ"])
def test_blocking(R, item):
    assert R[item]["pass_"], (item, {k: v for k, v in R[item].items() if k != "pass_"})


@pytest.mark.parametrize("item", ["T7", "T8"])
def test_followup(R, item):
    """追查項: 失敗時暫停並寫書面結論 (outputs/p9/suspects.md), 不自動作廢"""
    assert R[item]["pass_"], (item, R[item])
