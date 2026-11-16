# Phase 6–8 提案（本輪依指示**不執行**，只提出做法、驗收與時程）

今天是 2026-10-18（日）。官方時程：平台預計 10/21 開放測試；策略說明文件 10/21–10/26 繳交（截止前可覆蓋）；第一次每日繳交窗口 10/26 19:30–10/27 08:55；初賽 10/27–11/27 共 24 個交易日，至少 22 天成功繳交才列入排名。

## Phase 6：每日 Agent 接合與降級

### 6.1 現況
- Agent 在 `esun-agent-fund\esun-agent-fund`（分支 `codex/rehearsal-fundamentals-report`），有 Decimal 帳本、D-Plan v4.2 產生器與驗證、AS 模組、日曆、對帳、每日 worker。
- **但 Agent 目前用的是「transparent-baseline」動能策略，不讀任何 V3／修復後的研究輸出**；D-Plan schema 仍是 v4.2，官方已出 v4.3；30 檔 ETF 持股 accepted=0。

### 6.2 架構提案：單一決策核心
```
DataPack(JSON, 平台下載) ──► StateAdapter ──► LedgerState(shares, cash, receivable)
TWSE/TPEx/MOPS 每日資料 ──► FeedAdapters ──► PIT feature snapshot ──► scores(F4)
                                                  │
                     remediation_v1/src/engine.decide(snapshot, state, cfg)   ← 研究與 Agent 共用同一份程式
                                                  │ FrozenOrders(JSON + sha256)
                     compliance.project(AS 15%, 緩衝 20%) ─► 不可行 → 阻塞告警
                                                  │
              Agent D-Plan v4.3 產生器（sources/observations/inferences 由同一份結構化決策填寫）
                                                  │ 文字不得修改股數與權重
                           schema 4.3 驗證 + 自檢 8 項 ──► 檔案 D-Plan_TEAM_11586_<date>.json ──► 人工上傳、按「送出」
```
- **刪除 Agent 自己的選股與權重邏輯**，只保留帳本、驗證、對帳與文件產生，避免兩套交易邏輯分歧（prompt Phase 2 要求）。
- **每日從官方狀態開始**：前日淨值 = DataPack `nav_tradable`，持股 = `holdings[].shares`，應收配股和配息不可交易。DataPack `missing` 含 `prev_settlement` 時禁止產生委託，等待重新下載；不得從 `held=[]` 重新建倉。
- `prev_day_orders.outcome` 為 `voided`／`excluded_codes` 非空時，寫入事件紀錄；隔日決策以 DataPack 實際持股為準。

### 6.3 資料源（最大風險）
研究用的 TEJ 是一次性匯出，賽中需要每日更新。F4 四因子的替代來源與驗收：

| 因子 | 賽中來源（官方或免費） | 驗收（上線前必做） |
|---|---|---|
| DY | 證交所 BWIBBU／櫃買每日本益比、殖利率 | 抽 2026-09～10 共 20 日，與 TEJ 現金股利率比較，排序相關 ≥ 0.99 |
| F_HOLD | 證交所 MI_QFIIS 外資持股比率（櫃買對應表） | 記錄公告時間（解決 RM-37）；與 TEJ 外資持股率比較 |
| REV_YOY_Z | MOPS 月營收（每月 10 日前） | 以發布日為可得時間；與 TEJ 營收、發布日比較 |
| CNTD60 | 證交所／櫃買日收盤 | 與 TEJ 收盤 60 日上漲天數完全一致 |
| 次日漲跌停價 | 證交所／櫃買盤後資料（或 d 收盤 ±10% 依升降單位推算） | 與 TEJ `次日漲停價` 比較 |

每個來源記錄取得時間、資料 hash、新鮮度上限。降級規則（事前寫定）：
- 單一因子過期 → 該因子 z=0（evidence 計數）；兩個以上過期 → 不換股，只做合規修正（decide 已實作 fallback）。
- 價格界限缺 → 該股不下單。
- DataPack 缺 → 不產生委託、發告警。
- 合法備援不存在 → 不偽造合規單，保存診斷並告警。

### 6.4 提交流程
- 無 API（官方答覆）。Agent 產生檔案與「檢核摘要」；人工只負責上傳與按「送出」，**不得修改內容**（規則六(一)）。
- 決策 ID = `TEAM_11586-<trade_date>-<orders sha256 前 12 碼>`。同一交易日重跑時，若輸入（DataPack hash＋資料 hash＋code_version）相同，必須產生同一 sha256（冪等）；不同時產生新版本並保留舊版。
- 每日上限 25 次，Agent 端計數；截止前最後一次送出為準；只上傳不送出 = 未完成。
- 送出後下載平台「當日委託」或隔日 DataPack 的 `prev_day_orders` 對帳；不確定前一次是否送出成功時，先查平台「繳交狀態」，**不盲目重送**。
- `code_version` = 當日打包 zip 的 sha256 前 12 碼（英數，≤64 字），每日保存程式碼包。

### 6.5 必測情境
來源斷線、過期 ETF 快照、部分因子缺值、DataPack `prev_settlement` 缺、`voided`／`excluded_codes`、重複啟動（鎖）、平台持股與本地帳不符、未知公司行動（應收配股出現）、長假後首日、10/26 夜間首次繳交（as_of_date=null、全現金）。

### 6.6 交付與驗收
可執行 `daily_dryrun.py --datapack <file>`、adapter 與測試替身、結構化指令與 D-Plan 樣本（通過 schema 4.3）、對帳日誌、`OPERATIONS_RUNBOOK.md`。
沒有平台帳號時，狀態只能是「integration blocked」。

## Phase 7：端到端演練與凍結

| 日期 | 動作 |
|---|---|
| 10/19（一）–10/20（二） | 完成 6.2／6.3 adapter；用 10/16 以前的錄製資料做 20 日回放（DataPack 由引擎模擬產生） |
| 10/20–10/23 晚上 | **影子演練 4 個真實交易日**：每天 19:30 後真的抓當日資料、產生 D-Plan、跑檢核；隔日用真實均價結算、與預測對帳。不上傳正式（平台 10/21 開放後只用測試功能） |
| 10/21 起 | 平台測試功能：上傳 D-Plan 樣本，確認收件層檢核全數通過；上傳策略說明文件（截止前可覆蓋） |
| 10/24（六） | **凍結**：程式、參數（λ=1、N=22、k=1、AS 緩衝 0.20）、因子（F4）、資料契約、降級規則。產出 `RELEASE_MANIFEST.json` 與回滾指令 |
| 10/26（一）19:30 | 第一次正式繳交（10/27 交易日；DataPack as_of_date=null） |

報告必須分開：已完成的歷史回放日數、當日真實 dry-run、尚待自然時間完成的影子日數。凍結後只修阻斷錯誤，每次變更都換 `code_version` 並重跑受影響的門檻。

`GO_NO_GO.md` 分開判定：研究可跑、Agent 可跑、規則可驗證、正式部署可行。

## Phase 8：最後交付與停止條件

交付（逐項對應 prompt）：`IMPLEMENTATION_REPORT.md`、`BEFORE_AFTER.md`、`STRATEGY_DECISION.md`（已完成初版）、`MODEL_TEAM_HANDOFF.md`（以 FEATURE_CONTRACT 為基礎）、`GO_NO_GO.md`、`OPEN_BLOCKERS.md`，以及乾淨環境重跑命令。

停止條件：所有可執行的修復與驗證完成、沒有未解釋的測試失敗；外部阻塞明確列出。

## 目前的 GO/NO-GO 預判（以本輪證據）

| 項目 | 狀態 | 依據 |
|---|---|---|
| 規則 | **大致可驗證**；AS 權重口徑、減資、費用取整仍 UNKNOWN | rules-v2、OPEN_QUESTIONS |
| 研究引擎 | 可用（50 項測試全過、真實資料擾動 30/30） | ENGINE_VALIDATION |
| 資料洩漏修復 | 完成（交接檔＋allowlist＋walk-forward＋截斷不變） | FEATURE_CONTRACT |
| AS | 單日真實快照：三算法都 ≥0.265；**沒有每日管線** | AS_COVERAGE_AND_LIMITS |
| Agent 接合 | **NO-GO**（尚未接；仍用不同策略；schema v4.2） | 本提案 6.1 |
| 每日資料源 | **NO-GO**（TEJ 無每日更新；替代來源未驗證） | 6.3 |
| 前瞻演練 | **未開始** | Phase 7 |

## 需要使用者決定或提供

1. Agent repo 的修改授權：是否允許在新分支把 `remediation_v1/src` 接入 Agent（Phase 6 會修改 Agent 程式，與本輪「原檔唯讀」不同）。
2. 平台測試帳號（10/21 起）的上傳操作由誰執行。
3. 賽中資料源：是否仍可取得 TEJ 每日資料（可以的話 6.3 的風險大幅降低）。
4. 是否向主辦方送出 OPEN_QUESTIONS 的 Q3'（AS 口徑）、Q7（減資）、Q13（資金不足檢核口徑）。
