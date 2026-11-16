# 因子篩選

從 237 個候選因子，經過篩選漏斗和後續檢驗，選出團隊正式策略 **F4**：

| 因子 | 意義 |
|---|---|
| DY | 現金殖利率 |
| F_HOLD | 外資持股比率 |
| REV_YOY_Z | 月營收驚喜 |
| CNTD60 | 60 日上漲天數比例 |

| 位置 | 內容 | 負責 |
|---|---|---|
| [funnel/](funnel/README.md) | 因子庫與篩選漏斗，第六輪 v2（2026-10-15，**以此為準**）：時點正確股票池、`funnel_config.py` 定義各關卡。`_舊版/` 是被取代的程式 | guaisme（Joyce） |
| [funnel/round3_20261014/](funnel/round3_20261014/README.md) | 較早的第三輪（加入月營收，235 個候選、選出 44 個）的程式、報告與結果表 | guaisme（Joyce） |
| `候選池資料/` | ETF 主題候選池（AI 硬體 89 → 104 家）、因子候選池 | TyrannosaurusR |
| `策略檢驗/` | F4 的 λ2（指數傾斜強度）預先登記與結果 | TyrannosaurusR |

## 沒有放進來的

- **彭博相關的漏斗版本**（`inlcude_bloomberg/`）和彭博資料：依團隊決定不收錄。
- **第三輪的因子值檔** `features_selected_part*.csv.gz`（約 45 MB）：放在本機 `data/factor_research_round3/`。
- **TEJ 原始資料和面板** `panel.pkl`：授權資料，放在本機 `data/`。

## 來源

不在舊 repo 裡，是從 Linda 本機複製的（2026-11-16）：
- `funnel/` ← `Documents/Data Mining/factor_research/`（2026-10-21 打包版），排除 `inlcude_bloomberg/`
- `funnel/round3_20261014/` ← `Documents/Data Mining/Yushan_Project_1017/factor_research/`（2026-10-17），排除 `.gz`
