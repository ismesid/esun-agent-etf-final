#!/usr/bin/env bash
# 04 測試集＋02 步驟 8-5 的整夜排程（README「執行順序與停止規則」）。帳號 2，11/19 03:00 停止。
# 用法（在 04 資料夾）：bash run_overnight.sh
set -u
export CLAUDE_CONFIG_DIR="$HOME/.claude-acct2" PYTHONIOENCODING=utf-8
UNTIL="2026-11-19 03:00"
LOG=../../../data/derived/progress_report_2/04
LOG02=../../../data/derived/progress_report_2/02
START_AT="${START_AT:-2026-11-18 00:31}"

# 等 5 小時窗口重置
while [ "$(date '+%Y-%m-%d %H:%M')" \< "$START_AT" ]; do sleep 60; done
echo "[$(date '+%m-%d %H:%M')] 開始" >> $LOG/overnight.log

# (a) 洩漏檢查
python -u step4_call.py leak --prompt v1 --wait --until "$UNTIL" >> $LOG/leak_v2.log 2>&1
LEAK_OK=$(python - <<'EOF'
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
import step3_inputs as S3
comp = S3.companies()
fs = list(Path("../../../data/derived/progress_report_2/04/calls/leak_v2/leak").glob("*.json"))
hit = 0
for f in fs:
    j = json.loads(f.read_text(encoding="utf-8")); o = j.get("output") or {}
    c = str(j["code"]); short = comp.get(c, {}).get("short", "")
    hit += (str(o.get("code", "")).strip() == c) or bool(short and short in str(o.get("name", "")))
print("ok" if fs and hit / len(fs) <= 0.20 else f"fail {hit}/{len(fs)}")
EOF
)
echo "[$(date '+%m-%d %H:%M')] 洩漏檢查：$LEAK_OK" >> $LOG/overnight.log

# (c) 02 步驟 8-5：另一個程序並行
( cd ../02_ai_decisions && python -u step8_5.py run --until "$UNTIL" >> $LOG02/step8_5.log 2>&1
  echo "[$(date '+%m-%d %H:%M')] 8-5 結束" >> ../04_event_expectation/$LOG/overnight.log ) &

# (b) 不遮名前 700 筆
python -u step4_call.py queue --group named --start 0 --end 700 --wait --until "$UNTIL" >> $LOG/test_named.log 2>&1
echo "[$(date '+%m-%d %H:%M')] 不遮名 0–699 結束" >> $LOG/overnight.log

# (d) 遮名前 300 筆（洩漏檢查通過才跑）
if [ "$LEAK_OK" = "ok" ]; then
  python -u step4_call.py queue --group masked --start 0 --end 300 --wait --until "$UNTIL" >> $LOG/test_masked.log 2>&1
  echo "[$(date '+%m-%d %H:%M')] 遮名 0–299 結束" >> $LOG/overnight.log
fi

# (e) 交替延伸，各 100 筆
n=700; m=300
while [ "$(date '+%Y-%m-%d %H:%M')" \< "$UNTIL" ] && [ $n -lt 1053 ]; do
  python -u step4_call.py queue --group named --start $n --end $((n+100)) --wait --until "$UNTIL" >> $LOG/test_named.log 2>&1
  n=$((n+100))
  if [ "$LEAK_OK" = "ok" ] && [ $m -lt 1053 ]; then
    python -u step4_call.py queue --group masked --start $m --end $((m+100)) --wait --until "$UNTIL" >> $LOG/test_masked.log 2>&1
    m=$((m+100))
  fi
done
wait
echo "[$(date '+%m-%d %H:%M')] 全部結束" >> $LOG/overnight.log
