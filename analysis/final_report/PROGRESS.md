# 期末 v2 進度（額度中斷時照此接續）

計畫：`plans/PLAN_v2.md`（12/17 計畫類文件都搬到 `plans/`；資料夾導覽看 `README.md`）。原始討論：scratchpad 的 astra_*_final.txt（不進 git）。

### 檔案地圖（`analysis/final_report/`）

| 主題 | 計畫 | 程式 | 結果／輸出 |
|---|---|---|---|
| E1～E4、A、x（主線） | `plans/PLAN_v2.md` | `e1_factor_roles.py`、`e2_market_stress.py`、`e3e4_strategies.py`、`a_risk_reward.py`、`x_corpaction_exposure.py`；共用 `lib/`；抓資料 `data_fetch/` | `data/derived/final_report/{e1,e2,e3e4,a,x}/`；凍結 `ecf564c`，test 不得重跑 |
| E5 分散效果（隊友，12/16 合併） | `plans/PLAN_E5.md` | `e5_diversification.py`（dev→val，無 test） | `plans/RESULTS_E5.md`；`data/derived/final_report/e5/` |
| 實盤反事實 | `plans/PLAN_live_cf.md` | `live_cf/`（s0～s4、補抓 `live_cf_fetch.py`、檢查 `live_cf_fetch_check.py`） | `data/derived/final_report/live_cf/` |
| 給隊友的說明 | — | — | `plans/給隊友_期末進度與實驗方向.md` |
| 期中 v1 計畫（11/18，已被 v2 取代） | `plans/PLAN_v1_midterm.md` | — | — |

| 步驟 | 狀態 |
|---|---|
| 計畫 v2 定稿 commit | ✅ 12/15 |
| astra 第二次審查 | ✅ 改完 5 項必改（修訂一，`afb699b`），不需第三審 |
| 融資抓取 | ✅ 12/15 13:40 完成，log `data/derived/final_report/fetch_margin.log`；中斷就重跑 `python -u analysis/final_report/data_fetch/fetch_margin.py` |
| bridge 接線＋重現 P5 | ✅ 96/96 季完全一致（`lib/check_reproduce_p5.py`） |
| 連續 E0（開發） | ✅ 1,564 天、0 警告 |
| E3／E4 開發 | ✅ `e3e4_strategies.py dev`（50 季，無 DQ） |
| E1 開發 | ✅ `e1_factor_roles.py` |
| E2 開發 | ✅ 含融資族（2136 天全抓到，0 問題）：R²inc main L −0.057、M2−M1 −0.0075 |
| A | ✅ `a_risk_reward.py`（實盤 15 天 vs 開發各季前 15 天） |
| 2025 驗證全流程 | ✅ E3／E4 val（10 季無 DQ）；E2 val ✅：R²inc main L +0.044、M2−M1 +0.027（與 dev 方向相反） |
| 公司行動暴露（x） | ✅ dev／val 皆 0 筆（重疊的 5876、6669 事件在 2018–19，持有在 2020 後） |
| 凍結＋開 2026 | ✅ 12/15 凍結於 `ecf564c`，test 三支各跑一次、皆 exit 0（log：data/derived/final_report/test_run_*.log）。**不得再跑 test** |

## 交接（12/15 12:00，下一個 session 照做）

1. 確認融資抓完：`tail -2 data/derived/final_report/fetch_margin.log` 應到 2136/2136。若程序已中斷或未完，重跑 `python -u analysis/final_report/data_fetch/fetch_margin.py`（只會補抓缺的／無效的檔，每筆約 6 秒）。抓完後**再跑一次**同一指令補失敗。
2. `export PYTHONIOENCODING=utf-8`，跑 `python analysis/final_report/e2_market_stress.py dev`、`... val`；看 `data/derived/final_report/e2/margin_problems.csv` 與 `oos_summary_*`（margin 族 M0／M1／M2）。
3. 更新本表、commit。
4. 凍結：`git rev-parse HEAD > analysis/final_report/FREEZE.txt`（FREEZE.txt 不進 git，確認 `git status analysis/final_report` 只剩它），然後各跑一次：`e2_market_stress.py test`、`e3e4_strategies.py test`、`x_corpaction_exposure.py test`，輸出存 log（`... test 2>&1 | tee data/derived/final_report/test_run_*.log`）。test 只跑一次，有錯只修程式錯誤並記偏離。
5. 用故事線向使用者報告：理解風險（E1）→ 預測風險（E2）→ 管理風險（E3）→ 要不要每天調整（E4）→ 實盤風險報酬（A）。之後做英文圖與報告（莫蘭迪配色）。

## 實盤反事實（12/16 新增，`PLAN_live_cf.md`）

| 步驟 | 狀態 |
|---|---|
| 計畫＋astra 第二審＋修訂一 | ✅ `46c6d6d`（第二次交付維持當作沒有） |
| 使用者同意執行 | ✅ 12/16（含修訂二：補抓後 9 天） |
| 步驟 0 送件稽核（`live_cf/s0_audit.py`） | ✅ 15/15 天送件＝純 F4（AI／R 方案也全同）；D-Plan SHA 全對；10/27 22 筆、10/28 19 筆、11/13 1 筆、11/16 2 筆，其餘 0 筆 |
| 連續 E0 延伸（`s1_e0_ext.py`） | ✅ ≤10/13 與凍結快取逐值一致（1,994 天）；10/14 TEJ＋10/15 起官方接到 11/16，全有效 |
| 1A／1B（`s2_replay.py`） | ✅ 1A 15/15 逐筆相同、輸入檔 SHA 0 不符；1B 淨值每日最大差 0.016pp、15 日累積 F4_sim −12.50% vs 實盤 −12.51%；帳本差已解釋（見 PLAN 偏離紀錄）→ 等級「決策重現，結算採模擬」；賽季 E0 與 01 完全一致 |
| 案例凍結 commit（P1 程式 `s3_p1.py` 寫好未跑） | ✅ 本 commit |
| P1（`python analysis/final_report/live_cf/s3_p1.py 2026-11-16`，只跑一次） | ✅ 12/16 跑一次（log `s3_p1_1116.log`，輸出 `p1_2026-11-16/`）：P1_sim −11.46% vs F4_sim −12.50%（+1.04pp）；ΔC⁻ +0.096、ΔC⁺ −0.102、價差 −0.006 → 2×2「跟跌減少／報酬較高」；實際擋單只有 1303（F4 權重 3.9%，15 日 −9.7%）與 3037（4.5%，−34.7%），其餘是資金重分配；防前視測試通過；賽季 E0 與 01 一致；TEJ／官方重疊期 7 格不符（9/2 6669 等，未調除權；P1 只在 10/15 起用官方，不受影響） |
| 補抓後 9 天（`live_cf_fetch.py` → `live_cf_fetch_check.py check`／`lookahead` → `s1_e0_ext.py 2026-11-27` → `s3_p1.py 2026-11-27 raw_merged refetch`） | ✅ 168 請求全成功；格式：TPEx 與注意股逐位元相同、證交所行情／殖利率／外資只有 6949 改名；證交所除權息不能查歷史 → 用 11/16 存檔（TWT49U 核對完整）；PIT manifest 2,250 列全過；防前視（T＝11/24）通過；E0 ≤11/16 與 15 日版相同；**24 日：P1_sim −14.25% vs F4_sim −15.60%（+1.35pp），ΔC⁻ +0.074、ΔC⁺ −0.065、價差 +0.009 → 跟跌減少／報酬較高**；後 9 天單獨 P1 −3.15% vs F4 −3.54%、ΔC⁻ +0.041；F4_sim −15.60% 與實盤 −15.52% 差 0.08pp；歸因：3037 +2.02pp、1303 +0.77pp，資金重分配 −1.4pp（5274 −0.44、2301 −0.21）；名次（最後一日排行榜，`rank_estimate.csv`）：實盤 117／346（學生 95）→ P1 主估計約 89（學生約 73），約每 0.1pp 差 2 名 |
| 加做 (a)～(d)（`s4_extras.py`，只讀 P1 輸出與 dev_daily） | ✅ 24 日版也跑了（`p1_2026-11-27/extras/`：3037 −40.4% 省 2.02pp；11/16 占下跌總幅 14%，逐一排除下跌日 ΔC⁻ 0.067～0.086 全正）；15 日版（`p1_2026-11-16/extras/`）：(a) 第一張單 F4 22 檔；P1 擋 3037、1303，改買 1216、2886 並把其他 20 檔各加約 10%；(b) 3037 欣興：安全分數第 15／149 名，15 天全被擋，−34.7%，P1 省下 1.74pp；2360 致茂、2454 聯發科、2308 台達電第一天都不在最差 20%（第 35、52、53 名）→ P1 沒救到，反而因資金重分配多虧 0.04～0.08pp；瀑布：P1 新買 5274 信驊 −0.44pp；(c) 11/16 占下跌日 E0 總跌幅 24%，排除它 ΔC⁻ 0.099；逐一排除各下跌日 ΔC⁻ 0.087～0.107，全為正；(d) 開發 50 季前 15 天：本案 E0 −12.0% 比所有開發季都差（最差 −8.3%）；P1−F4 +1.04pp 位於第 92 百分位（開發中位數 0、46% 季 P1 較好）；ΔC⁻ 第 70 百分位（開發 66% 季為正） |

輸出都在 `data/derived/final_report/live_cf/`（s0_audit.csv、s2_1A.csv、s2_1B.csv、s2_summary.json、F4_sim_1116.csv、e0_cont_2026-11-16.parquet）。執行前 `export PYTHONIOENCODING=utf-8`。
| 組員 E5（分散效果） | ✅ 12/16 合併進 main（`54b1828`，只新增 3 檔）；結論可用；報告要補「2 對 12 檔有一部分是機械性的」。隊友提醒的 E3 用語（P1 三期一致只限「跟跌減少」，2025 價差 −0.0010→−0.0016、每季少 0.09pp）已核對 `val_e3_table.csv` 無誤，給隊友文件已是正確寫法；最終報告照此寫 |

## 期末交付（12/16 定案，繳交 12/17 23:59，`Team07_Esun.zip`）

課程要求：`C:/Users/User/Downloads/Final Project Requirements 2026 (1).pdf` 與 TA 信（簡報＋≤4 分鐘影片＋英文 PDF ≤6 頁；需排行榜截圖含隊名；未進複賽要寫明）。

| 交付 | 規格 | 狀態 |
|---|---|---|
| 圖 | `figures/make_figures.py paper`（PDF：論文風格，白底襯線、黑灰＋朱紅／藍、圖內無標題）／`slide`（簡報：莫蘭迪）；f00 流程、f01 24 天曲線、f02 P1 漏斗與 LightGBM、f03 E1、f04 E2、f05 E5、f06 E3、f07 E4、f08 瀑布、f09 運氣、f10 名次 | ✅ |
| 排行榜截圖 | `deck/screenshots/leaderboard_final_1127.png`（TEAM_11586 第 117 名 −15.52%） | ✅ |
| PDF | 英文、論文格式雙欄 10pt：Abstract → 1 Intro（一段）→ 2 Data & Preprocessing → 3 Methodology（3.1 漏斗、3.2 ML P9–P12、3.3 圖探勘、3.4 文字探勘、3.5 上線系統、3.6 P2 六分析設計、3.7 期末設計、3.8 評估原則）→ 4 Results（4.1 最終成績＋截圖＋未進複賽、4.2 P1、4.3 P2 六段各一小段、4.4 E1–E5、4.5 反事實）→ 5 Discussion & Reflection → 6 Conclusion → Group Contribution。故事線：贏不了大盤，能不能少輸？P1 找訊號 → P2 診斷（輸在曝險、AI 沒出手）→ Final 管理風險（預測不了、分散沒用、閘門有用）→ 反事實。PDF 圖約 5 張（f01、f02、f06、f08、截圖），其餘用表。HTML→Edge 印 PDF，放 `analysis/final_report/paper/`（12/16 由頂層 `report/` 搬入） | ✅ 12/16 `paper/Team07_Final_Report.{html,pdf}`（5 頁）；排行榜截圖裁切版 `paper/leaderboard_crop.png`；加權指數（證交所存檔 raw_merged/twse_quotes）24 天 −14.62%，我們輸它 0.9 點，只寫進正文與圖 4 圖說、不畫線（E0 才是公平基準）；重印：Edge headless `--print-to-pdf --no-pdf-header-footer` |
| 簡報 | pptxgenjs 沿用 P1/P2 版型，13 頁約 3:55：封面 3s／概覽＋P2 回顧 12s／成績＋截圖＋未進複賽 15s／期末問題 15s／E1 20／E2 18／E5 20／E3 35／E4 12／反事實 30／瀑布與運氣 25／反思 25／結尾 5 | ✅ 12/16 初版 `Team07_Final.pptx`（12/17 起與 PDF 同放 final_report/ 最上層）（`deck/build_deck.js`，講稿 `deck/notes.json`→`deck/make_script.py`→`deck/SCRIPT.md`，520 字約 3:35）；預覽 `deck/preview/`（PowerPoint COM 匯出，腳本在 scratchpad `render.py`）。建置：`NODE_PATH=<scratchpad>/node_modules node build_deck.js`（scratchpad 沒了就 `npm install pptxgenjs`）。數字皆取自 PDF 報告；E4 2026 區間 −1.03～−0.004 已回 `test_e4_table.csv` 核對。已依第三輪 astra（教授角度）同步修正：E1 改 β −0.343／VOL60 −0.273（原 −0.247 是 STD60）、外資「consistent with confounding」、safety IC 定義、E3 CI 標 individual 並拿掉 Holm p 0.0002、E4 改「no consistent advantage／2026 略差」、1.22 點改「單純降曝險的診斷對照，不是機制」（閘門平均現金 2.94% < F4 3.06%）、−0.67 標算術歸因、AI 改「0 proposals」、反思加偏態訊號的矛盾。12/17 再對齊 PDF `69f010f`：f09 改 24 日版（開發 50 季只有 5 季 ≥1.35，`e3e4/dev_seasons.csv` 核對），slide 版 f03 y 軸改 "holds up on market-down days?"。之後**降低 AI 感**（維持版型）：標題改白話（不用冒號揭曉、「不是 X 而是 Y」、俏皮句），三卡片改段落式說明＋小字註腳，少粗體，拿掉重複標題的菱形結論句，反思改四列，講稿口語化（523 字）。**待做**：使用者看預覽；錄影（許家炘）；打包 zip |
| 分工（本名） | 凃智中（TyrannosaurusR）28%、張津銪（Joyce；含 E5）27%、林芷瀅 30%（期末寫「期末分析與報告」不細分）、許家炘 15%（加：所有報告錄影，含期末）。事件層寫凃、張共同。百分比需四人同意 | 草稿 |
| 用語 | 2025＝已看過的驗證期；2026＝鎖定評估期（既有研究曾查看）；P1 三期一致只限跟跌減少；E5 附機械性提醒；名次是估計；F4_sim 與實盤差 0.08pp；因子數用 P1 簡報的 271（`research/01` 寫 237，口徑不同） | — |

## PDF 審查與修訂（三輪 astra 全部改完；PDF 定稿候選）

- 第一輪 astra（研討會審稿人角度，`reviews/astra_conference_review.md`）：已改完並 commit `9422dd9`（曝險對照 1.22/1.35 點、表 1 逐季勝負、E0＝22 檔市值加權、04 可評 683 筆、反事實限制、學生組第 6 名 −9.70%、AI 授權教訓；第 8 項大改結構**不做**，使用者要維持老師架構）。所有新數字已用輸出檔核對。
- 第二輪 astra（資料探勘助教角度，`reviews/astra_ta_review.md`，評 A−）：**已改完**（12/16）。第 1～9 項都做：表 1 探索發現→決策、缺值／過期處理、表 2 四因子定義與權重、SKEW60 被拒例、表 3 模型比較（集成 IC .064、慢速 LightGBM、加回成本 1.96 vs 2.24、逐年重跑漏斗）、圖 2 逐年選因子熱圖（新圖 `figures/paper/f11_wf.png`，資料來自 `competition/outputs/p3/fold_manifest.csv`）、圖探勘客戶→供應商例（5 日 0.0163、1 日 0.0061、20 日 0.0037、補年報後 0.0117、5 日為事後提出）、文字探勘 54% 誤抽例、注意／處置 489 估計＋5 樣本外＋反轉疑慮、Box 1 三個教訓、E1 圖、E2／E5 圖補回；措辭改白話（down-capture 例子、β 句、結果 D 句）、17 個稽核送件 run vs 15 天重現 vs 24 天比賽、48 vs 50 季（E3 賽季首尾相接）、進度報告不再簡稱 P1/P2。保留排行榜截圖。6 頁。所有新數字已回原始檔核對（MODEL_EXPERIMENT_RESULT_v1 §2–3.4、v2 §2、因子篩選_方法說明 §3–5、src/live/factors.py、04_text_mining/README、圖探勘_圖譜有效性報告、簡報內容_詳細版）。
- 第三輪 astra（資料探勘教授角度，`reviews/astra_professor_review.md`，A− 91）：**已改完**（12/16 早）必改與加分項全做：AI 權限句改正（暫緩買進只需合格新聞、減碼才需一手；改寫為「沒提出任何介入」）；安全訊號最強改為 BETA120 −0.343、閘門用 VOL60 −0.273（原 −0.247 是 STD60）；漏斗揭露「每類一個／買得到」是看過 2025–26 才加、Holm 5%／BH 10%、「約 15 個」、權重＝平均 IC 取絕對值（回測逐折重估、上線凍結）；圖探勘改「弱預測關聯」並揭露 2026/7 市值選樣、0.0117 未過 60 次門檻；文字補保守 p 0.002；摘要／結論改「曝險縮減可重現 1.22 點」、LightGBM「兩個基準都輸」、慢速模型不全歸因換手；表 4 註明個別區間、p 下限 0.0002、整季重抽 [0.062, 0.184]；E4 −0.54（CI −1.03～−0.004）；逐年重跑 Holm p 0.085；反事實：P1 現金 2.94% vs F4 3.06%（不是少持股）、後 9 天營收凍結 11/16、15 日百分位改為 24 日 5／50 季 ≥1.35（中位 +0.13）；反思加「偏態因子被刪 vs 期末發現避開危險股有用」；刪 E2、E5 圖（圖共 6 張），圖 3 y 軸改「holds up on market-down days」。6 頁。課程沒有口試，審查檔的口試題已刪。
- 分工比例定案（使用者 12/16）：26/26/26/22（凃／張／林／許）。依課程要求「個人＝團隊×比例÷25」（上限 105）：團隊 ≥91 時前三人 ≥90、許 ≥80；需四人同意。
- 重印 PDF：`bash analysis/final_report/reviews/render_pdf.sh`（Edge headless，輸出 analysis/final_report/Team07_Final_Report.pdf 並在 scratchpad 產生頁面預覽；scratchpad 路徑若變要改腳本）。
- 三輪後版面調整（12/17）：邊界改 Word「窄」12.7mm，表 1 移入第 1 頁左下；放回 E5 圖（圖共 6 張＋排行榜截圖）；4.2 加「Were the four factors reasonable?」段（CNTD 5/20/60 日 IC：2018–22 −0.017／−0.001／0.018、2023–24 0.022 vs 0.052、2025–26 20 日 0.012 vs 60 日 0.006 皆雜訊，來源 `research/01_factor_screening/funnel/round3_20261014/factor_eval_all.csv`；去一因子 0.07–0.15 點不顯著，`competition/outputs/p5/pairs.csv`；比賽中 DY +0.32、CNTD60 +0.28、F_HOLD −0.07、REV −0.08，P2 01 的 1-4）。6 頁，最後 commit `18c8693`。審查檔口試題已刪（課程無口試）。
- PDF 被 VS Code 開著時會鎖住無法覆寫；render_pdf.sh 會報錯並把新版留在 scratchpad `render_tmp.pdf`，請使用者關分頁後重跑。
- 簡報由另一個 session 做（交付檔與 PDF 同放 `analysis/final_report/` 最上層）。PDF 若再改，記得通知簡報對齊。
