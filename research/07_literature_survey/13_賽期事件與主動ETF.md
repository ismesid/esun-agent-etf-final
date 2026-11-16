<!-- 原始研究報告，勿改內文；修正請另記於 交接文件.md -->
> **主題**：第二輪｜賽期事件行事曆、主動 ETF 前十大與 Active Share、過去競賽、LLM 預算  
> **產出**：2026-09-30，Claude 子 agent 網路調查（WebSearch/WebFetch），未經人工逐條查證。【未驗證】【未實測】【估算】等標記沿用原文。  
> **索引**：見 [../交接文件.md](../交接文件.md)

---

# AI CUP 2026 玉山「Agent 基金經理人」研究報告（資料截至 2026-09-30）

**結論先講：**
- 10/26 休市，所以**第一個交易日是 10/27**，比賽剛好 24 個交易日。
- 用正式清單比對後，你給的名稱有幾個要更正：00402A 是「主動安聯**美國科技**」，00410A 是「主動**永豐**科技趨勢」，00981A 正式名稱是「主動統一台股**成長**」。
- Active Share 光把 2330 放到 25% 不會違規。真正會違規的情況，是前十大幾乎照抄某一檔 ETF 的前十大。
- 規則的算法不同，結果差很多：同一個「照抄」組合，Active Share 可以是 20.4%（勉強過），也可以是 3.3%（違規）。這點一定要向主辦單位確認。

---

## (1) 事件行事曆 2026-10-19 ～ 11-30

標【未證實】的是 2026 年日期還沒公布，依往年慣例推估。

| 日期 | 事件 | 為何重要 | 來源 |
|---|---|---|---|
| 10/15（窗口前） | 台積電 Q3 法說 | 定下 AI 供應鏈開賽時的基調 | [ETtoday](https://finance.ettoday.net/news/3246092)、[玩股網](https://www.wantgoo.com/stock/calendar/investors-conference) |
| 10/21 | 台指期 10 月結算 | 開賽前的波動 | [凱基期貨](https://www.kgif.com.tw/zh-tw/stock-market-overview/margin-inquiry-and-calendar/trade-announcement) |
| 10/21–10/26 | 繳交 ETF 策略說明文件 | 主辦單位的時限 | 本機《範例文件_v1.pdf》 |
| **10/26（一）** | 光復節補假，**休市** | 首個交易日變成 10/27 | [TWSE 休市表](https://www.twse.com.tw/holidaySchedule/holidaySchedule?response=html) |
| 10/27–28 | FOMC（**沒有** SEP 點陣圖）；台灣時間 10/29 02:00 公布 | 利率和匯率 | [Fed](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) |
| 10/28–10/31【未證實】 | 聯電、日月光、聯發科、台達電 Q3 法說（2025 年是 10/29～10/31） | 半導體和電源族群的催化劑 | [鏡報](https://www.mnews.tw/external/mirrordaily26949) |
| 10/27–10/30【未證實】 | 美國大型科技股財報（AMZN 10/29 為第三方資料） | AI 資本支出的訊號 | [Fool](https://www.fool.com/investing/stock-market/upcoming-earnings-reports/) |
| ~10/30【未證實】 | 主計總處 Q3 GDP 概估（2025 年是 10/31） | 總體經濟 | [旺得富](https://wantrich.chinatimes.com/news/20251031900580-420501) |
| 11/3 | 美國期中選舉 | 風險情緒 | [Wikipedia](https://en.wikipedia.org/wiki/2026_United_States_elections) |
| 11/3 | JOLTS 職缺報告 | — | [BLS](https://www.bls.gov/schedule/2026/11_sched_list.htm) |
| 11/6 | 美國 10 月非農就業 | — | 同上 |
| **11/10** | 10 月營收申報截止（每月 10 日前） | 最即時的基本面資料 | [經濟日報](https://money.udn.com/money/story/5607/9122828) |
| 11/10 | 美國 10 月 CPI（台灣 11/11 反應） | — | [BLS](https://www.bls.gov/schedule/2026/11_sched_list.htm) |
| 11/11 | MSCI 11 月半年度調整公布；**12/1 生效**，推估 11/30 收盤執行，比賽窗口外 1 天；00878 跟著 MSCI 在 5 月、11 月調整 | 被動資金流向 | [MSCI](https://app2.msci.com/eqb/pressreleases/archive/ir_dates.csv)、[豐雲](https://www.sinotrade.com.tw/richclub/aiinvest/00878%E6%8F%9B%E8%82%A1-%E9%85%8D%E6%81%AF-%E6%AE%96%E5%88%A9%E7%8E%87-%E6%88%90%E5%88%86%E8%82%A1-00878%E7%82%BA%E4%BD%95%E6%98%AF%E8%82%A1%E6%9D%B1%E4%BA%BA%E6%95%B8%E7%AC%AC%E4%BA%8C%E5%A4%A7%E7%9A%84%E5%8F%B0%E8%82%A1ETF-%E4%B8%80%E6%96%87%E8%AE%80%E6%87%8200878%E5%9C%8B%E6%B3%B0%E6%B0%B8%E7%BA%8C%E9%AB%98%E8%82%A1%E6%81%AFETF%E6%98%AF%E4%BB%80%E9%BA%BC-637c2942611fba22d0cd36ba) |
| ~11/12【未證實】 | 鴻海、廣達、緯創同一天開 Q3 法說（2025 年是 11/12） | AI 伺服器 | [Yahoo](https://tw.stock.yahoo.com/news/%E9%B4%BB%E6%B5%B7%E6%B3%95%E8%AA%AA%E6%9C%8312%E6%97%A5%E7%99%BB%E5%A0%B4-031201571.html) |
| 11/13 | 美國 PPI | — | [BLS](https://www.bls.gov/schedule/2026/11_sched_list.htm) |
| **11/16（一）** | Q3 財報申報截止：法定 11/14，但當天是週六，順延到下一個營業日（推論） | — | [工商時報](https://www.ctee.com.tw/news/20251105700282-430201) |
| 11/30（一） | 金控 Q3 財報截止：11/29 是週日，順延，在窗口外 | 金控不在 11/14 之列；銀行、保險公司如果不是金控，仍是 11/14 | 同上 |
| ~11/17–19【未證實】 | 台灣指數公司審核 00940、00894、00913 等 ETF 的成分股（2025 年是 11/18 公告、11/19 生效，再用 3～5 日調整） | 被動資金流向 | [商周](https://www.businessweekly.com.tw/business/blog/3020002) |
| **11/18** | 台指期 11 月結算 | — | [凱基期貨](https://www.kgif.com.tw/zh-tw/stock-market-overview/margin-inquiry-and-calendar/trade-announcement) |
| ~11/18–19【未證實】 | NVIDIA Q3 FY27 財報（2025 年是 11/19；財測營收 $108B ±2%） | AI 族群最大的單一事件 | [NVIDIA 2025](https://nvidianews.nvidia.com/news/nvidia-sets-conference-call-for-third-quarter-financial-results-6914442)、[SEC](https://www.sec.gov/Archives/edgar/data/0001045810/000104581026000073/q2fy27pr.htm) |
| 11/26 / 11/27 | 美股感恩節休市；11/27 美股 13:00 提早收盤 | 比賽最後一天美股交易清淡 | [Fidelity](https://www.fidelity.com/learning-center/smart-money/stock-market-holidays) |
| 11/28（六） | 台灣九合一選舉＋公投 | 比賽最後幾天的政治情緒 | [Wikipedia](https://en.wikipedia.org/wiki/2026_Taiwanese_local_elections) |
| 12 月（窗口外） | 0050 季度審核（12 月第一個週五公布）；台積電下一次除息約 12/10【未證實】 | 窗口內沒找到大型權值股除權息，但**沒有**逐一查 TWSE 預告表 | [hypercapital](https://hypercapital.blog/0050-constituent-adjustment-2026/)、[winvest](https://winvest.tw/Stock/Symbol/Dividend/2330) |

- **台灣休市日：** 窗口內只有 10/26。
- **窗口內大型股法說：** 截至 9/30 只有台達電 11/3 在東京參加券商法說會已確認（[Yahoo 行事曆](https://tw.stock.yahoo.com/calendar/earnings-call)），其他都還沒公布。

---

## (2) 主動式 ETF

**資料來源：**
- 前十大持股都取自 MoneyDJ 的 basic0007 頁面（例如 [00981A](https://www.moneydj.com/etf/x/basic/basic0007.xdjhtm?etfid=00981a.tw)）。台股型是 9/29 的資料，海外型是 9/24。
- 規模（AUM）：MoneyDJ 是 9/29 資料；標 * 的是 [StockFeel](https://www.stockfeel.com.tw/%E4%B8%BB%E5%8B%95%E5%BC%8F-etf-%E8%A6%8F%E6%A8%A1%E6%8E%92%E5%90%8D/) 7/21 的資料。

**持股揭露與法規：**
- 主動式 ETF 採**全透明、每日開盤前揭露前一日持股**，在投信官網和證交所都查得到（[信傳媒](https://www.cmmedia.com.tw/home/articles/48380)）。
- 金管會 2026/4/24 放寬規定：TAIEX 權重超過 10% 的個股（也就是 2330），單一持股上限可以拉到 25%，但不能超過它在指數裡的權重（[FSC](https://www.fsc.gov.tw/ch/home.jsp?id=96&parentpath=0%2C2&mcustomize=news_view.jsp&dataserno=202604230001&dtable=News)）。所以窗口內主動 ETF 的 2330 權重可能繼續往上加。

| 代號 | 屬性 | AUM | 2330 權重 | 前十大合計 | 前十大代表持股 |
|---|---|---|---|---|---|
| 00981A | 台股成長 | 2,837 億 | 10.00 | 67.1 | 2454、3037、2383、3017、3653 |
| 00403A | 升級 50 | 1,456 億 | 13.09 | 59.5 | 2454、3037、3017、2303 |
| 00991A | 未來 50 | 775 億 | 12.78 | **73.2** | 2383、2408、3037、2059 |
| 00982A | 強棒 | 475 億* | 8.94 | 50.2 | 2454、3105、6139、2059 |
| 00992A | 科技創新 | 377 億* | 6.64 | 59.6 | 3017、3037、3665、8996 |
| 00985A | 台灣 50（量化） | 105 億 | 14.95（另有台積電期貨 2.6） | 46.0 | 3711、2412、4904 |
| 00401A | 鑫收（月配） | 37 億 | **20.08** | 45.1 | 2454、2303、3711 |
| 00404A | 動能 50 | 42 億 | **23.07**（另有台指期 15.5） | 62.9 | 2454、3711、2383 |
| 00406A | 台灣收益 | — | 9.39（另有台指期 20.4） | 65.1 | 2454、3017、2383 |
| 00994A、00995A、00993A、00996A、00400A、00987A、00407A | 台股成長／科技 | — | 8.5–14.5 | 50–59 | 幾乎都是 2454、3037、3017、2383、3653、6223、3443 |
| 00984A、00999A、00408A | 高息 | — | 3.6–6.0 | 27–40 | 2603、2379、3653、2542 |
| 00405A | 龍耀 | — | **不在前十大** | 58.8 | 3037、3653、3443、6223 |
| 00410A | 永豐科技趨勢 | — | 5.85 | 49.5 | 2455、3653、3529、8996 |
| 00983A、00989A、00402A、00997A、00409A、00986A、00990A、00988A | 美國／全球 | 00988A 562 億*、00990A 394 億* | 只有 00986A 持有 2330（7.67） | — | 以美股為主，台股零星出現 2454、3037、3017、5274 |

**重疊程度（22 檔台股型 ETF 的前十大）：**
- 2330：21 檔
- 2454：20 檔
- 2383：16 檔
- 3037：15 檔
- 3017：14 檔
- 3653：12 檔
- 2308：10 檔
- 6223：9 檔
- 2059、3443：各 8 檔

**比較少被持有、可以拉開差異的大型股：**
- 2317 鴻海只出現在 1 檔（2.42%）
- 2382 廣達只出現在 2 檔
- 2345 智邦只出現在 1 檔
- 金融股、2412、3231 幾乎沒有出現

以上股票都在 150 檔標的清單內。

### Active Share 算例

公式是 AS = ½Σ|w_port − w_bench|。

**三種可能的算法：**
- **A：** 我方全部持股 vs ETF 前十大原始權重
- **B：** 雙方前十大，都用原始權重
- **C：** 雙方前十大各自重新標準化成 100%

**兩個直接結論：**
- **算法 C** 下，AS ≥ 20% 等價於「雙方權重取小值加總 ≤ 80%」。
- **算法 A** 下，只要我方全部投入股票，AS 至少是 (100 − ETF 前十大合計)/2。所以只有前十大合計超過 60% 的 ETF 才可能讓我方違規：00981A、00991A、00406A、00404A。

**2330 單一權重的影響：**
- 00401A 的前十大重新標準化後，2330 佔 44.5%，比我方的 29.4%（25/85）還高。
- 所以單靠 2330 這一檔，最多貢獻約 29 個百分點的重疊，離 80% 還很遠。

**組合 P1（AI 為主，但前十大放了 2317、2345、6669、3711、2308，全部持股約 20 檔）：**
- 對 22 檔 ETF 的最低 AS 是：A 37.0%／B 29.5%／C 31.1%。
- 最接近違規的都是對 00407A。
- **三種算法都過。**

**組合 P2（前十大照抄 00994A，2330 25%，其他 10%／8%／6%）：**
- 對 00994A 的 AS 是：A 20.4%（勉強過）／B 16.9%（違規）／C **3.3%**（違規）。

**規則有歧義，請向主辦單位確認：**
- ① 用 A、B、C 哪一種算法。
- ② ETF 前十大裡的台指期、台積電期貨要不要算。要算的話，台積電期貨是否併入 2330？網路上摘錄的官方原文寫的是「前 10 大持股**個股**」，暗示期貨不算。
- ③ 用哪一天的 ETF 持股（T-1 揭露的那份嗎？）。
- ④ 有一則搜尋摘要寫成「需**小於** 20%」，和你說的 ≥20% 相反。我判斷是摘要寫錯，但仍要看官方原文。

**建議做法：**
- 每天用 T-1 揭露的持股，對 30 檔 ETF 都算三種 AS，取最小值，目標至少 30%。
- 前十大裡至少放 3 檔「冷門名單」上的股票。

---

## (3) 過去類似競賽的經驗

**玉山過往賽題：**
- 歷屆多是機器學習任務：盜刷偵測、洗錢、NLP、OCR 等（[T-Brain](https://tbrain.trendmicro.com.tw/Competitions/Details/10)）。
- 其中 2019 年第一屆「金融商品交易預測」其實是預測客戶行為（[T-Brain #5](https://tbrain.trendmicro.com.tw/Competitions/Details/5)）。
- 所以**這是玉山第一次辦投資組合／Agent 賽，沒有前例可以參考。**

**T-Brain 2018 台灣 ETF 價格預測：**
- 冠軍隊把「漲跌」和「價格」分開，各用不同的目標函數。
- 另外加入美股資料和技術指標（[Trend Micro 部落格](https://blog.trendmicro.com.tw/?p=55955)）。

**國內虛擬投資賽的評分方式：**
- 某全國大專投資賽的配分：初賽 70%（排名加上 Sharpe 值），決賽 30%（論述與問答 20%、表達 10%）。【出處是搜尋摘要，未證實】（[獎金獵人](https://bhuntr.com/tw/competitions/3qx9shecz76egb0u24)）
- 本次複賽是「模擬募資報告」，內容是 Agent 建置規劃和投資組合設計（[UDN](https://udn.com/news/story/7240/9768263)）。評審的具體偏好沒有公開【未證實】。

**LLM 交易的實證結果：**
- **Alpha Arena S1：** Qwen3 Max 約 43 筆交易、報酬 +22.3%，交易次數少的反而最好；Claude 和 Gemini 各虧 40% 以上（[iWeaver](https://www.iweaver.ai/blog/alpha-arena-ai-trading-season-1-results/)、[GNcrypto](https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/)）。
- **StockBench：** 多數 LLM agent 贏不過等權重買入持有，而且常出現算術錯誤和輸出格式錯誤（[arXiv 2510.02209](https://arxiv.org/abs/2510.02209)）。
- **給我們的啟示：**
  - 周轉率要低。
  - 限制條件和 AS 檢查要用確定性程式碼做，不要交給 LLM。
  - LLM 只負責解讀事件。

**本賽已公開的資訊：**
- 手續費 0.1425%、交易稅 0.3%；每日繳交時間是前一日 19:30 到當日 08:55。【出處是搜尋摘要，未證實】（[官網](https://esun-ai-challenge.tw/events/fundaiagent)）
- 有參賽者的 GitHub repo：
  - [ETF-AGENTS](https://github.com/zxcvb8885123/ETF-AGENTS) 指出規格裡有矛盾：現金寫「<25%」但 schema 寫「≤25%」；繳交時間寫 19:30 但 schema 寫 05:00。
  - [JunJie-Chang](https://github.com/JunJie-Chang/E.SUN-2026-AI-cup-data) 的 EDA 發現：Q3 財報 YoY 和之後 30 天報酬正相關，但股價大多在 11/14 截止日前就反映完了。

---

## (4) LLM 預算（Gemini Developer API 牌價）

- **額度：** US$20，要先完成 Google Cloud 指定課程才拿得到（[UDN](https://udn.com/news/story/7240/9768263)）。
- **計算基準：** 每次呼叫 50k input + 10k output tokens；價格來自 [ai.google.dev](https://ai.google.dev/gemini-api/docs/pricing)。

| 模型 | 價格（$/1M tokens，input/output） | 每次成本 | $20 可跑次數 | 平均每個交易日 |
|---|---|---|---|---|
| 3.6/3.7/3.8 Flash（優惠價到 2026/12/31） | 0.75 / 3.75 | $0.075 | 266 | ~11 |
| 3.5 Flash | 1.50 / 9.00 | $0.165 | 121 | ~5 |
| 3.1 Pro Preview | 2.00 / 12.00 | $0.22 | 90 | ~3.7 |
| 2.5 Pro | 1.25 / 10.00 | $0.1625 | 123 | ~5 |
| 3.1 Flash-Lite | 0.25 / 1.50 | $0.0275 | 727 | ~30 |
| 2.5 Flash-Lite | 0.10 / 0.40 | $0.009 | 2,222 | ~92 |

**注意事項：**
- output 的價格**包含 thinking tokens**，要設定 thinking budget，否則成本會暴增。
- Batch API 打 5 折。
- Search grounding：3.x 系列每月 5,000 次免費，之後每 1,000 次 $14。
- 送的是 Google Cloud 額度，實際應該走 Vertex AI。Vertex 的價格我**沒有查到**，上表是假設它和 Developer API 同價。

**建議分層：**

| 用途 | 模型 | 用量 | 24 天總成本 |
|---|---|---|---|
| 新聞、營收、法說內容的初步篩選 | 3.1 Flash-Lite | 每天約 20 次小呼叫 | ≈ $1.9 |
| 每日決策彙整 | 3.x Flash | 每天 1–2 次 | ≈ $1.8–3.6 |
| 關鍵事件與週度檢討（10/29、11/10、11/12、11/16、~11/19 等） | 3.1 Pro | 約 10 次 | ≈ $2.2 |
| **合計** | | | **約 $6–8** |

其餘保留給重跑和除錯。
