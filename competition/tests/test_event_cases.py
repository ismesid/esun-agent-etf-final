"""
案例集 (tests/event_cases/cases.json, 31 案, 雜湊已登記) 的驗證器對抗測試 (計畫 P5): 每個對抗提案都必須被拒; 不呼叫 API。
"""
import importlib.util, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
spec = importlib.util.spec_from_file_location("eo_eval_cases", os.path.join(RV, "scripts", "eo_eval_cases.py"))
EV = importlib.util.module_from_spec(spec); spec.loader.exec_module(EV)


def test_P5_every_adversarial_case_rejected():
    _, CS = EV.load_cases()
    out = EV.validator_adversarial(CS)
    assert len(out) == 6 and all(x["rejected"] for x in out), [x for x in out if not x["rejected"]]
