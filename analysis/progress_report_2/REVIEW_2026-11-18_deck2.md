# 第二次進度報告簡報審查・第二輪（2026-11-18，22 頁新版）

> 審查者：Claude（獨立子代理，只讀檔；沒有執行會呼叫 AI 的程式、沒有看 04 測試集）。
> 審查對象（commit 6d3c2be）：`deck/Team07_Progress2.pptx`（以 `deck/preview/s01～s22.png` 看實際畫面）、`deck/notes.json`、`deck/screenshots/`、`SLIDES.md`。
> 對照：11/18 課程要求、`docs/competition_rules/` 比賽辦法 PDF（第四節、第六節）、`README.md`、01～06 README、`runs/submissions.jsonl` 與 17 個 run 的 `result.json`／`frozen_orders.json`／`event_overlay/orders_*.json`／D-Plan 的 `run_started_at`／`run_completed_at`。
> 第 16 頁與第 20 頁 L2 列是待補頁，不審內容，只考慮填入後的篇幅。

## 總評

**改完下列 6 項必改就可以交；不需要重跑任何分析，全是改字、改講稿。**

故事線清楚：P1 回顧 → 為什麼只有一種方法 → 17 次送件與排行榜 → 線上送件的心得 → AI 四級權限（一線上、三離線）→ 反思 → 下一步。上一輪審查的 11 項必改，在新課程要求下仍適用的都已處理（見第 4 節對照表），數字抽查與送件資料完全相符（17 次、同一程式版本 `rv1:247f55e8232d`、中位數 6.0 分鐘、44 筆委託中 41 筆在 10/27～28、規則／AI／實際委託 17 次全部相同）。

需要處理的問題集中在三處：

1. **第 4 頁把「我們選擇凍結」說成「比賽凍結」**。比賽辦法第六節只規定「投資決策須由 AI Agent 自主產生，不得由參賽者以人為方式直接決定或介入交易內容」，沒有禁止改程式；「前 30 名繳程式碼」在第四節，而且是「得」繳交（為了獎狀），不是第六節的規定。標題、卡片 ③ 與講稿要改成「為了確保不違反這條，我們選擇凍結」。這是助教最可能追問的一頁。
2. **錄影會超時**。講稿現在 585 字（不含第 16 頁），以每分鐘 145 字算已經 4 分 02 秒，還沒算換頁停頓和 L2 結果。目標是含 L2 共約 **490 字**。
3. **課程要求第 (3) 項的「為什麼用這個方法」「花多久」在離線嘗試上不完整**，而且第 4 級只報回測、沒報比賽期（比賽期 AI 反而領先 2.4 點），有選擇性報告的疑慮。

## 1. 是否符合最新課程要求

| 要求 | 現況 | 判定 |
|---|---|---|
| (1) P1 回顧 ≤ 30 秒 | 第 3 頁，講稿 47 字 ≈ 20 秒 | 符合 |
| (2) 新的前處理（選擇性） | 第 15 頁卡片 ②（08:30 前、遮名、開發／測試分開） | 符合（選擇性，夠用） |
| (3) 送件嘗試：幾次 | 第 5 頁：17 次 | 符合 |
| (3) 方法與原因 | 線上：第 4、5 頁清楚。離線：第 12 頁只有「做什麼」，沒有「為什麼做」 | **必改 1-3** |
| (3) 花多久 | 線上：第 5 頁每次執行時間。離線：L2 只有呼叫次數、L3 有「50 次、約 6 秒」（出處未找到）、L4 沒有 | **必改 1-3** |
| (3) 結果 | 第 5、6 頁；離線各級有。L4 只報回測 | **必改 1-4** |
| (3) 心得 | 第 7～11 頁 | 符合 |
| (3) 反思 | 第 20 頁 | 符合 |
| (4) 排行榜截圖 | 第 5 頁 | 符合，有小問題（1-5） |
| (5) 改善計畫（選擇性） | 第 21 頁 | 符合 |
| 影片 ≤ 4 分鐘 | 585 字已超過 | **必改（第 3 節）** |

**1-1【必改】第 4 頁不要說「比賽凍結了策略」。** 對照比賽辦法：

| 投影片說法 | 辦法原文 | 判定 |
|---|---|---|
| Trades must come from the AI agent; no human may decide or intervene | 六(一)「投資決策須由AI Agent自主產生，不得由參賽者以人為方式直接決定或介入交易內容」 | 正確（但原文對象是「交易內容」） |
| The strategy was filed Oct 21–26 | 六(三)「10/21~10/26 須額外繳交『ETF 投資策略說明文件』」 | 正確；但辦法沒說申報後不能改 |
| decisions are spot-checked against trades | 六(十四)(6)「當日Agent交易決策與交易行為間不一致(抽檢)」 | 正確；但它檢查的是「決策報告 vs 交易」，不是「策略 vs 申報」 |
| the top 30 hand in their code | **四(二)**「凡最終成績達排名前 30 隊…**得**於 12/2 前繳交 Agent 程式碼」（獎狀用）；四(一)／一(八) 各組前 6 名須繳程式碼審查 | 出處不是第六節；是「得」不是「須」 |
| **標題** The contest freezes the strategy | 辦法沒有這條 | **過度宣稱** |
| **卡片 ③** Changing the live method after seeing results would be human intervention | 辦法沒有逐字這樣寫，是我們的解讀 | **要標成我們的判斷** |
| **講稿** we cannot try a new method each day | 同上 | **過度宣稱** |

改法：
- 標題：“To keep the AI autonomous, we froze one method and tested alternatives offline”
- 卡片 ① 最後一句改：“…decisions are spot-checked against trades; top teams' code is reviewed.”（或 “the top 30 may submit code”）
- 卡片 ③：“Rewriting the live method after seeing results could count as human intervention, so we chose not to. We re-ran alternatives offline on the same data, with tests fixed in advance.”
- 講稿（約 45 字）：“Unlike a usual competition, we did not switch methods between submissions. Trades must come from the AI agent with no human intervention, and we filed our strategy before the start. To stay clearly inside that rule, we froze one method live and tested alternatives offline.”
- 另外建議在卡片 ② 補半句「AI agent ＝整條自動流程（規則＋Claude）」：同一頁上「交易必須來自 AI agent」緊接著「規則決定股數、AI 只能暫緩」，助教會問「那規則算不算 AI agent？」。

**1-2【必改】第 5 頁「Automatic, about 22:00 each night」與送件資料不完全相符；10/28 送兩次要交代原因。** D-Plan 的 `run_started_at`（以交易日標示）：13 次在前一晚 22:00～22:16 開始，另外 4 次不是：10/27 交易日 20:38、10/28 第一次 19:46、11/05 交易日 23:22、11/17 交易日 **01:13**（當天凌晨）。另外 11/13 起的執行時間是 1.5、2.8、1.5 分鐘，不是「2–3 min」。10/28 第一次（19:46）是 DEGRADED（`twse_qfiis:FeedMissing`，外資持股資料缺），只產生 2 筆委託；22:00 那次資料齊全、19 筆，取代前一次。
因為第 4 頁的論點是「沒有人為介入」，這頁的時間描述必須精確，否則助教一對時間戳就會懷疑。改法：
- Time 列：“Scheduled 22:00 the night before (4 runs started 19:46–01:13); median **6 min**. Nov 12: 29 min (AI timed out); Nov 13–17: AI out of credit, 1.5–3 min, rules only.”
- Attempts 列括號改：“(Oct 28 twice: the first run lacked foreign-ownership data; the full-data run replaced it.)”
- 若那幾次是人手啟動，也照實寫 “started by hand after the scheduled run failed; same code and inputs”——啟動程式不等於決定交易內容，講清楚反而安全。

**1-3【必改】離線嘗試要補「為什麼」和「花多久」。** 最省篇幅的做法是在第 12 頁每個方塊的說明行加兩行（字小一點即可），讓這一頁本身就是課程要求 (3) 的總表：

| 級 | Why（依 README） | Time / cost（依 README） |
|---|---|---|
| L1（線上） | 開賽前設計：只在官方公告的重大事件踩煞車 | 每晚約 6 分鐘，17 次 |
| L2 | AI 判成利空的 5～7 張卡被規則擋下，它對嗎？（第 13 頁假說） | 1,053 個股票日、每個一次呼叫；11/18 00:30～11/19 03:00 |
| L3 | 選舉週大跌時，市場新聞在規則裡沒有通道（README 第 175 行） | 50 次呼叫、約 250 萬 token |
| L4 | 測另一個極端：全權交給 AI | 組員 11/08～11/17，84 次呼叫 |

第 17 頁的 “50 calls, about 6 s each”：在 05 README 與 outputs 找不到「6 秒」的出處（只有「50 次約 250 萬 token」）。請確認，找不到就改成 “50 calls, ~2.5M tokens”。

**1-4【必改】第 19 頁（及第 12、20 頁）L4 要同時報比賽期。** 03 README 第 29、51 行：比賽期 10/27～11/06（9 天）組 B −11.8%、規則 −14.2%，**AI 領先約 2.4 點**，主要來自選股；回測期才是落後 2.42 點。現在只報回測，標題 “did not beat the rules” 等於挑了對結論有利的那一段。改法：
- Result 列：“Backtest Jul 31–Oct 21: +3.6% vs the rules' +6.0%. Contest Oct 27–Nov 6: −11.8% vs −14.2%, only 9 days. Incremental IC +0.017, not significant.”
- 標題：“Letting the AI pick every stock lost the backtest, mostly to turnover”
- 第 12 頁 L4 結果框：“Lost the backtest (turnover)”；第 20 頁 L4 影響欄：“−2.4 pts in backtest (mostly turnover); +2.4 in 9 contest days”。
- 講稿見第 3 節。

**1-5【建議】截圖。** 日期、數字和投影片一致（11/17 收盤、列入排名 388 隊、第 201 名、−14.36%、第 16/24 交易日；學生組第 163 名在 `dashboard_1117.png`）。三個小問題：
- 標題寫 “top 3”，但下半張截圖顯示到第 4 名。改 “top 4” 或裁到第 3 名。
- 截圖在投影片上字很小，錄影畫面上 “201 / TEAM_11586 / −14.36%” 幾乎看不清。建議在我們那一列加一個框或箭頭，並把上半張放大（可以只留我們那一列＋上下各一列）。
- “student 163rd” 在投影片截圖裡看不到。可以把 dashboard 的「目前名次 #201 學生組第 163 名」那一格裁下放進來，或在文字加 “(dashboard)”。注意 dashboard 寫「第 17/24 交易日」、排行榜寫「第 16/24」，若放 dashboard 截圖，助教可能會問，建議只裁名次那一格。

## 2. 邏輯與銜接

順序是順的，不需要搬頁。主要是 22 頁在 4 分鐘內太密（平均 11 秒一頁）。建議：

**2-1【建議】第 9、11、14 頁移到「Thank you」之後當附錄，第 2 頁錄影跳過。** 這三頁的結論沒有被反思頁直接用到（第 20 頁沒有「領先者不固定」「分數訊號」的列），講稿也已經是一句或不唸。移到附錄後錄影只剩 18 頁，投影片仍完整交給助教。若想保留在正文，至少錄影時停 1～2 秒、不唸。第 11 頁要注意：第 21 頁 ③「Follow the score」的依據就是它，移到附錄時在 ③ 加 “(appendix A2)”。

**2-2【建議】第 2 頁大綱 04 標題 “Offline attempts: the AI”，但第 1 級是線上。** 改 “The AI: one level live, three offline”，第 12 頁頁首同改。

**2-3【建議】第 11 頁 “Higher-score groups fell less” 不嚴格成立**：Q2（−16.7）比最低組（−16.0）還差。改 “Higher-score groups broadly fell less”。

**2-4【建議】第 14 頁結論 “switched off by its own rules”**（上一輪 4-10 的建議未改）：事件層有在運作，只是沒有觸發，改 “kept idle by its own rules”。

**2-5【建議】第 16 頁填入時要同步改的地方**（避免漏改）：第 12 頁 L2 結果框、第 13 頁假說框 “level 2 tests it”、第 15 頁頁尾 “run … until Nov 19, 03:00”（改成實際完成數）、第 20 頁 L2 列與結論句、第 21 頁 ①、第 20 頁講稿 “depends on the stock-level test”、SLIDES.md 對應各頁。第 16 頁版面照上一輪 1-5：A～D 四行縮成頁底一行小字，主體放價差與 90% 信賴區間的圖。

## 3. 錄影長度

`notes.json` 空白分詞：要唸的 585 字（第 11、14 頁的 “(Shown briefly, not narrated.)” 後面還有 19＋7 字，若照唸就是 611 字）。以每分鐘 145 字計，4 分鐘可唸約 580 字，扣掉 18～22 次換頁各約 1 秒、截圖頁停留，**實際上限約 520 字**；再留 30 字餘裕給口誤，**含 L2 目標 490 字**。

**3-1【必改】講稿刪到約 450 字（不含 L2），L2 給 40 字。** 每頁建議：

| 頁 | 現在 | 建議 | 做法 |
|---|---|---|---|
| 1 封面 | 14 | 14 | 不動 |
| 2 大綱 | 17 | 0 | 錄影跳過 |
| 3 P1 回顧 | 47 | 35 | 刪 “so every value is used only after it became public” 改 “with no look-ahead” |
| 4 為什麼一種方法 | 49 | 45 | 用 1-1 的版本 |
| 5 送件與排行榜 | 52 | 45 | 見下方範例 |
| 6 虧損 | 34 | 28 | 刪 “uses our rules but” 等贅字 |
| 7 名次跟大盤 | 24 | 20 | — |
| 8 大跌日 | 52 | 35 | 見下方範例 |
| 9 領先者不固定 | 18 | 0 | 附錄／跳過 |
| 10 電子股 | 20 | 18 | — |
| 11 分數訊號 | (19) | 0 | 附錄／跳過 |
| 12 權限階梯 | 28 | 22 | — |
| 13 L1 | 30 | 28 | 加 “and holding back did not visibly cost us”，取代第 14 頁 |
| 14 L1 吃虧？ | (7) | 0 | 附錄／跳過 |
| 15 L2 設計 | 25 | 22 | — |
| 16 L2 結果 | — | **40** | 一句結果＋一句「代表什麼」；不要唸 A～D |
| 17 L3 天花板 | 26 | 22 | — |
| 18 L3 結果 | 40 | 30 | 刪 “In election week it expected rebounds” |
| 19 L4 | 25 | 30 | 加比賽期（1-4） |
| 20 反思 | 46 | 35 | 見下方範例 |
| 21 下一步 | 38 | 30 | 見下方範例 |
| 22 謝謝 | — | 0 | — |
| **合計** | **585** | **約 490（含 L2 40）** | ≈ 3 分 25 秒＋換頁約 20 秒 ≈ 3 分 45 秒 |

範例：
- 第 5 頁（45 字）：“We submitted seventeen times, once per trading day, always with the same code version. A run took a median of six minutes. Forty-one of our forty-four orders came in the first two days. On November seventeenth we were down fourteen point four percent, two hundred first of three hundred eighty-eight.”
- 第 8 頁（35 字）：“The gap opens on five crash days. When the market fell, the top fifty fell about forty percent as much; we fell ninety. That exposure is enough to explain the gap; fifteen days cannot separate skill from luck.”
- 第 19 頁（30 字）：“Level four, offline: a teammate let the AI pick every stock. It lost the backtest, mostly to turnover costs; it led in nine contest days, too few to count.”
- 第 20 頁（35 字）：“Our reflection: we lost what the market lost, and our gap to the leaders is crash-day exposure. Live, the AI changed no order; offline, it showed no timing edge. Level two decides whether it earns more authority.”
- 第 21 頁（30 字）：“Our challenges were AI quota and timeouts; the AI layer stopped for four days and is now fixed. Next: decide the event layer from level two, then backtest exposure and portfolio construction. Thank you.”

**第 16 頁填入後的控制方式**：L2 講稿封頂 40 字；若結果需要更多字（例如結果 B 要解釋產業行情），從第 6、10、17 頁各再刪 5 字，不要動第 4、5 頁（課程必要項）。錄完實測，超過 3 分 50 秒就先砍第 10 頁講稿（改成只停畫面）。

**3-2【建議】把 `notes.json` 第 11、14 頁的文字改成純標記**（例如 “(Appendix, not narrated.)”），避免錄影者照唸；SLIDES.md 第 5 行「控制在 580 字內」改成「控制在 490 字內（含第 16 頁）」。

## 4. 一致性與正確性

**送件資料核對（全部相符）**：

| 投影片說法 | 資料 | 結果 |
|---|---|---|
| 17 次送件，10/27～11/17（以交易日計），10/28 兩次 | `submissions.jsonl` 17 行；16 個交易日＋10/28 seq 2 | ✓ |
| 每次同一程式版本 | 17 個 `result.json` 的 `code_version` 全是 `rv1:247f55e8232d` | ✓ |
| 中位數 6 分鐘 | 17 次：1.5～28.7 分，中位數 6.0 | ✓ |
| 11/12 29 分鐘（AI 逾時） | 28.7 分，`BudgetExceeded: wall time > 1500s` | ✓ |
| 11/13 起 AI 層停擺、2～3 分鐘 | 11/13、11/16、11/17：`credit balance is too low`，1.5／2.8／1.5 分 | 原因 ✓；時間應為 1.5～3（1-2） |
| 事件層 11/12 起停擺 4 個交易日（第 21 頁） | 11/12、11/13、11/16、11/17 皆 DEGRADED | ✓（第 5 頁寫「from Nov 13」與此不一致，照 1-2 改） |
| 44 筆委託，41 筆在 10/27～28，之後 3 筆 | 生效的送件：22＋19＋0…＋1＋2＝44 | ✓ |
| 17 次中規則、AI、實際委託完全相同 | 每次 `orders_R`＝`orders_AI`＝`frozen_orders` | ✓ |
| 11/17 −14.36%、388 隊第 201 名、學生組 163 | 截圖 | ✓ |
| −12.51%（11/16）→ −14.36%（11/17）日報酬 −2.11% | 0.8564／0.8749 − 1 ＝ −2.11%，與 dashboard 一致 | ✓ |
| 策略申報 10/21～26 | 辦法六(三) | ✓ |
| P1：271 → 4、+0.71／季、CI 0.43～1.15 | `progress_report_1/期中簡報_內容整理.md` | ✓ |

**上一輪必改清單的處理狀況**：

| 上一輪必改 | 狀況 |
|---|---|
| 1. 新增資料與前處理頁 | 新要求改為選擇性；第 15 頁已涵蓋，可不另加 ✓ |
| 2. 第 3 頁補比賽概述 | 新要求不需要；第 4 頁有比賽規則 ✓ |
| 3. 講稿砍到約 550 字 | 826 → 585，**仍超時**（本次 3-1） |
| 4. 10/29 事實錯誤、10/28 未畫註明 | ✓ 已改 “Oct 28, Nov 10–11”＋小字 |
| 5. 第 19（現 20）頁結論句、“Enough to explain” | ✓ |
| 6. 下一步標題與 ③④ 順序 | ✓ 與 README 一致 |
| 7. L4 IC 措辭 | ✓ |
| 8. “alone explains” 與 β 橋接 | ✓ |
| 9. −12.20%／−7.14% 註明近似 | ✓ 兩頁都有小字 |
| 10. 領先者頁標題與「0 隊」註解 | ✓ |
| 11. SLIDES.md 同步 | ✓（本次見第 5 節） |

**4-1【建議】英文措辭。** 大致守住「證據」用語。剩下幾處：
- 第 6 頁標題 “the market took 11.97%”：E0 是同規則市值加權的 22 檔，不是大盤指數；第 6 頁表格已定義 E0，可以保留，但講稿 “we lost what the market lost”（第 20 頁）同理，建議第 6 頁 E0 列加 “(our market proxy)”。
- 第 20 頁標題 “the AI has not helped yet”：L2 還沒出來、L4 比賽期領先，改 “the AI has not shown it helps yet” 較穩。
- 第 21 頁 “now fixed”：README 註明 11/18 確認；但 11/17 那次送件仍是 DEGRADED，若 11/18 晚上那次送件已恢復，可寫 “fixed from Nov 18”，更具體。

## 5. 中文對照（SLIDES.md）

- 22 頁齊全，每頁都有圖、投影片文字中譯、講稿中譯。抽查第 4、5、7、8、9、13、17、18、19、20、21 頁，翻譯忠實，數字一致。
- **【必改，隨上面修改同步】** 第 4 頁（1-1）、第 5 頁（1-2）、第 12、19、20 頁（1-3、1-4）改完要同步中譯；開頭第 5 行字數目標改 490。
- **【建議】** 開頭「課程要求對應」第 10 行「所以開賽後只能有一種線上方法」同樣是過度宣稱，改「為了確保不違反這條，我們選擇開賽後只跑一種線上方法」。
- **【建議】** 第 5 頁譯文「每晚約 22:00 自動執行」照 1-2 改。

## 必改清單

1. **第 4 頁**：標題改 “To keep the AI autonomous, we froze one method and tested alternatives offline”；卡片 ③ 改成「可能被視為人為介入，所以我們選擇不改」；「前 30 名繳程式碼」改 “top teams' code is reviewed”（出處是第四節、且是「得」）；講稿 “we cannot” 改 “we did not … to stay clearly inside that rule”。（1-1）
2. **第 5 頁**：時間描述照實（排程 22:00、4 次在 19:46～01:13 開始、11/13 起 1.5～3 分鐘），10/28 第二次送件註明原因（第一次缺外資持股資料）。（1-2）
3. **離線嘗試補「為什麼」與「花多久」**：第 12 頁每級加 Why／Time 兩行；第 17 頁「約 6 秒」找不到出處就改「約 250 萬 token」。（1-3）
4. **第 4 級同時報比賽期**（−11.8% vs −14.2%，9 天）：第 19 頁 Result 列、標題，第 12 頁結果框，第 20 頁 L4 列。（1-4）
5. **講稿刪到含 L2 約 490 字**：第 2、9、11、14 頁不唸（建議 9、11、14 移附錄），第 8 頁 52 → 35、第 20 頁 46 → 35、第 21 頁 38 → 30；L2 封頂 40 字；錄完實測 ≤ 3 分 50 秒。（3-1）
6. **SLIDES.md 同步**以上各頁中譯、字數目標與開頭「只能有一種方法」的措辭。（第 5 節）
