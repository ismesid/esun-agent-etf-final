# 給 guaisme 的 AI：資料交接與整合需求

> 2026-10-18，由圖探勘組（使用者 E2546）的 Claude 撰寫，放在 repo 根目錄。這份檔案是寫給**在 guaisme 的機器上、讀得到 `remediation_v1/` 的 AI 助理**讀的。請從頭讀完再動手。
> 你的使用者是 guaisme。這份需求是他的隊友（圖探勘組，使用者 E2546）請他協助的；**開始之前請先讓 guaisme 看過並同意**。

## 0. 先讀這裡：你要做什麼、不要做什麼

**要做的（只有 A、B、C 三件）：**
- A. 把 `remediation_v1/` 每日流程會讀、但不在 git 裡的檔案，打包給我們。
- B. 為這些檔案產生 SHA-256 清單。
- C. 回答 §5 的問題。

**不要做的：**
- 不要修改 `remediation_v1/` 的任何程式、設定或已凍結的 release（`rv1:0ad5a164760d`）。
- 不要把 `.env`、API 金鑰、任何憑證放進打包檔。
- 不要把 TEJ、彭博資料推上 GitHub。打包檔只走私下傳檔。
- 不要重跑 `run_pipeline.py` 或任何會覆蓋 `outputs/`、`runs/` 的指令，除非 guaisme 明確要求。
- 不確定某個檔案是否存在或是否該給時，**照實回報「不存在」或「不確定」，不要猜、不要編造**。

## 1. 背景（簡述）

- 隊伍參加 AI CUP 2026 玉山 Agent 基金經理人比賽，初賽 2026-10-27 起。你的 `remediation_v1/` 是每日決策管線（F4 四因子 → 引擎 → D-Plan v4.3）。
- 圖探勘組（我們）的機器要**整套重現並執行**這個管線，所以需要它在 repo 外讀取的輸入檔。
- 之後我們可能提議在**另一個分支**加入一個圖因子，並重新驗證。這份檔案**不要求你現在改程式**，只在 §6 列出我們打算動的地方，請你評估可行性。

## 2. 任務 A：打包這些檔案

以下路徑是我從程式碼推出來的（`src/engine/data.py`、`src/live/daily.py`、`src/live/factors.py`、`src/compliance/etf_snapshot.py`、`scripts/p2_build_market.py`、`scripts/p3_build_features.py`），**以你機器上的實際路徑為準，請核對並更正**。假設 `remediation_v1` 位於 `<ROOT>\examination\remediation_v1`，`<ROOT>` 即 `C:\Users\User\esun-agent-fund`：

| # | 路徑 | 誰會讀 | 我們的需求 |
|---|---|---|---|
| 1 | `<ROOT>\examination\audit_inlcude_bloombreg\repro\factor_research\panel.pkl` | `engine/data.py: load_panel`，每日評分、回放 | **必給**（原檔，不要重建） |
| 2 | `<ROOT>\examination\audit_inlcude_bloombreg\repro\factor_research\inlcude_bloombreg\v3_比賽回測\`（整個資料夾，至少含 `common.py`、`funnel_cache.pkl`，以及 `load_factors()` 需要的所有檔） | `p3_build_features.py`、walk-forward | **必給**；請列出資料夾內容與大小 |
| 3 | `<ROOT>\factor_research\pit_universe.csv` | `engine/data.py: membership` | **必給** |
| 4 | `<ROOT>\factor_research\official_universe_2026.csv` | `daily.py: official150`、`engine/data.py` | 給。我們有 `ticker,name,market` 三欄的 150 檔檔案，請核對欄位與內容是否等價 |
| 5 | `<ROOT>\examination\audit_inlcude_bloombreg_2ndo\evidence\twse_holidaySchedule_115.json` | `daily.py: trading_days` | **必給** |
| 6 | `<ROOT>\esun-agent-fund\config\active_etfs.csv` | `compliance/etf_snapshot.py` | 只要雜湊（我們有 `ticker,name` 兩欄的版本，請比對） |
| 7 | `<ROOT>\tej_export\`（`price_raw_*.xlsx`、`x_price_raw_*.xlsx`、`revenue_*.xlsx`、`x_revenue_*.xlsx`，及其他檔） | `p2_build_market.py`、`factors.py: load_tej_revenue_yoy` | **不要傳檔案**，只要雜湊，與附錄 CSV 比對。若有差異，只傳有差異的檔 |
| 8 | `remediation_v1\outputs\p2_market_extra.pkl`（被 gitignore） | `engine/data.py`、`daily.py` | 給；若你確定它可由 `p2_build_market.py` 重建且結果相同，請說明 |
| 9 | `remediation_v1\data_live\raw\`（尤其 2026-09-01 之後的快取） | `feeds.py` | 給。我們要避免重打交易所 API |
| 10 | `remediation_v1\outputs\p3\handoff\predictors_*.parquet`、`labels.parquet` | 研究與模型組 | 給（若檔案太大請先回報大小） |

打包方式：一個壓縮檔，內部保留相對路徑（`<ROOT>` 以下的結構），另附 §3 的雜湊 CSV 與 `README.txt` 說明每個檔案的來源與日期。

## 3. 任務 B：雜湊清單

在打包前，對 §2 每個檔案（含 #7 的 `tej_export\` 全部檔案）算 SHA-256，輸出 `package_manifest.csv`，欄位：`relative_path, bytes, sha256, modified_time(+08:00), source_note`。PowerShell 範例（請依實際路徑調整）：

```powershell
Get-ChildItem -Recurse -File "<要打包的資料夾>" |
  ForEach-Object { [pscustomobject]@{
    relative_path = $_.FullName.Substring($root.Length+1)
    bytes = $_.Length
    sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
    modified_time = $_.LastWriteTime.ToString("yyyy-MM-ddTHH:mm:sszzz")
  } } | Export-Csv package_manifest.csv -NoTypeInformation -Encoding UTF8
```

另外請把 `outputs\p0_inventory.json`（已在 git）裡記錄的輸入雜湊，與你現在實際檔案的雜湊**再核對一次**，若有不符，在回覆中列出。

## 4. 附錄：我們已經有的檔案（請比對，不要重傳）

下面是我們機器上這些檔案的 SHA-256（48 列，CSV 格式，可整段複製成檔案）。比對規則：

- `sha256` 相同 → 同一個檔，不用傳。
- 不同 → 請在回覆中標出，並說明你的版本是不是 `remediation_v1` 實際使用的那份。
- 我們有、你沒有的檔 → 列出（可能是不同時間的匯出）。

```csv
file,bytes,sha256
tej_export/allmkt_0.xlsx,35646992,0fc81822a5a018e45233439a41f982733f6709cd99878d890777367d4f18df46
tej_export/allmkt_1.xlsx,6301316,f11ac4b9c65dbd893dfd3f00df145633235c7216abdcd7b28c31e871ba023cd2
tej_export/extra_codes_110.txt,550,f331fbdd33a7859f937e7574c26641d53655dcae0802ef2e0cd510f02f2e2920
tej_export/extra_codes_110_comma.txt,555,9e23ffe0cb48bd908ea763f875f56eefacc5a46511f648a8a9542ecab438a421
tej_export/inst_0.xlsx,35998976,f7cb1a6f51981593f6036d647d1dda556e00f4940fa26b4d9ac7ed246810c941
tej_export/inst_1.xlsx,19013675,ecd6a9201bb8568e0a9b7147cc15cf5550fe66f1614fa37fb49256a0ae1e0dfc
tej_export/inst_2.xlsx,28188347,4352241d01686434228737f69afe49838c12c8e0cb6e49f1312457fb0258a298
tej_export/price_raw_0.xlsx,32757153,59ebff680bda152506b04495c0dbb31a6fe73fdbefcbe50728e1d9d513c52d55
tej_export/price_raw_1.xlsx,34013288,479aba9ff1d19753e5d038bd0adebdafeda380a0b1759a8fda58549db3a49573
tej_export/price_raw_2.xlsx,6950663,67244bb3657d73c4506c355326fd65a55ce2a5ae30272221306dfb32f37e85b4
tej_export/revenue_0.xlsx,1551850,87b68f369479a0938dac30e20be30c6b4da1ae6d6d2963698b07670c13c00766
tej_export/revenue_1.xlsx,819275,b7407c15ca8a5f7887ca23803561a336d5949673b5c9cedce12524b5328390f2
tej_export/revenue_2.xlsx,1144944,6af2b53dd5bd12d4dec44858a6944ae995818aba1d4a853b0a3bd80ae20a62f5
tej_export/stock_codes_150.txt,750,29c9110a5c0af7ad4eb5fa899b00398bcbf78062dbef12526675b453c73f0cec
tej_export/stock_codes_150_comma.txt,750,1c65ed64991c0d91f05e99971898fda4844878ff28fa2dd56a0ef7330ff0bd80
tej_export/x_inst_0.xlsx,24723599,15178697c9ab4820975c9ddfb2858472729985b037314bf6cf25a752e8a376d0
tej_export/x_inst_1.xlsx,12691505,f4a04790117dfdb8f5e309110983825a2a653f236dbf303931fd62625dd0a1c2
tej_export/x_inst_2.xlsx,17597771,952ba64e885b35a2c6d03b2e199d8b44f2c27caa2031446ca03116a41ace7adb
tej_export/x_price_raw_0.xlsx,24122194,b2350433cde4ccd4d3680136536f4ad32b5523ce1c95ac1d7f6e33c011785de2
tej_export/x_price_raw_1.xlsx,12064263,e505b28687c5851715f7ae1419f0119b9bcaa03ab56e14b89f2eb38a30cfa654
tej_export/x_price_raw_2.xlsx,16620383,4001549664b7ef664cf4c86198378aa84fbfc9db017e57c1b69bb29a57c2a82f
tej_export/x_revenue_0.xlsx,1171926,6a45fb4fb41586dcd04c1b3beee6107e38bd90471a930dc4a91e526eaf2f332d
tej_export/x_revenue_1.xlsx,593213,4048072826b4effa99d96275a4f50d3ac7ae34d065f6a8615745635cb42ad45f
tej_export/x_revenue_2.xlsx,798439,50c3a22d6e6c4630ad84079da651fc268b1514e1b2fb755037979b3ab11f34e6
active_etfs.csv(joyce's mvp/config),936,a630c1bd5205c78d4faa55f72b162d88fe838bb7bceae1b022813abec8d5a15d
universe.csv(system/config),2782,600db7fbb87bba106454a241d1d3848bd019005f6f2d67114fb9df364a158801
factor_research/00_load_xlsx.py,1008,9f9223ad74c28ba93c1144acd46997518bacfa2bf185a752eea06439a2a3d679
factor_research/01_build_panel.py,4896,59237a7085da369c0b0275ae8c271c92ef0fcecdbdc5ec8b188b21c8ec33663d
factor_research/02_factors.py,7959,ea1840b01479dc3dadb54dd1e634882026470d7d0f291c36d0aa646781684bb6
factor_research/02b_inst_factors.py,3783,64592004d23bedef57bc323e33c0ce773db47981f8e5bbeb52270b017b9d48b2
factor_research/02c_revenue_factors.py,5155,e9397321a4c55fd0cd4fdce3c41bcee660f4eaf5e5ffe86670802eb8d695d255
factor_research/03_evaluate.py,4184,f3418cd2c2018769ad876e6cf9569cfd7b57b023243f1294700c631ef70f6358
factor_research/04_select.py,3189,4d42424445f328895736c84148b4eafcd4411dd8ce79fc6e0856e5b674d60fc6
factor_research/05_composite.py,3152,42c5d006d4100bbbc1b232495c43e1194c742b430cd9a4c963942afe38e6115a
factor_research/06_export_selected.py,5318,e8dddc9d43e2b22923fa6b9ae30f5d39445aaba08974d6434b9360d1ca5e6e25
factor_research/README.md,14477,1824261742e836d4d7b1d743bbdedbb134b85c6209c5e368f7b047e66d08ad9b
factor_research/common.py,446,2ae76fcf25fd8d96686ce3a0804d1af713839d4bd958dcc7f348ab181a96b641
factor_research/composite_check.csv,4880,308cdc9abd2d81c5a44afd61bf4a79afed24e8a4da4381b219cdb89131242f43
factor_research/composite_pillars.csv,2636,d4e314531018a633194d30b4a2d88710820b99d7a2653d1826949c8d7f79893f
factor_research/factor_eval_all.csv,237635,1d1ebe39c0cfd0729b125ab48b28602b50bacc0a46218b42c5e538a00422f7be
factor_research/factor_meta.csv,4278,4b41c6daf969691552d21e08f4495e39482a197c8d7d00af8f4ed1f8bc91c9a4
factor_research/factor_meta_inst.csv,1361,8b57ca63f8a63eea3fa353308e694d91cde67e6653164bee71d61b626ca769d1
factor_research/factor_meta_rev.csv,710,38aa6c28d5c42b7f6a195c847a4132eb31b5b38c1ea83d2ec850ce7f0553bfb6
factor_research/factor_ops.py,2910,27a09b1d3fd8eb134d5f69ae91de93d8ed8368eb2eade98822a7f2f2b735a59a
factor_research/features_selected_part1_2018-2022H1.csv.gz,21125458,b61ead19cca229c5e723cd6f7cf66c389ca7347723aded71d397e53b93ae7f60
factor_research/features_selected_part2_2022H2-2026.csv.gz,23850861,4c02677fdd7ce2b78e5716fabd95de465ebb235f961108d9cc9010c7275aa985
factor_research/selected_corr.csv,10908,521149ace4756a89d67235e5a4c251e34f6aa2dfdbfb18125cf6917547b99e8a
factor_research/selected_factors.csv,18029,55b36d94ed2e957cfa5deb521c3a99bd010d140f616c936dc014dadebbee1252
```

說明：`tej_export/` 與 `factor_research/` 是我們從隊伍共享資料夾取得的副本；`active_etfs.csv` 取自 repo 內的 `joyce's mvp/config/`；`universe.csv` 取自 repo 內的 `system/config/`。

## 5. 任務 C：請回答這些問題

請逐題回答，不知道就寫「不知道」。

1. `pit_universe.csv` 是怎麼產生的？欄位意義？每年 7 月底名單的選取規則（例如上市前 100 加上櫃前 50？依哪一天的市值？）。
2. `panel.pkl` 是由哪個程式從 `tej_export` 建出來的？是否就是 `factor_research\01_build_panel.py`（含 |TEJ 報酬| > 10.5% 的現金增資修正規則）？或另有版本？產生日期？
3. `funnel_cache.pkl` 裡有什麼？是 V3 漏斗的結果，還是必須與 `load_factors()` 一起使用的中間檔？
4. `<ROOT>\esun-agent-fund\config\active_etfs.csv` 與 `joyce's mvp\config\active_etfs.csv` 是否相同？
5. 10/19 的 `runs\2026-10-19\` 底下有 4 個執行資料夾（`268b4ba905a9`、`8bcdd22ee80a`、`dc049e300a71`、`ecabc5bc6094`）。**哪一個對應 release `rv1:0ad5a164760d`？**請提供該次的 `decision_id`、`frozen_orders.json` 的 sha256，以及執行時使用的指令與是否加 `--offline`。我們會用它做一致性驗證（§7）。
6. 需要的 Python 與套件版本（`RELEASE_MANIFEST.json` 或 `pip freeze`）。我們這邊是 Python 3.14、pandas 3.x，請確認沒有版本衝突。
7. 凍結計畫：10/24 凍結是否仍然成立？如果我們另開分支、改 `FACTORS` 並換 `code_version`，你是否同意？合併回主線的條件由誰決定？
8. `data_live\raw\` 中已有哪些日期的資料？2026-09-01 到今天是否連續？
9. 賽中每日流程，你預計由誰在哪一台機器上執行？是否已有排程？

## 6. 我們打算在分支上動的地方（僅供評估，請勿現在修改）

目的：評估把「圖因子」加入 F4 的可行性與工作量。

| 位置 | 目前行為 | 我們的想法 |
|---|---|---|
| `src/live/factors.py` | `FACTORS`、`SIGN` 寫死四因子；`frozen_weights()` 斷言權重集合等於 `FACTORS` | 加入新因子與其每日計算函式 |
| `src/live/daily.py: build_inputs` | 依 `FX.FACTORS` 計算並併分 | 併入圖因子 |
| `scripts/p3_walkforward.py` | 折內篩選因子，權重＝訓練期 \|IC5\| | 把圖因子當新候選，或預註冊一個固定集合（F4＋圖） |
| `scripts/p3_build_features.py` | 從 `load_factors()` 組 `predictors_*.parquet` | 併入圖因子欄位，更新 allowlist 雜湊 |
| `scripts/p5_run_experiments.py` | `STRAT` 與比較清單寫死（預註冊雜湊驗證） | 增加策略集，並**重新預註冊**（會改變預註冊雜湊） |
| `tests/` | 部分測試寫死四因子 | 同步更新 |

請評估：(a) 以上是否漏列；(b) 哪些牽涉預註冊雜湊或 release 雜湊；(c) 你認為最小改動的做法。

**日期語意（請確認）：**我們的特徵在決策日 t 使用 t−1 以前的資料；你的 `predictors` 以 `date = d` 為準、標籤從 d+1 開始。我們理解 `t = d+1`，也就是我們的 t 列要放到你的 `d = t 的前一個交易日`。是否正確？

## 7. 驗證程序（我們收到打包檔後會做）

1. 解壓並重建相同的資料夾結構。
2. 比對 `package_manifest.csv` 的雜湊。
3. 以 §5 第 5 題指定的指令與日期執行一次，比對 `decision_id` 與 `frozen_orders.json` 的 sha256。
4. 若不一致，我們會回報差異的檔案與欄位，不會自行調整程式。

## 8. 回覆格式

請把以下內容放在同一個資料夾，並告知 guaisme 交給我們：

- `package.zip`（§2）
- `package_manifest.csv`（§3）
- `回覆.md`：§3 的核對結果、§4 的比對結果、§5 逐題回答、§6 的評估
- 任何你不確定或找不到的檔案，請列在 `回覆.md` 的「缺漏」一節，並寫明原因
