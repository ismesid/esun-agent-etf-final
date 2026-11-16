"""
唯讀查平台狀態 (不上傳、不按任何按鈕)。給 Claude session 開工前看: 有沒有登入、時窗、今天送了幾次、說明書狀態、最近繳交紀錄。
用法 (Bash): PYTHONUTF8=1 ~/.claude/scripts/bh < D:/esun-agent-fund/tools/platform_status.py; ~/.claude/scripts/bh --stop
"""
import json

exec(open("D:/esun-agent-fund/tools/bh_common.py", encoding="utf-8").read())
open_backend("/overview")
t, h = api("/api/submissions/today/"), api("/api/submissions/?page=1")
if t["http"] != 200:
    print(f"未登入或平台異常: HTTP {t['http']} ({t['url']}) → 請使用者執行 ~/.claude/scripts/bh --login 重新登入"); raise SystemExit(0)
b = json.loads(t["text"]); hb = json.loads(h["text"]) if h["http"] == 200 else {}
print("日期", b["date"], "| 交易日", b["is_trading_day"])
print("D-Plan 時窗", b["window"])
print("試繳", b["rehearsal"])
print("今日 D-Plan", b["dplan"])
print("說明書", {k: b["prospectus"][k] for k in ("status", "submitted_at", "submission_id", "file_name", "size_bytes")})
print("繳交紀錄", h["http"], "共", hb.get("count"), "筆; 最近:", json.dumps(hb.get("results", [])[:3], ensure_ascii=False)[:600])
