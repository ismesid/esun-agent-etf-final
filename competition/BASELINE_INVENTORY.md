# Phase 0：版本、資料、基線與污染時間線

建立：2026-10-18（Asia/Taipei）。本檔只陳述可追溯的事實；「本次實跑」與「舊報告數字」分開列。

## 1. 版本識別（不可混用績效）

| 代號 | 位置 | 性質 | 本輪角色 |
|---|---|---|---|
| R0 根目錄固定 150 版 | `factor_research\*.py`（funnel-v2，10/15） | 上游：面板、TEJ 因子、時點正確池名單 | 只讀；面板與 TEJ 因子由此產生 |
| R0' round6_official | `factor_research\round6_official\` | v1（比賽 150 檔篩選） | **不在範圍**（使用者原指示不審） |
| R1 含彭博版 | `factor_research\inlcude_bloomberg\`（v2-bbg，10/16） | 彭博因子＋漏斗 | 只讀 |
| R2 V3 | `factor_research\inlcude_bloomberg\v3_比賽回測\`（funnel-v3，10/17） | 本輪修復對象：`compbt.py`、`11_funnel_v3.py`、`13_export.py` | 只讀；以副本執行 |
| R2-copy 審計副本 | `examination\audit_inlcude_bloombreg\repro\factor_research\` | R0+R2 程式逐字複本＋重建 .pkl | 本輪所有資料讀取來源（唯讀） |
| R3 第二輪模擬器 | `examination\audit_inlcude_bloombreg_2ndo\scripts\exante_sim.py` | 事前張數參考實作 | 參考；不再當正式引擎 |
| A 正式 Agent | `esun-agent-fund\esun-agent-fund\`（git 分支 `codex/rehearsal-fundamentals-report`，HEAD 檔讀取，未執行 git） | Google ADK Agent＋Decimal 帳本 `src/competition/simulator.py`、`src/portfolio/active_share.py` | **Agent 目前不讀 V3 任何輸出**：`config/alpha_strategy.yaml` 是「transparent-baseline-1.0」（5/20 日動能、20 日波動），grep 無 `factor_research`／`SCORE_MAIN` 引用。Agent 接合屬 Phase 6（本輪只給提案） |
| V3.1 | `factor_research\include_bloomberg_V3.1\` | 空資料夾（10/17 12:28 建立） | 無內容 |

程式同一性（`scripts/p0_inventory.py` → `outputs/p0_code_identity.csv`）：R0 與 R2 的 31 個 .py 在原處與審計副本 **sha256 全部相同**。資料輸出（csv/gz/pkl）不同是因為副本重建（見 §3）。

## 2. 原始資料與環境

全部 hash、大小、修改時間：`outputs/p0_inventory.json`（rule 原文、TEJ 25 檔、彭博 10 檔、extra110 3 檔、重現 pkl 13 檔、Agent 官方文件／設定／引擎原始碼）。

- 執行環境：Anaconda Python 3.14.6、numpy 2.4.6、pandas 3.0.3、Windows 11（同一環境亦跑出第二輪結果）。
- 面板：2018-01-02 至 2026-10-14，260 檔（2026 官方 150 + 歷年前 150 大另 110 檔）。**2018 年以前沒有資料**（TEJ 匯出限制，STAT-008）。
- 本輪新發現可用欄位：TEJ 原始檔有 `次日開盤參考價` 與 `漲跌停`（`01_build_panel.py` 讀入但面板未保留）。Phase 2 以唯讀方式重讀，用於價格界限與公司行動事件帳。
- 缺：30 檔主動 ETF 持股（本機 0 筆；Agent 端 `accepted=0`）、官方股利／配股事件表、主辦方 FAQ／Slack 答覆。

## 3. 基線重現（本次實跑）

命令：`PYTHONDONTWRITEBYTECODE=1 python scripts/p0_baseline.py`、`python scripts/p0_t01_exante_tests_copy.py <repro v3 dir>`。輸出：`baseline_metrics.csv`、`outputs/p0_baseline.log`、`outputs/p0_t01/`。

| ID | 引擎 | 期間 | 年化 | 對受限市值加權超額 | 年換手 | 警告/無效日 | V3 報告值 |
|---|---|---|---|---|---|---|---|
| B1 | 原 compbt（隔日 VWAP 定張數） | 2018-07-04..2024-12-31 | 18.34% | +2.17% | 6.59 | 不適用 | 年化 17.92%、超額 +1.75% |
| B2 | exante_sim N=20、band 10% | 2018-08-02..2024-12-31 | 17.46% | +2.24% | 6.46 | 0/0 | — |
| B2' | exante_sim N=22 | 同上 | 17.42% | +2.20% | 6.47 | 0/0 | — |

- B1 與 V3 報告值差 0.42 個百分點：與原審計 BT-007 相同（折外 2020 折主要因子因 CNTD60 同值排序不同）。**舊報告數字與本次實跑分開引用**；V3 報告值不可重現。
- 第二輪 T1–T4 在副本上重跑全部 PASS（`outputs/p0_t01/t01_exante_tests.csv`）。
- B2 仍是 `dividend="reinvest"`、公司行動以報酬差推估、未含 AS：**不是官方結算績效**（見 ERRATA_APPLIED.md）。

## 4. 污染時間線（研究者看過什麼、何時改了什麼）

來源：`funnel_config.py` 的 `TRIALS`、`factor_research\README.md`、`v3_比賽回測\README.md`、檔案修改時間。無直接證據者標 UNKNOWN。

| 時間 | 動作 | 看過的期間 | 證據 |
|---|---|---|---|
| 10/09 | 骨架 §3a 先驗族 10 個寫成 | 宣稱「未算任何 IC」；**無法獨立驗證**（UNKNOWN） | funnel_config `PRIOR` 註解 |
| 10/14 第一～四輪 | 197＋25＋13 個候選、多個組合；固定 150 與時點池比較 | **2018–2026 全期，含 2025–26**（README 第一～四輪表格列出 2025–26 超額） | README §第一～四輪 |
| 10/15 第五、六輪 | 四支柱手挑（後作廢）；funnel-v1→v2 改股票池（使用者 23:13 確認） | 全期 | README、TRIALS |
| 10/15 夜 | 彭博 20 個因子、3 組對照；`FREEZE_DATE=2026-10-15` | 全期 | TRIALS |
| 10/16 | 補抓彭博 110 檔 | — | `bloomberg\mkup` mtime |
| 10/17 | v3：產業內因子 14、**「家族大類」「頂部條件」看過 v2 在 2025–26 失敗後加入**、MOM A/B、λ×N 9 組 | 全期；開發期 7 折重複使用 | v3 README 第 7、114 行 |
| 10/17–18 | 審計、第二意見、複審（λ/N/帶寬/季節實驗） | 全期 | examination 各資料夾 |

結論：**沒有任何 2018–2026 的年份是乾淨的樣本外**。開發期折外（2018–2024）被 v1/v2/v2-bbg/v3 四版規則重複比較；2025–26 被看過多次且直接觸發 v3 規則修改。修正後的 walk-forward 只能消除「程式內的未來資訊」，不能消除研究者選擇偏誤。真正的前瞻資料自規則凍結（本輪預註冊 hash 時間）之後才算。

## 5. 問題對照表

`issue_register.csv`（由 `scripts/issue_register.py` 產生）：涵蓋主報告 BT/PIT/FAC/STAT/SUE、第二意見 S1–S20、複審新增項目，共 51 項（含本輪新發現 RM-17／18／19／25），每項有新 ID、原 ID、證據、修正位置、測試、狀態。
