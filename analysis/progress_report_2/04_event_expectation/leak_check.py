"""洩漏檢查判定（README「洩漏檢查（修訂）」：猜中公司 > 20% → 遮名失效）。與 run_overnight.sh 的判定相同。
  python leak_check.py leak_v3      → 印出 ok 或 fail k/n，並寫入 leak_status_<tag>.txt
猜中＝代號正確，或公司簡稱出現在 AI 回答的名稱裡。公司簡稱用本資料夾的 companies_short.json（公開資料）。
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
tag = sys.argv[1] if len(sys.argv) > 1 else "leak_v3"
calls = HERE.parents[2] / "data/derived/progress_report_2/04/calls" / tag / "leak"
cj = HERE / "companies_short.json"
if cj.exists():
    short = json.loads(cj.read_text(encoding="utf-8"))
else:
    sys.path.insert(0, str(HERE))
    import step3_inputs as S3
    short = {c: i["short"] for c, i in S3.companies().items()}
fs = sorted(calls.glob("*.json"))
hit = 0
for f in fs:
    j = json.loads(f.read_text(encoding="utf-8")); o = j.get("output") or {}
    c = str(j["code"]); s = short.get(c, "")
    hit += (str(o.get("code", "")).strip() == c) or bool(s and s in str(o.get("name", "")))
res = "ok" if len(fs) == 50 and hit / len(fs) <= 0.20 else f"fail {hit}/{len(fs)}"
(HERE / f"leak_status_{tag}.txt").write_text(res + "\n", encoding="utf-8")
print(res)
