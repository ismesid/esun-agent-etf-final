<!-- 原始研究報告，勿改內文；修正請另記於 交接文件.md -->
> **主題**：事件導向（event-based）與 LLM 結構化抽取，如何把新聞／公告變成可交易的數字；理論／業界依據、驗證方法與已知陷阱
> **產出**：2026-10-10，Claude 子 agent 網路調查，未經人工逐條查證。
> **方法**：WebSearch（標準＋extended）找來源，WebFetch 讀頁面；PDF 另用 curl 下載後以 pdftotext 抽文字，再用 grep／分段閱讀。每條來源在文末標「全文／部分全文／摘要／搜尋摘要」。「搜尋摘要」＝只看到搜尋引擎或 WebFetch 小模型的轉述，沒有自己讀到原文，一律視為【未驗證】。本報告區分【實證】（論文自己報告的結果）與【推論】（我的判斷）。

**讀者須知**
- 「全文」只代表我讀了該檔文字層；若該檔很長，我註明讀了哪幾段。
- WebFetch 的回覆是小模型摘要，數字可能轉述錯；凡是只靠它的，我標【經摘要器轉述】。
- 今天是 2026-10-10；部分來源（arXiv 2607.*、2608.*）是 2026 年 7–8 月的預印本，未經同儕審查。

---

## 0. 一句話結論（先看這個）

1. 你的設計骨架（LLM 只做抽取、不給強度；規則量化；G[type] 用事件研究估）**有文獻對應**，而且和 2026 年一篇預印本（Kargarzadeh et al., arXiv:2608.14014）的設計幾乎同構。但該文的實證結果對你**不利**：在美股約 3,000 檔、2023–2026，扣掉「背景漂移（background drift）」之後，各事件類型在事件日**之後**的調整後漂移都很小（最大 +0.35%／天 +6~+20），價格變動集中在**發佈之前與當天**。
2. 大型股：事件後漂移（drift）在多篇文獻中**已經很小或不存在**（PEAD 對大型股自 2006 起消失：Martineau；Lopez-Lira & Tang 稱大型股負面新聞後無漂移；Ke-Kelly-Xiu 市值加權 Sharpe 遠低於等權）。G[type] 若定義成「事件後 5–10 日平均異常報酬」，對 150 檔大型股很可能接近 0，且**會隨時間衰減**。
3. 前視偏誤：LLM 在訓練期內回標歷史新聞，對「判斷利多利空」這類任務**不是 future-invariant**，污染證據相當強；對「純抽取事件類型」未見直接測試，但沒有理由預設安全。可行緩解：測試期放在模型截止日之後、避免讓 LLM 做價格影響判斷、做 pre/post-cutoff 對照。
4. 階層式收縮／經驗貝氏於事件類型 CAR：**在金融文獻中沒有找到直接先例**；最近的類比是 Jensen-Kelly-Pedersen (2023) 對因子 alpha 的階層貝氏。
5. 台股專屬證據：幾乎**找不到**。

---

## 1. 事件研究法基礎（MacKinlay 1997；AR／CAR；對大型股的注意事項）

### 1.1 讀到什麼
- MacKinlay (1997) JEL 35(1):13–39：**沒有讀到全文**。我抓到的 BU 檔案只是 JSTOR 引用頁（無內文），其他是二手投影片／教學網站。【未驗證】
- Kothari & Warner (2006) "Econometrics of Event Studies"（Handbook of Corporate Finance 第 1 章）：**讀了摘要、第 3 節開頭、3.5 節的重點段落（部分全文）**。

### 1.2 方法（標準流程）
【一般方法，非逐字引用 MacKinlay；二手來源一致說法】
- 估計窗（estimation window）：事件前一段期間（二手投影片舉例日資料 120 天），**不得與事件窗重疊**，否則事件本身會污染「正常報酬」模型。
- 市場模型：R_it = α_i + β_i·R_mt + ε_it；異常報酬 AR_it = R_it − (α̂_i + β̂_i·R_mt)；CAR 是事件窗內 AR 的加總；再跨證券平均並檢定。
- Kothari & Warner 列出的其他「正常報酬」模型：constant-expected-return、market model、CAPM 等；並指出各模型的偏誤與精度不同。
- 近期 LLM／新聞文獻實作的版本：Kargarzadeh et al. 用滾動 252 日 OLS beta 對 SPY（最少 126 筆）算 beta 調整後 AR，並用 date-clustered bootstrap 檢定。（全文，見 §2.5）

### 1.3 已知陷阱（Kothari & Warner 部分全文，【實證／綜述】）
- 短窗（short-horizon）檢定「相對直接、可靠」；長窗（long-horizon）檢定 joint-test problem 嚴重、power 低。你的 5–10 日持有介於兩者之間；**G[type] 若看 +1~+10 日累積，要小心**。
- **事件時間聚集（event-time clustering）**使橫斷面獨立假設失效，標準誤被低估、t 值被高估；常用解法是用「事件投資組合報酬時間序列」的變異來估標準誤。
- **事件引起的變異數上升（event-induced variance）**會讓檢定過度拒絕；變異數上升與「各證券異常報酬不同」難以區分。
- Power 與證券報酬變異成反比：報酬越吵，越難偵測固定大小的異常報酬。
- 建議以分層樣本（stratified）檢驗檢定性質，性質會隨日曆時期與樣本公司特徵（如波動）而變。

### 1.4 對大型股的意涵【推論】
- 大型股日報酬變異較小，對同樣大小的 AR 偵測力較高，但 AR 本身也小（見 §2）。
- 同一天許多股票遇到同類事件（如財報季、總體消息）→ 聚集嚴重 → 要用按日期聚類的標準誤。
- **「基準偏誤（benchmark misfit）」是現實問題**：Kargarzadeh et al. 發現單 beta 基準下，有新聞覆蓋的股票事後 20 日平均落後 beta 基準 −0.34%（大型股）至 −0.92%（小型股），沒有新聞的「安靜日」也落後 −0.59%~−0.88%。他們用「中性新聞事件」當 placebo 扣掉。→ **G[type] 必須扣除安慰劑／匹配基準**，否則會把基準殘差誤當成事件效果。（全文）

---

## 2. 事件類型很重要：Boudoukh et al.、Tetlock、Chan、PEAD

### 2.1 Boudoukh, Feldman, Kogan & Richardson（讀的是 NBER WP 18725 全文，非期刊版）
- 期刊版：RFS 32(3):992–1033 (2019), doi:10.1093/rfs/hhy083。摘要（搜尋摘要）：可辨識的基本面資訊占隔夜特質波動的 49.6%，盤中僅 12.4%。【搜尋摘要，未驗證】
- 我讀的是 2012/2013 NBER 版全文（前 140 行＋第 5 節等）。【實證】
  - 資料：S&P 500 成分股，2000–2009；Dow Jones Newswire 約 190 萬則，**只有約 50% 被辨識為相關事件**。
  - 事件分類：Feldman et al. (2011) 規則式平台，**14 大類、56 子類**（Analyst Recommendations、Financial、Acquisition、Deals、Employment、Product、Partnerships、Legal…）。分析時去掉 Stock Price Change、Award、Facilities、Inside Purchase（樣本不足）→ **只剩 8 大類**。
  - 市場模型 R²：可辨識新聞日 16% vs 無新聞日 33%（Roll 1988 的結果被推翻）；變異數比：可辨識新聞日高 120%、不可辨識新聞日僅高 20%。
  - 「新」新聞 vs「舊」新聞：變異數比中位數 2.2 vs 1.5（新穎度有資訊）。
  - 極端報酬後：無新聞日反轉（日自相關 −3.7%），可辨識新聞日**延續**；延續最大的類別：Analyst Recommendations、Deals、Employment、Financials。
  - 價格延續只持續約 1 天：CAR 圖顯示可辨識新聞後「一天延續、之後沒有明顯變動」，作者結論是「若有 under-reaction 也是短命的」。
  - 一日持有的延續策略日報酬 19.6 bp、Sharpe 1.7（**未扣成本**；作者在註腳 24 明說一日週轉會有可觀的來回交易成本）。
  - 加入情緒分數後 "Long Score" 策略日 alpha 34 bp。
- 【推論】這是你「事件類型有差異」假設最直接的學術支持：**類型辨識是關鍵**；但它同時顯示（a）大類只有 8 類夠用、（b）延續只維持約 1 日，與你 5–10 日持有不合。

### 2.2 Tetlock (2010) "Does Public Financial News Resolve Asymmetric Information?"
- 讀了預印本摘要＋前言（部分全文；約全文的前 1/8）。【實證】
- 資料：Dow Jones archive，1979–2007，約 220 萬則新聞事件。
- 結果：新聞日的十日報酬反轉減少 38%；對小型股、低流動性股更明顯；「新聞對小公司傳遞更多資訊」。
- 【推論】新聞作用在「降低資訊不對稱」，主要出現在小型／不流動股，大型股效應較弱。

### 2.3 Chan (2003)（只有摘要／搜尋摘要）
- JFE 70:223–260。摘要說法：有新聞的股票出現月報酬漂移，**負面新聞後最強**；無新聞的極端報酬後反轉；型態集中在小型、低流動性股票。【搜尋摘要，未驗證】
- Frank & Sanati (2018, JFE 129(1):136–153)：有新聞時，正向價格衝擊之後反轉、負向之後漂移。【只有摘要】

### 2.4 PEAD 類比：大型股還有 drift 嗎？
- Martineau, "Rest in Peace Post-Earnings Announcement Drift"（Critical Finance Review 11(3–4):613–646, 2022）：**讀了摘要與開頭**。【實證】「大型股的 PEAD 自 2006 年起不存在，微型股也是最近才消失」。
- 反方（2025，**二手：UCLA Anderson 評論**）：Dickerson-Julliard-Mueller 與 Hirshleifer-Peng-Wang 主張 drift 仍在；Subrahmanyam 工作論文認為差異來自研究設計：納入微型股 t=2.18、排除微型股 t=1.43（不顯著）。【未驗證，二手轉述】
- 【推論】對 150 檔大型股，財報類事件的長窗漂移不應被當作常數；同時方向上可能存在於爭議中，不是定論。

### 2.5 事件類型 → 平均異常報酬的實證表長什麼樣？（最接近你要的東西）
Kargarzadeh, Khaledian, Parvini, Ghatak, Khaledian, "Buy the Rumor, Sell the News: When Is News Priced In?"，arXiv:2608.14014，2026-08-14 預印本。**我下載 PDF 讀了全文大部分（方法、Table 1–3、§5、限制）**。【實證，但為未同儕審查預印本；同一作者群另一篇 arXiv:2608.12283 已被作者自行撤回，理由「technical mistakes」，故整批結果建議降權】
- 資料：NewsWitch 新聞 457 萬則、約 3,000 檔美股、2023–2026（2023 為回補，占 <3%）；事件 168 萬個（stock×day×tag），其中 73% 為正向情緒、364,405 為中性（placebo）。
- 標註：GPT 老師（Azure gpt-5-mini）標 29,472 篇 → 蒸餾成 distilroberta-base 學生；與老師主標籤一致率 87.5%（信心≥0.8 時 94.0%）；17 個事件標籤＋5 個屬性。
- **LLM 只指派標籤和屬性、不做預測**；情緒方向是新聞供應商的 LLM 所給。
- 事件窗：−5..0、第 0 日、+1..+5、+6..+20；beta 調整 AR；按日期 cluster bootstrap；用中性事件當 baseline（依市值分三組）。
- **主要結果（Table 2，調整後 +6..+20 日漂移，%，順著新聞方向）**：
  資本回饋 +0.35、財報 +0.22、財測 +0.13、分析師動作 +0.10、價格評論 +0.09、促銷 +0.08、融資稀釋 +0.07、營運供應 +0.04、內部人 +0.03、併購 −0.05、合作 −0.08、法律 −0.08、其他公司 −0.09、競爭 −0.17、領導階層 −0.18、產品發表 −0.18、總體 −0.34。
  - 多重檢定（Benjamini-Hochberg，FDR 5%）後，只有「總體反轉」「資本回饋延續」「財報延續」存活；分析師、領導、產品在邊界；財測「suggestive」。→ **17 類中真正有可信事後效果的只有約 3 類**。
  - **價格移動集中在發佈前與當天**：財報事件前 5 日至當日 +1.41%、當天 +0.42%、之後 +1..+5 僅 −0.05；分析師 +1.12／+0.22／−0.05。整體而言「到發佈日收盤已走完約 2.8 倍於 20 日後水準」。
  - 這是用日收盤算；作者自己承認無法區分盤中與隔夜。
  - 背景漂移（baseline）解釋了原始表中「好消息反轉、壞消息延續」的不對稱與「小型股反轉較強」的規模梯度——調整後都消失。
  - 年度衰減：調整後的整體漂移自 2025 年起為零（「consistent with a market that learns」）。
  - 來源：新聞稿（press wire）發佈前無漂移（−0.06%），零售分析網站／入口網站／主流媒體有 +0.6~+1.5% 的發佈前漂移（寫的是已發生的走勢）。
  - 經濟顯著性（Table 6）：「反向交易小型股產品／合作新聞」年化 15.8%、Sharpe 1.35，與「不管情緒，一律放空所有有新聞的小型股」完全重疊（15.9%、1.35）——**情緒方向沒有貢獻**。「財報延續」每事件 +0.22%／15 日「真實但相對成本很薄」。
- 其他事件類型的供應商說法：RavenPack 研究 "Using Sentiment to Create Theme-based Alphas"（頁面，讀到的是網頁文字，**表格沒顯示**）：市場反應在 10 日內大致與情緒一致，尤其是負面事件與小型股；不同事件類型反應不一致；美歐共有 21 個事件群，16 個群在不同市值與地區皆成立；Russell 1000/2000；樣本期、Sharpe、成本都沒報。【供應商研究，非同儕審查】

### 2.6 小結（§2）
【推論】
- 「事件類型 × 平均異常報酬」表在文獻中確實存在（Boudoukh、Kargarzadeh、RavenPack 主題 alpha），**但報告的效果都很小、衰減很快、且集中在發佈前／當天**。對 T 日 08:55 前下單、持有 5–10 日的設定，可吃到的主要是「隔夜消息 → 開盤跳空之後的殘餘」與「少數延續型類別（財報、資本回饋、財測、分析師）」。
- 你把 G[type] 定義為「歷史平均異常報酬」，必須明確是**哪一個窗口、相對哪一個基準、扣除什麼 baseline**。以上文獻顯示這三個選擇會決定 G 的正負號。

---

## 3. 業界怎麼做：RavenPack、Bloomberg、LSEG MarketPsych；novelty 與去重

### 3.1 RavenPack
- **一手官方文件（User Guide）沒讀到**。WRDS 的 RavenPack.pdf 抓下來是廣告單頁（無定義）。以下定義來自學術論文的資料章節與 Bigdata 官方部落格頁面。
- Relevance（REL）：0–100，表示新聞與該公司關聯強度；75 以上視為「顯著相關」，RavenPack 指南建議 75 門檻。（來源：arXiv:2307.02673 線上附錄，**讀了該段全文**；該文再引 Kolanovic & Krishnamachari 2017）。
- Event Novelty Score（ENS）：0–100，24 小時窗內該事件的新穎度；該文保留 ENS=100。
- Event Sentiment Score（ESS）：多篇論文描述為 0–100，50 中性，「以金融專家對公司特定事件的問卷評分衡量新聞強度」。【搜尋摘要；另有一篇原油論文說是 −1~+1，可能是轉換後版本；未驗證】
- Bigdata.com（RavenPack 新平台）部落格頁：`daily_sentiment` = 當日事件情緒的加權平均，權重 **(relevance/100)² × (novelty/90)²**；`sentiment_pressure` = 90 日移動平均對公司過去一年做 z-score 再壓到 [−1,1]。【網頁經摘要器轉述；relevance 與 novelty 的計算方式該頁未定義】
- RavenPack 事件分類體系（taxonomy）：Lopez-Lira & Tang 的資料章節用「event similarity>90、relevance=100、去除近似重複」過濾；分類體系的大類／類型數**沒有取得**。

### 3.2 Bloomberg、LSEG MarketPsych
- Bloomberg（2018 簡報與部落格，搜尋摘要）：以人工標註（「若持有該證券多頭，讀完是看多／看空／中性」）訓練監督式模型；story-level 分數 ∈{−1,0,+1}，信心當機率；polarity = P(pos) − P(neg)；公司層級為過去 24 小時 story 分數的加權平均，開盤前可得。story count 公式未公開。【搜尋摘要，未驗證】
- LSEG MarketPsych Analytics（前身 Thomson Reuters MarketPsych Indices, TRMI；搜尋摘要）：新聞＋社群，每 60 秒／每小時／每日出分數，有垃圾訊息與去重過濾；詞典與公式**沒有取得**。【搜尋摘要，未驗證】

### 3.3 學術上用 RavenPack 驗證的結果
- **Ke, Kelly & Xiu (2019), "Predicting Returns with Text Data"（NBER WP 26186）：讀了全文大部分**。【實證】
  - 資料：Dow Jones Newswires 1989–2017/07，樣本外 2004/02–2017/07。
  - 一日持有、等權（EW）多空 Sharpe：SESTM 4.3、RavenPack（CSS）3.2、Loughran-McDonald（LM）1.7；市值加權（VW）：1.3／1.1／0.7。**等權遠高於市值加權 → 新聞情緒主要預測小型股**。
  - 多空兩腿：等權下多頭 Sharpe 2.12、空頭 1.21（作者說多頭腿較強部分因為買到市場風險溢酬、部分因為放空限制）。
  - RavenPack 與 LM 訊號約在 2 天內完全被價格吸收；SESTM 需要 4 天。
  - **衰減跡象**：作者指出 2008 之後、特別是 2014 年中，RavenPack 策略的累積報酬斜率明顯變平，推測與機構訂閱增加有關（作者稱為「anecdotes」，非檢定）。
  - 交易成本：假設每日 10 bp（引 Frazzini et al. 2018 的大型管理人平均成本）。用降低週轉的 EWCT 組合，SESTM 淨 Sharpe 峰值 2.3（週轉參數 0.5；毛 Sharpe 4.26）。→ 不調降週轉的話，毛 Sharpe 3-4 會被成本吃掉一半以上。
  - 價格反應速度：低波動股約 1 天內消化，高波動股要 3 天；首 15 分鐘的反應低波動 12 bp、高波動 59 bp。
- Li, Qiao & Zheng (2025)：RavenPack CSS75 與 LM 當 baseline，在報紙資料 2008–2022 的結果「接近零或負」（見 §4.2）。
- 供應商自家研究（RavenPack Quantitative Research）：Hafez & Xie 等，年化 8.6%／13.9%（資訊比率 1.82／2.64，一日持有，未扣成本）等數字來自 EACCNY 新聞稿轉述。【二手＋供應商，未驗證，不採信】
- 「發表後衰減」：找不到專門針對 RavenPack 的同儕審查發表後衰減研究（我記憶中的 Heston & Sinha 2017 沒有查證，**不採用**）。可用的衰減證據：Ke-Kelly-Xiu 的 RavenPack 斜率變平；Lopez-Lira & Tang 的 GPT-4 Sharpe 逐季下降（§4.1）；Kargarzadeh 的年度衰減。

### 3.4 Novelty 與去重的標準做法
- **Ke-Kelly-Xiu（全文）**：Novelty_{i,t} = 1 − max_j cos(d_{i,t}, d_{j})，j 為同一公司前 5 個交易日的文章（詞袋向量的 cosine similarity）。分「fresh」（novelty ≥ 0.75；樣本平均約 0.75）與「stale」：fresh 新聞的一日多空反應 39 bp、stale 23 bp；fresh 要 4 天才被價格完全吸收、stale 2 天。摘要：stale 新聞的情緒仍有弱顯著預測力，但 fresh 大 70%。
- **Kargarzadeh（全文）**：標題＋摘要 embedding 的 cosine similarity 閾值 0.80、限同一主標籤，再與公司「進行中的故事」質心比對；各標籤有故事壽命（M&A 12.9 日、法律 10.6、內部人 4.0、分析師 2.5、財報 2.3、財測 1.4、融資 0.9、產品 0.9、促銷 0.4）；55% 的文章是已進行中故事的後續報導。只留 NEW 時財報的發佈前漂移從 +1.41% 降為 +1.02%（後續報導會灌水「預期」），發佈後結論不變。
- **RavenPack**：ENS（24h 內）；Lopez-Lira & Tang 另用 event similarity>90 並去近似重複。
- **Boudoukh**：以「是否與該公司近期新聞辨識到同一事件」分新舊。
- 【推論】你的「新穎度」乘子在文獻中有三個獨立依據（Boudoukh 變異數比 2.2 vs 1.5；Ke-Kelly-Xiu fresh 大 70%；RavenPack 把 novelty 平方進權重）。但沒有任何文獻驗證「乘法形式」，也沒有驗證 exp(−Δt/τ) 這種單一指數衰減；Kargarzadeh 顯示不同類型壽命差一個數量級（0.4~12.9 日），**τ 應該是 type-specific**。

---

## 4. LLM 結構化抽取 vs 直接給分數 vs 詞典／FinBERT

### 4.1 Lopez-Lira & Tang, "Can ChatGPT Forecast Stock Price Movements?"（arXiv:2304.07619 v6，2025-10-28）
- 讀了 HTML v6 約前 2/3（前 200,000／281,574 字元，透過摘要器；後 1/3 未讀，含線上附錄 F.6）。【經摘要器轉述】
- **做法是「LLM 直接給分數」**：GPT-4（gpt-4-0314，temp 0）回答 YES／NO／UNKNOWN 判斷標題對股價短期利多或利空，映射成 +1／−1／0。
- 資料：2021-10 至 2024-05（全在模型截止日 2021-09 之後），4,123 檔美股，159,137 個公司×標題×日期；82% 為隔夜新聞。標題 67.5% 為新聞稿。
- 結果：
  - 初始反應（不可交易）命中率 93%（隔夜）；漂移（drift）命中率 58%，日均 0.34%，**未扣成本 Sharpe 2.97**；多頭腿 8 bp／日（Sharpe 0.78）、空頭腿 26 bp／日（Sharpe 2.01）→ **負面新聞後的漂移較強**。
  - 成本：5 bp 來回仍累積 >300%、10 bp >100%、**20 bp 不獲利**。
  - 模型比較（隔夜、多空）：GPT-4 Sharpe 2.97、GPT-3.5 1.66、DistilBART-MNLI 1.26、BART-large 1.05、Llama2-70b 0.97；FinBERT −0.33（只對 25% 的隔夜新聞給出方向）；GPT-1/2、BERT 皆負。embedding 路線（GPT-4 之外）：OpenAI embeddings 漂移 Sharpe 2.53、MiniLM 1.42。
  - FF5 日 alpha：GPT-4 0.33%（t=4.62）；GPT-3.5 0.28（t=2.65）；FinBERT −0.07（t=−0.58）。
  - **規模**：漂移對小型股遠強（GPT-4×Small 交互項 0.404，t=4.75）；「大型股（前三分位）負面新聞後無漂移、小型股持續漂移」（§8.2，數字在附錄 F.6，未讀）。
  - **衰減**：隔夜漂移 Sharpe 2021Q4 6.54 → 2022 3.68 → 2023 2.33 → 2024/1–5 1.22。作者稱與 LLM 採用率上升、市場更有效一致（"suggestive"）。
  - 與 RavenPack 同入迴歸時，RavenPack 的漂移係數不顯著。
  - 進場時序：盤前新聞以開盤價進場、收盤出場（同日）——**與你「T 日 08:55 前下單、T 日均價成交」最接近的設定**，但他們的持有期是一天。
- 這篇是「直接給分數」路線；LLM 在回答時被要求判斷對股價的影響，屬於 judgment-based 任務（見 §5 對 future-invariance 的討論）。

### 4.2 Li, Qiao & Zheng (2025), "Structured Event Representation and Stock Return Predictability"（arXiv:2512.19484，2025-12-22）
- **下載 PDF，讀了方法、資料、主結果表（部分全文）**。【實證】
- 這就是你問的 "arXiv:2512.19484, Li et al. 2025"：作者 Gang Li（CUHK）、Dandan Qiao、Mingxuan Zheng（NUS）。
- **做法是「LLM 抽取」**：GPT API（**gpt-3.5-turbo-0125**）把每篇報導抽成 JSON 事件三元組（subject, action, object）加 context，並要求回傳 DBpedia URL 做實體連結；few-shot 範例＋LLM-as-judge 後驗證；**LLM 不看報酬，不輸出方向、強度**。之後的下游模型（實體／動作 embedding＋注意力＋MLP，MSE loss）**每個滾動窗重新從零訓練**，所以下游不會洩漏到測試期。
- 資料：CRSP 2003–2022；新聞為 WSJ、NYT、WaPo、FT（ProQuest／Factiva）；301,409 個公司日、4,355 檔、6,157,014 個事件；平均市值 >90 億美元（以大型股為主）。滾動窗：5 年訓練＋1 年測試，**樣本外 2008–2022**。
- 結果（等權五分位多空）：
  - 日頻：年化 10.93%，t=3.31，Sharpe 0.78；週頻：5.23%，t=3.03，Sharpe 0.63；FF5 alpha 顯著為正。
  - Baselines：LM 與 RavenPack（CSS75）「接近零或負」；BERT 日頻 2.12%、週頻 3.56%；FinBERT 日頻 8.59%（t=2.66）、週頻 3.78%（t=2.31）。Fama-MacBeth 結果同向（SER 日頻係數 t≈1.7–2.9）。
  - **延遲執行（Table 3）**：+2T（晚一天）日頻年化報酬變為 −3.1%（t=−1.01），Sharpe −0.35；之後忽正忽負皆不顯著。→ **訊號只活一天，且隔天反轉**。
  - **未見**：交易成本、換手率、多空以外的僅做多結果、前視偏誤的討論（全文 grep「look-ahead／leak／memoriz／cutoff」在方法與討論中沒有相關討論，僅有「滾動窗不洩漏」的說法）。gpt-3.5 的訓練資料到約 2021-09（引 Glasserman & Lin 對 ChatGPT 的說法；0125 版本的確切截止日我沒查證），而其樣本到 2022 年——**抽取步驟本身未做 pre/post cutoff 檢查**。
- 【推論】
  - 這是 2023–2026 文獻中**與你設計最接近且有 OOS 數字**的：「LLM 只抽取事件、不給分數、下游用歷史報酬學對應」。差別是它的下游是神經網路，你的是「事件類型平均異常報酬 G × 規則」。
  - 結果是**多空、日頻、等權、無成本**；Sharpe 0.78（日）是此類論文裡相對謙虛的數字，可參考其量級。
  - 它的 baseline「RavenPack 近零」與 Ke-Kelly-Xiu 的「RavenPack Sharpe 3.2」形成強烈反差——差在樣本（報紙 vs Dow Jones Newswire）、期間（2008–2022 vs 2004–2017）、時點（日 vs 隔日）、是否聚焦小型股。**這提醒你：所有數字都極度依賴實驗設計。**

### 4.3 "Beyond Sentiment: Structured Information Extraction from Financial News"（arXiv:2607.28496，2026-07-30；Zhu, Ge, Wang, Chen, Hou, Wan, Qin）
- 下載 PDF，**讀了方法、主結果段落、限制**。預印本。【實證】
- LLaMA-3.1-70B-Instruct 零樣本抽取 6 個維度：情緒方向與強度、事件類型（earnings, merger, policy, product, mgmt, macro, other）、影響範圍（company/industry/macro）、時間範圍（short/long）、**信心**。FNSPID，S&P 500 新聞 2019–2023，N=41,618，標籤＝次一交易日收盤是否高於當日（正例 48.7%）。
- 結果（F1，**方向分類，不是投資組合**）：FinBERT+XGBoost 0.576；FinBERT+LR 0.230；**LLM 抽取特徵單獨 0.450**；兩者合併 0.600（p<0.0001）；移除情緒維度後只用「非情緒維度＋FinBERT」0.594（比 FinBERT 單獨 +0.019）。LLM 與 FinBERT 在 53.5% 樣本上方向不一致。
- 作者自己承認：LLaMA-3.1 訓練資料與 2019–2023 評估期重疊（前視風險）；bootstrap 有訓練／測試重疊；評估指標只是次日方向。
- 【推論】抽取出的「事件類型、範圍、時間範圍」對預測有**小而顯著**的邊際貢獻（+0.019 F1），但單獨使用不如 FinBERT；這與你「刻意不輸出強度與信心」的決定不矛盾（他們的信心維度貢獻 ~14–21% 的特徵重要性，但整體提升很小），但也沒有證明抽取優於直接給分。

### 4.4 其他（僅摘要／搜尋摘要）
- Chen, Kelly & Xiu, "Expected Returns and Large Language Models"：用 ChatGPT／LLaMA 等的 embedding 預測報酬，16 個市場、13 種語言，宣稱優於詞典與傳統 NLP；價格對反映市場無效率的新聞反應較慢；**前視偏誤處理我沒查到**。【搜尋摘要，未驗證】
- Kirtac & Germano (2024, Finance Research Letters 62:105227)：OPT、BERT、FinBERT、LM，Refinitiv 新聞 965,375 篇、2010–2023；OPT 準確率 74.4%，WASSA 版 Sharpe 3.05（LM 1.23）。標籤由未來 3 日超額報酬建立；樣本與模型訓練期重疊。【搜尋摘要，未驗證，且訓練期內回測，疑似受前視影響】
- Choi et al., "From Text to Alpha"（arXiv:2510.03195）："LLM as extractor, embedding as ruler"，財報電話會議「moving targets」，五因子 alpha −0.52%（多空），對比 NER 基準不顯著。【搜尋摘要】

### 4.5 「抽取」vs「直接給分」：目前證據能說什麼
【推論，以上述論文為依據】
- 找不到**同一資料、同一樣本外期間、同一執行規則**下，「抽取＋歷史平均法」對「LLM 直接給分」的正面比較。
- 間接證據：
  - 抽取路線（Li et al.）在 2008–2022 報紙資料上勝過詞典／RavenPack／BERT／FinBERT（日頻 Sharpe 0.78）。
  - 直接給分路線（Lopez-Lira & Tang）在 2021–2024 美股小型股主導的標題資料上 Sharpe 很高但逐季遞減，且僅限小型股與負面新聞。
  - 結構化特徵與 FinBERT 互補，但邊際小（Zhu et al.）。
- 兩條路線**對前視偏誤的暴露程度不同**：直接給分要求 LLM 判斷「對股價好壞」，最容易吃到記憶；抽取只要求讀文字（見 §5）。

---

## 5. 前視偏誤（look-ahead bias）與緩解

### 5.1 Lopez-Lira, Tang & Zhu (2025), "The Memorization Problem: Can We Trust LLMs' Economic Forecasts?"（arXiv:2504.14765 v2）
- 讀了 HTML v2 前 100,000／184,671 字元（經摘要器轉述）；SSRN 最後修訂 2026-04-02，我讀的版本可能不是最新。
- 方法：GPT-4o（gpt-4o-2024-08-06，temp 0，訓練到 2023-10）為主，Llama-3.1-70B 輔；只給變數名稱與日期要它回憶；資料含指數、7 個總經指標、90,123 則 WSJ 頭版標題、財報電話會議開場（實體中性化）、約 136 萬則 RavenPack 公司標題。
- 結果（數字皆經摘要器）：截止日前 S&P 500 日水準平均絕對百分比誤差 0.61%、方向準確率 80.6%；截止日後 16.87%、45.7%。標題的年份回憶 98.45%、確切日期 47.03%（截止後 7.86%）。
- **緩解方法的有效性**：
  - Prompt 假裝截止日：**無效**（告訴它只用 2010 年前資料，準確度幾乎不變）。
  - 遮蔽（masking）／匿名化：**大致無效**——GPT-4o 在匿名化的 Apple、Meta、Microsoft 財報開場中 100% 認出公司，所有 Magnificent 7 >85%；Apple 的季度年份 93.2% 正確。
  - 事後微調「遺忘」：無法驗證。
  - 截止日後測試：部分有效，但樣本小、power 低，不能證明沒有記憶；作者主張應當**主要分析**而非穩健性檢定。
  - 建議：判斷該任務是否 **future-invariant**；情緒、風險辨識、相關性、預測**不是**；對每個模型與設定做記憶測試（直接引出）；負面結果只是下界；優先用截止日後評估或時間序列一致（chronologically consistent）模型。

### 5.2 Sarkar & Vafa (2024), "Lookahead Bias in Pretrained Language Models"
- 下載 NBER 會議版 PDF（2024-06-28），**讀了摘要、前言、第 3 節概述（部分全文）**。【實證】
- Llama-2-70B 對 2019/9–11 的財報電話會議預測 2020 風險：6.8% 的生成內容直接出現 "COVID-19"；"pandemic"／"disease outbreak" 在預測 2020 風險時比預測 2019 風險多 3.6 倍；即使勝差 0.5–2% 的接近選舉，模型也能 70–80% 預測勝者。
- Prompt 指令「不要使用未來資訊」無法消除洩漏；遮蔽日期與公司名也無法保證不能被推回——**70% 的公司名可從被遮蔽的片段猜出，推論年份與真實年份相關係數 0.79**。
- 建議：使用預訓練資料沒有生存者偏誤、且**只含分析期之前語言**的模型。
- 注意：作者的測試是「**生成式預測**」任務，不是抽取任務。

### 5.3 Glasserman & Lin (2023), "Assessing Look-Ahead Bias in Stock Return Predictions Generated by GPT Sentiment Analysis"（arXiv:2309.17322 v1）
- 下載 PDF，**讀了摘要、導論、資料、匿名化方法段落（部分全文）**。【實證】
- GPT-3.5-Turbo；樣本內 2015/1–2021/9（模型訓練期內），樣本外 2021/10–2022/12；新聞：RavenPack 抓取標題（市值中位數 25.9 億美元）與 Thomson Reuters S&P 500 標題（181,908 則、678 家、市值中位數 567 億美元）。
- 匿名化＝把公司名與產品名換成 "Blahblahblah"。發現：**樣本內匿名化的標題績效反而較好**——「分心效應（distraction）」（LLM 對公司的一般知識干擾情緒判斷）大於前視偏誤；樣本外兩者差異不顯著，但對大公司有「邊緣顯著」的匿名化優勢。
- 與 §5.1–5.2 的張力：匿名化可以去除一部分一般知識干擾，但 LTZ 與 Sarkar-Vafa 證明模型常能從殘餘線索還原身份，所以**匿名化不是前視偏誤的充分解**。

### 5.4 其他緩解方法的證據
- He, Lv, Manela & Wu (2025), "Chronologically Consistent Large Language Models"（arXiv:2502.21206 v3；經摘要器轉述 HTML）：ChronoBERT／ChronoGPT，每年一個版本（1999–2024），只用當時可得的文字訓練。Dow Jones Newswire 標題 2007/1–2023/7，測試 2008/1–2023/7，十分位多空 Sharpe：ChronoGPT Realtime 4.92、Llama 3.1 4.90、ChronoBERT Realtime 4.80、BERT 4.18、FinBERT 3.86（與 FinBERT／StoriesLM 差異在 1% 顯著，與 Llama 無顯著差異）。作者結論：在此應用中前視偏誤「modest」。限制（摘要器列出）：Llama 3.1 本身有 2023-12 截止、不是無洩漏基準；只有一個新聞源。
- Yan et al. (2026), DatedGPT（arXiv:2603.11838，**只看到摘要頁**）：12 個 1.3B 參數模型，年度截止 2013–2024；在 61,000 則公司日標題上，lookahead-bias-free 設定 Sharpe 3.20；訓練資料涵蓋結果期間的模型有「每個標準差 26.4 bp 的前視溢酬」（1% 顯著）。【摘要，未驗證】
- Kargarzadeh（§2.5）的做法：LLM 只指派事件標籤，語料為 2024 起每日實時產生，標籤由事後訓練的分類器指派但作者做了「teacher-only」穩健性檢查。——**這是「設計上降低暴露」而非「消除」**。
- 對照結論：在**判斷／預測**任務上污染顯著（LTZ、Sarkar-Vafa、DatedGPT）；在**新聞標題→次日報酬**的特定應用中，He et al. 與 Glasserman-Lin 認為污染有限。兩邊不矛盾：任務與模型不同。

### 5.5 對「用 LLM 回標歷史新聞估 G[type]」的意涵【推論】
1. **你要的 LLM 輸出裡，風險最高的是「方向」**：若方向是「對股價是利多或利空」就是 judgment，LTZ 認為非 future-invariant。若方向被限定為文字本身可驗證的規則（例如「公告營收高於公司自己披露的預期／去年同期」「公司宣布買回庫藏股」），較接近純抽取。
2. **事件類型**的辨識較像分類／抽取，通常不需要知道之後股價；**但沒有文獻直接測過**——我找不到專門針對「抽取事件類型」的記憶測試。
3. **G 的估計發生在歷史期間**，若所用 LLM 的訓練截止日晚於這段歷史，則歷史標籤可能被未來知識影響（例如：模型知道這個併購後來失敗，標成較負面的子類型），G 會偏離「當時可得資訊」的真實值，**而且樣本內看起來更準**。測試期必須放在 LLM 截止日之後，才能避免「樣本內回標＋樣本內驗證」的雙重污染。
4. 可行檢查（皆為我的建議，文獻有類似做法）：
   - Pre/post-cutoff 對照：用同一模型標註截止日前與截止日後的資料，比較標籤分佈與 G 的穩定性（類似 Sarkar-Vafa 的可預測性測試與 LTZ 的 post-cutoff 評估）。
   - 對照模型：用一個訓練截止日早於分析期的模型（或 ChronoBERT 類）重標一小部分，比較一致率（Kargarzadeh 做了 87.5%／94.0% 的 teacher-student 一致率，可作方法參考）。
   - 禁止把報酬、股價走勢、事後事件放進 prompt；固定模型版本與 prompt，保存原始輸出。
   - 遮蔽可以做，但不要把它當保證（Sarkar-Vafa 70% 還原公司名）。
5. 「測試期在截止日之後」的代價：測試樣本短（Lopez-Lira 稱 power 低），而且 G 的歷史估計仍是用被污染的標籤——所以**需要用截止日後的資料重估或至少重驗 G**。

---

## 6. 階層式收縮／經驗貝氏估計事件效果

### 6.1 結論：沒有找到「金融事件研究中，對事件類型的 CAR 做階層式收縮」的直接先例
- 我搜尋「empirical Bayes ... event study ... CAR」「hierarchical Bayes announcement returns」「James-Stein cumulative abnormal returns」，結果均未出現金融事件研究的直接應用。
- 最接近的搜尋結果與其性質：
  - **Jensen, Kelly & Pedersen (2023, JF), "Is There a Replication Crisis in Finance?"**：讀了 NBER WP 28432 的方法段落（部分全文）。對因子 alpha 設零均值先驗 N(0, τ²)，收縮因子 = 資料精度與先驗精度的比（T 越大收縮越少、先驗越強收縮越多）；並提出階層模型（共同成分＋個別成分、「Multi-level Hierarchical Model」把因子分群為主題），做部分合併（partial pooling）。**這就是你「家族→子類型」收縮的最近類比**，但對象是因子，不是事件類型。
  - Gelbach & Hawkins（證券訴訟中的貝氏事件研究）：只處理單一事件，不跨類型合併。【搜尋摘要】
  - Botosaru & Liu, arXiv:2509.13698：其 "event study" 是**差異中差異（DiD）面板**，不是股票事件研究；用經驗貝氏收縮跨單位效果。與你無直接關係，**避免誤引**。【摘要器判讀，未驗證】
  - 「Do t-Statistic Hurdles Need to be Raised?」（arXiv:2204.10275）整理 Efron 式經驗貝氏收縮於資產定價（Chen & Zimmermann 等），細節【未驗證】。

### 6.2 事件數很少的類型，一般怎麼處理
- Boudoukh et al.：14 大類中**直接剔除** Stock Price Change、Award、Facilities、Inside Purchase（樣本不足），只剩 8 類（全文）。
- Kargarzadeh：17 類全部估，但用 Benjamini-Hochberg 控制 FDR，只有 3 類穩健（全文）；並用單一類別日 (single-tag days)、NEW only 等穩健性切割。
- Kothari & Warner：建議分層樣本檢驗；power 隨樣本數增加（綜述）。
- 【推論】上述做法是「剔除」與「多重檢定控制」，**不是**你設計中的收縮。收縮的優點是不必硬砍；風險是（a）**可交換性（exchangeability）假設**——被合併的類型需具備相似分佈，否則收縮會把真實差異平均掉（流行病學文獻的警告，搜尋摘要）；（b）事件類型的 G 可能隨時間改變，收縮的先驗均值也要滾動；（c）若多數類型的真實效果其實接近 0（Kargarzadeh 的結果），**把先驗均值設為 0 或接近 0（如 JKP）**比設為「家族平均」更保守。

---

## 7. 「大型股、只能做多、開盤後才成交」：能搬與不能搬

| 面向 | 文獻結論 | 對你的情境 | 信心 |
|---|---|---|---|
| 大型股的事件後漂移 | Martineau：大型股 PEAD 自 2006 不存在；Lopez-Lira & Tang（摘要器轉述）：大型股負面新聞後無漂移；Ke-Kelly-Xiu：VW Sharpe 遠低於 EW（1.3 vs 4.3）；Tetlock、Chan：效應集中在小型／不流動股；Kargarzadeh：調整後規模梯度消失 | **不能直接搬**「新聞事件後會漂移」。G[type] 對 150 檔大型股的 5–10 日窗口可能很小 | 中（多個獨立來源方向一致；2025 年有 PEAD 反方研究，爭議存在） |
| 價格反應時間 | Boudoukh（S&P 500）：延續約 1 日；Ke-Kelly-Xiu：低波動股 1 日內、高波動 3 日；Kargarzadeh：移動集中於發佈前與當天 | 5–10 日持有期**超過**文獻中可偵測的反應期；多數效果在你的下單時點前已發生 | 中高 |
| 隔夜／開盤 | Lopez-Lira：盤前新聞以開盤進場、收盤出場的日內漂移有 15 分鐘到收盤係數 0.189 (t=5.12)；首 15 分鐘 1–15 分報酬不顯著 | 你的「T 日均價成交」可能吃到一部分日內延續；但他們是小型股主導且逐年衰減（Sharpe 6.54→1.22） | 低中（樣本期短、衰減快） |
| 只能做多 | Ke-Kelly-Xiu：多頭腿 Sharpe 2.12 vs 空頭 1.21（EW）；Lopez-Lira：**空頭腿漂移 26 bp vs 多頭腿 8 bp**；Frank & Sanati：好消息後反轉、壞消息後漂移 | 最強的訊號（負面新聞後下跌）**做多組合吃不到**；負面事件只能當「排除」或降權的濾網【推論】 | 中 |
| 成本 | Lopez-Lira：20 bp 來回即不獲利；Ke-Kelly-Xiu：10 bp 使毛 Sharpe 4.3 變淨約 1.9–2.3（降低週轉後）；Kargarzadeh：財報延續 +0.22%／15 日「相對成本很薄」 | 持有 5–10 日降低週轉，利於成本；但單次事件的邊際報酬量級（0.1–0.4%）與台股單邊成本（證交稅 0.3% 賣出、手續費）同量級【推論；台股費率我沒有查證】 | 中 |
| 前視偏誤 | 見 §5 | 測試期放在模型截止日之後 | 中高 |
| 背景漂移 | Kargarzadeh：基準殘差 −0.3~−0.9%／月，會讓「好消息反轉、壞消息延續」假象 | G[type] 必須扣 placebo；台股的對應基準（TAIEX、產業、規模配對）要自行建 | 中 |
| 時間穩定性 | Lopez-Lira（Sharpe 逐季下降）、Ke-Kelly-Xiu（RavenPack 斜率變平）、Kargarzadeh（2025 起調整後整體漂移為零） | G[type] 用全歷史平均會高估現在；建議滾動或加權 | 中 |
| 台股專屬 | **找不到**直接證據。搜尋摘要顯示：台股漲跌幅 2015-06-01 由 7% 放寬到 10%；有 NCCU 研究猜測台股較以散戶為主、資訊效率較低，但那只是推測；外資持股高可減弱台股 PEAD（2021 研究，摘要）；NTU 舊論文（1996–2005）檢驗「散戶造成漂移」與資料不符。**均為搜尋摘要，未驗證** | 美股文獻的方向可參考，但大小不能直接搬；中文新聞的 LLM 抽取品質、訓練截止日、及「重大訊息」揭露時點（盤後／盤前）需另查 | 低 |

---

## 8. 適用性小結

### 8.1 設計中「有依據」的部分
- 去重與新穎度：Boudoukh（新 vs 舊的變異數比）、Ke-Kelly-Xiu（fresh 大 70%）、RavenPack（ENS、權重平方）、Kargarzadeh（cosine 閾值 0.80 的故事聚類）。
- 事件類型辨識有資訊：Boudoukh（可辨識 vs 不可辨識）、Kargarzadeh（財報／資本回饋／財測／分析師延續、總體／產品／領導反轉）、RavenPack 主題 alpha。
- LLM 做抽取而非給分：Li et al.（抽取＋下游學習）、Kargarzadeh（只標籤不預測，作者明說這是為了避開前視偏誤）、Zhu et al.（互補）。
- 來源可信度：Kargarzadeh Table 5（新聞稿 vs 零售分析網站）。

### 8.2 設計中「沒有直接文獻依據」或「文獻提出警告」的部分
1. **G[type] = 事件後歷史平均異常報酬**：多篇文獻顯示大型股事件後漂移微弱、衰減快，且價格已在發佈前／當天移動。G 應該用**你下單點之後**的報酬窗口、且扣 placebo。
2. **乘法式 e = 方向 × G × 規模 × 來源 × 新穎度 × exp(−Δt/τ)**：沒有任何文獻驗證這個乘法形式；τ 應依類型而異（壽命差一個數量級）。
3. **不輸出強度／信心**：文獻中 Zhu et al. 有信心維度（貢獻小）；Boudoukh 的情緒分數有明顯加成（"Long Score" alpha 34 bp vs "Short Score" 0）；Kargarzadeh 的「方向」沒有貢獻（寬度才有）。**沒有證據說去掉強度更好或更壞。**
4. **階層式收縮**：無金融事件研究先例；JKP 是最近的方法類比。
5. **「方向」由 LLM 判斷**：這是前視偏誤的主要入口。
6. **台股**：缺證據。

### 8.3 最可能用得上的驗證清單（皆為我的建議）
- 用 date-clustered bootstrap 或事件投組時間序列估 G 的標準誤；
- 以中性事件／無事件日做 placebo，報告調整前後；
- 多重檢定（BH-FDR）後再決定哪些類型的 G 不等於 0；
- 測試期在 LLM 截止日之後；做 pre/post-cutoff 標籤與 G 穩定性對照；
- 每年／每季畫 G 的時間序列，檢查衰減；
- 報告扣成本後結果並含 20 bp 以上的壓力測試；
- 與簡單基準比較：不用事件類型的情緒、純 FinBERT／詞典（Li et al. 與 Ke-Kelly-Xiu 的比較設計可抄）。

---

## 9. 來源清單（URL、讀取程度）

**事件研究基礎**
1. MacKinlay (1997) JEL 35(1):13–39 — https://www.bu.edu/econ/files/2011/01/MacKinlay-1996-Event-Studies-in-Economics-and-Finance.pdf（僅 JSTOR 引用頁，無內文）；其他為二手教學頁。【未讀全文】
2. Kothari & Warner (2006) "Econometrics of Event Studies" — https://www.bu.edu/econ/files/2011/01/KothariWarner2.pdf（**部分全文**：摘要、§3 前段、§3.5）

**事件類型與新聞**
3. Boudoukh, Feldman, Kogan, Richardson, NBER WP 18725 — https://www.nber.org/papers/w18725 ；PDF https://www.nber.org/system/files/working_papers/w18725/w18725.pdf（**全文**，約 2/3 實讀）。RFS 版 doi:10.1093/rfs/hhy083 — https://cris.huji.ac.il/en/publications/information-trading-and-volatility-evidence-from-firm-specific-ne/（搜尋摘要）
4. Tetlock (2010) 預印本 — https://business.columbia.edu/sites/default/files-efs/pubfiles/4150/Tetlock%2004%2010%20News%20and%20Asymmetric%20Information-1.pdf（**部分全文**：摘要＋前言）
5. Chan (2003) JFE — 搜尋摘要（academicnewsletter.sufe.edu.cn/info/357702 與 es.scribd.com chan-pdf）【未讀全文】
6. Frank & Sanati (2018) — https://ideas.repec.org/a/eee/jfinec/v129y2018i1p136-153.html（摘要）
7. Martineau, CFR — https://cfr.ivo-welch.info/published/papers/martineau2021rest.pdf（摘要與開頭）；UCLA Anderson 評論 https://anderson-review.ucla.edu/is-post-earnings-announcement-drift-a-thing-again/（二手，經摘要器）
8. Kargarzadeh et al., "Buy the Rumor, Sell the News" — https://arxiv.org/abs/2608.14014 、PDF https://arxiv.org/pdf/2608.14014（**大部分全文**；預印本；同作者群 arXiv:2608.12283 已撤回）
9. RavenPack, "Using Sentiment to Create Theme-based Alphas" — https://www.ravenpack.com/research/sentiment-theme-bases-alphas（網頁，經摘要器；表格未顯示）

**業界／供應商**
10. Ke, Kelly, Xiu NBER WP 26186 — https://www.nber.org/system/files/working_papers/w26186/revisions/w26186.rev1.pdf（**大部分全文**：資料、新穎度、RavenPack 比較、交易成本）
11. arXiv:2307.02673（RavenPack REL、ENS 的用法描述）— https://arxiv.org/pdf/2307.02673（**線上附錄該段全文**）
12. Bigdata.com Entity Sentiment — https://docs.bigdata.com/blog/market-data/entity-sentiment-signals（經摘要器）
13. WRDS RavenPack 頁 — https://wrds-www.wharton.upenn.edu/pages/news/enhanced-ravenpack-analytics-gives-researchers-extensive-scope-and-depth-of-events/（全文，無定義）；https://wrds-www.wharton.upenn.edu/documents/1395/RavenPack.pdf（無內容）
14. Bloomberg 相關頁 — https://www.bloomberg.com/professional/insights/data/trading-news-use-machine-readable-data-find-alpha 、https://www.bloomberg.com/professional/blog/can-get-edge-trading-news-sentiment-data （搜尋摘要）
15. LSEG MarketPsych — https://www.lseg.com/content/dam/data-analytics/en_us/documents/brochures/lseg-marketpsych-analytics-brochure.pdf（搜尋摘要）
16. S&P 500 RavenPack AI Index 手冊 — 403，未讀
17. RavenPack 研究／Hafez & Xie — 僅見 EACCNY 新聞稿與 MATLAB 文件轉引【未驗證】

**LLM 抽取與評分**
18. Lopez-Lira & Tang — https://arxiv.org/abs/2304.07619 、HTML https://arxiv.org/html/2304.07619v6（**約 2/3，經摘要器**）
19. Li, Qiao, Zheng — https://arxiv.org/abs/2512.19484 、PDF https://arxiv.org/pdf/2512.19484（**部分全文**：方法、資料、Table 2–4）
20. Zhu et al., "Beyond Sentiment" — https://arxiv.org/abs/2607.28496 、PDF https://arxiv.org/pdf/2607.28496（**大部分全文**；預印本）
21. Chen, Kelly, Xiu — https://nlpecofin.web.ox.ac.uk/node/3041271 等（搜尋摘要）
22. Kirtac & Germano (2024) — https://eprints.lse.ac.uk/view/creators/Kirtac=3AKemal=3A=3A.html 、https://aclanthology.org/2024.wassa-1.1.pdf（搜尋摘要）
23. Choi et al. — https://arxiv.org/abs/2510.03195（搜尋摘要）

**前視偏誤**
24. Lopez-Lira, Tang, Zhu — https://arxiv.org/html/2504.14765v2 、SSRN https://papers.ssrn.com/abstract=5217505（**約 54%，經摘要器**）
25. Sarkar & Vafa — https://conference.nber.org/conf_papers/f205530/f205530.pdf（**部分全文**）
26. Glasserman & Lin — https://arxiv.org/abs/2309.17322 （**部分全文**，v1）
27. He, Lv, Manela, Wu — https://arxiv.org/abs/2502.21206 、https://arxiv.org/html/2502.21206v3（約 96%，經摘要器）
28. Yan et al., DatedGPT — https://arxiv.org/abs/2603.11838（**只有摘要頁**）

**階層式／經驗貝氏**
29. Jensen, Kelly, Pedersen — https://nber.org/system/files/working_papers/w28432/w28432.pdf （**部分全文**：§1.1–1.2、階層模型段落）
30. Botosaru & Liu — https://arxiv.org/abs/2509.13698（摘要器判讀，DiD 脈絡）
31. 「Do t-Statistic Hurdles Need to be Raised?」— https://arxiv.org/pdf/2204.10275（搜尋摘要）

**台股**
32. NCCU 台股 PEAD 研究（https://nccur.lib.nccu.edu.tw/handle/140.119/157773）、台股 7%→10% 漲跌幅研究（pure.lib.cgu.edu.tw 等）— 搜尋摘要【未驗證】
