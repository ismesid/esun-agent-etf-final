"""
P10 程式雜湊凍結 (各試驗分開)。範圍: p10 共用與該試驗程式、評估與檢驗程式、p9 匯入的模組、src/engine、V3 外部程式。LF 正規化。
  python scripts/p10_freeze_code.py --exp C          寫入 outputs/p10/CODE_SHA256_C.json
  python scripts/p10_freeze_code.py --exp C --check  比對
"""
import argparse, glob, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p10_common as PC

ap = argparse.ArgumentParser(); ap.add_argument("--exp", required=True, choices=["C", "A"]); ap.add_argument("--check", action="store_true"); a = ap.parse_args()
own = ["src/research/p10_c.py", "scripts/p10_c_run.py"] if a.exp == "C" else ["src/research/p10_a.py", "scripts/p10_a_run.py", "src/research/p10_audit_a.py"]
files = [os.path.join(RV, p) for p in own + ["src/research/p10_common.py", "scripts/p10_evaluate.py", "scripts/p10_audit_post.py", "scripts/p10_runner.py",
                                             "src/research/p9_common.py", "src/research/p9_models.py", "src/research/p9_funnel.py", "scripts/p3_walkforward.py"]]
files += glob.glob(os.path.join(RV, "src", "engine", "*.py")) + glob.glob(os.path.join(PC.ROOT, PC.V3_REL, "*.py")) + glob.glob(os.path.join(PC.ROOT, PC.REPRO_REL, "*.py"))
cur = {os.path.relpath(p, PC.ROOT): PC.sha256_file(p) for p in sorted(set(files)) if os.path.exists(p)}
path = os.path.join(PC.OUT, f"CODE_SHA256_{a.exp}.json")
if a.check:
    old = json.load(open(path, encoding="utf-8"))["files"]
    diff = sorted(k for k in set(old) | set(cur) if old.get(k) != cur.get(k))
    print("code unchanged" if not diff else f"CHANGED: {diff}"); sys.exit(0 if not diff else 1)
PC.write_json(f"CODE_SHA256_{a.exp}.json", dict(frozen_at=PC.now_tw(), plan_sha256=PC.verify_plan(), files=cur))
PC.trial_log(f"{a.exp}-S3", "CODE_FROZEN", reason=f"{len(cur)} files"); print("frozen", a.exp, len(cur))
