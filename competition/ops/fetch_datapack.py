"""
從玉山 AI 競技場下載當日資料包 (GET /api/data-pack/; 10/25 實測)。由 run_daily.ps1 步驟 3 經 ~/.claude/scripts/bh 執行。
環境變數: DATAPACK_OUT (存檔路徑)。最後印一行 RESULT {json} (純 ASCII)。
平台每次下載都重新產生 generated_at → 檔案雜湊會變 → decision_id 會變; 所以 run_daily.ps1 只在缺檔或前日結算未完成時才呼叫。
"""
import json, os, re

exec(open("D:/esun-agent-fund/tools/bh_common.py", encoding="utf-8").read())
OUT = os.environ["DATAPACK_OUT"]
open_backend("/docs")
r = api("/api/data-pack/")
if r["http"] != 200:
    print("RESULT " + json.dumps(dict(ok=False, http=r["http"], url=r["url"], detail=re.sub(r"<[^>]+>|\s+", " ", r["text"]).strip()[:160]))); raise SystemExit(0)
d = json.loads(r["text"])
with open(OUT, "w", encoding="utf-8", newline="") as f: f.write(r["text"])
print("RESULT " + json.dumps(dict(ok=True, trade_date=d.get("trade_date"), team_id=d.get("team_id"), missing=d.get("missing"), bytes=len(r["text"].encode("utf-8")))))
