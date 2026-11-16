# 文字探勘（text_mining）— 給 Claude 的工作脈絡

玉山 AI CUP 2026。這個資料夾是「文字探勘（橘色組）」，負責人 gracee1109。
其他資料夾（TZZ/、joyce's mvp/、Linda's idea/）是組員的，不要動。

## 流程（每支程式的角色）
collect_news.py（FinMind 新聞）→ clean_news.py → extract_numbers.py（原文數字、期間、可交易日）
→ score_events.py（文章併成事件、分數 e）→ event_study.py（安慰劑・τ・階層收縮 → G[type]）
→ build_event_signal.py（每日因子給因子篩選、事件影響給圖探勘）。
fetch_prices.py 抓股價（--update 只補新日期）；verify_timestamps.py 驗證新聞時間；batch_classify.py 用 Gemini（只在前測用）。
fetch_mops.py：MOPS 重大訊息（POST mops/api/t05st01 一檔一年、t05st01_detail 一則一次；間隔 ≥3 秒）→ 主旨分類 → mops_events.csv（e_one=1）。
fetch_month_revenue.py：月營收（每檔 1 次請求）→ revenue 事件（event_source=month_revenue），--merge-with 合併新聞事件 → event_scores_merged.csv。
daily_run.py：10/21 起每天早上一鍵產生當天因子（抓新聞→補股價→clean→extract→score→build --as-of，G 凍結不重估＝trial2b；
失敗會輸出全 0 檔、結束代碼 2）。測試只能用 --dry-run 或假資料，不要呼叫 FinMind。
公司別名：universe/aliases.csv（extract_numbers 用來判斷數字屬於哪檔）；check_mentions.py 檢查每檔「沒提到本股」比例。
所有參數在 text_config.py，改任何參數 = 一次新嘗試，要記到 README 的 N_trials 表。

## 已確定的決策（不要改，除非使用者明確要求）
- 歷史回測只用 e_rule（原文年增率，不經 LLM）；e_llm 只在前測 10/12–10/23 比較。
- FinMind 新聞時間是 UTC（10/16 verify_timestamps：29 篇中位數差 −8 小時）→ SOURCE_TZ = "UTC"。
- 可交易日：T 日 08:30（台北）前發布的新聞才能用於 T 日；競賽 08:55 截止、以 T 日成交均價成交。
- 休市：10/9、10/26 已確認。
- 股票名單：universe/ai_candidates_104.csv（欄位 code，104 檔）。
- TAU_MAIN = 5、收縮中心 0、YOY_SCALE = 30（事前設定）。

## 安全規則（重要）
- 絕對不要刪除、移動、覆蓋 data/ 或 .venv/。10/16 曾因整個資料夾被取代而遺失約 44,000 筆新聞。
  動資料前先備份：cp -r data ~/Documents/text_mining_data_backup
- 不要在 data/raw/news.csv 正被 collect_news.py 寫入時直接讀；先 cp 成 news_snapshot.csv 再處理。
- FinMind 免費額度約每小時 600 次，collect_news.py 與 fetch_prices.py 共用；其中一支在跑時不要再呼叫 FinMind。
- 改程式後先跑 python tests/test_pipeline.py，必須「全部通過」才 commit。
- data/、.venv/、金鑰不可進 git（.gitignore 已設定）。推之前先 git pull --rebase。
- 環境：Mac、Python 3.9（指令用 python3 建 venv；venv 啟用後用 python）。
  每個新終端機：cd ~/DataMiningFinalProject2026/text_mining && source .venv/bin/activate && export FINMIND_TOKEN=...

## 目前進度（10/16 傍晚）
- prices.csv：2022-12-01 起（10/17 重抓）；舊檔 prices_2024.csv 保留。
- 歷史新聞重抓 15:46 開始（使用者終端機，caffeinate）：
  collect_news.py --start 2025-01-01 --end 2026-10-14 --days-of-month 1-11 --stocks-file universe/ai_candidates_104.csv
- 10/16 用 10/8 真實新聞修了 3 個 bug（見 README「舊程式發現的問題」7–9）：同一公告拆多事件、別家公司數字、樣本內因子。
- 10/16 傍晚（已 commit，全部測試通過）：fetch_prices --update 與 402/429 才算額度；event_id 穩定（股票_類型_期間）；
  README 收集日統一 1–11；別名表 aliases.csv（南亞 vs 南亞科、世界→世界先進、日月光、-KY）。
- 10/16：daily_run.py 完成（dry-run 與完整歷史結果一致；15,000 篇規模計算約 10 秒）。創意、創見保留短名稱（使用者決定）。
  前測前要做：(1) 跑出真實 G_by_type.csv 並凍結（之後不要再覆蓋）；(2) 10/20 晚上停掉歷史抓取；(3) 10/21 08:00 跑 daily_run.py。
- 10/16 晚：collect_news 網路中斷改為等待重試（e381d71，需重啟才生效）；fetch_month_revenue.py 完成（只用假資料測試，
  FinMind 欄位名 revenue_year/revenue_month/create_time 尚未用真實回應確認 → 先用 --stocks 2330 試 1 次）。
  待決定：daily_run 是否也併入月營收事件（目前只用新聞）。
- 10/16 23:15、23:17 第一次真實事件研究（trial 1、2）→ **作廢**（期限未順延的前視、日曆前事件擠到第一天、新聞 YoY 正負號）。
  已修並在 README 預先登記 trial 2b、3、4（修正後資料），N_trials = 5，門檻 p < 0.01。不要在看結果後新增 trial 而不登記。
- 10/16 23:3x：data/ 已備份到 ~/Documents/text_mining_data_backup；prices.csv 改名 prices_2024.csv，10/17 已重抓 2022-12-01 起。
- 10/17 11:35 trial 2b、3、4（修正後資料）全部不顯著：2b g=−0.15% p=0.265 G=−0.03%；3 g=+0.15% p=0.43 G=0；4 g=−0.12% p=0.69 G=0。
  **結論：營收年增率類事件訊號在 104 檔候選池中無顯著 5 日超額報酬（Bonferroni p<0.01 皆未達）。** N_trials = 5。
- 10/17 fetch_mops.py 完成：實測 2330／2026-09 共 6 次請求成功（清單 1 + 說明 5）。README 已預先登記 trial 6（MOPS 7 類型，
  總檢定 12 次、門檻 p < 0.0042），分類規則凍結。**全部抓取待使用者確認後再跑。**
- 10/18 eval/：label_sheet.csv 已產生（200 則，母體 85,344，種子 20261018），**待人工標註**；標好後跑 eval/run_eval.py。
  label_sheet.csv 已存在時 make_label_sheet 不會覆蓋（--force 才重抽）——不要重抽，會蓋掉標註。
- 10/18 trial 6（MOPS）：只有處置／注意通過門檻（n=489, g=−0.83%, 2000 次安慰劑保守 p=0.0020 < 0.0042；
  2000 次是同一檢定提高精度，不是新 trial）。earnings_report、securities_trading、monthly_revenue 是探索性、未登記、不可宣稱。
  → 新增 risk_flags.py，daily_run 每天輸出 data/live/risk_flags_<日期>.csv（用法：風險旗標，不加進 text_event_alpha）。
  daily_run 會查 MOPS t05st02（通常 2 次）；旗標失敗只警告、flag_status=unavailable。
- daily_run 預設 G = data/processed/trial2b/G_by_type.csv（G≈0，等於不下注）。不要覆蓋 trial2b/ 資料夾。
  data/processed/G_by_type.csv 是作廢的 trial 2，不要再用。
- 待辦：新聞抓完後跑 check_mentions.py（用法見檔頭），未提及比例 > 20% 的股票檢查是否要補別名。
  目前 news.csv 只有 3 檔，無法判斷其餘 101 檔。
- 下一步：8–10 月抓完後跑 clean → extract → score →
  event_study.py --score-col e_rule --train-end 2026-09-25
- 時程（團隊甘特圖）：10/19 圖、文字特徵截止；10/20 決定最終因子；說明書繳交 10/21–10/26；10/24 系統定版；10/27 初賽首日。

## 交接給其他組的檔案
- risk_flags_<日期>.csv → 因子篩選／系統（disposition_attention_flag：過去 5 個交易日有處置／注意公告；flag_status=unavailable 代表不知道）
- daily_text_signal.csv → 因子篩選（stock_id, date, text_event_alpha, n_active_events, g_in_sample；只能用 g_in_sample=False 的日期評估）
- event_impacts_for_graph.csv → 圖探勘（每個有效事件的 impact，可沿供應鏈傳遞）
- G_by_type.csv、trials_log.csv → 說明書 / N_trials

## 已知限制
- e_rule 目前只涵蓋營收類（需要標題或描述有 YoY 數字）。
- 價格未還原除權息。
- 名單只有候選池 104 檔；圖探勘若需池外公司新聞要另抓。
- **1590 亞德客-KY、6548 長科：FinMind 完全沒有新聞**（10/16 check_mentions）。可能是代號或資料源問題，10/17 用一次請求確認 FinMind 代號；確認前這兩檔文字因子恆為 0。
