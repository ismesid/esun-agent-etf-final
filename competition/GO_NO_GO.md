# GO / NO-GO（2026-10-18，release `rv1:0ad5a164760d`）

四項分開判定，任何關鍵 UNKNOWN 都不包裝成全綠。

| 判定 | 結論 | 依據 |
|---|---|---|
| **研究可跑** | **GO** | `run_pipeline.py` 全流程；62 項測試全過；walk-forward、預註冊實驗完成 |
| **Agent（每日管線）可跑** | **GO（dry-run 層）** | `scripts/daily.py`：真實官方資料 20 日端到端回放 0 警告、0 自檢失敗、20/20 對帳一致；10/19 真實資料 dry-run 狀態 OK、schema 4.3 與 8 項自檢全過、AS 最小 0.283 |
| **規則可驗證** | **有條件**：AS 權重口徑、減資、費用取整、作廢日費用仍 UNKNOWN | rules-v2；OPEN_QUESTIONS Q3'、Q4、Q5、Q7、Q13 |
| **正式部署可行** | **CONDITIONAL GO**：下列 4 項完成前不得視為就緒 | 見下 |

## 正式部署前必須完成（依時間）

1. **10/19（一）–10/23（五）影子演練**：每天晚上跑完整流程（fetch → fetch-etf → run → 隔日 reconcile 以引擎試算為準）。這必須真的等資料發生，本輪**無法也沒有**代為完成。驗收：5 日全部 OK 或 DEGRADED，無 BLOCKED_SELFCHECK；對帳試算與隔日官方收盤一致。
2. **10/21 起平台測試功能**：上傳 10/19 的 dry-run D-Plan（或當天產生的），確認「收件層檢核全數通過」。這是驗證平台檢核器與本系統自檢一致的**唯一**方法，例如 posture 容差與 `content_as_of` 格式。
3. **第一份真實 DataPack**（10/27 前後）：確認欄位與 `src/live/datapack.py` 解析一致；規格範例的 `schema_version` 為 "3.0"。
4. **主辦方答覆 Q3'（AS 口徑）**：目前三種算法的最小值都 ≥ 0.28，風險低，但仍屬 UNKNOWN。

## 已完成的演練（分開報告）

| 類型 | 天數 | 結果 | 證據 |
|---|---|---|---|
| 歷史錄製資料回放（真實官方資料，資料包由本系統合成） | 20 個交易日（9/16–10/16） | 全部合法；AS 依規則未檢查（快照抓取日晚於回放日），所以全部標 DEGRADED | `outputs/p7/replay_summary.json`、`runs_replay/` |
| 當日真實 dry-run（最新資料 10/16 → 交易日 10/19） | 1 | OK；22 筆委託；預估現金 9.0%；AS 最小 0.283 | `runs/2026-10-19/dc049e300a71/` |
| 自然時間影子日 | 0／5（待執行） | — | 每日命令見 OPERATIONS_RUNBOOK |

## 已知行為與風險（不阻擋，但要知道）

- **首日預估現金約 9%**：事前預算用漲停價估買進成本，且容忍一筆賣單失敗，所以首日少買約 7%；隔日的「現金 >5% 補足」規則會補回。代價是首日約 7% 部位慢一天進場。
- **現金補足造成連續小額加碼**：回放 10/13、10/14 各 13 筆，多為 ADD。合法，成本按金額比例計，但委託筆數較多。
- **DY 錨定 10/14 的 TEJ 每股股利**：賽期 6 週內約 3% 的股票股利資訊會變動但不更新（parity Spearman 0.992）。
- **VWAP**：官方定義是成交金額 ÷ 成交股數；研究回測使用的 TEJ 均價有千位取整誤差（中位 0.007%，最大 0.8%）。實盤以官方為準。
- **原 Agent repo（`esun-agent-fund\esun-agent-fund`）沒有修改**。目前的每日決策由 `remediation_v1` 的管線產生（官方答覆：系統化規則策略、無人工介入即符合 Agent 自主決策）。若要把 ADK／LLM Agent 接上，見 PHASE6_8_PROPOSAL 的 adapter 介面（`src/live/daily.run` 的輸入輸出）。

## 回滾

`releases/rv1_0ad5a164760d.zip` 含 src、configs、scripts、tests 與官方 schema。回滾到某個 release：解壓上一個 zip 覆蓋，然後重跑 `python -m pytest tests -q`。`code_version` 是內容雜湊，會自動回到舊值。也可以在你的 git repo 用 `git checkout <commit>`。
