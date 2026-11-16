# 因子篩選

從 235 個候選因子（價量 197、法人 25、營收 13）經過篩選漏斗，選出團隊正式策略 **F4**：

| 因子 | 意義 |
|---|---|
| DY | 現金殖利率 |
| F_HOLD | 外資持股比率 |
| REV_YOY_Z | 月營收驚喜 |
| CNTD60 | 60 日上漲天數比例 |

## 目前有的

| 位置 | 內容 | 負責 |
|---|---|---|
| `候選池資料/` | ETF 主題候選池（AI 硬體 89 → 104 家）、因子候選池 | TyrannosaurusR |
| `策略檢驗/` | F4 的 λ2（指數傾斜強度）預先登記與結果 | TyrannosaurusR |

## 待補

**因子庫與篩選漏斗的程式和報告**（`00_load_xlsx.py` ～ `13_export.py`、`funnel_config.py`、`inlcude_bloombreg/` 等）不在舊 repo 裡，目前只在 Linda 的本機（`factor_research/`、`Yushan_Project_1017/`、`examination/`）。作者和要放哪個版本確認之後再補進來。
