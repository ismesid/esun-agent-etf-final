"""P9 S3: 執行新模型的流程審查計算 (src/research/p9_audit.run_all), 結果存 outputs/p9/audit_pre_raw.pkl; 斷言在 tests/test_p9_audit.py"""
import os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
import pandas as pd
from src.research import p9_common as PC

if __name__ == "__main__":
    from src.research import p9_audit as AU
    PC.verify_plan()
    R = AU.rerun_partial(log=lambda s: print(s, flush=True)) if "--partial" in sys.argv else AU.run_all(log=lambda s: print(s, flush=True))
    pd.to_pickle(R, os.path.join(PC.OUT, "audit_pre_raw.pkl"))
    print("audit_pre computed", R.get("partial_rerun", R["n_reruns"]), flush=True)
