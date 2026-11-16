# 文字探勘執行說明

> 位置：repo 根目錄的 `text_mining/`。所有指令都在這個資料夾內執行（`cd text_mining`）。
> `data/` 不進 GitHub（見 `.gitignore`），每個人在自己電腦上重抓或互傳。
> 股票名單：`universe/ai_candidates_104.csv`（團隊 AI 候選池 104 檔，欄位 `code`）。

對應甘特圖：資料收集 → 抽取 → 自評 → 事件研究 → **事件因子交給因子篩選、事件影響交給圖探勘**。

## 今晚：開始抓歷史新聞（歷史只用 e_rule，不需要 Gemini）

```bash
export FINMIND_TOKEN=你的token          # Windows PowerShell：$env:FINMIND_TOKEN="你的token"
# 只抓每月 1–11 日（月營收在每月 10 日前公告，10 日盤後的新聞要到 11 日以後才可交易），從最新往回抓；額度用完會自動等 20 分鐘再繼續
python collect_news.py --start 2025-01-01 --end 2026-10-14 --days-of-month 1-11 --stocks-file universe/ai_candidates_104.csv
```
- 中途關掉、斷線、Ctrl+C 都沒關係，重跑同一行會從斷點繼續（進度記在 `data/raw/news.done.csv`）。
- 明早看到多少算多少：因為從最新往回抓，最近幾個月一定先完成。
- 104 檔 × 每月 11 天 ≈ 1,144 次／月；免費額度約 600 次／小時，約 2 小時抓 1 個月，一晚約可抓 4–5 個月。

### 明天：歷史 e_rule 流程（不呼叫 Gemini）
```bash
python fetch_prices.py --start 2024-06-01 --end 2026-10-14 --stocks-file universe/ai_candidates_104.csv
python verify_timestamps.py --n 40
python clean_news.py
python extract_numbers.py --input data/processed/event_candidates.csv
python score_events.py
python event_study.py --score-col e_rule --train-end 2025-12-31
python build_event_signal.py --start 2026-01-01 --universe universe/ai_candidates_104.csv
```
`e_llm`（Gemini）只在前測 10/12–10/23 期間用，歷史回測一律 `e_rule`。

## 完整流程（含 Gemini，前測與初賽每日用）

```bash
# 0. 測試（不需網路、不需 API Key，約 10 秒）
python tests/test_pipeline.py

# 1. 資料收集（FinMind 新聞一次只能查一天：104 檔 × 天數 = 請求數，免費約每小時 600 次，會自動續抓）
python collect_news.py --start 2026-09-01 --end 2026-10-14 --stocks-file universe/ai_candidates_104.csv
python fetch_prices.py --start 2024-01-01 --end 2026-10-14 --stocks-file universe/ai_candidates_104.csv   # 爬蟲組有價格檔就跳過
python verify_timestamps.py --n 40          # 驗證 FinMind 時間是不是台北時間（看輸出決定 SOURCE_TZ）

# 2. 清理 + LLM 標註（原本的程式）
python clean_news.py
python batch_classify.py --limit 200

# 3. 抽取：原文數字、期間、實際/預估、可交易日
python extract_numbers.py
# 4. 自評：文章 → 事件 → 分數 e
python score_events.py
# 5. 事件研究：扣安慰劑・τ・階層收縮 → G[type]
python event_study.py --score-col e_rule --train-end 2025-12-31
# 6. 事件因子（歷史面板給因子篩選；初賽每天早上用 --as-of）
python build_event_signal.py --start 2025-01-01 --universe universe/ai_candidates_104.csv
python build_event_signal.py --as-of 2026-10-27 --universe universe/ai_candidates_104.csv
```

## 月營收事件（官方 YoY，補新聞沒寫數字的股票）：fetch_month_revenue.py

```bash
python fetch_month_revenue.py --stocks-file universe/ai_candidates_104.csv \
    --merge-with data/processed/event_scores.csv --merged-out data/processed/event_scores_merged.csv
python event_study.py --events data/processed/event_scores_merged.csv --score-col e_rule --train-end 2026-09-25
```
- 每檔一次請求：104 檔 = **104 次**（2022-01 起，算 2023-01 起的 YoY）。與 collect_news 共用額度。
- 事件：e_rule = tanh(YoY/30)、event_id = `股票_revenue_YYYY-MM`（與新聞事件相同）、`event_source = month_revenue`。
- 事件日：「create_time 的下一個交易日」與「法定期限之後第一個交易日」取較早（期限過後一定已公布，不會前視）。
  法定期限 = 次月 10 日，遇假日順延到下一個交易日（例：2026-10-10 週六 → 期限 10/12 → 可交易 10/13）。
  股價檔開始之前的期限無法判斷 → 事件丟掉（股價請從 2022-12-01 抓，才涵蓋 2023-01 起的事件）。
  create_time 晚於期限（例如 2026-04-21 初始化寫入的舊月份）→ 用期限規則，`time_precision = deadline_rule_ct_late`。
- 合併：同 event_id 取可交易日較早者（同日取月營收）；同股票同一天只留一個 revenue 事件。
- `--no-fetch`：不呼叫 API，只用已抓的 `data/raw/month_revenue.csv` 重算。

## 每天早上（前測 10/21 起、初賽 10/27 起）：daily_run.py

```bash
cd ~/DataMiningFinalProject2026/text_mining && source .venv/bin/activate && export FINMIND_TOKEN=你的token
python daily_run.py            # 建議 08:00 開始；正常約 5 分鐘（抓新聞 ~3 分、補股價 ~1.5 分、計算 ~10 秒）
```
- 做的事：抓新聞（UTC 昨天＋今天，週一自動補週末，約 208 次請求）→ `fetch_prices.py --update` → clean → extract → score →
  `build_event_signal --as-of 今天`。**G 用凍結的 `data/processed/trial2b/G_by_type.csv`（trial 2b），不重新估計**（log 會印 G 表的 sha1，可確認沒被換掉）。
- 產出：`data/live/daily_text_signal_<日期>.csv`（交給因子篩選／系統）、`data/live/event_impacts_for_graph_<日期>.csv`（給圖探勘）；
  中間檔與每步耗時、筆數在 `data/live/<日期>/run_log.txt`。
- **一定有檔案可交**：一開始就先寫全 0 的因子檔，全部成功、通過檢查（104 檔、無 NaN、日期正確）才換成真正結果。
  任何一步失敗 → 保留全 0 檔（`signal_source = FALLBACK_ZERO|原因`）、印出 `!!!` 警告、結束代碼 2。
  抓新聞或補股價失敗只警告、不中止（用已有新聞照算）。抓資料會在 `--deadline`（預設 08:30）前 5 分鐘自動中斷並存檔。
- 演練／測試：`python daily_run.py --dry-run --as-of 2026-10-14`（不呼叫 API，用現有資料跑完全程）。
- **注意**：歷史 `collect_news.py` 與 daily_run 共用 FinMind 額度（約 600 次／小時），早上執行前要先停掉歷史抓取。
- 風險旗標：每天查 MOPS 全市場當日重大訊息（t05st02，通常 2 次請求）→ `data/live/risk_flags_<日期>.csv`
  （stock_id, date, disposition_attention_flag, last_subject, last_announce_time, n_announcements, flag_status）。
  旗標失敗不影響因子，檔案標 `flag_status = unavailable`（代表「不知道」，不是「安全」）。
- 新聞累積在 `data/live/news_live.csv`；因子輸入 = 歷史 `news.csv` 的副本 + `news_live.csv` 的最近 120 天（讓追蹤報導能併回原事件）。

## 交給其他組的檔案

| 檔案 | 給誰 | 內容 |
|---|---|---|
| `daily_text_signal.csv` | 因子篩選 | stock_id, date, **text_event_alpha**（預期超額 log 報酬）, n_active_events |
| `event_impacts_for_graph.csv` | 圖探勘 | 每個有效事件的 impact，可沿供應鏈邊傳到鄰居（節點值的「別人傳來的」部分） |
| `G_by_type.csv` | 說明書 | 各事件類型的效果大小、安慰劑 p 值、收縮權重、樣本外斜率 |
| `trials_log.csv` | 因子篩選（N_trials） | 每跑一次事件研究自動記一行 |

## 檔案說明

- `universe.py`：讀股票名單（接受 `stock_id` 或 `code` 欄位）；`load_aliases()` 讀別名。
- `universe/aliases.csv`：公司別名表（省略字「日月光」、常用詞名稱「世界」只認「世界先進」、「南亞」在「南亞科／南亞電路板」裡不算）。
  發現媒體慣用簡稱漏掉時，直接在這裡加 `add_aliases`（多個用 `|` 分隔）。
- `fetch_month_revenue.py`：月營收 → revenue 事件，與新聞事件合併（見上方）。
- `fetch_mops.py`：MOPS 重大訊息（新版 API `mops/api/t05st01`、`t05st01_detail`）→ 主旨規則分類 → 事件（e_one = 1）。
  清單一檔一年一次請求；說明一則一次（預設只抓登記要測的類型）；請求間隔 3–4 秒。
- `risk_flags.py`：每日風險旗標（過去 5 個交易日有處置／注意公告；只用 T 日 08:30 前可得的公告），daily_run 自動輸出 `risk_flags_<日期>.csv`。
- `daily_run.py`：每天早上的一鍵流程（見上方「每天早上」）。
- `check_mentions.py`：每檔股票「標題沒提到本股」的比例，找別名表漏掉的股票（用法見檔頭）。

- `text_config.py`：所有參數，**＝預先登記**。改任何數字就是一次新嘗試。
- `text_time.py`：新聞 → 可交易日 T（T 日 08:30 前發布才能用於 T；只有日期的新聞保守延後一天；跳過假日）。
- `extract_numbers.py`：YoY/MoM/QoQ、金額（含千分位、美元）、EPS、毛利率、「三成」、期間（含跨年修正）、實際/預估。
- `score_events.py`：同期間或標題相近的文章併成一個事件；**事件分數只用事件日當天可得的文章**。輸出 `e_llm` 與 `e_rule` 兩種分數。
- `event_study.py`、`build_event_signal.py`、`verify_timestamps.py`、`fetch_prices.py`、`tests/`。

## 舊程式發現的問題（已處理或已被取代）

1. **前視偏誤（最嚴重）**：舊的 `build_event_factors.py`、`build_text_factors.py` 用「發布日期」當 source_date，13:00 的新聞被當成當天 08:55 前就知道。模擬資料上這會把效果**高估約 50%**。新流程改用 `tradable_date`，兩支舊程式已移除。
2. **跨年年份錯**：`deduplicate_events.py` 用新聞年份當期間年份，1 月報導的「12 月營收」會被標成今年 12 月。已在 `extract_numbers.py` 修正；舊檔已移除，由 `score_events.py` 取代。
3. **BOM 編碼**：`deduplicate_events.py` 等讀 CSV 沒用 `utf-8-sig`，第一欄名會變成 `﻿article_id`，導致 article_id 讀不到。已修。
4. **只能抓一天**：`collect_news.py` 只吃 `--date`。已加區間、150 檔名單、斷點續抓。
5. 「10月14日」這類日期會被當成 10 月營收期間；「3,312億」會被讀成 312。已修。
6. 重複事件只看同日：同一個 9 月營收在 10/9、10/12 各被報導，舊版算兩次。已改成跨日合併。
7. **同一則營收公告被拆成多個事件（10/16 用 10/8 真實新聞發現）**：台積電 9 月營收被拆成 4 個事件（9 月／Q3／無期間），
   聯發科還多一個「Q4」（標題寫「Q4營運表現受關注」）。事件研究會重複計數、每日因子會重複加總。
   已改：同股票同類型同一可交易日一律合併；期間判斷「N月營收」優先於季；e_rule 優先用 YoY，當天沒有 YoY 才用 QoQ。
8. **別家公司的數字被算給本股**：舊版從整個標題抓第一個「年增X%」。掛在供應鏈股底下的「台積電9月營收年增54%，供應鏈XX受惠」
   會讓 XX 得到 54%。已改：只從標題中第一次提到本股（代號／名稱）之後的文字抽數字；完全沒提到本股的文章不給數字（`mentions_stock`）。
9. **樣本內因子**：`daily_text_signal.csv` 在 train_end 以前的日期，用的 G 就是用同一批事件估的。已加 `g_in_sample` 欄，
   因子篩選評估時只能用 `g_in_sample = False` 的日期。

## 要團隊決定 / 自己確認的事

- ~~e_rule 還是 e_llm~~：**10/14 決定歷史回測只用 `e_rule`**（Gemini 對歷史新聞有記憶偏誤）。`e_llm` 只在前測期間比較。
- ~~假日表~~：10/9、10/26 休市已確認。
- ~~SOURCE_TZ~~：**10/16 驗證完成，FinMind 時間是 UTC**（29 篇比對，中位數差 −8 小時），已設 `SOURCE_TZ = "UTC"`。
- **價格未還原除權息**：事件研究用原始成交均價，除息日會有小幅雜訊；有還原價就換掉。
- **模擬限制**：模擬資料裡隨機事件同月份會被併成一個營收事件，真實資料一個月只有一次營收公告所以不受影響。

### MOPS 重大訊息事件研究（10/17 預先登記；登記時尚未抓全部資料、未看任何報酬）

| trial | 內容 | 結果 | 狀態 |
|---|---|---|---|
| 6 | MOPS 重大訊息依主旨分類，**7 個類型各自檢定**：`buyback`（庫藏股）、`clarify_media`（澄清媒體報導）、`asset_transaction`（取得或處分實體資產）、`board_resolution`（董事會決議）、`guarantee_loan`（背書保證／資金貸與）、`litigation`（訴訟／裁罰）、`disposition_attention`（處置／注意／交易異常） | 見下表 | 10/18 14:24 已跑；14:2x 以 2000 次安慰劑重跑提高精度 |

- 分數 e = 1（`--score-col e_one`，只看事件發生；G 的正負由資料決定，雙尾檢定）、τ = 5（TAU_MAIN）、train_end 2026-09-25（不變）、收縮中心 0。
- 範圍：104 檔候選池、2023-01 起；事件 = 同股票同類型同一可交易日；可交易日 = 台北時間 T 日 08:30 前公告才用於 T 日。
- 分類規則以本次 commit 的 `fetch_mops.MOPS_TYPES` 為準並凍結（規則只依 2330 的 2026 年主旨調整過，沒有看報酬）。
  其他類型（securities_trading、dividend、earnings_report、investor_conference、monthly_revenue、other）不檢定。
  事件數 < 20 的類型 G 自動為 0，但仍計入檢定次數。看到結果後若改規則或加類型 = 新 trial，要先登記。
- **多重檢定**：7 個類型 = 7 個假設，加上先前 5 次 → **總檢定次數 12，Bonferroni 門檻 p < 0.05/12 ≈ 0.0042**。
- 指令：`python event_study.py --events data/processed/mops_events.csv --score-col e_one --train-end 2026-09-25 --out-dir data/processed/trial6_mops --note "trial 6: MOPS"`

**trial 6 結果（τ = 5，e = 1；g 為事件後 5 日相對等權大盤的超額 log 報酬）**

200 次安慰劑的 p 解析度只有 1/200 = 0.005，處置／注意顯示 0.000 無法和門檻 0.0042 比較，
所以用 `--placebo-draws 2000` 重跑（`data/processed/trial6_mops_2000/`）。**這是提高同一檢定的精度，不是新 trial**：
事件檔、類型、τ、train_end 全部相同，N_trials 不變。判斷用保守 p =（超過次數 + 1）/（抽樣次數 + 1）。

| 類型（登記） | n | g | se | p（200 次） | p（2000 次） | 保守 p（2000 次） | 通過 p < 0.0042？ | 樣本外 n／斜率 |
|---|---|---|---|---|---|---|---|---|
| disposition_attention 處置／注意 | 489 | −0.83% | 0.28% | 0.000 | 0.0015 | 0.0020 | **是** | 5／−2.06% |
| buyback 庫藏股 | 179 | +0.78% | 0.37% | 0.025 | 0.0355 | 0.0360 | 否 | 2／+2.57% |
| clarify_media 澄清媒體報導 | 534 | −0.38% | 0.22% | 0.13 | 0.088 | 0.088 | 否 | 4／+3.66% |
| asset_transaction 實體資產交易 | 1127 | −0.19% | 0.12% | 0.14 | 0.128 | 0.128 | 否 | 19／−0.56% |
| board_resolution 董事會決議 | 1986 | +0.17% | 0.11% | 0.125 | 0.152 | 0.152 | 否 | 8／−1.21% |
| guarantee_loan 背書保證／資金貸與 | 566 | −0.25% | 0.22% | 0.32 | 0.262 | 0.262 | 否 | 4／+1.36% |
| litigation 訴訟／裁罰 | 44 | +0.66% | 0.77% | 0.49 | 0.381 | 0.381 | 否 | 0／— |

（g、se 取 2000 次重跑；200 次的 g 只差在安慰劑平均，處置／注意為 −0.84%、se 0.27%。）

**結論（只採登記的 7 類）：處置／注意（交易異常、達公布注意交易資訊標準、處置）事件後 5 日平均超額報酬 −0.83%，
保守 p = 0.0020 < 0.0042，通過 12 次檢定的 Bonferroni 門檻；其餘 6 類不顯著。**
- 樣本外只有 5 個事件（方向相同，−2.06%），證據主要來自估計期。
- 注意／處置是交易所依「價量異常」觸發，這個效果比較像短期過熱後的反轉，不一定是公告「文字」帶來的新資訊。
- 用法：當**風險旗標**（`risk_flags.py`，daily_run 每天輸出），交給因子篩選／系統決定避開或降權；不加進 text_event_alpha。
- 收縮（G）是在 13 個類型（含未登記類型與 other）之間一起做的，只影響 G 的大小，不影響各類型的 p。

**探索性、未登記，不可宣稱**（同一次執行順帶算出，不在登記的 7 類內，不能當作結論或寫成「顯著」）：

| 類型 | n | g | 保守 p（2000 次） |
|---|---|---|---|
| earnings_report 自結／財報 | 3051 | +0.31% | 0.0010 |
| securities_trading 有價證券買賣 | 725 | +0.37% | 0.011 |
| monthly_revenue 月營收公告 | 95 | +1.03% | 0.027 |

若之後要正式檢定這些類型，必須先登記為新 trial（並重算門檻），且最好用 train_end 之後的新資料。

## LLM／規則評測（eval/）

```bash
python eval/make_label_sheet.py        # 已產生：eval/label_sheet.csv（200 則，種子 20261018）
# 人工填 gold_company_specific（true/false）、gold_event_type（8 類）、gold_sentiment（positive/negative/neutral/unclear）
python eval/run_eval.py --methods keyword            # 先跑規則（不連網）
python eval/run_eval.py                              # 規則 + Gemini（200 次呼叫，結果快取，重跑不重複計費）
```
- 依 clean_news 關鍵字類型分層抽樣（每類 ≥15，不足全取），標註表**不含任何模型或規則預測**；分層與權重在 `eval/sample_design.csv`，標註時不要打開。
- 兩種方法都只看標題（條件相同）；Gemini 用 batch_classify 的 prompt 與模型。
- 輸出 `eval/results/`：各類型 precision／recall／F1（樣本與依抽樣權重加權回母體）、混淆矩陣、summary。
  分層超抽了小類型，看全體表現請用加權欄位。
- 標註表含新聞標題，與 data/ 一樣不進 git（`.gitignore`）；要給組員標註請直接傳檔。

## 已知限制

- e_rule 只涵蓋營收類（新聞標題／描述要有 YoY，或用 fetch_month_revenue.py 的月營收）。
- 價格未還原除權息。
- 名單只有候選池 104 檔；圖探勘若需池外公司新聞要另抓。
- **1590 亞德客-KY、6548 長科：FinMind 完全沒有新聞**（10/16 check_mentions）。可能是代號或資料源問題，10/17 用一次請求確認 FinMind 代號；確認前這兩檔文字因子恆為 0。

## N_trials 紀錄（手動補充 trials_log 沒記到的設計變更）

| 日期 | 變更 | 原因 |
|---|---|---|
| 10/14 | 初版：TAU_MAIN=5、線性遞減、收縮中心 0、YOY_SCALE=30 | 事前設定，尚未看真實結果 |
| 10/14 | 歷史分數固定用 e_rule（不是看結果後挑的） | 避免 LLM 記憶偏誤 |
| 10/16 | SOURCE_TZ 改為 UTC | 時間戳驗證結果（不是看報酬後改的） |
| 10/16 | MVP 用 --train-end 2026-09-30 | 目前只有 2026-07 以後的新聞 |
| 10/16 | 事件合併加「同一可交易日」、月營收期間優先、e_rule 優先 YoY、數字須在本股名稱之後 | 修 bug（10/8 真實標題被拆成多事件、別家數字），尚未跑過真實事件研究 |
| 10/16 | event_id 改為 股票_類型_期間；公司別名改用 universe/aliases.csv（取代自動取名稱前兩字） | 修 bug，尚未跑過真實事件研究 |
| 10/16 | 新增月營收事件來源（event_source），事件研究改用合併檔 | 擴大 revenue 事件覆蓋，尚未跑過真實事件研究 |

### 真實事件研究嘗試（每一列 = 一次 trial；N_trials 以此表為準）

共同設定：TAU_MAIN=5、train_end 2026-09-25、收縮中心 0、YOY_SCALE=30、事件檔 event_scores_merged.csv（月營收＋新聞）。

| trial | 時間 | 內容 | revenue 結果（τ=5） | 狀態 |
|---|---|---|---|---|
| 1 | 10/16 23:15 | e_rule；月營收事件日：有 create_time 就用其下一交易日 | n=2841, g=−0.26%, se=0.19%, placebo_p=0.165, G=−0.13% | **作廢** |
| 2 | 10/16 23:17 | e_rule；事件日改為 create_time 下一交易日與期限規則取較早 | n=2898, g=−0.27%, se=0.18%, placebo_p=0.13, G=−0.15% | **作廢** |
| 2b | 10/17 11:35（10/16 預先登記） | 同 trial 2，但用修正後的資料（下方 bug 1–3 已修、股價自 2022-12-01 起） | n=4623, g=−0.15%, se=0.13%, placebo_p=0.265, G=−0.03% | 不顯著；**daily_run 採用此 G** |
| 3 | 10/17 11:35（10/16 預先登記） | `--score-col e_surprise`（tanh((YoY_t − mean(YoY_{t−1..t−3}))/30)），修正後資料 | n=4133, g=+0.15%, se=0.18%, placebo_p=0.43, G=0 | 不顯著 |
| 4 | 10/17 11:35（10/16 預先登記） | `--score-col e_rule --source news`（只用新聞事件），修正後資料 | n=705, g=−0.12%, se=0.27%, placebo_p=0.69, G=0 | 不顯著 |

**結論（10/17）：營收年增率類事件訊號在 104 檔候選池中無顯著 5 日超額報酬（Bonferroni p<0.01 皆未達）。**
三種設定（月營收＋新聞的 YoY、相對近 3 個月的驚奇、只用新聞）的 placebo_p 介於 0.265–0.69，收縮後 G 皆約為 0。
daily_run 預設採用 trial 2b 的 G（revenue G=−0.03%，等於幾乎不下注）；trial 3、4 的 G 收縮為 0，選它們結果相同。
各 trial 的完整輸出在 `data/processed/trial2b|trial3|trial4/`。

**trial 1、2 作廢原因（10/16 審查 deadline_rule_ct_late 時發現）**
1. **法定期限沒有順延（前視一天）**：月營收期限是次月 10 日，遇假日順延到下一個上班日（證交法 36 條）。
   舊規則用「10 日之後第一個交易日」，10 日是假日時那天就是順延後的期限當天，公司可能當天盤中／盤後才公布。
   影響 11 個月份、817 個事件（估計期內 806 個）。已改為「順延後期限之後的第一個交易日」。
2. **交易日曆開始前的事件全擠到第一天**：價格檔從 2024-06-03 開始，2023-01～2024-04 的 1,567 個月營收事件都被放在 2024-06-03，
   合併後每檔留一個 → 98 個事件用 2023–24 的營收配 2024 年 6 月的報酬。已改為日曆開始前的事件丟掉（並計數），股價改從 2022-12-01 抓。
3. （影響新聞事件／trial 4）**新聞 YoY 正負號與指標**：「年增率-34.05%」被讀成 +34.05；「8月獲利年增664%」「前三季年增逾4成」被當成營收 YoY。
   已改為保留數字自帶的負號；前文最近的指標是獲利／EPS 等、或同一子句是累計期間時不採用。

**trial 2b、3、4 在看到任何修正後結果之前登記（10/16）。** 作廢的 trial 仍計入嘗試次數：
**N_trials = 5**（1、2、2b、3、4），Bonferroni 門檻 **p < 0.05/5 = 0.01** 才算顯著。之後再加 trial 也要先登記再跑。

## 已知限制

- e_rule 只涵蓋營收類（新聞標題／描述要有 YoY，或用 fetch_month_revenue.py 的月營收）。
- 價格未還原除權息。
- 名單只有候選池 104 檔；圖探勘若需池外公司新聞要另抓。
- **1590 亞德客-KY、6548 長科：FinMind 完全沒有新聞**（10/16 check_mentions）。可能是代號或資料源問題，10/17 用一次請求確認 FinMind 代號；確認前這兩檔文字因子恆為 0。

## N_trials 紀錄（手動補充 trials_log 沒記到的設計變更）

| 日期 | 變更 | 原因 |
|---|---|---|
| 10/14 | 初版：TAU_MAIN=5、線性遞減、收縮中心 0、YOY_SCALE=30 | 事前設定，尚未看真實結果 |
| 10/14 | 歷史分數固定用 e_rule（不是看結果後挑的） | 避免 LLM 記憶偏誤 |
| 10/16 | SOURCE_TZ 改為 UTC | 時間戳驗證結果（不是看報酬後改的） |
| 10/16 | MVP 用 --train-end 2026-09-30 | 目前只有 2026-07 以後的新聞 |
| 10/16 | 事件合併加「同一可交易日」、月營收期間優先、e_rule 優先 YoY、數字須在本股名稱之後 | 修 bug（10/8 真實標題被拆成多事件、別家數字），尚未跑過真實事件研究 |
| 10/16 | event_id 改為 股票_類型_期間；公司別名改用 universe/aliases.csv（取代自動取名稱前兩字） | 修 bug，尚未跑過真實事件研究 |
| 10/16 | 新增月營收事件來源（event_source），事件研究改用合併檔 | 擴大 revenue 事件覆蓋，尚未跑過真實事件研究 |

### 真實事件研究嘗試（每一列 = 一次 trial；N_trials 以此表為準）

共同設定：e_rule、TAU_MAIN=5、train_end 2026-09-25、收縮中心 0、config_sha1 05ad4f281b、事件檔 event_scores_merged.csv（月營收＋新聞 09–10 月）。

| trial | 時間 | 內容 | revenue 結果（τ=5） | 備註 |
|---|---|---|---|---|
| 1 | 10/16 23:15 | 月營收事件日：有 create_time 就用其下一交易日 | n=2841, g=−0.26%, se=0.19%, placebo_p=0.165, G=−0.13%（不顯著） | G 表已被 trial 2 覆蓋，數字來自當時輸出 |
| 2 | 10/16 23:17 | 事件日改為 create_time 下一交易日與次月 10 日後第一個交易日取較早 | n=2898, g=−0.27%, se=0.18%, placebo_p=0.13, G=−0.15%（不顯著） | 修 2026-04-21 初始化造成的晚到事件（不是看結果改的） |
| 3 | **預先登記** | 分數改用 `e_surprise = tanh((YoY_t − mean(YoY_{t−1..t−3}))/30)`，其餘同 trial 2：`--score-col e_surprise` | （待跑） | 假設：市場已預期穩定的高成長，只有「比近 3 個月更好／更差」才是新資訊 |
| 4 | **預先登記** | 只用新聞事件：`--score-col e_rule --source news`，其餘同 trial 2 | （待跑） | 檢查月營收是否稀釋了新聞事件的效果 |

**trial 3、4 在看到 trial 3、4 結果前登記（10/16）。** 不論結果如何都要記下來；若之後再加 trial 5 以後，也要先登記再跑。
評估顯著性時以 N_trials = 4 做多重檢定校正（例如 Bonferroni：p < 0.05/4 ≈ 0.0125 才算顯著）。
