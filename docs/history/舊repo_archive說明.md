# archive：已封存的研究、文件與早期版本（2026-10-20 整理）

這裡的東西**都不在每天產生 D-Plan 的路徑上**。正式系統是 `remediation_v1/` 加上 `TZZ/系統建置/`，入口是 repo 根目錄的 [系統交付文件_20261020.md](../系統交付文件_20261020.md)。整理的計畫、測試與驗收記錄在 [專案整理計畫_20261019.md](../專案整理計畫_20261019.md)。

**沒有刪除任何檔案**，只用 `git mv` 搬家（整理前的回復點是 commit `f358caa`）。搬移時**保留了原本的相對層級**：`TZZ/X` → `archive/TZZ/X`、`joyce's mvp` → `archive/joyce's mvp`。所以程式彼此靠相對路徑找到對方的地方都不用改（例如 `parents[3] / "joyce's mvp"`、`HERE.parent / "圖譜資料"`），凍結的程式一個字都沒動。

## 搬移對照

| 原路徑 | 新路徑 |
|---|---|
| `TZZ/圖譜資料/`（含被忽略的 `raw/` 約 7.8 GB、`_backup_v1/v2_20261018/`） | `archive/TZZ/圖譜資料/` |
| `TZZ/圖譜特徵/` | `archive/TZZ/圖譜特徵/` |
| `TZZ/策略檢驗/` | `archive/TZZ/策略檢驗/` |
| `TZZ/候選池資料/` | `archive/TZZ/候選池資料/` |
| `TZZ/research/` | `archive/TZZ/research/` |
| `TZZ/骨架整理/`、`TZZ/設計與理論筆記/`、`TZZ/會議記錄/` | `archive/TZZ/` 下同名 |
| `TZZ/交接文件.md`（已過期）、`TZZ/ETF主題企劃書.md`、`TZZ/因子篩選改善方向.md`、`TZZ/專案現況與參賽差距_20261018.md`、`TZZ/資料抓取交接文件.md` | `archive/TZZ/` 下同名 |
| `TZZ/圖探勘_v2檢定與供應邊補資料交接.md`、`圖探勘_上線系統規劃.md`、`圖探勘_圖譜有效性報告.md`、`圖探勘_多關係圖建置交接.md`、`圖探勘_年報與重大訊息收尾交接.md`、`圖探勘_重大訊息定稿與稀疏度盤點交接.md`、`圖探勘交付文件.md`、`圖探勘交接文件.md` | `archive/TZZ/` 下同名 |
| `joyce's mvp/`、`Linda's idea/`、`system/`（含被忽略的 `.env`） | `archive/` 下同名 |
| `給guaisme的AI_資料交接與整合需求.md` | `archive/給guaisme的AI_資料交接與整合需求.md` |
| `系統交付文件_20261019.md`（10/20 晚被 `系統交付文件_20261020.md` 取代） | `archive/系統交付文件_20261019.md`（內文的相對連結以 repo 根目錄為準，從這裡點會打不開） |
| `remediation_v1.zip`（含 guaisme 的 `.env`、`.git`） | 移出 repo：`D:\esun-agent-fund\_received\remediation_v1_20261019.zip` |

**留在原位的**：`remediation_v1/`、`text_mining/`（gracee1109 還在 main 上更新）、`TZZ/系統建置/`、`TZZ/競賽繳交/`、`TZZ/比賽官方文件/`、`TZZ/隊友給的資料/`（`D:\esun-agent-fund\tej_export` 目錄連結的目標）、`TZZ/每日交易系統上線規劃.md`。

## 舊東西在新位置怎麼跑（10/20 實測）

| 目的 | 指令（PowerShell，Python 用 `C:\Users\E2546\AppData\Local\Python\bin\python.exe -X utf8`） | 結果 |
|---|---|---|
| 圖探勘測試 | 在 `archive\TZZ\圖譜特徵`：`python -X utf8 -m pytest -q -p no:cacheprovider` | 72 過 |
| walk-forward 重現閘門 W1、W2 | 在 `archive\TZZ\圖譜特徵`：`python -X utf8 wf_graph.py --rv D:\esun-agent-fund\examination\remediation_v1 --check-only`（**會覆寫** `outputs/wf_v1/check.log`，先備份） | replication PASS |
| 凍結雜湊 | 四份圖特徵預登記、walk-forward v1／v2、λ2 預登記的雜湊表，以及 3 個 `PREREG_SHA256.txt` | 84 項全部相符 |
| `system/` 測試 | 在 `archive\system`：`python -X utf8 -m pytest -q -p no:cacheprovider` | 37 過、1 失敗（見下面 E4） |

圖探勘上線規劃（`圖探勘_上線系統規劃.md`）裡「未來可能做」的終審窗 S0／S8，以及每日圖研究管線，**如果要做，在 `archive/TZZ/圖譜特徵` 裡執行**。試驗帳本從 68 起算，先登記再跑。以前的禁令照舊：不要重跑 `nodedata.build_long`、`trial_long.py`、`make_report_long.py`；`raw/` 裡的東西都不要動。

## 已知斷點（整理時刻意不修）

| # | 狀況 | 為什麼不修／怎麼處理 |
|---|---|---|
| E1 | `TZZ/圖譜特徵/tests/test_wf_graph.py` 原本用 `parents[3]` 找 repo 根目錄的 `remediation_v1`，搬家後要多一層 | **已改**成 `parents[4]`（這個測試檔沒有被記雜湊）。這是這次整理唯一改到的 archive 檔案 |
| E3 | `archive/TZZ/圖譜特徵/export_wf_factors.py`（凍結，不能改）重跑時會找 `archive/TZZ/隊友給的資料/tej_export/extra_codes_110.txt`，但那個資料夾留在 `TZZ/` | 它的輸出 `outputs/graph_factors_wf_v1.parquet` 已凍結，不需要重跑；測試也用不到。真的要重跑的話，先建目錄連結：`cmd /c mklink /J "archive\TZZ\隊友給的資料" "TZZ\隊友給的資料"`（要先把這個路徑加進 `.gitignore`），用完就刪 |
| E4 | `archive/system/tests/test_pipeline_and_validation.py::test_official_positive_example_passes_v4_3_schema` 用 `parents[2]/TZZ/競賽繳交` 找官方範例，現在會找到 `archive/TZZ/競賽繳交`（不存在） | `system/` 已不維護。整理前 38 過，整理後 37 過、這 1 項失敗 |
| E7 | archive 裡的舊文件有 26 條連結指向留在原位的東西（`競賽繳交/`、`比賽官方文件/`、`隊友給的資料/`、`remediation_v1/`、`每日交易系統上線規劃.md`），現在打不開 | 歷史文件，不改內容。要找目標的話，把路徑裡的 `archive/` 拿掉就是它現在的位置。出處：`research/30`（4 條）、`research/31`（1）、`交接文件.md`（6）、`圖探勘_上線系統規劃.md`（1）、`專案現況與參賽差距_20261018.md`（5）、`設計與理論筆記/架構設計草案_v0.md`（1）、`骨架整理/modules/M1`（4）、`M6`（2）、`M7`（2）。另外有 25 條是整理前就已經壞的連結 |
| E10 | `*.log`（例如 `圖譜特徵/outputs/wf_v1/check.log`、`run.log`）被 `.gitignore` 擋，不在 git 裡 | 已跟著資料夾搬過來；整理前後的檔案清單（89,431 個檔）逐一比對 sha256，確認都在 |

其他：
- `joyce's mvp/`、`Linda's idea/` 的測試在這台機器本來就跑不完整：缺 `google.adk`；`etf_agent` 沒有安裝成套件。搬家前後結果一樣。
- 搬過來的 `__pycache__` 已刪除（被忽略、會自動重建）。`圖譜資料/raw/` 裡另外有 2 個 `__pycache__`，因為 `raw/` 是受保護的資料夾，沒有動。
- `.gitignore` 的規則改成 `**/圖譜資料/raw/`、`**/圖譜資料/_backup_*/`，所以搬到這裡之後仍然有效。
