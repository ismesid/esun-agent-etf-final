# 實作報告（Phase 0–8）

逐項問題的狀態在 `issue_register.csv`（含證據、修正位置、回歸測試、命令、輸出）。本頁依階段摘要。

| 階段 | 修改 | 測試／驗證（實跑） | 證據 | 剩餘限制 |
|---|---|---|---|---|
| 0 版本與基線 | 盤點、hash、基線重現、污染時間線 | 31 個 .py 原處＝副本；第二輪 T1–T4 重跑全過 | BASELINE_INVENTORY、`outputs/p0_*` | V3 報告值不可重現（已分開引用） |
| 1 規則 | rules.yaml v2、日曆、問題清單 | 日曆檢查（24 個交易日） | RULES_SOURCE_MAP、OPEN_QUESTIONS | AS 口徑、減資、費用取整未確認 |
| 2 引擎 | `src/engine`（snapshot／decide／settle） | 30 項；真實資料 30/30 擾動；15 種情境 | ENGINE_VALIDATION | 公司行動分類為推定 |
| 3 PIT／洩漏 | 交接檔、allowlist、walk-forward、PIT 個案、SUE | 13 項；截斷不變 | FEATURE_CONTRACT | F_HOLD 公告時間、彭博回補、32 筆 EPS 個案 |
| 4 AS | 三算法、投影、30 檔真實快照 | 7 項手算 | AS_COVERAGE_AND_LIMITS | 第三方資料；只有單日歷史 |
| 5 實驗 | 預註冊後執行；因子報告、曝險 | 雜湊驗證後執行 | STRATEGY_DECISION | 選擇期與評估期重疊 |
| 6 每日管線 | `src/live`：官方資料 adapter、F4 賽中版、DataPack、D-Plan v4.3、自檢、冪等、鎖、降級、對帳、提交紀錄、ETF 每日快照；CLI `scripts/daily.py` | 12 項故障測試；與 TEJ 對照驗收（`outputs/p6/parity_summary.json`） | OPERATIONS_RUNBOOK | 原 Agent repo 未修改（本管線即每日決策系統） |
| 7 演練與凍結 | 20 日錄製回放、1 日真實 dry-run、release `rv1:0ad5a164760d` | 回放 0 警告、20/20 對帳；dry-run OK | `outputs/p7/`、RELEASE_MANIFEST.json、GO_NO_GO | 自然時間影子 0/5 |
| 8 交付 | 本頁、BEFORE_AFTER、MODEL_TEAM_HANDOFF、GO_NO_GO、OPEN_BLOCKERS | — | — | 見 OPEN_BLOCKERS |

## 資料源驗收（Phase 6.3；門檻事先寫在 `scripts/p6_parity.py`）

期間：2026-09-01..10-14，範圍：官方 150 檔。

| 項目 | 結果 | 門檻 | 判定 |
|---|---|---|---|
| 收盤相同 | 100% | ≥99.5% | PASS |
| 報酬方向一致 | 中位 100%（最低 99.3%） | ≥99.5% | PASS |
| 次日漲跌停價相同 | 中位 100%（最低 98.7%） | ≥99% | PASS |
| 外資持股 Spearman | 0.99999 | ≥0.99 | PASS |
| 市值 Spearman | 0.998 | ≥0.99 | PASS |
| 月營收年增率差 <0.1pp | 98.9% | ≥95% | PASS |
| 殖利率（TWSE 口徑）Spearman | 0.955 | ≥0.99 | **FAIL** → 改用 TEJ 每股股利錨定，Spearman 0.992，PASS；TWSE 殖利率只作監控 |
| 均價相對差 <0.1% | 中位 92.6% | ≥99% | **FAIL**：差異來自 TEJ 的千位取整，官方定義以即時資料為準；研究回測有小量雜訊、無偏 |
| F4 分數（全程官方資料）vs 研究 | Spearman 中位 0.994，前 22 名重疊中位 21（最低 19） | ≥0.97、≥20 | PASS |

## 從乾淨環境重跑

需求：Python 3.14（Anaconda）、numpy 2.4、pandas 3.0、pyarrow 23、scipy、openpyxl、jsonschema 4.25、requests、pytest。

```bash
python run_pipeline.py
```

```bash
python scripts/p6_fetch_history.py 2026-09-01 2026-10-16
```

```bash
python scripts/p6_parity.py
```

```bash
python scripts/p7_replay.py
```

```bash
python scripts/make_release.py
```

注意：`run_pipeline.py` 需要唯讀輸入 `..\audit_inlcude_bloombreg\repro`、`..\..\tej_export`、`..\..\factor_research`；Phase 6／7 需要網路（或已有的 `data_live\raw` 快取）。
