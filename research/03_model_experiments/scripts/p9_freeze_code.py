"""
P9: 凍結程式雜湊 (計畫 §7 S3、A1)。範圍: 全部 p9 程式、src/engine/*.py、src/research/*.py、V3 外部 .py。LF 正規化後計算。
  python scripts/p9_freeze_code.py          寫入 outputs/p9/CODE_SHA256.json
  python scripts/p9_freeze_code.py --check  與已凍結值比對, 不符 → 結束碼 1
"""
import glob, json, os, sys
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research import p9_common as PC

files = sorted(set(glob.glob(os.path.join(RV, "scripts", "p9_*.py")) + glob.glob(os.path.join(RV, "src", "research", "*.py"))
                   + glob.glob(os.path.join(RV, "src", "engine", "*.py")) + [os.path.join(RV, "tests", "test_p9_audit.py")]
                   + glob.glob(os.path.join(PC.ROOT, PC.V3_REL, "*.py")) + glob.glob(os.path.join(PC.ROOT, PC.REPRO_REL, "*.py"))))
cur = {os.path.relpath(p, PC.ROOT): PC.sha256_file(p) for p in files}
path = os.path.join(PC.OUT, "CODE_SHA256.json")
if "--check" in sys.argv:
    old = json.load(open(path, encoding="utf-8"))["files"]
    diff = sorted(k for k in set(old) | set(cur) if old.get(k) != cur.get(k))
    print("code unchanged" if not diff else f"CHANGED: {diff}")
    sys.exit(0 if not diff else 1)
PC.write_json("CODE_SHA256.json", dict(frozen_at=PC.now_tw(), plan_sha256=PC.verify_plan(), files=cur))
PC.trial_log("S3", "CODE_FROZEN", reason=f"{len(cur)} files")
print("frozen", len(cur), "files")
