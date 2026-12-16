# 期末報告（Final Report）

比賽結束後的分析與期末交付。工作紀錄與每一步的狀態看 [PROGRESS.md](PROGRESS.md)。

## 交付物（都在本資料夾最上層）

- [Team07_Final_Report.pdf](Team07_Final_Report.pdf)：英文 PDF 報告
- [Team07_Final.pptx](Team07_Final.pptx)：英文簡報
- [deck/SCRIPT.md](deck/SCRIPT.md)：錄影講稿

| 原始檔 | 內容 |
|---|---|
| [paper/](paper/) | PDF 的 HTML 原稿與截圖（重印：`bash reviews/render_pdf.sh`，輸出到本資料夾） |
| [deck/](deck/) | 簡報產生程式 `build_deck.js`（輸出到本資料夾）、講稿 [SCRIPT.md](deck/SCRIPT.md)、預覽圖 `preview/`、排行榜截圖 `screenshots/`；簡報由 `build_deck.js` 產生，講稿由 `make_script.py` 產生 |
| [figures/](figures/) | 報告與簡報用圖：`make_figures.py paper`（PDF 用，論文風格）／`slide`（簡報用，莫蘭迪） |

## 計畫與審查

| 資料夾 | 內容 |
|---|---|
| [plans/](plans/) | 事先寫好的計畫（先 commit 再寫程式）：`PLAN_v2.md`（E1～E4、A、x 主線）、`PLAN_E5.md`＋`RESULTS_E5.md`（隊友的分散分析）、`PLAN_live_cf.md`（實盤反事實）、`PLAN_v1_midterm.md`（11/18 舊計畫，已被 v2 取代）、給隊友的說明 |
| [reviews/](reviews/) | 三輪獨立審查（研討會審稿人、助教、教授角度）的 prompt 與意見 |

## 程式（2026 評估已凍結，不要搬動或重跑 test）

| 檔案 | 用途 |
|---|---|
| `e1_factor_roles.py` | E1 理解：因子賺報酬還是避跌 |
| `e2_market_stress.py` | E2 預測：市場壓力能否預警 |
| `e3e4_strategies.py` | E3 管理（安全閘門 P1、拿掉外資 P2）、E4 持有 |
| `e5_diversification.py` | E5 分散（隊友） |
| `a_risk_reward.py`、`x_corpaction_exposure.py` | 實盤風險對照、公司行動暴露檢查 |
| `lib/` | 共用：接正式系統（`bridge.py`，含凍結檢查）、融資資料 |
| `data_fetch/` | 抓融資餘額 |
| `live_cf/` | 實盤反事實（s0 稽核 → s4 加做） |
| `FREEZE.txt` | 凍結 SHA `ecf564c`；2026 只在此版本跑過一次 |

程式放在資料夾最上層，是因為 `lib/bridge.py` 用相對路徑找 `FREEZE.txt` 與 repo 根目錄；搬動會讓凍結紀錄對不上。輸出都在 `data/derived/final_report/`（不進 git）。
