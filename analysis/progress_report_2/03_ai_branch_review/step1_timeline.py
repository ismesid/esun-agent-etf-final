"""03 步驟 1-d：預先登記後的偏離（標準 3-5）的時間證據。

從 TyrannosaurusR 的 Claude Code 對話紀錄找出每個事件「第一次出現」的時間（UTC → 台灣時間），
加上 step1_leak_runs.csv 的 CLI 呼叫時間。只抽時間與一小段原文，判定寫在 README。
輸出：outputs/step1_timeline.csv
"""
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOG = (ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/extra/claude_projects"
       / "d-------------/8868fdba-3519-4fc9-9697-a8cab3114b3b.jsonl")
TZ = dt.timezone(dt.timedelta(hours=8))

# (代號, 說明, 區塊種類, 必含字串, 時間下限 UTC)
EVENTS = [
    ("B2", "宣告比賽期輸入改用鉅亨網（偏離交接文件）", "text", "比賽期的輸入也用鉅亨網", ""),
    ("B1", "發現 Opus 跳過 10/23（日曆問題）", "text", "Opus 只完成 10/27，而且跳過了 10/23", ""),
    ("B1", "修改日曆常數（回測決定日 7/31–10/21、比賽首日 10/22）", "tool_use", "10/23 颱風休市", ""),
    ("B1", "說明 Opus 舊結果已清空、從 10/22 重跑", "text", "已清空，要從 10/22 重跑", ""),
    ("B3", "evaluate.py 第一次寫入", "tool_use", "評分（交接文件 §2，看結果前寫死）", ""),
    ("B3", "第一次看到指標（部分資料試跑）", "tool_result", "回測期 M1 增量 IC", ""),
    ("B3", "完整 verdict 第一次印出", "tool_result", "產生於 2026-11-09T02:31", ""),
    ("R0", "月營收題 evaluate.py 寫入（EVAL_ASOF 11-11、MIN_COVER 145）", "tool_use", "EVAL_ASOF = \\\"2026-11-11\\\"", ""),
    ("R0", "判定因引用 20/22 已確定未通過（尚未算命中率）", "text", "引用合計只成立 20/22", ""),
    ("R1", "決定提前計算 7–9 月", "text", "現在就先算 7–9 月", ""),
    ("R1", "7–9 月命中率第一次印出", "tool_result", "B1", "2026-11-09T08:24"),
    ("R2", "第一次跑 10 月判定被拒（11-11 只有 49 檔）", "tool_result", "10 月營收只有 49 檔公布", ""),
    ("R2", "EVAL_ASOF 改 11-16", "tool_use", "EVAL_ASOF = \\\"2026-11-16\\\"", ""),
    ("R3", "第二次被拒（137 檔 < 145）", "tool_result", "10 月營收只有 137 檔公布", ""),
    ("R3", "MIN_COVER 改 137", "tool_use", "MIN_COVER = 137", ""),
    ("R3", "10 月（四個月合併）命中率第一次印出", "tool_result", "AI 命中率", "2026-11-16"),
]


def blocks():
    for line in open(LOG, encoding="utf-8"):
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = o.get("timestamp")
        c = (o.get("message") or {}).get("content")
        if not ts or not isinstance(c, list):
            continue
        for b in c:
            k = b.get("type")
            if k == "text":
                s = b["text"]
            elif k == "tool_use":
                s = json.dumps(b.get("input"), ensure_ascii=False)
            elif k == "tool_result":
                x = b.get("content")
                s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
            else:
                continue
            yield ts, k, s


def main():
    B = list(blocks())
    rows = []
    for code, desc, kind, needle, after in EVENTS:
        needle = needle.replace("\\\\", "\\")
        hit = next(((ts, s) for ts, k, s in B if k == kind and ts >= after and needle.replace('\\"', '"') in s.replace('\\"', '"')), None)
        if hit is None:
            rows.append(dict(code=code, event=desc, time_tw=None, excerpt="（找不到）"))
            continue
        ts, s = hit
        t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ)
        i = s.replace('\\"', '"').find(needle.replace('\\"', '"'))
        rows.append(dict(code=code, event=desc, time_tw=t.strftime("%Y-%m-%d %H:%M:%S"),
                         excerpt=s.replace('\\"', '"')[max(0, i - 60):i + 120].replace("\n", " ")))
    R = pd.read_csv(HERE / "outputs/step1_leak_runs.csv")
    for (g, tag), r in R.groupby(["group", "tag"]):
        at = pd.to_datetime(r.called_at)
        rows.append(dict(code="CALL", event=f"CLI 呼叫 {g}/{tag}（{len(r)} 次）",
                         time_tw=f"{at.min():%Y-%m-%d %H:%M} ～ {at.max():%Y-%m-%d %H:%M}", excerpt=""))
    T = pd.DataFrame(rows)
    T.to_csv(HERE / "outputs/step1_timeline.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250, "display.max_colwidth", 90)
    print(T)


if __name__ == "__main__":
    sys.exit(main())
