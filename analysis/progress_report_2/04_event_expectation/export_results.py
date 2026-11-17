"""把 AI 呼叫結果（data/derived/…/calls，不進 git）複製到 repo 內 results/ 以便 commit。只複製，不改內容。
  python export_results.py test_sonnet_v1/masked test_opus_v1
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[2] / "data/derived/progress_report_2/04/calls"
DST = HERE / "results"
for sub in sys.argv[1:]:
    n = 0
    for f in (SRC / sub).rglob("*.json"):
        t = DST / f.relative_to(SRC)
        t.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, t); n += 1
    print(f"{sub}: {n} 檔 → {DST / sub}")
