# B｜美股隔夜資訊的「個股截面」預測力與台積電 ADR

> 調查角度：個股層級（截面排名可用）的美股隔夜資訊，不含「大盤昨晚漲多少」這種全市場同值的訊號。
> 調查日期：2026-10-11。方法：網路搜尋＋能取得的全文逐頁閱讀。
>
> **證據等級標註**
> - 【全文】：我親自逐頁讀過 PDF 原文（數字可回頁核對）
> - 【全文·工具擷取】：由網頁擷取工具讀全文後回報，我沒有逐字核對，數字有轉述錯誤的風險
> - 【摘要】：只讀到期刊／資料庫的摘要頁
> - 【搜尋片段】：只看到搜尋引擎的片段或二手轉述
> - 【推論】：我根據上述證據推出來的，沒有文獻直接檢驗
> - 【未驗證】：常識或記憶，本次沒有查證

---

## 0. 一頁結論

| # | 問題 | 結論 | 信心 |
|---|---|---|---|
| 1 | 「個股對美股暴露 × 隔夜美股報酬」能否預測台股個股**開盤後**的截面報酬？ | **沒找到台灣個股層級、以開盤後報酬為目標的直接實證。** 間接證據有三點。（a）美股資訊大多在台股**開盤那一刻**就被反映：2004–06 年台積電 ADR 美股日間報酬可解釋 2330 隔夜報酬的 92%【全文】。（b）台灣與韓國有「開盤過度反應、之後部分反轉」的證據【摘要】。（c）日本**產業層級**有「美股昨晚的產業報酬 → 日本當天開盤到收盤報酬」的延續，扣成本前風險報酬比（年化報酬／年化波動）約 2.2【全文】；但訊號晚一天用就掉到約 0.6，每邊滑價 2bp 就幾乎被吃光【全文·工具擷取，部落格複製】。對「T 日均價進場、持有 5–10 日」來說，直接拿「β × 昨晚美股報酬」當因子，預期 IC 很小，連正負方向都不確定。 | 中（間接證據方向一致，但缺台灣個股的直接檢驗） |
| 2 | 跨國同業／客戶的領先落後在**大型股**、**數日尺度**還在嗎？ | 學術上穩健的是**月頻**、**偏小型股**的版本：22 國產業層級年化異常報酬最高約 15%，但**最大型供應商不顯著**【摘要】；43 國個股層級多空約 14%/年，而且**幾乎全部報酬來自金融壓力期**【全文·引言】；52 國產業層級市值加權約 0.54%/月，效果隨國家規模遞減【摘要】。美國本土的客戶動能在**發表後變小、失去顯著性**【摘要】。日頻的跨市場效果（美→日產業、美→中個股）存在，但集中在**下一個交易日**。對 150 檔大型股、5–10 日持有：預期有，但很小，要扣成本後再驗證。 | 中 |
| 3 | 台積電 ADR 溢價能否預測 2330 之後報酬？ | **沒找到直接檢驗的研究。**（a）2000–2011 年 169 檔亞洲 ADR（含台灣 5 檔）的價差收斂，**約 10 倍來自 ADR 端下跌**，本地股端貢獻很小；中位數 3 天就收斂【全文】。（b）2330 與 2303 的**股票期貨有夜盤**（17:25–05:00），ADR 的隔夜資訊在台股開盤前就已經被定價【全文·工具擷取】。（c）2026 年溢價縮小時，反而是**台股漲得比 ADR 多**【全文·工具擷取（新聞）】，可見收斂由哪一端完成會隨時期改變。（d）150 檔裡只有約 4–5 檔有美國 ADR，做不成截面因子。 | 「不適合當截面因子」：高。「對 2330 單檔有沒有預測力」：低（沒有直接證據） |
| 4 | 效果量 | 見 §4 彙總表。共通點有四個：扣成本前才漂亮、集中在第 1 天、偏小型股、近年衰退。 | — |
| 5 | 如果要做成因子，最有機會的寫法 | 不要用原始的「β × 昨晚美股報酬」，它每天正負翻轉、在開盤就被定價。比較有機會的兩種寫法：**F3「同業隱含落後缺口」**（美國同業過去 K 日累積報酬 × 載荷，減去個股自己同期的報酬，對齊 5–10 日持有）；**F2「開盤前反應缺口」**（用 08:30–08:55 的試撮價，衡量市場對昨晚美股訊號反應過度或不足）。兩者都還要以「T 日均價 → T+h」為目標重新驗證。 | 低到中（設計推論） |

**一句話**：美股隔夜資訊確實會「傳到」台股個股，但主要在開盤那一刻完成。以 T 日均價成交，要賺的是開盤之後**還沒被反映的部分**或**反應過頭的部分**，而這兩者在文獻裡都只有間接證據，效果小，而且很怕交易成本。

---

## 1. 問題一：個股對美股的暴露 × 隔夜美股報酬

### 1.1 時序：美股資訊在哪裡、何時被台股吸收

- 美股收盤是台北時間 04:00（夏令）或 05:00（冬令），台股 09:00 開盤。08:30–09:00 是開盤前委託時段，**證交所自 2015-06-29 起在開盤前 30 分鐘揭露模擬成交價（試撮）**；開盤前最後 1 分鐘若模擬價漲跌超過 3.5%，該股暫緩開盤 2 分鐘（2023-03-20 起，盤前 1 分鐘大量撤單也納入暫緩）【搜尋片段】。來源：[經濟日報](https://money.udn.com/money/story/5607/9704289)、[商周](https://smart.businessweekly.com.tw/Magazine/detail.aspx?id=7004615)。
- **期交所夜盤**自 2017-05-15 起運作。指數類商品 15:00–翌日 05:00；**股票類商品 17:25–05:00，名單包含台積電期貨（CD）、小型台積電期貨（QF）、聯電期貨（CC）**、台灣 50 ETF 期貨等【全文·工具擷取】。來源：[TAIFEX 夜盤介紹](https://www.taifex.com.tw/enl/eng4/aHIntroduction)。
  → 【推論】大盤層級與 2330／2303 的美股隔夜資訊，在台股開盤前就由期貨定價完畢。其他 147 檔則是在 09:00 集合競價時一次反映。

### 1.2 證據：美股資訊大多在「開盤」就反映（對 T 日均價成交不利）

**Wang & Wu (2014), *International Journal of Financial Research* 5(3)：台灣 5 檔 ADR 的價格發現**【全文】
- 樣本：TSM、UMC、ASX、SPIL、AUO。期間 2004-01–2006-12，另取 2008-09–2010-12 的金融危機期。
- **加權價格貢獻（WPC）**：美股日間報酬對台股「隔夜報酬」的解釋比例，TSM 為 **92.04%**，UMC 102.03%，ASX 65.47%，SPIL 85.28%，AUO 82.15%，平均 **85.38%**。危機期平均掉到 **35.29%**（TSM 44.68%）。作者把下降歸因於兩岸經濟連結增強。
- 個股回歸：台股個股 t+1 日收盤到收盤報酬，對同日加權指數（β1）與**前一個美國交易日的美股指數報酬（β21）**做回歸。β21 的結果：TSM **0.41（t=5.08）**、UMC 0.27（3.35）、ASX 0.38（3.60）、SPIL 0.24（2.28）、AUO −0.09（不顯著）。改用 SOX 時，TSM β21＝0.27（t=9.72）。危機期 TSM 的 β21 降到 0.09。
- **對我們的意義**【推論】：β21 在控制同日加權指數之後仍顯著，表示「個股對美股的額外暴露」確實存在，而且因股而異，也就是有截面差異。但應變數是**收盤到收盤**報酬，包含了開盤跳空。WPC 顯示這部分主要在開盤完成，所以這篇**不能**證明開盤之後還有可賺的部分。
- 來源：[文章頁](https://sciedupress.com/journal/index.php/ijfr/article/view/4942)、[PDF](https://sciedupress.com/journal/index.php/ijfr/article/download/4942/2896)

**Lin, Engle & Ito (1994), *RFS*：東京與紐約**【搜尋片段】
- 紐約日間報酬與東京**隔夜**報酬顯著相關，但除了 1987 股災後「紐約→東京」有一項例外，**幾乎沒有顯著的落後外溢**。也就是說，外國資訊在開盤就被吸收，不會延續到日間。來源：[NBER w3911](https://www.nber.org/papers/w3911)

**Becker, Finnerty & Gupta (1990), *JF*：美國→日本**【搜尋片段】
- 美股前一日開盤到收盤的報酬，與日本隔日表現高度相關。但模擬交易**在計入交易成本與交易稅後，超額利潤消失**。樣本 1985-10 至 1988-12。來源：[IDEAS](https://ideas.repec.org/a/bla/jfinan/v45y1990i4p1297-1306.html)

**Hoang & Vo (2026), *Australian Journal of Management* 51(1)**【摘要】
- ADR 的開盤價效率與收盤到開盤的價格發現，都顯著高於一般美股；母國市場交易越多，ADR 開盤價越有效率。這支持非重疊交易時段下，**資訊在「下一個開盤」就被吸收**的觀點。來源：[metatoc 摘要](https://www.metatoc.com/papers/131268-multi-market-trading-and-overnight-price-discovery-evidence-from-american-depository-receipts)

### 1.3 證據：開盤之後是「延續」還是「反轉」？（這是均價成交真正吃到的部分）

**偏向「開盤過度反應 → 之後反轉」的證據（台灣、韓國）**

| 研究 | 市場 | 發現 | 等級 |
|---|---|---|---|
| Chang, Cheng, Huang & Huang (2011), *Managerial Finance* 37(1) | 台灣 | **E-mini Nasdaq 100 大漲時，加權指數在開盤出現過度反應**；美國指數期貨從電子盤開盤到台股開盤的持有期報酬，是台股投資人的重要參考 | 【摘要】[Emerald](https://emerald.com/insight/content/doi/10.1108/03074351111092148/full/html) |
| Lee et al. (2009), *Review of Pacific Basin Financial Markets and Policies* | 台灣 | 2001 年期貨延長交易時段後，**股市開盤價的過度反應減輕** | 【搜尋片段】[IDEAS](https://ideas.repec.org/a/wsi/rpbfmp/v12y2009i03ns021909150900168x.html) |
| Tsai, Lih & Ko (2012), *Physica A* 391(24) | 台灣 | 隔夜報酬與日間報酬的**正負號呈負相關**；隔夜變動越大，日間越可能反向 | 【搜尋片段】[IDEAS](https://ideas.repec.org/a/eee/phsmap/v391y2012i24p6497-6505.html) |
| Ho, Hsiao, Lo & Yang (2023), *Pacific-Basin Finance Journal* 82 | 台灣 | 日內動能（IMOM）顯著為正，**隔夜動能（OMOM）顯著為負**，作者解讀為修正隔夜的初始過度反應；效果可持續到一年（月頻、個股截面） | 【摘要】[IDEAS](https://ideas.repec.org/a/eee/pacfin/v82y2023ics0927538x23002226.html) |
| 변영태・김수경・박종해 (2019), 무역통상학회지 19(5) | 韓國 | **SOX 漲跌時，韓國 KRX／KOSDAQ 半導體指數先同方向過度反應，之後調整** | 【摘要】[GNU repository](https://scholarworks.gnu.ac.kr/handle/sw.gnu/9682?mode=full) |
| Zhao (2026), arXiv 2608.03703 "Preying on Leveraged ETFs" | 韓國 | 有槓桿 ETF 追蹤的韓國股票，對**開盤前美國消息的第一天反應，到隔日收盤約反轉 75%**，之後數日震盪；作者稱**對照組沒有此現象**，歸因於槓桿 ETF 收盤再平衡 | 【摘要】[arXiv](https://arxiv.org/abs/2608.03703) |
| Wang (2025, JFQA 即將刊出) "Decoding Momentum Spillover Effects" | 美國 | **同業隔夜報酬高 → 焦點股隔夜報酬也高，但在日內完全反轉**；同業日內報酬高 → 焦點股日內延續。作者歸因於散戶追逐顯著消息、扭曲開盤價 | 【搜尋片段】[JFQA 列表](https://jfqa.org/?p=10140) |

**偏向「開盤後仍延續」的證據（日本、中國）**

**Nakagawa, Takemoto, Kubo & Kato (2026)，人工知能學會 SIG-FIN-036：日美產業領先落後**【全文】
- 設定：以美國 11 檔產業 ETF（Select Sector SPDR）**當日收盤到收盤報酬**為資訊集，預測日本 17 檔 TOPIX-17 產業 ETF **隔日開盤到收盤**報酬。這正是「開盤後」的報酬。
- 資料期間 2010-01 至 2025-12（先驗相關矩陣用 2010–2014 估計）。滾動窗 60 日，取前 30% 做多、後 30% 放空。
- 結果（表 2）：子空間正則化 PCA 年化報酬 **23.79%**、波動 10.70%、**風險報酬比 2.22**、最大回撤 9.58%；單純 PCA 為 6.24%／0.62；動能為 5.63%／0.53。Fama-French 三因子 alpha **22.17%（t=6.69）**，Carhart 四因子 alpha 22.23%（t=6.73）。
- **論文沒有計入交易成本。**
- 來源：[J-STAGE](https://www.jstage.jst.go.jp/article/jsaisigtwo/2026/FIN-036/2026_76/_article/-char/ja/)

**SmartScope 對上文的獨立複製（部落格，非同儕審查）**【全文·工具擷取】
- 樣本 2021–2025：風險報酬比 2.47。
- **安慰劑測試**：正確訊號 2.24；**訊號晚一天用只剩 0.60**；隨機多空 0.34。
- 每日換手約 62%。成本敏感度（稅後）：每邊滑價 0 → 2.14；**1bp → 1.20；2bp → 0.27**；3bp → −0.66。
- 來源：[SmartScope](https://invest.smartscope.blog/articles/japan-us-sector-lead-lag-pca-strategy/)

**Liu, Grith, Dong & Cucuringu (2026), arXiv 2603.10559：美→中個股**【全文·工具擷取】
- 美中各取平均市值前 500 大（作者自承用全樣本選股，有前視偏誤），2014–2021，樣本外 2016–2021。
- 用美股前一日收盤到收盤報酬預測中國個股**開盤到收盤**報酬，多數方法夏普值 >1、部分接近 2，**皆為扣成本前**；反方向（中→美）弱得多。預測連結沒有明顯集中在特定產業。
- 來源：[arXiv](https://arxiv.org/abs/2603.10559)

**"Half-day trading and spillovers"（PMC 7887722）**【搜尋片段】
- 美股對中國**隔日上午**有一致的正向外溢，對**下午**不顯著。來源：[PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7887722/)

**【推論】怎麼調和兩組證據**
- 日本與中國的「開盤後延續」，在台灣不一定成立。中國 A 股外資參與受限、本地散戶比重高；日本的結果是產業 ETF 層級。台灣有指數與 2330／2303 期貨夜盤，外資比重高，開盤定價效率可能更接近 Wang & Wu 的 WPC 85–92%。
- 台韓證據偏向開盤過度反應。若成立，以 T 日均價買進「昨晚美國同業大漲」的股票，等於在一個會部分回吐的價位進場，原始「β × R_US」因子對 VWAP(T)→T+h 的 IC 甚至可能為負。
- 兩組證據都指向：**有效時間窗是第 1 天，晚一天就大幅衰減**。這與「持有 5–10 日」的設定不搭。

### 1.4 機制證據：外資資金流把美股訊號「分好幾天」帶進台股

**Richards (2005), *JFQA* 40(1)「Big Fish in Small Ponds」（讀的是 RBA 2004 工作論文版）**【全文】
- 樣本：1999–2002 年，6 個亞洲新興市場（含**台灣證交所**）全體外資的每日淨買賣。
- 外資有**正回饋交易**：美股漲的隔天，外資是買方。**台灣的外資流量方程式中，美股隔夜報酬的 t 值超過 15**；對台灣最具解釋力的是 **Nasdaq**，加入後調整 R² 從 0.305 升到 0.465。作者特別指出，**美國科技股報酬最能解釋流入科技導向的韓國與台灣市場的資金**。
- 衝擊反應（圖 1，台灣）：美股報酬 1 個百分點的衝擊，帶來的外資累積淨流入約從第 1 天的 0.5bp（占市值）**持續累積到約第 10–15 天的 1.5bp**（我從圖上目測，屬近似值）。
- 價格衝擊：控制美股與亞洲市場後，台灣淨流入係數 0.161（t=7.3）；流入日異常報酬 +0.29%，流出日 −0.21%。外資流量衝擊的價格效果**略多於一半在當天、約 80% 在隔天、約 10 天內完成**。作者認為這種延遲「不太可能被拿來交易」。
- 來源：[RBA RDP 2004-05](https://rba.gov.au/publications/rdp/2004/pdf/rdp2004-05.pdf)、[IDEAS](https://ideas.repec.org/p/rba/rbardp/rdp2004-05.html)
- **對我們的意義**【推論】：這是目前找到唯一說明「美股訊號為何可能在台股延續數日」的台灣實證機制。但它是**市場層級**，樣本也老（1999–2002，那時沒有夜盤）。個股層級的延伸（外資持股高的股票，在美國科技股連漲數日後是否持續獲得流入）沒有找到研究。

### 1.5 問題一小結

- 「個股暴露 × 隔夜美股報酬」確實有截面差異，例如 Wang & Wu 的 β21 從 0.41 到不顯著不等。但它主要解釋**開盤跳空**。
- 開盤之後的方向：日本與中國偏延續，台灣與韓國偏過度反應後反轉。**沒有台灣個股層級的直接測試。**
- 有效期集中在第 1 天，對成本極敏感（日本複製版每邊 2bp 就失效）。台股一買一賣的成本遠高於 2bp【未驗證：手續費上限 0.1425%×2、證交稅 0.3%，競賽規則可能不同，需以競賽公告為準】。

---

## 2. 問題二：跨國產業／同業領先落後

### 2.1 主要文獻與效果量

| 研究 | 層級／頻率 | 樣本 | 效果量 | 大型股？ | 等級 |
|---|---|---|---|---|---|
| Cohen & Frazzini (2008), *JF* 63(4) | 美國個股／月 | 美國，客戶平均占供應商營收 20% | 客戶動能；原文月 alpha 本次沒查到 | — | 【摘要】[AQR](https://www.aqr.com/Insights/Research/Journal-Article/Economic-Links-and-Predictable-Returns) |
| Pinchuk (2023), arXiv 2301.11394（複製 C&F） | 美國個股／月 | — | 十分位多空 **等權 122bp/月（t>4）、市值加權 106bp/月（t>2.8）**；**發表後效果變小、失去顯著性**；部分來自大小型股領先落後 | 部分來自「大股領先小股」 | 【摘要】[arXiv](https://arxiv.org/abs/2301.11394) |
| Shahrur, Becker & Rosenfeld (2010), *FAJ* 66(3) | 產業（用美國投入產出表定義客戶產業）／月 | **22 個已開發國家，1995-01 至 2007-07** | 前一個月客戶產業報酬，五分位等權多空，**年化異常報酬最高約 15%** | **小型供應商較強，最大型供應商不顯著** | 【摘要】[IDEAS](https://ideas.repec.org/a/taf/ufajxx/v66y2010i3p60-77.html) |
| Albuquerque, Ramadorai & Watugala (2015), *JFE* 115(3) | 個股，以客戶**國家**報酬預測／月 | **43 國，1993–2009** | 依客戶國表現與貿易信用排序的多空**約 14%/年**（CEPR 版轉述 12–15%）；集中在**高貿易信用、高海外銷售**的公司；**幾乎全部買進持有報酬來自金融壓力期**；低成交量時較強 | 文中控制了規模；大小型股差異未讀到 | 【全文·引言】[OFR 工作論文](https://www.financialresearch.gov/staff-discussion-papers/files/OFRsdp2014-04_AlbuquerqueRamadoraiWatugala_TradeCreditandCross-countryPredictableFirmReturns.pdf) |
| Wang & Zhang (2023), *International Review of Finance* 23(4) | 產業（OECD ICIO 投入產出）／月 | 52 國 | 依落後進口國報酬，市值加權組合**月異常報酬 0.539%**；**國際客戶的預測力大於國內客戶**；**效果隨國家金融成熟度與市場規模遞減** | 遞減 | 【摘要】[vLex](https://international.vlex.com/vid/the-crosspredictability-of-industry-1049447312) |
| Rapach, Strauss & Zhou (2013), *JF* 68(4) | 國家指數／月 | 已開發國家 | **落後的美股報酬能預測多數非美國家**，反向很弱；作者歸因於資訊逐步擴散 | （市場層級） | 【搜尋片段】[Wiley](https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.12041) |
| Monteiro, Silva & Sebastião (2023), *Financial Innovation* 9:40 | 產業指數／**週** | 美、加、法、德、日、中、英；**1973-01 至 2021-05**（不含台韓） | 美國→他國 66 組 Granger 檢定中 49 組在 5% 顯著，反向只有 11 組；**美國科技→日本科技 VAR 係數 0.167（1% 顯著）**；美→日科技樣本外 R² **3.09%**；美→日多空年化 alpha 1.05%（不顯著）；**沒有計入成本** | （指數層級） | 【全文·工具擷取】[PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9842501/) |
| FactSet Insight（業界文章） | 個股、全球供應鏈網路／月 | 2003–2019，全球 >27,000 家公司 | 12 個月客戶動能優於 1 個月，用到第 4 層供應鏈最好；**文中沒有數字**，跨境效果沒有拆開 | 沒有討論 | 【全文·工具擷取】[FactSet](https://insight.factset.com/propagating-momentum-information-through-global-supply-chain-networks) |
| Nakagawa et al. (2026) | 產業 ETF／**日** | 美→日，2010–2025 | 見 §1.3：風險報酬比 2.22（扣成本前），晚一天就衰減 | 大型產業 ETF | 【全文】 |
| Liu et al. (2026) | 個股／**日** | 美→中前 500 大，2016–2021 樣本外 | 見 §1.3：夏普 >1（扣成本前） | 只有大型股 | 【全文·工具擷取】 |

### 2.2 台灣相關（多為碩士論文或指數層級）

- **蘋果 → 台灣蘋果供應鏈**：師大碩士論文用 2014–2018 年蘋果公布的前 200 大供應商名單組成投資組合，以 VAR 分析，結果是「考慮時差後」蘋果股價與台灣供應商組合報酬、外資淨流入都呈正相關。摘要沒有寫落後期數和單向性【搜尋片段】。[NTNU](https://etds.lib.ntnu.edu.tw/thesis/detail/062602b7917107ce8b6e1251f9df5173)
- **SOX → 台灣 IC 類股**：一篇 2005-07 至 2006-06 的 VAR 研究指出，台灣 IC 股價受 SOX 強烈影響，**衝擊在 2 期內反映完畢**；另一篇 2003–2008 日資料研究指出，SOX 對台積電的影響大於加權指數；2001 年的論文指出 SOX 對台灣電子股的影響大於 Nasdaq，**IC 設計股受 SOX 短期衝擊最大，可能因為 β 較高**【搜尋片段】。來源：[NDLTD](https://ndltd.ncl.edu.tw/handle/46908265697267363836)、[張耀升 2008（airiti）](https://www.airitilibrary.com/Publication/Index/18151663-200803-5-1-67-79-a)、[airiti 論文](https://www.airitilibrary.com/Article/Detail/U0023-2208200819151300)
- Richards (2005)：美國科技股報酬是台灣外資流入最重要的解釋變數（見 §1.4）【全文】。

### 2.3 問題二小結：大型股、數日尺度還在嗎？

- **大型股**：多數跨國研究顯示效果在大型股或大國較弱。Shahrur 等人發現最大型供應商不顯著；Wang & Zhang 發現效果隨規模遞減；Pinchuk 發現有一部分來自「大股領先小股」。例外是**日頻、跨時區**的版本（Nakagawa 的大型產業 ETF、Liu 等人的前 500 大），但它們只在下一個交易日有效，而且扣成本前才漂亮。
- **時間尺度**：月頻的跨國客戶／供應鏈效果最穩健，但這個尺度比我們的 5–10 日長。日頻效果集中在第 1 天。**介於 5–10 日之間的個股層級跨國證據很少**，我沒有找到直接研究。
- **時期**：Albuquerque 等人指出報酬幾乎都在金融壓力期；Pinchuk 指出發表後衰退；Wang & Wu 指出 2008–2010 美國影響下降。效果**依時期而變**。
- 【推論】2023–2026 的 AI 行情中，美國 AI／半導體股與台灣供應鏈的連動，從新聞看非常強。這可能讓「美國同業 → 台灣供應商」在大型股中重新變得有效，但沒有研究涵蓋這段期間，必須用自己的資料檢驗。

---

## 3. 問題三：台積電 ADR 溢價（TSM vs 2330）

### 3.1 定義與時序陷阱

- 1 ADR＝5 股 2330（Wang & Wu 2014 表 1）【全文】。溢價定義為 ADR 美元價 ÷（5 × 2330 台幣價 ÷ 美元兌台幣匯率）− 1。
- **時序陷阱**【推論】：08:55 能拿到的是 TSM 美股收盤（台北清晨 04:00／05:00）和 2330 的前一日台股收盤（前一日 13:30）。兩者相差約 15 小時，直接相除得到的「溢價」由兩部分混合而成：
  1. **結構性溢價**：長期存在、緩慢變動；
  2. **非同步部分**：前一日 13:30 之後 TSM 的漲跌，也就是隔夜資訊。
  第 2 部分會在 2330 夜盤期貨與 T 日開盤被定價（§1.1、§1.2），以 T 日均價進場吃不到。若要用溢價做訊號，至少要先把第 2 部分拆掉，例如改用「TSM 的台股收盤同時點價格」（需要盤中資料），或用溢價的移動平均。

### 3.2 溢價水準（描述性）

| 時點 | 溢價 | 來源 | 等級 |
|---|---|---|---|
| 2000 年科技泡沫 | 約 80–90% | Acadian（Owen Lamont） | 【搜尋片段】[Acadian](https://acadian-asset.com/investment-insights/owenomics/tsmc-totally-stupid-market-chaos) |
| 2010–2020 | 約 3%（轉述自 WSJ）；Chen Yaotung 的研究稱 2000–2023 平均約 1.8–3.3% | 搜尋片段（期刊名與期間未核實） | 【搜尋片段】[Asiae 專訪](https://view.asiae.co.kr/en/article/2026042322584246584) |
| 2024-06-14 | 21%（過去五年平均 <8%） | TechNews／彭博 | 【搜尋片段】[TechNews](https://finance.technews.tw/2024/06/17/popular-arbitrage-trade-backfires-as-tsmc-frenzy-grows-in-us/) |
| 2024-10 | 約 20% | Acadian | 【搜尋片段】 |
| 2025-12 | 近 26% | 經濟日報／彭博 | 【全文·工具擷取】[UDN 2026-04-23](https://udn.com/news/story/6811/9459796) |
| 2026-04（月初至報導日） | 約 17%（一年低點），過去一年平均約 22%；法說會當天盤中低到約 10% | 同上 | 【全文·工具擷取】 |
| 2026-05 | 平均 13.7%，連續 5 個月下降；**今年以來 2330 漲 >50%，ADR 漲 <40%**，歸因於台灣散戶買進與本地基金持股上限放寬 | 世界日報／彭博 | 【全文·工具擷取】[世界日報](https://www.worldjournal.com/wj/amp/story/121477/9537506) |

- 成因：台股轉換成 ADR 需要主管機關專案核准，供給受限；TSM 納入 SOX 與多檔 ETF，形成被動需求；外國人買 ADR 比較方便【全文·工具擷取（新聞）】。
- 歷史研究：Li, Teruya & Tsai（*Journal of Accounting, Auditing & Finance*，年份未確認）研究 1994–2000 年 33 家台灣存託憑證，發現 **QFII 持股上限的剩餘額度與 DR 溢價呈反向關係**，也就是外資持股限制越緊溢價越高；另有 DR 供給效果與投資人情緒效果【全文（讀了前 4 頁）】。[NTU scholars PDF](https://scholars.lib.ntu.edu.tw/bitstreams/e93603fa-5533-4391-b9db-e3cbce778738/download)

### 3.3 價格發現與「誰來修正價差」

- **Wang & Wu (2014)**：TSM 美股日間報酬可解釋 2330 隔夜報酬的 92%（2004–06），也就是 **ADR 收盤價是 2330 開盤價的指引**【全文】。
- **Yang, Doong, Wang & Chang (2005)**，日、台、韓、港、星：母國股日間報酬**顯著影響**之後的 ADR 日間報酬，ADR 日間報酬**不顯著影響**之後的母國股日間報酬。這與「ADR 資訊只在開盤被吸收、不延續到日間」一致【摘要】。[IDEAS](https://ideas.repec.org/a/jec/journl/v1y2005i2p119-141.html)
- **Hong & Susmel (2013 工作論文)「Pairs-Trading in the Asian ADR Market: Returns and Convergence」**【全文】
  - 樣本：169 檔亞洲 ADR（**台灣 5 檔**），2000-01 至 2011-12。
  - 規則：溢價超過門檻時放空 ADR、買進母國股（因為亞洲市場有放空限制）。
  - 基準情境（持有上限 90 天、估計期 60 天）：中位數報酬 2.91%（摘要）。內文 k0=1.65、kC=0 時，ROCE 平均 3.47%、中位數 2.50%；**部位存續中位數 3 天**（四分位距 2–4 天）。
  - 關鍵句：「**ADR 端對報酬的貢獻平均約為母國端的 10 倍**，也就是一價法則的收斂是透過 ADR 價格下跌，而不是母國股價上漲。」
  - 整體價差平均 1.37%（中位數 0.72%）。
  - 來源：[PDF](https://www.bauer.uh.edu/rsusmel/Academic/adrarb_1.pdf)
- **Hong & Susmel (2003 版)**：64 檔亞洲 ADR（含台灣），1991–2000；3 個月持有期中 82%（1,073／1,315）的部位收斂；年化報酬依衡量方式為 8.5%（3 個月）到 33.8%（12 個月）。**沒有扣成本**【全文】。[PDF](https://www.bauer.uh.edu/rsusmel/Academic/ptadr.pdf)
- **Gagnon & Karolyi (2010), *JFE* 97(1)**：35 國 506 檔跨國掛牌股，平均價差只有 4.9bp，但範圍從 −40.4% 到 +127.4%，與持有成本（特別是特有風險）有關【全文（經 Hong & Susmel 二手引用）】。[IDEAS](https://ideas.repec.org/a/eee/jfinec/v97y2010i1p53-80.html)
- **Owen Lamont／Acadian (2024)**：把 TSMC ADR 溢價視為美股泡沫指標；在兩次兩地看法分歧的事件中，事後證明美股是錯的一方【搜尋片段】。
- **2026 年的反例**：溢價從 26% 縮到 13.7% 的過程主要靠 2330 上漲（§3.2 世界日報）【全文·工具擷取（新聞）】。

### 3.4 問題三小結

1. **沒有找到**「TSM 溢價 → 2330 後續 1–10 日報酬」的直接實證（學術論文或碩士論文都沒有）。
2. 溢價中的**非同步部分**在開盤（甚至夜盤期貨）就被定價，以 T 日均價進場吃不到。
3. **結構性部分**的收斂：2000–2011 年亞洲 ADR 主要由 ADR 端修正（約 10 倍）；2026 年 TSM 則由台股端追上。方向依時期而變，而且只能做多的我們只吃得到「2330 上漲」這一端。
4. 150 檔中有美國掛牌 ADR 的只有約 4–5 檔：2330、2303、3711（日月光投控，ASX）、2412（中華電，CHT），以及 2409（友達）。友達在整理網站上顯示為 AUOTY，是否仍在 NYSE【未驗證】，來源：[topforeignstocks](https://topforeignstocks.com/foreign-adrs-list/the-full-list-of-taiwan-adrs/)。每檔 ADR 的換股比例也要個別確認【未驗證】。**這不構成截面因子**，最多只是 2330 的單檔調整項。

---

## 4. 效果量彙總

| 訊號 | 目標報酬 | 市場／層級 | 期間 | 效果量 | 扣成本？ | 規模 | 等級 |
|---|---|---|---|---|---|---|---|
| 前一晚美股指數報酬（β21） | 台股個股收盤到收盤 t+1（控制同日加權） | 台灣 5 檔 ADR 母股 | 2004–06 | TSM 0.41（t=5.08）、UMC 0.27、ASX 0.38、SPIL 0.24；危機期 TSM 0.09 | 不適用（解釋性） | 大型 | 【全文】 |
| ADR 美股日間報酬 | 台股隔夜報酬（WPC） | 同上 | 2004–06／2008–10 | TSM 92.04% → 44.68%；平均 85.38% → 35.29% | 不適用 | 大型 | 【全文】 |
| 美國產業當日收盤到收盤 | 日本產業 ETF 隔日開盤到收盤 | 日本 TOPIX-17 | 2010–2025 | 年化 23.79%、風險報酬比 2.22、FF3 alpha 22.17%（t=6.69） | **否** | 產業 ETF | 【全文】 |
| 同上（複製） | 同上 | 同上 | 2021–25 | 風險報酬比 2.47；晚一天 0.60；1bp → 1.20；2bp → 0.27 | 有做敏感度 | 同上 | 【全文·工具擷取（部落格）】 |
| 美股個股前一日收盤到收盤 | 中國個股開盤到收盤 | 美→中前 500 大 | 2016–21 樣本外 | 夏普 >1，部分接近 2 | **否** | 大型 | 【全文·工具擷取】 |
| 前月客戶產業報酬 | 供應商產業下月 | 22 國 | 1995–2007 | 年化異常報酬最高約 15% | 否 | **最大型不顯著** | 【摘要】 |
| 客戶國報酬 × 貿易信用 | 個股下月 | 43 國 | 1993–2009 | 約 14%/年 | 未讀到 | 未讀到；集中在金融壓力期 | 【全文·引言】 |
| 落後進口國產業報酬 | 產業下月 | 52 國 | 未讀到 | 0.539%/月（市值加權） | 未讀到 | 隨國家規模遞減 | 【摘要】 |
| 客戶動能（美國） | 個股下月 | 美國 | 複製 | 122bp／106bp 每月；發表後不顯著 | 否 | 部分來自大小型股落差 | 【摘要】 |
| 美國科技指數週報酬 | 日本科技週報酬 | 7 國 | 1973–2021 | 係數 0.167；樣本外 R² 3.09%；多空 alpha 1.05%/年（不顯著） | 否 | 指數 | 【全文·工具擷取】 |
| 美股隔夜報酬 | 台灣外資每日淨流入 | 台灣（市場） | 1999–2002 | t>15；流量反應累積約 10–15 天；價格衝擊約 80% 在 2 天內完成 | 不適用 | 市場 | 【全文】 |
| 亞洲 ADR 溢價（放空 ADR、買母國股） | 配對收斂 | 169 檔亞洲 ADR | 2000–2011 | 中位數 2.91%；存續中位數 3 天；ADR 端貢獻約為母國端 10 倍 | 未讀到 | 80% 以上為中大型 | 【全文】 |

---

## 5. 對我們設定的含義（截面排名、T 日均價、持有 5–10 日、只做多、大型股）

### 5.1 先釐清：「大盤指標在截面裡沒資訊」這個前提只對了一半

- 對。R_US 本身對 150 檔都相同，排名時會被消掉。
- 但 **β_i × R_US 不是常數**：它等於「美股漲的夜晚偏好高 β 股、美股跌的夜晚偏好低 β 股」。這有截面變異，可是本質上是**每天正負號翻轉的 β 押注**。【推論】它有兩個問題：
  1. 換手率極高，與持有 5–10 日的設定衝突；
  2. 它押的正是**開盤跳空**那一段，均價成交吃不到。依台韓的過度反應證據，甚至可能在高點買進。
- 所以「個股化」本身不夠，還要問**開盤之後還剩下什麼**。

### 5.2 目標報酬要對齊成交方式

- 因子評估的目標應為 **r_i(VWAP_T → VWAP_{T+h})** 或 r_i(VWAP_T → Close_{T+h})，h = 5、10。不要用 Close_{T−1} → Close_{T+h}，那會把吃不到的開盤跳空算進 IC，高估效果【推論】。
- 建議把 IC 拆成兩段：(a) VWAP_T → Close_T（當日剩餘）；(b) Close_T → T+h（後續數日）。日本的證據暗示 (a) 可能有正貢獻，(b) 很小；台韓的證據暗示 (a)、(b) 都可能為負。

### 5.3 如果要做成一個因子，最有機會的寫法（依我判斷的優先順序）

> 以下都是【推論】的設計，文獻只提供間接支持。符號說明：i 是個股，T 是決策日（08:55 下單），US 夜 T−1 指台北時間 T 日清晨收盤的那個美股交易日。

**共同前置：個股的「美國同業載荷」β̂_i**
- 為每檔股票指定美國同業籃子 P(i)，例如半導體對 SOX 成分股或 NVDA／AMD／AVGO／MU，蘋果供應鏈對 AAPL，伺服器對 SMCI／DELL 等。籃子報酬先減去美國大盤（SPX 或 NDX），取得**產業特有**的部分，避免回到大盤 β 押注。
- 用滾動 120–250 日，把台股個股的**隔夜報酬**（Open_T / Close_{T−1} − 1，因為美股資訊在這段落地）對 P(i) 的超額報酬做回歸，得到 β̂_i。Wang & Wu 的 β21 證明這種載荷因股而異【全文】。

**F3（首選）「同業隱含落後缺口」：跨國客戶／同業動能的短週期版**
- 公式：CU_i,T = β̂_i × Σ_{k=2..K} R̃_P(i), 夜T−k − Σ_{k=2..K} r̃_i, 日T−k+1，K 取 5–20。也就是過去 K 天美國同業（扣大盤後）暗示的台股應有漲幅，減去台股實際（扣台股大盤後）的漲幅。
- **刻意跳過最近一夜（k=1）**，因為它會在 T 日開盤被定價。
- 依據：月頻的 Cohen-Frazzini、Albuquerque、Shahrur、Wang-Zhang 都是「客戶漲了、供應商還沒跟上 → 之後補漲」；Richards 顯示外資對美國科技股報酬的流量反應累積約 10 天【全文】。
- 優點：與 5–10 日持有對齊；訊號是累積量，換手較低；只做多時取 CU 最高的一端即可。
- 風險：大型股效果文獻上偏弱；發表後衰退；可能與台股自身的短期反轉因子高度重疊，必須控制。

**F2（次選，需確認資料取得）「開盤前反應缺口」**
- 先算 08:55 試撮價隱含的跳空：gap̃_i = P_試撮,i,T / Close_{T−1} − 1。再算 U_i = β̂_i × R̃_P(i), 夜T−1 − gap̃_i。U 為正代表市場還沒反映美國同業訊號，為負代表反應過頭。
- 依據：日本與中國的開盤後延續（支持 U>0 做多）；台韓的開盤過度反應（支持避開 U<0）。
- 風險：試撮價在 08:55 到 09:00 之間仍會變（有暫緩開盤機制）；競賽平台能否在 08:55 前取得試撮資料**未知，需確認**；效果多半集中在 T 日當天，對 5–10 日持有的貢獻有限。比較適合當**進場濾網**，例如「不要在預期過度反應的股票上用均價追高」，而不是主要的排名因子。

**F4（機制延伸）外資流量通道**
- 公式：FO_i × Σ_{k=1..K} R_Nasdaq／SOX, 夜T−k（K≈5–10），FO_i 為外資持股比。
- 依據：Richards 指出美國科技股報酬帶動外資流入台灣、流量反應累積約 10 天【全文】。個股層級沒有研究，純屬假設，需要檢驗。

**F5（僅 2330，不列入截面）ADR 結構性溢價偏離**
- 公式：z = (溢價_平滑 − 60 日均值) / 60 日標準差，平滑溢價需先去除非同步部分（§3.1）。
- 預期很弱（2000–2011 年由 ADR 端修正約 10 倍），只建議當 2330 的權重微調。

**F1（只當負向對照）原始的 β_i × R_US, 夜T−1**
- 預期 IC ≈ 0 或為負。拿它當基準，證明「為什麼不能直接用」。

### 5.4 驗證時要守的規矩（避免自己騙自己）

- **時間戳**：美股 T−1 夜的資料是台北時間 T 日 04:00／05:00 才確定，夏令與冬令時間的切換、美股或台股單邊休市都要對齊。Richards 的做法可參考：單邊休市就合併期間【全文】。
- **控制變數**：台股自身短期反轉（1 日、5 日）、市場 β、規模、產業。用 Fama-MacBeth 看**增量** IC。
- **安慰劑**：把同業對應打亂、把訊號晚一天用。SmartScope 的做法顯示真訊號應該在晚一天時明顯衰減。
- **分組**：電子與非電子、上市前 100 與上櫃前 50、美股大漲大跌夜與平常夜、2023 年後的 AI 期間與之前。
- **成本**：只做多、持有 5–10 日時，一來一回的成本【未驗證：約 0.585%，即手續費 0.1425%×2 加證交稅 0.3%，以競賽規則為準】分攤到每天約 6–12bp，前五分位的超額報酬要先跨過這條線。

---

## 6. 缺口與未驗證事項

1. **最大的缺口**：沒有找到「台灣個股層級、以開盤後（或 T 日均價後）報酬為目標」的美股隔夜資訊截面研究。§5 的設計都靠其他市場或其他頻率的證據外推。
2. **沒有找到 TSM 溢價預測 2330 後續報酬的研究。** Chen Yaotung 的 TSMC ADR 溢價論文，期刊（是否為 *Applied Economics Letters*）、樣本期間（2000–2023）與「平均溢價 1.8–3.3%」都只來自搜尋片段，未核實。
3. Hong & Susmel (2013) 沒有拆出台灣 5 檔的個別結果，我也沒讀到交易成本的處理。
4. Richards 的樣本為 1999–2002，當時沒有期貨夜盤、沒有盤前試撮揭露（2015 起），台股結構已大幅改變；JFQA 正式版數字可能與 RBA 工作論文版不同。
5. Nakagawa 等人是學會研究會資料（非期刊同儕審查）；成本敏感度只來自部落格複製。Liu 等人是 arXiv 預印本，選股有前視偏誤。
6. Zhao (2026) 的韓國槓桿 ETF 論文、Wang (2025 JFQA) 的同業隔夜／日內拆解、韓國 SOX 研究、Chang 等人 (2011)、Tsai 等人 (2012)、Ho 等人 (2023)：只讀到摘要或片段，沒有效果量與樣本細節。
7. Cohen & Frazzini (2008) 原文的月 alpha 本次沒查到，表中只放 Pinchuk 的複製數字。
8. Monteiro 等人與 Liu 等人的數字經工具擷取，沒有逐字核對。
9. 友達的 ADR 是否仍在 NYSE、各 ADR 的換股比例：未驗證。
10. 台股交易成本與競賽是否計成本、競賽平台能否取得盤前試撮資料與美股資料：未驗證，需看競賽規則。
11. 2023–2026 年 AI 行情期間，美國 AI／半導體股對台灣供應鏈的領先落後：沒有學術研究涵蓋，只有新聞。

---

## 7. 來源清單

**台灣 ADR／價格發現／溢價**
- Wang, M.-C. & Wu, Y.-C. (2014). Where Does Price Discovery Occur? An Empirical Study of Taiwan's ADRs and Their Underlying Foreign Stocks. *IJFR* 5(3). https://sciedupress.com/journal/index.php/ijfr/article/view/4942 ；PDF https://sciedupress.com/journal/index.php/ijfr/article/download/4942/2896 【全文】
- Yang, Doong, Wang & Chang (2005). Return and Volatility Intra-Day Transmission of Dually-Traded Stocks. *Journal of Economics and Management* 1(2). https://ideas.repec.org/a/jec/journl/v1y2005i2p119-141.html 【摘要】
- Li, S.-H., Teruya, J. & Tsai, B.-H. Foreign Ownership Restrictions, Depositary Receipt Supply, and Investor Sentiment on Taiwanese Depositary Receipt Premiums. *JAAF*. https://scholars.lib.ntu.edu.tw/bitstreams/e93603fa-5533-4391-b9db-e3cbce778738/download 【全文（前 4 頁）】
- Hong, G. & Susmel, R. (2013 WP). Pairs-Trading in the Asian ADR Market: Returns and Convergence. https://www.bauer.uh.edu/rsusmel/Academic/adrarb_1.pdf 【全文】
- Hong, G. & Susmel, R. (2003 WP). Pairs-Trading in the Asian ADR Market. https://www.bauer.uh.edu/rsusmel/Academic/ptadr.pdf 【全文】
- Gagnon, L. & Karolyi, G. A. (2010). Multi-market trading and arbitrage. *JFE* 97(1). https://ideas.repec.org/a/eee/jfinec/v97y2010i1p53-80.html 【搜尋片段＋二手引用】
- Hoang, L. T. & Vo, D. H. (2026). Multi-market trading and overnight price discovery: Evidence from ADRs. *Australian Journal of Management* 51(1). https://www.metatoc.com/papers/131268-multi-market-trading-and-overnight-price-discovery-evidence-from-american-depository-receipts 【摘要】
- Leung, T. & Kang, J. (2016). Asynchronous ADRs: Overnight vs Intraday Returns and Trading Strategies. arXiv:1611.03110. https://arxiv.org/abs/1611.03110 【摘要】（本報告未使用其結論）
- Lamont, O. (2024). TSMC: Totally Stupid Market Chaos. Acadian. https://acadian-asset.com/investment-insights/owenomics/tsmc-totally-stupid-market-chaos 【搜尋片段】
- 經濟日報（2026-04-23）台積電 ADR 溢價降至一年來谷底。https://udn.com/news/story/6811/9459796 【全文·工具擷取】
- 世界日報（2026-05-31）為何台積電 ADR 溢價連 5 個月縮減。https://www.worldjournal.com/wj/amp/story/121477/9537506 【全文·工具擷取】
- TechNews（2024-06-17）台積電 ADR 溢價創 2009 年來新高。https://finance.technews.tw/2024/06/17/popular-arbitrage-trade-backfires-as-tsmc-frenzy-grows-in-us/ 【搜尋片段】
- Asiae 專訪 Chen Yaotung（2026-04）。https://view.asiae.co.kr/en/article/2026042322584246584 【搜尋片段】
- Taiwan ADR 清單（topforeignstocks，2026-05）。https://topforeignstocks.com/foreign-adrs-list/the-full-list-of-taiwan-adrs/ 【搜尋片段】

**美→亞隔夜傳導、開盤反應**
- Lin, Engle & Ito (1994). Do Bulls and Bears Move Across Borders? *RFS* 7(3). https://www.nber.org/papers/w3911 【搜尋片段】
- Becker, Finnerty & Gupta (1990). The Intertemporal Relation between the U.S. and Japanese Stock Markets. *JF* 45(4). https://ideas.repec.org/a/bla/jfinan/v45y1990i4p1297-1306.html 【搜尋片段】
- Chang, Cheng, Huang & Huang (2011). Lead-lag relationship, volatility asymmetry, and overreaction phenomenon. *Managerial Finance* 37(1). https://emerald.com/insight/content/doi/10.1108/03074351111092148/full/html 【摘要】
- Lee et al. (2009). *Review of Pacific Basin Financial Markets and Policies* 12(3). https://ideas.repec.org/a/wsi/rpbfmp/v12y2009i03ns021909150900168x.html 【搜尋片段】
- Chen, C.-N. (2013). The predictability of opening returns for the returns of the trading day: Evidence from Taiwan futures market. *IREF* 25. https://ideas.repec.org/a/eee/reveco/v25y2013icp272-281.html 【摘要】（台指期開盤前 10 分鐘報酬可預測當日，作者稱扣成本後仍獲利；本報告未直接使用）
- Tsai, Lih & Ko (2012). The overnight effect on the Taiwan stock market. *Physica A* 391(24). https://ideas.repec.org/a/eee/phsmap/v391y2012i24p6497-6505.html 【搜尋片段】
- Ho, Hsiao, Lo & Yang (2023). Momentum investing and a tale of intraday and overnight returns: Evidence from Taiwan. *PBFJ* 82. https://ideas.repec.org/a/eee/pacfin/v82y2023ics0927538x23002226.html 【摘要】
- 변영태・김수경・박종해 (2019). 필라델피아 반도체지수의 국내 반도체시장에 대한 수익률 및 변동성 전이효과. 무역통상학회지 19(5). https://scholarworks.gnu.ac.kr/handle/sw.gnu/9682?mode=full 【摘要】
- Zhao, Y. (2026). Preying on Leveraged ETFs. arXiv:2608.03703. https://arxiv.org/abs/2608.03703 【摘要】
- Wang, H. (2025, forthcoming). Decoding Momentum Spillover Effects. *JFQA*. https://jfqa.org/?p=10140 【搜尋片段】
- Akbas, Boehmer, Jiang & Koch (2022). Overnight returns, daytime reversals, and future stock returns. *JFE* 145(3). https://ink.library.smu.edu.sg/lkcsb_research/7712 【搜尋片段】（背景，未直接使用）
- Half-day trading and spillovers. https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7887722/ 【搜尋片段】
- Nakagawa, Takemoto, Kubo & Kato (2026). 部分空間正則化付き主成分分析を用いた日米業種リードラグ投資戦略. JSAI SIG-FIN-036, 76–83. https://www.jstage.jst.go.jp/article/jsaisigtwo/2026/FIN-036/2026_76/_article/-char/ja/ 【全文】
- SmartScope 複製文章。https://invest.smartscope.blog/articles/japan-us-sector-lead-lag-pca-strategy/ 【全文·工具擷取（部落格）】
- Liu, Grith, Dong & Cucuringu (2026). A Bipartite Graph Approach to U.S.-China Cross-Market Return Forecasting. arXiv:2603.10559. https://arxiv.org/abs/2603.10559 【全文·工具擷取】
- Richards, A. (2005). Big Fish in Small Ponds. *JFQA* 40(1)；RBA RDP 2004-05. https://rba.gov.au/publications/rdp/2004/pdf/rdp2004-05.pdf 【全文】
- TAIFEX 夜盤交易時段與商品。https://www.taifex.com.tw/enl/eng4/aHIntroduction 【全文·工具擷取】
- 盤前試撮與暫緩開盤（新聞整理）。https://money.udn.com/money/story/5607/9704289 ；https://smart.businessweekly.com.tw/Magazine/detail.aspx?id=7004615 【搜尋片段】

**跨國經濟連結／產業領先落後**
- Cohen, L. & Frazzini, A. (2008). Economic Links and Predictable Returns. *JF* 63(4). https://www.aqr.com/Insights/Research/Journal-Article/Economic-Links-and-Predictable-Returns 【摘要】
- Pinchuk, M. (2023). Customer Momentum. arXiv:2301.11394. https://arxiv.org/abs/2301.11394 【摘要】
- Shahrur, Becker & Rosenfeld (2010). Return Predictability along the Supply Chain: The International Evidence. *FAJ* 66(3). https://ideas.repec.org/a/taf/ufajxx/v66y2010i3p60-77.html 【摘要】
- Albuquerque, Ramadorai & Watugala (2015). Trade credit and cross-country predictable firm returns. *JFE* 115(3)；OFR WP 2014-04. https://www.financialresearch.gov/staff-discussion-papers/files/OFRsdp2014-04_AlbuquerqueRamadoraiWatugala_TradeCreditandCross-countryPredictableFirmReturns.pdf 【全文·引言】
- Wang, X. & Zhang, H. (2023). The cross-predictability of industry returns in international financial markets. *IRF* 23(4). https://international.vlex.com/vid/the-crosspredictability-of-industry-1049447312 【摘要】
- Rapach, Strauss & Zhou (2013). International Stock Return Predictability: What Is the Role of the United States? *JF* 68(4). https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.12041 【搜尋片段】
- Monteiro, Silva & Sebastião (2023). Industry return lead-lag relationships between the US and other major countries. *Financial Innovation* 9:40. https://pmc.ncbi.nlm.nih.gov/articles/PMC9842501/ 【全文·工具擷取】
- FactSet Insight. Propagating Momentum Information Through Global Supply Chain Networks. https://insight.factset.com/propagating-momentum-information-through-global-supply-chain-networks 【全文·工具擷取】
- 師大碩士論文（蘋果與台灣供應鏈）。https://etds.lib.ntnu.edu.tw/thesis/detail/062602b7917107ce8b6e1251f9df5173 【搜尋片段】
- SOX 與台灣 IC 產業相關論文：https://ndltd.ncl.edu.tw/handle/46908265697267363836 ；https://www.airitilibrary.com/Publication/Index/18151663-200803-5-1-67-79-a ；https://www.airitilibrary.com/Article/Detail/U0023-2208200819151300 【搜尋片段】
