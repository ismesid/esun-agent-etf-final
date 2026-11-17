# data/：原始資料（只放本機，不進 git）

這個資料夾除了本說明檔，其他內容都被 `.gitignore` 排除，**永遠不會被 push**。

原因有三個：
- 有授權限制：TEJ。（彭博資料不收錄。）
- 有著作權：新聞全文。
- 檔案太大：圖譜原始資料約 7.8 GB。

## 結構（規劃）

| 位置 | 內容 | 來源 | 狀態 |
|---|---|---|---|
| `tej/` | TEJ 面板 `panel.pkl`（2018-01-02 ～ 2026-10-14）等 | 2026-10-21 隊友打包（本機 `examination/audit_inlcude_bloombreg/repro/factor_research/panel.pkl`，只有 TEJ 欄位） | 已放入 |
| `competition_live/` | 比賽期間的每日資料、Claude 研究紀錄、新聞快照、排程紀錄 | 隊友電腦 `D:\esun-agent-fund`（2026-10-15 以後新增的部分） | **已放入（第一次交付）**：`competition_live/esun-agent-fund_since20261015_20261117/`，解壓後 22,476 個檔、2.55 GB。來源 zip 1,564,377,330 bytes，SHA-256 `f408a786779652024d9487f00180eba39989953f9520942dadf3417d0788a9d7`，11/17 核對相符。打包時間 11/17 00:47–01:35，內容與排除項目見包內 `INVENTORY.md`。含 TEJ 授權資料。第二次交付在 11/27 之後 |
| `graph_raw/` | 圖探勘原始資料 | 隊友電腦 | 待決定要不要拿 |
| `factor_research_round3/` | 因子漏斗第三輪的因子值檔（`features_selected_part*.csv.gz`） | 本機 `Yushan_Project_1017/factor_research/` | 已放入 |
| `derived/` | 分析產生的大檔，依 `analysis/NN_名稱/` 分子資料夾 | 自己產生 | — |

## 規則

- 每份資料放進來時，在上表記下來源、日期範圍，以及壓縮檔的 SHA-256（隊友的 `INVENTORY.md` 會附）。
- 原始資料只讀不改；處理過的版本放 `derived/`。
