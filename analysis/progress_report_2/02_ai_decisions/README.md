# 02 AI 決策檢視

| 項目 | 內容 |
|---|---|
| 負責 | Linda Lin |
| 開始日期 | 2026-11-17 |
| 狀態 | 操作定義已定（計算前 commit） |

## 1. 問題

正式系統裡的 Claude（事件層＋文字層）每天做了什麼？有沒有改變委託？事後看對不對？

## 2. 資料

`PACK` ＝ `data/competition_live/esun-agent-fund_since20261015_20261117/`，`RV` ＝ `PACK/repo_資料探勘/remediation_v1/`。

- **送件 run**：`RV/runs/<T>/<id>/`，有 `upload/*submit_submitted.png` 的才算送件。10/28 有兩個送件 run（19:52 與 22:08），以較晚的 `361cfe8a5f03` 為準，兩個都檢查。
- **送件 run 用的研究**：`event_overlay/summary.json` 的 `research_dir`（例：10/27 → `research/2026-10-27/draft_203821`）。研究資料夾有 `proposal.json`（論點卡、`layer_A`、`layer_B`、`lift`）、`pack.json`（候選 40 檔與證據）、`meta.json`（文件數、token）、`llm_calls/`。
- **委託**：`event_overlay/orders_F4.json`（F4 原始）vs `orders_AI.json`（AI 介入後），另核對 `frozen_orders.json`（實際送出）。
- **文字層**：同一 run 的 `template_D-Plan_*.json`（程式模板）vs `D-Plan_*.json`（送件版）。
- 研究存檔總計：32 份研究資料夾、84 個 `llm_calls` 檔（與「84 次呼叫」相符）。

計算前已看到的事實（只看檔案結構時發現，不是分析結果）：所有研究存檔的 `layer_A`、`layer_B`、`lift` 都是空的；論點卡的 `proposed_action` 只有 `NO_CHANGE` 與 `HOLD`。

## 3. 方法與 4. 判斷標準

照 [progress_report_2/README.md](../README.md) 的「02 AI 決策檢視」，標準 2-1、2-2 不重抄。以下是計畫沒寫到、計算前補定的操作定義。

### 步驟 1：AI 做了什麼
每個送件日報：候選檔數（`pack.companies`）、證據文件數（`meta.n_docs`）、呼叫數與 token（`meta.budget`）、論點卡數與 `proposed_action` 分布、A／B／LIFT 數、程式採用與拒絕數（`summary.accepted`、`summary.rejected`）、狀態（`OK`／`DEGRADED`）與失敗原因。未送件的研究存檔另列總數，不併入。

### 步驟 2：有沒有改變委託（標準 2-1）
逐日比對 `orders_F4.json` 與 `orders_AI.json` 的每一筆（代號、方向、股數、價格），另核對 `orders_AI.json` 與 `frozen_orders.json` 一致。

### 步驟 3：事後對不對（標準 2-2）
- A／B 提案數為 0 → 標準 2-2 無樣本，命中率不計算；「AI 提案全部採用」的假設情境與實際相同，差 0。
- **探索性補充（不下結論）**：送件研究裡的論點卡（`NO_CHANGE`、`HOLD`），以（交易日 T、代號）去重，報之後 1、5 個交易日的異常報酬分布（平均、中位數、負值比例、最差 5 筆）。`NO_CHANGE` 不是方向預測，所以**不算命中率**。
- **異常報酬**：AR ＝ 實際含息報酬 − (α ＋ β × 市場報酬)，期間 T−1 收盤到 T＋h−1 收盤（h＝1、5），超過 11/16 的不算。
  - α、β：TEJ 到 10/14 的最後 120 個交易日，個股 `ret_adj` 對市場報酬做 OLS。
  - **市場報酬**：估計窗口沒有 E0 的歷史日報酬，用 **TEJ 150 檔市值加權（前一日市值為權重）** 代理；比賽期用 01 的 E0 日報酬（`01_performance/outputs/benchmarks_daily.csv` 的 `ret_e0`）。敏感度：兩段都用 150 檔市值加權（比賽期為 `ret_capw150`）。04 沿用同一做法。
  - 比賽期個股報酬：01 的 `e0_rebuild.build_market()` ＋ `step3.period_returns()`（含息）。
- 另查 01 推論 2 的四檔（2360、3037、2383、2303）：每個送件日是否在候選 40 檔、有幾則證據、有沒有論點卡、卡片動作。

### 步驟 4：文字層
對每個送件日，逐欄比對模板與送件版的文字欄位（`observations`、`market_view`、`inferences`、`decisions`、`no_trade_decisions` 底下的字串；不含 `agent_metadata`），只看有改動的欄位，以規則分類（一欄可同時屬於「補充事實」與「新增判斷」）：
- **補充事實**：送件版出現模板該欄沒有的數字（含小數、百分比、日期）或 4 位代號。再分「在當天模板任一欄找得到」與「模板裡找不到」（後者另列，供人工檢查是否有出處）。
- **新增判斷**：下列判斷用語在送件版出現的次數多於模板：代表、顯示、屬、類型、符合、一致、理念、研判、可能、將、仰賴、依賴、支撐、集中、風險、影響。
- **改語氣**：有改動，但不屬於上面兩類（含只改標點、空白）。
- 另核對 `orders`、`decisions` 的數值欄位兩版完全相同（文字層不能改委託）。
- **退回模板的日子**：`agent_metadata.model_provider` 不是 `anthropic`，或送件版文字與模板相同，另外標示。

### 步驟 5：跟 04 對照
04 尚未做；比賽期沒有 A／B，04 完成後只能對照 `NO_CHANGE`／`HOLD` 卡片，屆時補。

### 步驟 6：缺口
T＝11/12～11/17 的事件研究失敗（`DEGRADED`），不算 AI 參與，在所有表格另外標示；11/17 的委託在 11/16 收盤之後，只列在步驟 1、2。

---

## 5. 結果

（計算後填）

## 偏離紀錄

| 日期 | 偏離 | 原因 |
|---|---|---|
| 2026-11-17 | 步驟 3 增加論點卡（`NO_CHANGE`／`HOLD`）的探索性事後檢查，不下結論 | 比賽期 A／B 為 0，標準 2-2 無樣本；補充描述 AI 看過但沒動作的股票之後的走勢 |
| 2026-11-17 | 估計窗口的市場報酬用 TEJ 150 檔市值加權代理 E0 | 沒有 E0 的歷史日報酬；附兩段都用 150 檔市值加權的敏感度 |
