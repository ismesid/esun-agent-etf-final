# remediation_v1：V3 因子系統修復版與每日決策管線（Phase 0–8）

依 `examination/CLAUDE_AUDIT_REMEDIATION_PROMPT.md` 執行。原始資料、原策略程式、原審計輸出全部唯讀；所有新程式與輸出都在本資料夾。沒有執行任何 git 操作，沒有送出任何競賽資料。

## 先讀

0. `GO_NO_GO.md`：目前能不能上線（研究 GO；每日管線 dry-run GO；正式部署 CONDITIONAL GO）與 `reports/OPERATIONS_RUNBOOK.md`（每日怎麼操作）
1. `reports/STRATEGY_DECISION.md`：結論（保留 F4、不換 S4、選擇機制沒有可證明的增益）
2. `ERRATA_APPLIED.md`：16 項舊說法的更正
3. `IMPLEMENTATION_REPORT.md`、`BEFORE_AFTER.md`、`MODEL_TEAM_HANDOFF.md`、`OPEN_BLOCKERS.md`（Phase 8 交付）
4. `issue_register.csv`：54 項問題（VERIFIED 44、BLOCKED_EXTERNAL 6、IMPLEMENTED_UNVERIFIED 2、DEFERRED 2）

## 各階段交付

| 階段 | 交付 | 驗收 |
|---|---|---|
| 0 版本與基線 | `BASELINE_INVENTORY.md`、`baseline_metrics.csv`、`outputs/p0_inventory.json`（全部輸入的 hash） | 31 個 .py 原處與副本 sha256 相同；第二輪 T1–T4 重跑全過；V3 報告值不可重現（+1.75% vs +2.17%），已分開引用 |
| 1 規則契約 | `configs/rules.yaml`（rules-v2）、`reports/RULES_SOURCE_MAP.md`、`reports/OPEN_QUESTIONS.md`、`outputs/p1_trading_calendar.csv` | 每項附 status 與條款；納入 2026-10-18 的官方問答、DataPack v4.3、指南 v4.3、後台說明 |
| 2 引擎 | `src/engine/`、`reports/ENGINE_VALIDATION.md`、`outputs/p2/` | 30 項合成測試；真實資料 30/30 日擾動後委託 hash 相同；15 種情境 |
| 3 PIT／洩漏 | `outputs/p3/handoff/`、`reports/FEATURE_CONTRACT.md`、`outputs/p3/fold_manifest.csv`、`pit_case_closure.csv`、`sue_audit.json` | 13 項測試（allowlist、成熟標籤、2018/7、walk-forward 時序、截斷不變） |
| 4 AS | `outputs/p4/`、`src/compliance/`、`reports/AS_COVERAGE_AND_LIMITS.md`、`evidence/etf_snapshots_20261018/` | 7 項手算測試；30 檔真實快照；三算法最小 AS ≥ 0.265 |
| 5 實驗 | `reports/EXPERIMENT_PREREGISTRATION.md`（sha256 61036d42…，先於結果）、`outputs/p5/`、`reports/STRATEGY_DECISION.md` | 48 季主要窗、17 季已查看窗、成本敏感度、消融、曝險 |

## Phase 6–8

| 階段 | 交付 | 驗收 |
|---|---|---|
| 6 每日管線 | `src/live/`（官方資料 adapter、F4 賽中版、DataPack、D-Plan v4.3 與自檢、對帳、提交紀錄）、`scripts/daily.py`、`reports/OPERATIONS_RUNBOOK.md` | 12 項故障測試；資料源與 TEJ 對照驗收（`outputs/p6/`） |
| 7 演練與凍結 | `scripts/p7_replay.py`、`runs/2026-10-19/`（真實 dry-run）、`RELEASE_MANIFEST.json`、`releases/` | 20 日回放 0 警告；release `rv1:0ad5a164760d` |
| 8 交付 | `IMPLEMENTATION_REPORT.md`、`BEFORE_AFTER.md`、`MODEL_TEAM_HANDOFF.md`、`GO_NO_GO.md`、`OPEN_BLOCKERS.md` | — |

每日操作（詳見 RUNBOOK）：

```bash
python scripts/daily.py fetch --date 2026-10-23
```

```bash
python scripts/daily.py run --trade-date 2026-10-27 --first-day
```

`reports/PHASE6_8_PROPOSAL.md` 是原提案。實作與提案的差異：沒有修改原 Agent repo，每日決策由本管線產生（官方答覆：不呼叫 LLM 的系統化策略也可以）。

## 重跑

```bash
python run_pipeline.py
```

依序執行全部步驟（約 20–30 分鐘）。各步日誌寫到 `outputs/pipeline_logs/`；所有檔案雜湊在 `manifest.json`。

## 核心介面（研究與未來 Agent 共用）

```python
from src.engine.snapshot import build_asof_snapshot   # 只含 ≤ d 的唯讀資料
from src.engine.decide import decide, EngineConfig, LedgerState   # 官方下單公式＋事前預算 → FrozenOrders(sha256)
from src.engine.settle import settle                  # 唯一讀 d+1 的層：官方成交、公司行動、驗證、作廢回沖
from src.compliance.active_share import active_share  # 前 15 大、三算法
from src.compliance.projection import project         # 現金、檔數、單股、AS 聯合投影
```
