# AI 支線（組 B）進度 — 2026-11-09 02:31

## 結果（2026-11-09 02:31，evaluate.py）：**未通過**（條件 1 不成立）
- Sonnet 7/31–11/6、Opus 10/22–11/6 全部跑完；reports\verdict.md、metrics.json。
- M1 回測增量 IC +0.017（NW t 0.58）、比賽期 −0.18（4 天）；條件 2 靠 M3 p = 0.039 成立，但 AI 命中率 0.456 < 0.5（只是動能對照 0.324 更差）。
- 依交接文件：未通過 → 不接正式送件，正式系統維持四因子。

## 已完成
- 程式：common.py、market.py、news.py、market_public.py、build_inputs.py、validate.py、run_cli.py、simulate.py、evaluate.py、tests\（22 項全過）。
- 快取：鉅亨網 7/27–11/8、加權指數 4/1–11/6、外資 7/1 起。
- 提示詞與格式已凍結：prompts/system_B.md、prompts/schema_B.json（雜湊記在每天 meta.json）。CLI：claude-sonnet-5-5／claude-opus-5-5、--effort high。
- 日曆：10/23 颱風休市、10/26 補假 → 比賽第一個決定日 10/22（交易日 10/27）。回測決定日 7/31–10/21。

## 續跑（中斷後照抄；已完成的日子自動跳過）
```
cd D:\esun-agent-fund\ai_branch
python -X utf8 run_cli.py --tag sonnet --from 2026-07-31 --to 2026-11-06
python -X utf8 run_cli.py --tag opus   --from 2026-10-22 --to 2026-11-06
python -X utf8 evaluate.py          # 會自己跑防偷看與隔離測試 → reports\verdict.md、metrics.json
```
（python = C:\Users\E2546\AppData\Local\Python\bin\python.exe）
- 之後每多一天收盤資料，可以用 --to 延長兩條鏈並重跑 evaluate，比賽期可評分天數會增加。
- test_isolation 會比對正式系統所有檔案；22:00／08:00 排程送件時跑會誤判，避開那兩個時段。
