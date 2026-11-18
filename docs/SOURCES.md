# 檔案來源對照

本 repo 的內容都是從舊 repo [TyrannosaurusR/DataMiningFinalProject2026](https://github.com/TyrannosaurusR/DataMiningFinalProject2026) 原樣複製，再重新分類，檔案內容沒有修改。複製於 2026-11-16。

| 來源分支與 commit | 說明 |
|---|---|
| `system-skeleton` @ `0ee27fd`（2026-10-29） | 下表大部分內容 |
| `system-skeleton` @ `d7e397d`（2026-11-17） | 11/17 同步：`0ee27fd..d7e397d` 的全部變動（517 個檔案），照下表的路徑對照套用。包括 10/30–11/17 的送件紀錄、改走 Claude Code CLI 的程式（release `rv1:8228e1d6ee2b`）、週報腳本、AI 支線交接、期中報告簡報 |
| `system-skeleton` @ `a8fffaa`（2026-11-18） | 11/18 同步（TyrannosaurusR）：`d7e397d..a8fffaa` 的全部變動（43 個檔案），照下表的路徑對照套用。包括排行榜全部頁數（`fetch_official.py`）、19:10 官方數據排程、平台官方數據快照 10/26–11/17、T=11/18 送件紀錄、交接文件 |
| `linda/model-experiments-p9-p12` @ `2169bd3` | 只取 Linda 在 `a1e110f` 之後新增的 139 個檔案，全部是新增、沒有修改既有檔案 |

`codex/joyce-mvp-snapshot` 裡的 `Linda's idea/`、`joyce's mvp/` 和 `system-skeleton` 的 `archive/` 版本逐檔比對完全相同，所以不另外複製。

## 新位置 ← 舊位置

| 新位置 | 舊位置（`system-skeleton`，另外註明的除外） |
|---|---|
| `competition/` | `remediation_v1/`（整個資料夾，保持可執行的相對路徑） |
| `competition/ops/` | `TZZ/系統建置/` |
| `docs/competition_rules/` | `TZZ/比賽官方文件/`、`TZZ/競賽繳交/`（`我方繳交/` 除外） |
| `results/submitted_documents/` | `TZZ/競賽繳交/我方繳交/` |
| `results/platform_official/` | `TZZ/競賽繳交/平台官方數據/`（11/18 新增；本機 `D:\esun-agent-fund\official\` 的複本） |
| `docs/system/` | 根目錄的 `系統交付文件_20261020.md`、`事件層上線計畫_20261023.md`、`Session操作規則_比賽期間.md`；`TZZ/每日交易系統上線規劃.md` |
| `docs/handoffs/` | 根目錄的 `交接文件_*.md`、`給guaisme_*.md`；`archive/給guaisme的AI_資料交接與整合需求.md` |
| `analysis/progress_report_1/` | 根目錄的 `期中報告/`（簡報、講稿、素材，`d7e397d`）和 `期中簡報_內容整理.md` |
| `docs/history/` | 根目錄的 `README.md`→`舊repo_README.md`、`CLAUDE.md`→`舊repo_CLAUDE.md`、`專案整理計畫_20261019.md`；`archive/README.md`→`舊repo_archive說明.md`、`archive/系統交付文件_20261019.md` |
| `docs/design/` | `archive/TZZ/設計與理論筆記/`、`archive/TZZ/骨架整理/`、`archive/TZZ/` 的 `ETF主題企劃書.md`、`交接文件.md`、`資料抓取交接文件.md`、`專案現況與參賽差距_20261018.md`、`因子篩選改善方向.md` |
| `docs/meetings/` | `archive/TZZ/會議記錄/` |
| `research/01_factor_screening/` | `archive/TZZ/候選池資料/`、`archive/TZZ/策略檢驗/` |
| `research/01_factor_screening/funnel/` | **不在舊 repo**：Linda 本機 `factor_research/`（2026-10-21），排除 `inlcude_bloomberg/` |
| `research/01_factor_screening/funnel/round3_20261014/` | **不在舊 repo**：Linda 本機 `Yushan_Project_1017/factor_research/`（2026-10-17），排除 `.gz` |
| `research/08_v3_second_opinion/` | **不在舊 repo**：Linda 本機 `Yushan_Project_1017/examination/second_opinion_20261017/`（2026-10-17，Linda 用 Codex 產生，依本機 Codex 對話紀錄判定） |
| `research/09_ai_branch/` | **不在舊 repo**：隊友 11/17 資料包的 `esun-agent-fund/ai_branch/`（不在任何 git repo）。排除 `runs/`、`cache/`、`revtest/runs/`、`revtest/cache/`、`research/manager_behavior/raw/`、`docs/`、log，這些留在本機 `data/` |
| `research/03_model_experiments/` | `linda/model-experiments-p9-p12` 分支的 `remediation_v1/` 底下新增的檔案（保持原相對路徑） |
| `research/04_text_mining/` | `text_mining/` |
| `research/05_graph_mining/` | `archive/TZZ/圖譜特徵/`、`archive/TZZ/圖譜資料/`、`archive/TZZ/圖探勘*.md` |
| `research/06_risk_flags/` | `TZZ/風險旗標檢驗/` |
| `research/07_literature_survey/` | `archive/TZZ/research/` |
| `prototypes/linda_idea/` | `archive/Linda's idea/` |
| `prototypes/joyce_mvp/` | `archive/joyce's mvp/` |
| `prototypes/system_skeleton/` | `archive/system/` |

## 沒有複製的

- 舊 repo 根目錄的 `.gitignore`：改寫成本 repo 自己的版本。
- 被舊 repo `.gitignore` 排除的資料：例如 `圖譜資料/raw/`、`TZZ/隊友給的資料/`、新聞快照、Claude 研究紀錄。這些放在本機 `data/`，見 [data/README.md](../data/README.md)。
- `__pycache__/`。
- 彭博相關的程式與資料（依團隊決定不收錄）。文件和檢驗紀錄裡提到彭博的文字、因子名稱（例如 `SUE_BBG`）、檔名與雜湊保留，因為那是紀錄的一部分，不含彭博資料。

## 已知斷掉的相對路徑

研究資料夾換了位置，所以裡面有些程式用相對路徑找其他資料夾會找不到，例如圖探勘找 `remediation_v1`、文件裡的連結。這些研究已經凍結，不修改原檔；要重跑的話，到舊 repo 的對應 commit 執行。
