"""manifest.json: 本版所有程式/設定/報告/輸出 (不含大型 parquet 內容以外的資訊) 的 sha256 + 環境 + 種子 + 預註冊雜湊"""
import os, sys, json, hashlib, datetime as dt, platform
import numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
files = {}
for d in ("src", "scripts", "tests", "configs", "reports", "outputs", "evidence"):
    for root, _, fs in os.walk(os.path.join(RV, d)):
        if "__pycache__" in root: continue
        for f in fs:
            p = os.path.join(root, f); files[os.path.relpath(p, RV).replace("\\", "/")] = dict(sha256=sha(p), bytes=os.path.getsize(p))
for f in ("README.md", "WORKLOG.md", "ERRATA_APPLIED.md", "BASELINE_INVENTORY.md", "baseline_metrics.csv", "issue_register.csv", "run_pipeline.py", "STATUS.json"):
    p = os.path.join(RV, f)
    if os.path.exists(p): files[f] = dict(sha256=sha(p), bytes=os.path.getsize(p))
m = dict(version="remediation_v1", generated_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
         env=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__, platform=platform.platform()),
         seeds=dict(bootstrap=20261018, R1_perturbation=11, synthetic_tests="fixed in tests"),
         preregistration_sha256=open(os.path.join(RV, "outputs", "p5", "PREREG_SHA256.txt")).read().split()[0],
         inputs_manifest="outputs/p0_inventory.json", files=files)
json.dump(m, open(os.path.join(RV, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("files", len(files))
