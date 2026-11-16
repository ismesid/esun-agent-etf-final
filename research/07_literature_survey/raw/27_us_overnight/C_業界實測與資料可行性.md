# C. 業界實測與資料可行性：用隔夜美股指標決定台股買法

- 調查日期：2026-10-11（台北）
- 負責角度：業界實測、資料時點、免費資料來源、台積電 ADR 溢價計算
- 方法：WebSearch／WebFetch 讀網頁與文件，加上讀專案內已存的 FinMind 文件快照（`research/raw/17_finmind/`）。**沒有安裝套件，也沒有執行任何呼叫外部 API 的程式。**
- 證據等級：
  - 【全文】：打開原文讀過該段
  - 【摘要】：只讀到摘要
  - 【搜尋片段】：只看到搜尋引擎摘錄
  - 【實測】：實際打開官方頁面或文件，確認當下顯示的內容
  - 【推論】：由上面的證據推出來，沒有直接來源
  - 【未驗證】：沒有查到，或需要跑程式才能確認

---

## 0. 一頁結論

| # | 問題 | 結論 | 證據 |
|---|---|---|---|
| 1 | 業界有沒有實測「隔夜美股 → 台股」？ | **有，但都是指數層級的時間序列相關，沒有 150 檔選股的截面 IC，也沒有扣成本的選股回測。** FinLab（2015-01～2026-06，yfinance 資料）：台股當日報酬跟美股前一晚報酬的相關係數是 S&P 500 0.43、Nasdaq 0.45、費半 0.49；同日相關只有 0.15。 | 【全文】 |
| 2 | 隔夜美股資訊在台股哪一段被消化？ | 市場先生（2005 年中～2015 年初，約 2000 筆，S&P 500 對台股報酬指數）：美股漲跌跟台股**隔日開盤**的相關是 0.77，跟**盤中（開→收）**是 −0.17。美股漲時台股開高的機率 87%，但盤中續漲只有 42%。作者結論：「知道開盤會上漲對獲利沒有幫助」。學術論文方向一致：外溢集中在 close-to-open，開盤有過度反應。 | 【全文】（市場先生）；學術【搜尋片段】 |
| 3 | 對我們「T 日成交均價進場」的意思 | 美股訊號大多在**開盤跳空時就反映完了**，成交均價已經含跳空，所以拿不到這段。還能用的只剩兩種：(a) 開盤過度反應後的**日內反轉**；(b) **5–10 日**的延續或反轉。這兩種業界都沒有公開回測，要自己驗。 | 【推論】（依 #2） |
| 4 | ADR 溢價有沒有回測、勝率或 IC？ | **找不到任何「溢價 → 2330 隔日或 5–10 日報酬」的公開回測。** 只有溢價水準的描述和券商觀點：瑞銀認為溢價約 10% 時買 ADR 賣台股合理，接近 30% 時反向操作。溢價水準會隨制度和資金結構漂移：2024-06 為 21%（過去五年平均 <8%），2025-12 約 26%，2026-05 月均 13.7%，2026-10-09 為 13.44%。定態檢定結果分歧（ADF p=0.28，PP p=0.01）。 | 【全文】 |
| 5 | ADR 換算比例 | **1 ADS = 5 股普通股**（台積電 2024 年報）。溢價 = (TSM 美元價 × USD/TWD ÷ 5) ÷ 2330 價 − 1。 | 【全文】 |
| 6 | 美股收盤是台北幾點？2026 夏令時間何時結束？ | 夏令時間收盤是台北 **04:00**，冬令是 **05:00**。2026 年夏令時間在 **11/1（日）02:00** 結束。比賽期間：美股 10/23～10/30 這幾個交易日在 04:00 收，美股 11/2 起在 05:00 收。另外，《陽光保護法案》眾議院已在 7/14 通過，參議院到 10/3 仍卡著；若在 11/1 前立法，回撥可能取消。 | 【全文】 |
| 7 | 比賽期間台美假日錯開 | 台股 **10/26（一）補假**，所以 T=10/27 要累計美股 10/23 和 10/26 兩個交易日。美股 **11/26（四）感恩節休市**，所以 T=11/27 **沒有新的美股收盤資訊**。美股 11/27 只開半天（13:00 ET 收）。 | 【全文】 |
| 8 | 怎麼對齊才不會前視 | 台股日 T 只能用「美東日期 ≤ T−1（日曆日）」的美股日 K。要用 as-of join，**不要先 inner-join 再 shift**。註：使用者舉的「美股 10/23 → 台股 10/24」在 2026 年不成立，因為 10/24 是週六；10/23 的美股資料實際對應 T=10/27。 | 【推論】（時區算術，見 §2） |
| 9 | yfinance | ^GSPC、^IXIC、^SOX、TSM、NVDA、TWD=X 都抓得到（^SOX、TWD=X 我開過 Yahoo 頁面）。`auto_adjust` 預設是 True，Close 已經是還原價。Yahoo 依 IP 限流，2025-02 起多次出現 429，維護者在 2026-01 建議做快取。官方聲明只限個人使用。 | 【實測】／【全文】 |
| 10 | FinMind 免費版 | `USStockPrice`：Free，文件說每天 08:00 更新，範例只有 ^DJI，**沒確認有 ^SOX 或 TSM**。`TaiwanExchangeRate`：Free，19 種幣別，欄位是銀行買賣價。`TaiwanFuturesDaily`：Free，要帶 data_id，有 `trading_session=after_market`（夜盤），**更新時間是週一至五 16:30，所以當天夜盤 08:55 前拿不到**。即時期貨 snapshot 要 Sponsor 才能用。額度：匿名 300 次/小時，註冊 600 次/小時。 | 【全文】 |
| 11 | 台指期夜盤 | TAIFEX 官網「期貨每日交易行情」的盤後時段：2026-10-11（週日）就查得到歸屬 10/12 的夜盤行情（10/08 15:00～10/09 05:00）。「前 30 個交易日每筆成交」中，10/12 那筆的時間戳是 **10/09 05:11**。所以官網在夜盤收盤後很快就公布了，但這只是單一樣本。OpenAPI 沒寫更新時間；使用者說的「晚一天」我沒驗證，因為沒有呼叫 API。官網逐筆只給近 30 個交易日，更早的要付費。 | 【實測】（單例） |

**一句話**：業界證據支持「美股前一晚會影響台股**開盤**」，不支持「會影響台股**盤中**」。用成交均價進場時，美股訊號的價值要另外驗證，不能直接套用「美股漲→買」。資料面三個關鍵：(1) 用時間戳做 as-of 對齊；(2) 處理 10/27、11/27 兩個假日錯開的日子；(3) 夜盤即時資料只能從 TAIFEX 官網拿，FinMind 免費版要到 16:30 才有。

---

## 1. 業界／社群實測

### 1.1 有數字的實測

| 來源 | 類型 | 設定 | 數字 | 期間 | 證據 |
|---|---|---|---|---|---|
| 市場先生〈如果美股昨天收高，台股隔天開盤有 87% 的機率上漲…〉 | 業界部落格 | S&P 500（價格指數）對台股報酬指數；有處理台美交易日不同（春節、聖誕） | 開盤相關 0.77；當天收盤相關 0.44；盤中相關 −0.17。美股漲→台股開盤漲 87%、盤中漲 42%。美股跌→台股開盤跌 62%（美股跌超過 0.5% 時是 81%），盤中跌 49%。作者估背離策略每 100 天約 1%～10%，較差的那版不夠付交易成本。 | 2005 年中～2015 年初，約 2000 筆 | 【全文】 |
| FinLab〈台股相關性分析：Python 相關係數正確算法…〉 | 業界教學 | yfinance `^TWII` 對 `^GSPC`、`^IXIC`、SOX，用日報酬（不是價格）。美股報酬往後移一個交易日。 | 前一晚：S&P 0.43、Nasdaq 0.45、費半 0.49；同日：0.15。另外示範一個配對交易，含成本年化 −1.04%，不含成本 +1.35%。 | 2015-01～2026-06（快照日 2026-06-09） | 【全文】 |
| chungderson/tsmc-adr-premium（GitHub） | 個人專案 | TSM 對 2330，用未還原收盤價，比例 1:5，USD/TWD（沒寫來源） | ADF p=0.2816（不能拒絕非定態）；Phillips-Perron p=0.01（拒絕）。作者解讀為長記憶性，收斂「extremely slow」。**沒有預測檢定。** | 2004 至今 | 【全文】（README） |
| jameschen108/tw-stock-sentiment（GitHub） | 個人專案 | 把 TSM、^SOX 的隔夜變動當**控制變數**，預測台股**成交量**和日內振幅（不是報酬） | 加入 ADR 和 SOX 後，PTT 情緒對成交量的 MSE 改善剩 0.96%，「about 3/4 of it was relaying the ADR's overnight move」 | 開發 2019–2023；測試 2024；複驗 2025-01～2026-09 | 【全文】（README） |
| 群益投信（經媒體轉述） | 投信統計 | 台股盤中大跌超過 2000 點後 20 日 | 平均漲 6.5%，正報酬 100%，**只有 4 個樣本** | — | 【搜尋片段】 |

**解讀【推論】**

- FinLab 的 0.43～0.49 是台股**收盤到收盤**的報酬，裡面包含開盤跳空。市場先生把它拆開後，相關性幾乎都落在開盤（0.77），盤中是負的（−0.17）。兩份資料相隔十年、指數不同，但結論方向一致。
- 費半（0.49）比 S&P（0.43）高，符合台股以半導體為主的結構。不過差距不大，三個美股指數彼此高度相關，**同時放進模型會有共線性**。
- 業界數字全部是**大盤指數的時間序列**，沒有人公開過「隔夜美股報酬對 150 檔個股做截面排序」的 IC 或分組報酬。

### 1.2 只有觀點、沒有回測

| 來源 | 內容 | 證據 |
|---|---|---|
| 凱基證券專欄（2020-12-11） | 算出溢價 15.8%，是五年高點（以前印象中只有 2～3%）。匯率用 28.52 和用盤中 28.25 會差約 1%。把溢價當成**市場熱度指標**，不建議追價。**沒有回測。** | 【全文】 |
| 經濟日報引用瑞銀宋鼎文（2026-04-23） | 溢價約 10% 時「買進 ADR 並賣出台灣股票」合理，接近 30% 時反向。本月平均 17%（一年低點），2025-12 近 26%，過去一年平均約 22%；法說會當天曾觸及 10% 低點。 | 【全文】 |
| GuruFocus／Yahoo（2026-06-02，彭博資料） | 2026-05 平均溢價 13.7%，兩年低點，連五個月下降。原因是本地資金買進台股、台股今年漲超過 50%（ADR 漲不到 40%）。 | 【全文】 |
| TechNews 轉 MoneyDJ（2024-06-17，彭博資料） | 6/14 溢價 21%，過去五年平均 <8%，2009 年以來新高。押價差收斂的「買台股、空 ADR」套利遭反噬。 | 【全文】 |
| 工商時報（2024-06-18） | 「今年 2 月農曆新年台股休市期間，台積電 ADR 與股票的溢價幅度甚至高達 30%」，這說明台股休市時溢價會被高估。 | 【全文】 |
| 各媒體盤前評論（費半、ADR、夜盤） | 都是個案描述，例如「夜盤漲 670 點，明天大概開高」，**沒有統計**。 | 【搜尋片段】 |

### 1.3 學術（只列出處，不是本組重點）

- 蔡佳樺、周雨田（2008，陽明交大碩論，分量迴歸）：美股對台股的外溢集中在 close-to-open；open-to-close 有過度反應效果。【搜尋片段】
- 2007 年 DCC-GARCH 碩論：close-to-open 受美股影響最大，台股開盤有過度反應。【搜尋片段】
- Chang et al.（2011, *Managerial Finance*, doi:10.1108/03074351111092148）：台股加權指數在開盤時，對 E-mini Nasdaq 100 期貨大漲有過度反應。【搜尋片段】
- 中央大學碩論（夜盤）：盤後時段台指期報酬跟日盤報酬**顯著負相關**。【搜尋片段】
- 淡江大學碩論（2017-05～2024-12）：盤後成交量對隔日日盤報酬和開盤跳空有正向預測力。2020-03-23 改逐筆撮合後，盤後平均報酬由微負轉為小幅顯著正。【搜尋片段】

【推論】學術和業界一致指向「開盤跳空 + 盤中部分反轉」。如果反轉存在，大跌夜後以 T 日均價進場，可能比開盤進場划算。但上面沒有任何一篇測過「5–10 日」的持有期。

### 1.4 找不到的東西

- 以「隔夜美股報酬／SOX 報酬」做台股**截面**選股的 IC、分組報酬、勝率：**找不到**。
- 「ADR 溢價 → 2330 隔日或 N 日報酬」的回測和勝率：**找不到**。搜尋過中英文、GitHub、券商、FinLab。
- NVDA 對台灣 AI 供應鏈個股的隔日相關：**只有新聞個案**，沒有統計。

---

## 2. 資料時點

### 2.1 美股收盤換算台北時間

| 期間 | 美東時區 | 常規盤（台北） | 盤後交易（台北） | 證據 |
|---|---|---|---|---|
| 夏令（3 月第二個週日～11 月第一個週日） | EDT, UTC−4 | 21:30～次日 04:00 | 04:00～08:00 | 【全文】（Yahoo 奇摩、工商時報整理） |
| 冬令 | EST, UTC−5 | 22:30～次日 05:00 | 05:00～09:00 | 【全文】 |

- **2026 年夏令時間結束：11/1（日）02:00**。【全文】（Farmers' Almanac 2026-09-23 更新、Time Out 等）
- 《陽光保護法案》（H.R. 139）在 2026-07-14 以 308–117 通過眾議院，已送參議院商業委員會。10/3 川普公開要求參議員 Cotton 不要再阻擋。**到 10/3 仍未成法**。若在 11/1 前成法，回撥可能取消。【全文】／【搜尋片段】
  - 【推論】實作時用時區資料庫（`zoneinfo` 的 `America/New_York`）算收盤時間戳，不要寫死「冬令 +1 小時」。法律如果改了，只要系統 tzdata 更新就好。比賽前一週再確認一次。
- NYSE 2026 休市日：1/1、1/19、2/16、4/3、5/25、6/19、7/3、9/7、**11/26**、12/25。提早收盤（13:00 ET）：**11/27**、12/24。【實測】（NYSE 官網）
- 盤後交易（台北 04:00～08:00 或 05:00～09:00）在 08:55 前**看得到**。但 yfinance 日 K 預設 `prepost=False`，不含盤後價。如果遇到美股盤後財報（例如 NVDA），日 K 收盤價會漏掉這段資訊。【全文】（yfinance docs）＋【推論】

### 2.2 比賽期間逐日對照（2026-10-27～11-27）

規則：台股日 T 的前一個台股交易日記為 T_p。對 T 來說，「新的」美股交易日是**美東日期落在 [T_p, T−1] 的美股交易日**。原因：美東日期 T_p 那一場在台北 T_p 21:30 開盤，晚於台股 T_p 13:30 收盤；美東日期 T_p−1 那一場在台北 T_p 早上已經收盤，T_p 的台股價格已經反映過了。【推論】

| 台股 T | T_p | 新的美股交易日（美東日期） | 美股收盤（台北時間） | 備註 |
|---|---|---|---|---|
| 10/27（二） | 10/23（五） | 10/23（五）、10/26（一） | 10/24 04:00、10/27 04:00 | 台股 10/26 補假（光復節）。**要累計兩天**。【推論】TAIFEX 10/26 沒有夜盤，所以夜盤資料只涵蓋到美股 10/23。 |
| 10/28～10/30 | 前一日 | T−1 | T 04:00 | 夏令。FOMC 10/27–28，決議在台北 10/29 02:00，含在 10/28 美股收盤內。 |
| 11/2（一） | 10/30（五） | 10/30（五） | 10/31 04:00 | 11/1 夏令結束。 |
| 11/3（二） | 11/2 | 11/2（一） | 11/3 **05:00** | 開始冬令。 |
| 11/4（三） | 11/3 | 11/3（二） | 11/4 05:00 | 11/3 美國期中選舉（法定日期）。開票落在美股收盤後，結果會在台北 11/4 白天陸續出來，**大部分不在 11/3 美股收盤價裡**。【推論】 |
| 11/19（四）前後 | 11/18 | 11/18（三） | 11/19 05:00 | NVDA 財報**預估** 11/18 盤後（未經官方確認）。財報在台北約 05:00 之後公布，只會反映在盤後價，不在日 K 收盤裡。【搜尋片段】 |
| 11/26（四） | 11/25 | 11/25（三） | 11/26 05:00 | |
| 11/27（五） | 11/26 | **無**（感恩節休市） | — | 美股訊號應為「無新資訊」（n=0），**不可以往前填 11/25 的報酬**。 |

台股 2026 年 11 月沒有休市日（10 月是 10/9、10/10、10/25、10/26）。【全文】（wearn 轉載證交所表＋經濟日報）證交所官網頁面要按查詢才顯示，我沒抓到原表。【未驗證】

### 2.3 台美假日錯開的一般規則【推論】

| 狀況 | 例子 | 處理 |
|---|---|---|
| 美股休市、台股開市 | 感恩節、7/4、MLK、Juneteenth 等 | `n_us_new=0`，報酬特徵設為 0，並加一個旗標欄位。**不要 forward-fill**，否則同一筆美股報酬會被用兩次。 |
| 台股休市、美股開市 | 春節、補假 | 累計 [T_p, T−1] 間所有美股交易日的報酬，`n_us_new≥2`。 |
| 都休市 | 聖誕、元旦 | 照上面規則，天然處理。 |
| 美股半日 | 11/27、12/24 | 收盤時間要用交易所行事曆，不能寫死 16:00。 |

**常見前視錯誤**

1. 用同一個日期欄位 join（台股 T 配美股 T）。美股 T 在台股 T 收盤後才收盤，所以這是前視。FinLab 指出這樣算出的同日相關只有 0.15，會讓人誤判「沒關係」。如果反過來拿去預測 T 日報酬，就會洩漏未來。【全文】＋【推論】
2. 先 inner-join 共同交易日再 `shift(1)`（FinLab 教學的做法）。算相關係數還勉強可以，但遇到美股休市日，會把兩天前的美股報酬當成「新資訊」；遇到台股休市，則會漏掉休市期間的美股交易日。實作要用 `merge_asof(direction="backward", allow_exact_matches=False)` 按日期，或直接用收盤時間戳對齊。【推論】
3. yfinance 日 K 的索引是交易所當地日期 00:00（美股是 America/New_York）。轉成台北時區後，日期不會跨日，但**不要把它當成收盤時間**。【全文】（yfinance price repair 頁的範例）＋【推論】

---

## 3. 免費資料來源

### 3.1 yfinance

| 代號 | 內容 | 確認方式 | 歷史起點 |
|---|---|---|---|
| `^GSPC` | S&P 500 | 業界文章使用；GitHub issue #2422 用它重現限流 | 【未驗證】 |
| `^IXIC` | Nasdaq Composite | FinLab 文章使用 | 【未驗證】 |
| `^SOX` | PHLX Semiconductor（資料來源 Nasdaq GIDS，延遲報價） | 【實測】Yahoo 頁面 | 指數 1993-12-01 起編【全文】；Yahoo 起點【未驗證】 |
| `TSM` | 台積電 ADR | 常識＋多個專案使用 | NYSE 1997-10-08 掛牌【全文】；Yahoo 起點【未驗證】 |
| `NVDA` | NVIDIA | — | 【未驗證】 |
| `TWD=X` | USD/TWD（Yahoo 延遲報價） | 【實測】：頁面顯示「At close: October 10 at 4:09:19 AM GMT+1」 | 【未驗證】 |

已知問題：

- **限流**：2025-02-21 起大量回報「Too Many Requests」（429）。有人觀察到大約 100 次請求後要停 30 秒；VPN 或某些 IP 會被擋；多半是暫時的。維護者在 2026-01-21 回應「Stop spamming Yahoo」，建議用 yfinance-cache。【全文】（GitHub discussion #2431、issues #2422/#2441/#2480）
- **還原價預設改變**：`auto_adjust` 預設 True，Close 就是還原價。要原始價必須 `auto_adjust=False`。【全文】（官方 API docs）0.2.54（2025-02）曾因這個改動讓 Adj Close 消失。【搜尋片段】
  - 影響：還原價會在每次除息後**整段改寫**，回測看到的歷史價格跟當時真實看到的不同。對報酬特徵影響小，但算 ADR 溢價**必須用未還原價**。【推論】
- **資料錯誤**：Yahoo 會有 100 倍幣別單位錯誤、缺漏、除權息沒調整等問題。`repair=True` 可以嘗試修正，預設是 False。【全文】
- **盤中資料**：小於 1d 的 interval 只能抓近 60 天。`prepost` 預設 False。【全文】
- **授權**：「Yahoo! finance API is intended for personal use only」，跟 Yahoo 沒有關係。【全文】（PyPI，最新 1.7.0，2026-08-26）
- **TWD=X 的收盤時點不透明**：頁面時間是 GMT+1，可能是倫敦時區。英國 10/25 結束夏令時間，換日時點也會跟著變。【實測】＋【推論】

### 3.2 FinMind（免費版）

來源：官方文件和 `research/raw/17_finmind/llms-full.txt`、`pricing.html`。

| 資料集 | 等級 | 重點 | 證據 |
|---|---|---|---|
| `USStockPrice` | **Free** | 欄位：date, stock_id, Adj_Close, Close, High, Low, Open, Volume。**文件寫「每天 08:00」更新**。範例只有 `^DJI`；`^GSPC`、`^IXIC`、`^SOX`、`TSM`、`NVDA` 在文件中**完全沒有出現**。首頁寫「2021-04-28 ~ now」，另一份第三方頁面寫 2019-06-01。 | 【全文】 |
| `USStockPriceMinute` | Backer／Sponsor | 免費版不能用 | 【全文】 |
| `TaiwanExchangeRate` | Free | 19 種幣別，欄位 cash_buy/cash_sell/spot_buy/spot_sell，看起來是銀行牌告價（**來源和時點沒寫**），範例從 2006-01-01 起 | 【全文】 |
| `TaiwanFuturesDaily` | Free（要帶 data_id）；不帶 data_id 要 Backer | 1998-07-01 起。`trading_session` 有 `position`（一般）和 `after_market`（夜盤）。夜盤歸屬次一營業日：00:00–05:00 的成交算交易日 D 的 after_market，15:00–24:00 的算下一個交易日。**更新時間：週一至五 16:30** | 【全文】 |
| `taiwan_futures_snapshot`（期貨即時） | Sponsor | 免費版不能用 | 【全文】 |
| `TaiwanFuturesInstitutionalInvestorsAfterHours`（夜盤三大法人） | Backer／Sponsor | 免費版不能用 | 【全文】 |
| 額度 | — | 匿名 300 次/小時，註冊 600 次/小時，超過回 HTTP 402 | 【全文】 |
| 授權 | — | Free／Backer／Sponsor 限非商業用途 | 【全文】 |

【推論】

- FinMind 的夜盤列（after_market）在歸屬日 16:30 才更新，所以**只能當歷史資料**。比賽日早上要用夜盤，只能從 TAIFEX 官網拿。
- `USStockPrice` 08:00 更新，離 08:55 只有 55 分鐘，可以當**備援或核對**，不適合當主要來源。而且要先確認它有沒有我們要的代號。
- 順帶發現（不屬於本題）：`pricing.html` 列出「台灣還原股價」是 **Backer 才能用**。如果專案需要還原後的台股價格，免費版要自己用除權息表還原。

### 3.3 TAIFEX（台指期夜盤）

| 項目 | 內容 | 證據 |
|---|---|---|
| 夜盤時間 | 國內股價指數類 15:00～次日 05:00（13:45 收盤的商品）；匯率、黃金、股票類 17:25～05:00。**官方頁面沒有提到會隨美國夏令時間調整** | 【全文】（TAIFEX aHIntroduction）；不調整是【推論】 |
| 上線日 | 臺股期貨夜盤 2017-05-15 上線 | 【搜尋片段】（wantgoo、TKU 論文摘要） |
| 日期歸屬 | 「盤後交易時段之交易屬於次一一般交易時段」。查詢時要用歸屬日，例如 2017/7/3 15:00～7/4 05:00 要查 7/4 | 【全文】 |
| 假日 | 國定假日當天下午沒有夜盤；假日前一晚照常開，歸屬到下一個營業日。2026-10-08 晚上的夜盤就歸屬 10/12 | 規則【搜尋片段】（uptogo）；10/12 案例【實測】 |
| 官網即時性 | 2026-10-11（週日）在 `futDailyMarketReport` 查得到歸屬 10/12 的盤後行情表「2026/10/08 15:00~次日05:00」：TX 202610 開 49122、高 49226、低 48413、收 48705、跌 652。「前 30 個交易日每筆成交」中，10/12 的檔案時間戳是 2026/10/09 05:11:42，一般日的檔案大約 16:37–16:45 | 【實測】（只看了這一次） |
| 免費歷史 | 每筆成交只給近 30 個交易日，更早要付費申請。日行情下載每次最多一個月，另有年度 zip（1998–2025）。年度檔有沒有夜盤欄位【未驗證】 | 【全文】（TAIFEX Q&A、futDailyMarketView） |
| OpenAPI | `openapi.taifex.com.tw` 的 `/DailyMarketReportFut` 有 `Date` 和 `TradingSession` 欄位，**沒寫更新時間**。使用者說「晚一天」，我沒有呼叫 API，所以沒驗證 | 【全文】（swagger）；延遲【未驗證】 |
| 跟美股收盤的重疊 | 夏令時：夜盤 05:00 收，比美股晚 1 小時，涵蓋美股收盤加 1 小時盤後。冬令時：夜盤收盤剛好等於美股收盤 05:00 | 【推論】 |

【推論】夜盤收盤價是「市場自己把所有隔夜資訊換算成台指」的結果，比自己組合 S&P、SOX、TSM 更直接。代價是即時資料要爬 TAIFEX 官網，而且官網只保留 30 天逐筆。歷史回測用 FinMind，比賽當天用官網，**兩個來源要先對同一段日期核對數值是否一致**。

### 3.4 匯率的免費來源

| 來源 | 時點 | 優點 | 缺點 | 證據 |
|---|---|---|---|---|
| 央行「銀行間市場新臺幣對美元收盤匯率」（data.gov.tw #7232；CSV `FTDOpenData015.csv`；WebAPI `cpx.cbc.gov.tw/api/OpenData/FTDOpenData_Day`） | 台北 **16:00** 收盤（台北外匯經紀） | 官方、免費、時點明確 | 比 TSM 收盤早 12～13 小時；當天幾點公布沒寫 | 【全文】（16:00 出自央行文件的搜尋片段） |
| yfinance `TWD=X` | 近即時延遲 | 時點接近 TSM 收盤 | 收盤時點不透明 | 【實測】 |
| FinMind `TaiwanExchangeRate` | 不明 | 一個 API 就能拿 | 是銀行買賣價，不是銀行間成交價；時點沒寫 | 【全文】 |
| FRED `NASDAQSOX`（補充，不在隊伍原本清單內） | — | SOX 日資料 2004-09-02 起，可當第二來源核對 | 更新慢，不適合當日即時用 | 【搜尋片段】 |

---

## 4. ADR 溢價的計算細節

### 4.1 公式

- 比例：**1 ADS = 5 股普通股**。台積電 2024 年報原文：「Each unit of ADS represents five TSMC Common Shares」；2002、2003、2007 年新聞稿也是同一比例。【全文】
- 公式：
  ```
  ADR 折合台股每股價 = TSM 收盤（USD）× USD/TWD ÷ 5
  溢價 = ADR 折合台股價 ÷ 2330 收盤 − 1
  ```
  【全文】（fxbrokertrust、MoneyDJ 數字可回推、money101）
- 驗算一：MoneyDJ ADR 套利工具（實際打開頁面）：ADR 453.31 USD（10/09）、匯率 31.9070（10/09）、2330 為 2,550（**10/08**）。453.31 × 31.907 ÷ 5 = 2,892.75，溢價 13.44%，跟頁面一致。【實測】
- 驗算二：ETtoday（2026-05-28）：TSM 422.73，換算 2,655.17，對 2330 收盤 2,300，溢價 15.4%。回推匯率約 31.40。【全文】＋【推論】

### 4.2 業界實際怎麼配對時點

- 媒體和工具普遍用「美股 D 日收盤」配「台股最近一個收盤」，例如美 5/27 配台 5/27、美 10/09 配台 10/08。凱基示範則用美 12/7 收盤配台 12/8 收盤。兩邊相差 12～15 小時以上。【全文】
- 匯率配對方式不一：MoneyDJ 用 10/09 匯率，但那天台灣外匯市場休市，推測是境外報價【推論】；凱基用試算網站的值，並指出跟盤中匯率差約 1%。【全文】

### 4.3 常見錯誤

1. **漏掉 1:5 比例**，直接拿 TSM 美元價跟 2330 比。【全文】
2. **時點不同步**：用台股收盤配隔了一夜的 ADR 收盤。這樣算出的「溢價」裡面包含 TSM 隔夜漲跌。【全文】＋【推論】：日溢價變動 ≈ TSM 隔夜報酬 + 匯率變動 − 2330 前一日報酬（取對數時嚴格成立）。所以「溢價變動」當訊號，跟「TSM 隔夜報酬」幾乎是同一件事。如果要區分「結構性溢價」和「隔夜漲跌」，要另外算一個時點同步的版本，例如用台指期夜盤或 TSM 在台北 13:30 那個時點的價格，但後者免費資料拿不到。
3. **台股休市時用 ffill 補 2330 價**：休市期間 ADR 照常變動，溢價會被高估。工商時報指出 2024 春節休市期間溢價高達 30%。【全文】
4. **一邊用還原價、一邊用原始價**：yfinance 預設 `auto_adjust=True`，TSM 的 Close 是還原價。2330 如果用 TWSE 原始價，溢價會隨時間系統性漂移。**兩邊都要用未還原價**（GitHub 專案也這樣強調）。【全文】＋【推論】
5. **除息日不同步**：TSM 和 2330 除息日不一定同一天，當天溢價會跳動一個股利大小（季配）。【推論】台積電每季除息通常在 3、6、9、12 月，比賽期間應該不會碰到，但回測歷史資料要處理。【未驗證】
6. **匯率方向搞反**：`TWD=X` 是每 1 美元兌多少台幣（約 31.9），要用乘的。【實測】
7. **把溢價水準當成會均值回歸的訊號**：溢價水準有制度性漂移（2024 年 21%、2025-12 約 26%、2026-05 約 13.7%），定態檢定結果分歧，套利者也曾虧損。如果要用，建議用**相對於自身滾動分布的 z 分數或變動量**，不要用固定門檻。【全文】＋【推論】

---

## 5. 實作建議

### 5.1 原始資料表（每天抓、只增不改）

`us_daily`：`us_date`（美東日期）、`symbol`、`open`、`high`、`low`、`close_raw`、`adj_close`、`volume`、`source`（yfinance/finmind）、`fetched_at_utc`、`close_ts_utc`（由交易所行事曆算出；平日 16:00 ET，半日 13:00 ET）

- 抓原始價：`auto_adjust=False`，同時保留 Close 和 Adj Close。
- 每次抓取**另存快照**，不要覆蓋舊資料，這樣才能事後重現「08:55 當下看到的值」。【推論】

`fx_daily`：`date`、`usdtwd_cbc_close`（16:00）、`usdtwd_yahoo_last`、`yahoo_ts`

`tx_night`：`trade_date`（歸屬日，就是 T）、`contract`（近月）、`open/high/low/close`、`volume`、`source`（taifex_web/finmind）、`fetched_at`

### 5.2 衍生特徵（以台股日 T 為列）

| 欄位 | 定義 | 08:55 前可得？ |
|---|---|---|
| `n_us_new` | 美東日期在 [T_p, T−1] 的美股交易日數 | 是 |
| `r_spx_on`、`r_ndx_on`、`r_sox_on`、`r_tsm_on`、`r_nvda_on` | ln P(最後一個新美股日) − ln P(T_p 之前最後一個美股日)；`n_us_new=0` 時設 0 | 是（收盤後） |
| `us_close_taipei` | 最後一個新美股日的收盤時間（台北），用來稽核 | 是 |
| `tsm_prem` | TSM_close_raw(最後一個美股日 ≤ T−1) × FX ÷ 5 ÷ P2330_close_raw(T_p) − 1 | 是 |
| `tsm_prem_z` | tsm_prem 相對過去 N 日的 z 分數 | 是 |
| `fx_source` | 標示用的是 CBC(T_p) 還是 Yahoo | — |
| `tx_night_ret` | 歸屬 T 的夜盤收盤 ÷ T_p 一般盤收盤 − 1（同一近月合約；換月週要處理） | 官網：是（實測 05:11 就有，單例）；FinMind：否（16:30） |
| `night_available` | 夜盤資料是否存在（10/27 這類補假後的日子，夜盤不涵蓋最後一個美股日） | 是 |

- 匯率建議：回測和實盤**都固定用 CBC 的 T_p 16:00 收盤**。它保證在 08:55 前已知，時點也明確。代價是跟 TSM 收盤有 12 小時落差，報告裡要寫明。如果改用 Yahoo，要先實際確認 `TWD=X` 日 K 的換日時點。【推論】
- 標籤要配合比賽規則：進場價是 T 日成交均價，所以目標應該是從 VWAP_T 起算 5–10 日的報酬。**不要用收盤到收盤報酬當目標**，那會把已經吃不到的開盤跳空算進績效。【推論】

### 5.3 對齊規則（寫進程式碼的硬規則）

1. 每筆美股資料用 `close_ts_utc` 當「可用時間」。台股日 T 的決策時間是 T 08:30 台北（留 25 分鐘緩衝）。只能用 `close_ts_utc ≤ 決策時間` 的資料。實作上，這等於「美東日期 ≤ T−1 的日曆日」。
2. 用 as-of 合併，**不要先 inner-join 再 shift**。
3. `n_us_new=0`（例如 11/27）時，報酬設 0 並加旗標，不 forward-fill。`n_us_new≥2`（例如 10/27）時累計報酬，並保留天數欄位。
4. 夏令和冬令交給時區資料庫處理，不寫死 04:00 或 05:00。陽光保護法案如果成法，也會自動跟上。
5. 收盤後不要馬上抓（官方收盤價可能還在定版），建議在**台北 07:30** 抓第一次，08:05 用 FinMind 核對一次（前提是它有這些代號）。【推論】
6. 資料抓取失敗時要**明確標示缺值**，模型退回「不使用美股訊號」的預設，並記錄下來。不能默默拿前一天的值頂替。

### 5.4 建議的驗證順序（只列項目，不排時程）

- 先確認來源：FinMind `USStockPrice` 能不能抓到 `^GSPC`、`^IXIC`、`^SOX`、`TSM`、`NVDA`（用 datalist 端點）；yfinance 各代號的歷史起點；`TWD=X` 日 K 的換日時點。
- 對同一段日期，比較 FinMind `TaiwanFuturesDaily` 的 after_market 列和 TAIFEX 官網的盤後行情，確認數值相同。
- 先驗證市場先生的結論在近年是否還成立，也就是把台股報酬拆成 close→open 和 open→close（或 VWAP）兩段。如果「盤中相關 ≈ 0 或負」仍成立，美股訊號在均價進場下的價值就要重新評估。

---

## 6. 缺口與未驗證

| 項目 | 狀態 | 怎麼補 |
|---|---|---|
| 隔夜美股特徵對台股個股的**截面 IC** | 業界和學術都找不到 | 要自己算 |
| ADR 溢價 → 2330 的回測和勝率 | 找不到 | 要自己算 |
| 業界相關係數是否在 2026 年仍穩定 | FinLab 到 2026-06；市場先生只到 2015 | 自己用滾動窗口重算 |
| yfinance 各代號的歷史起點 | 【未驗證】（要跑程式） | `history(period="max")` 看第一列 |
| FinMind `USStockPrice` 支援哪些代號 | 【未驗證】（文件只有 ^DJI） | 呼叫 datalist |
| FinMind `TaiwanExchangeRate` 的來源和時點 | 【未驗證】 | 跟臺灣銀行牌告或 CBC 對照 |
| TAIFEX 官網夜盤公布時間是否穩定 | 【實測】只有一個樣本（05:11） | 連續幾天觀察 |
| TAIFEX OpenAPI「晚一天」 | 使用者說的，我沒驗證 | 看 API 回傳的 Date |
| TAIFEX 年度 zip 有沒有夜盤欄位 | 【未驗證】 | 下載一個年度檔看欄位 |
| TAIFEX 夜盤不隨美國夏令調整、10/26 補假沒有夜盤 | 【推論】（官方頁沒寫；第三方寫「假日當天無夜盤」） | 看期交所公告或 10/26 當天確認 |
| NVDA 財報日 11/18 | 第三方估計，未經官方確認 | 看 NVDA IR |
| 陽光保護法案進度 | 到 10/3 卡在參議院 | 比賽前一週再確認 |
| 證交所官網 2026 休市表原表 | 頁面要按查詢才顯示，用二手轉載代替 | 到官網下載 CSV |
| 學術論文全文 | 只有搜尋片段，原頁 502 或 403 | 由學術組補 |
| TWSE 08:30–09:00 盤前試撮資訊（可能比美股更直接反映開盤跳空） | 不在本題範圍，【未驗證】 | 另開題 |

---

## 7. 來源清單

**業界實測**
- 市場先生（2015-02-08）〈如果美股昨天收高，台股隔天開盤有 87% 的機率上漲…〉 https://rich01.com/87-2/
- FinLab〈台股相關性分析：Python 相關係數正確算法，配對交易實測年化 -1.04%〉（2026-06 更新） https://finlab.finance/python%E6%96%B0%E6%89%8B%E6%95%99%E5%AD%B84%E7%9B%B8%E9%97%9C%E6%80%A7%E5%88%86%E6%9E%90/
- chungderson/tsmc-adr-premium README https://github.com/chungderson/tsmc-adr-premium/blob/main/README.md
- jameschen108/tw-stock-sentiment https://github.com/jameschen108/tw-stock-sentiment
- 凱基證券〈台積電ADR溢價持續擴大的意義〉（2020-12-11） https://www.kgi.com.tw/zh-tw/resources-index/article-details?id=5e8a19a86cdf4591a9177397fdf6046d&tid=bc1b63e6b0904af9965ac03e3cecb882
- 經濟日報〈台積電ADR溢價降至一年來谷底 瑞銀看好…〉（2026-04-23） https://udn.com/news/story/6811/9459796
- GuruFocus／Yahoo〈TSMC ADR Premium Falls To Two-Year Low…〉（2026-06-02） https://finance.yahoo.com/markets/stocks/articles/tsmc-adr-premium-falls-two-172103819.html
- TechNews（2024-06-17） https://technews.tw/?p=1242464 ；https://finance.technews.tw/2024/06/17/popular-arbitrage-trade-backfires-as-tsmc-frenzy-grows-in-us/
- 工商時報（2024-06-18） https://www.ctee.com.tw/news/20240618700056-439901
- ETtoday（2026-05-28）〈台積電ADR收新高 溢價15.4%〉 https://finance.ettoday.net/news/3173413
- MoneyDJ ADR 套利工具 https://www.moneydj.com/us/tool/tool0001
- fxbrokertrust〈TSMC ADR vs 2330: Conversion, Premiums and Costs〉 https://www.fxbrokertrust.com/insights/tsmc-adr-vs-2330-conversion-premiums-and-costs

**學術（搜尋片段）**
- 美國對台灣股市外溢效果之分量迴歸分析（NYCU） https://ir.lib.nycu.edu.tw/handle/11536/43039
- 台灣與美國股票市場之動態連結（NYCU） https://ir.lib.nycu.edu.tw/handle/11536/39065
- NCU 夜盤論文 https://ir.lib.ncu.edu.tw/handle/987654321/83650
- TKU 夜盤論文 https://etds.lib.tku.edu.tw/ETDS/Home/Detail/U0002-2107202520483200
- Chang et al. 2011, Managerial Finance https://emerald.com/insight/content/doi/10.1108/03074351111092148/full/html

**時點與假日**
- Farmers' Almanac（2026-09-23 更新） https://www.farmersalmanac.com/?p=440838
- Just the News（2026-10-03，川普要求 Cotton） https://justthenews.com/government/congress/trump-calls-cotton-stop-blocking-sunshine-protection-act
- NYSE Holidays & Trading Hours https://www.nyse.com/markets/hours-calendars
- Federal Reserve FOMC calendar https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
- 台股 115 年休市表（wearn 轉載） https://stock.wearn.com/traday.asp ；經濟日報 https://money.udn.com/money/story/5607/9105340
- Yahoo 奇摩股市（美股夏令／冬令時間） https://tw.stock.yahoo.com/news/%E7%BE%8E%E5%9C%8B%E5%A4%8F%E4%BB%A4%E6%99%82%E9%96%93%E5%88%B0-%E7%BE%8E%E8%82%A1%E4%BA%A4%E6%98%93%E6%99%82%E9%96%93%E8%AA%BF%E6%95%B4-%E6%8F%90%E6%97%A9-%E5%B0%8F%E6%99%82%E9%96%8B%E7%9B%A4-221300968.html ；工商時報 https://www.ctee.com.tw/news/20251104700625-430702
- NVDA 財報日（第三方估計） https://www.wallstreethorizon.com/nvidia-earnings-calendar

**資料來源文件**
- yfinance PyPI https://pypi.org/project/yfinance/
- yfinance download API docs https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html
- yfinance price repair https://ranaroussi.github.io/yfinance/advanced/price_repair.html
- yfinance 限流討論與 issue https://github.com/ranaroussi/yfinance/discussions/2431 ；https://github.com/ranaroussi/yfinance/issues/2422 ；https://github.com/ranaroussi/yfinance/issues/2441 ；https://github.com/ranaroussi/yfinance/issues/2480
- Yahoo ^SOX https://finance.yahoo.com/quote/%5ESOX/history/ ；TWD=X https://finance.yahoo.com/quote/TWD%3DX/
- FinMind 文件 https://finmind.github.io/tutor/UnitedStatesMarket/Technical/ ；https://finmind.github.io/tutor/TaiwanMarket/Derivative/ ；https://finmind.github.io/tutor/ExchangeRate/ ；https://finmind.github.io/Pricing/ ；https://finmind.github.io/llms-full.txt （本地快照 `research/raw/17_finmind/`）
- TAIFEX 盤後交易介紹 https://www.taifex.com.tw/cht/4/aHIntroduction
- TAIFEX 期貨每日交易行情（盤後） https://www.taifex.com.tw/cht/3/futDailyMarketReport
- TAIFEX 前 30 個交易日每筆成交 https://www.taifex.com.tw/cht/3/futPrevious30DaysSalesData
- TAIFEX 每日行情下載 https://www.taifex.com.tw/cht/3/futDailyMarketView
- TAIFEX 歷史資料 Q&A https://www.taifex.com.tw/cht/9/tradersQAIS
- TAIFEX OpenAPI swagger https://openapi.taifex.com.tw/swagger.json
- 夜盤假日規則（第三方） https://uptogo.com.tw/財經/期貨六日有嗎？/
- 央行銀行間收盤匯率（data.gov.tw #7232） https://data.gov.tw/dataset/7232
- 台積電 2024 年報 ADS 頁 https://investor.tsmc.com/static/annualReports/2024/english/ebook/files/basic-html/page84.html
- FRED NASDAQSOX https://fred.stlouisfed.org/data/NASDAQSOX
