<!-- 原始研究報告，勿改內文；修正請另記於 交接文件.md -->
> **主題**：投資理論中「詞典法（dictionary-based）」如何把文字變成可交易的數字，以及「新聞量／關注度（attention）」如何變成因子；並檢驗其在「台股大型股、只能做多、持有 5–10 日、T 日 08:55 前下單、以 T 日均價成交、僅用 T-1 盤後以前資訊」情境下是否站得住。
> **產出**：2026-10-10，Claude 子 agent 網路調查，未經人工逐條查證。
> **方法**：用 WebSearch 找論文與摘要、用 WebFetch／curl 下載 PDF 並以 pdftotext 抽全文，對照原文逐項取數。每個來源標註閱讀深度：
> - 【全文】= 取得完整 PDF 文字，並讀了方法、主要結果表與討論章節（沒有逐頁讀完每個穩健性檢驗）。
> - 【摘要】= 只讀到期刊／資料庫頁面的摘要或搜尋結果的二手整理，**其內文細節未驗證**。
> - 【未驗證】= 只來自搜尋工具的轉述、部落格或論文索引頁，未見原文。
> - 本報告「論文實證」與「我的推論」分開標示；推論一律以「【推論】」開頭。
> - 搜尋關鍵字：Loughran McDonald 2011；Tetlock 2007 / 2008 / 2011；Fang Peress 2009；Garcia 2013；Barber Odean 2008；Da Engelberg Gao 2011；Chan 2003；Heston Sinha；Ke Kelly Xiu；Jiang Lee Martin Zhou；McLean Pontiff；Boudoukh et al.；NTUSD / ANTUSD；姜富偉／姚加權／Du et al. 中文金融情緒詞典；台股 新聞情緒 詞典；CKIP / jieba 斷詞。
> - 版本提醒：Garcia (2013) 我讀的是作者網站 2012-12-04 工作稿，非期刊定稿；Da et al. (2011) 讀的是 2010-12 工作稿；Heston & Sinha 讀的是 Fed FEDS 2016-048 工作稿；Hillert & Ungeheuer 為 2016-03 工作稿。數字可能與定稿不同。

---

## 0. 先給結論（一頁版）

1. **詞典法的本質**：數「財經負面詞佔全文的比例」（bag of words，詞袋），再除以字數或做 tf-idf 加權，得到一個每篇文件一個的純量。Tetlock (2007) 用哈佛 IV-4 詞典做市場層級（Dow Jones 指數）；Loughran & McDonald (2011) 證明哈佛詞典在 10-K 裡 73.8% 的「負面詞次數」不是財經意義上的負面，並自建財經詞典。
2. **對齊到股票-日的標準做法**（論文怎麼做）：把同一公司同一交易日的所有新聞合併成一篇「合成文章」→ 算負面詞比例 → 用「前一年的平均與標準差」標準化成 z 分數（Tetlock et al. 2008）→ 取前一年分布的上／下四分位當正／負面 → 隔日持有一天。**這是對自身歷史的 surprise，加上絕對門檻，不是當日截面排名**；但 Ke-Kelly-Xiu (2019) 對 LM 分數是用「每天截面前 50／後 50」。
3. **效果極短、集中在小型股、且很小**：
   - Tetlock et al. (2008)：S&P 500 成分股，負面詞每增 1 個標準差，次日異常報酬低 **3.20 bp**；多空策略 1980–2004 年 Fama-French alpha 約 **10.3 bp／天**（t=4.55），但每趟來回成本 **約 8–9 bp 就歸零**。
   - Ke-Kelly-Xiu (2019)：以 LM 詞典打分的每日多空，等權 **12 bp／天**、價值加權 **5 bp／天**；LM 訊號 **2 天內完全反映**。（另，他們用自家 SESTM 訊號做大小分組：市值高於 NYSE 中位數的股票反應 11 bp、**一天內完成**，小型股 52 bp、需 3 天；此為 SESTM 而非 LM 的數字。）
   - Loughran & McDonald (2011) 自己的年度多空：**alpha 為正但不顯著**，作者結論「不足以支持主動交易」。
4. **新聞量／關注度**：Fang & Peress (2009)——**沒有新聞的股票報酬較高**（月差 0.39%），但「**在最大市值組完全沒有效果**」；Da-Engelberg-Gao (2011)——Google 搜尋量異常上升預測**未來 2 週**正報酬、之後一年反轉，且「只存在於 Russell 3000 較小的那一半」；Barber & Odean (2008)——**散戶**買進受關注的股票（包含大型股），法人不會，且這種買進「不帶來超額報酬」。三者都**不是**「大型股、做多、5–10 日」可直接使用的訊號。
5. **中文**：現成的繁體中文財經詞典很少，且品質證據薄弱。有台大會計所碩論（2013，把 LM 翻譯＋人工共識）、政大碩論（2021，人工建 MD&A 詞典）；通用詞典 NTUSD／ANTUSD 非財經專用；大陸有姚加權等 (2021) 與 Du et al. (2022, Review of Finance) 的簡體財經詞典，Du et al. 的結論是「直接翻譯 LM 的詞典，表現被他們的 Word2vec 詞典超越並涵蓋」，即**詞典法高度依賴語言與領域**。找不到「用詞典法對台股個股做 5–10 日選股」的同儕審查文獻。
6. **不能直接搬**：所有英文研究的報酬預測期間是「新聞發布後下一個交易日」，而且多半以開盤或收盤成交；我們是「T-1 盤後資訊 → T 日均價成交 → 持有 5–10 日」，等於**錯過了論文中最強的第 0–1 天**，剩下的多是 LM 訊號已被價格吸收（≥2 天）的部分。見第 6 節。

---

## 1. 詞典法的標準做法與分數公式

### 1.1 Tetlock (2007)：哈佛詞典 + 主成分，市場層級【全文】

**論文實證**（Tetlock 2007, JF 62:1139–1168，取自 Columbia 作者頁 PDF）：

- 文本：華爾街日報專欄「Abreast of the Market」，1984–1999 共 16 年。這個專欄是收盤後立即撰寫、像「前一天市場的驗屍報告」，次日見報。
- 詞典：General Inquirer 的 Harvard IV-4 心理社會詞典，**77 個預設類別**，逐日計算每個類別的詞數。為避免星期幾的文體差異，把所有類別對「星期幾」重新置中。
- 合成：對 77 類做**主成分分析**，取第一主成分，命名為「悲觀因子（pessimism factor）」。第一因子約等於 4 個類別的線性組合：Negative、Weak、Fail、Fall；對 Positive 為負權重但較弱。Negative 與 Weak 各自能解釋因子 57% 以上的變異。
- **避免前視偏誤（look-ahead）**：因子載荷用 t−1 年的資料估計，再套用到 t 年。各年載荷估出的因子平均兩兩相關 0.96，最小 0.80。
- 檢驗：5 期落後的 VAR（Dow 報酬、悲觀因子、NYSE 去趨勢成交量）。
- 結果：悲觀因子每增 1 個標準差 → **次日 Dow Jones 報酬 −8.1 bp**（t = 3.94；Dow 的無條件日均報酬為 5.4 bp）；落後 2–5 天的反轉合計 +6.8 bp，5 期係數總和 −1.3 bp 不顯著 → **一週內幾乎完全反轉**。
- 單用 Negative 與 Weak 類別：分別預測 Dow 次日 −4.4 與 −6.0 bp，之後的反轉（+9.5 與 +10.7 bp）甚至比下跌大。
- 排除「專欄含新資訊」的檢驗：把報酬窗口改為次日 10:00 起，係數至多縮小 25%，結論不變。
- 小型股：對 Fama-French SMB 因子，三種悲觀指標都能預測**未來一週**的負報酬，合計約 5 bp、p<0.02，「對小型股的影響更持久、更大」。
- 成交量：悲觀的絕對值（極端高或低）預測次日高成交量。

【推論】這是**指數層級**、且用的是「市場評論」而非「公司新聞」，不能直接當個股選股訊號。

### 1.2 Loughran & McDonald (2011)：為什麼通用詞典在財經失效【全文】

**論文實證**（JF 66(1):35–65，取自 UTS 代管 PDF）：

- 樣本：1994–2008 年 EDGAR 10-K／10-K405，最終 **50,115 個 firm-year、8,341 家公司**（Table I：自 121,217 份起，經 CRSP 比對、普通股、有市值、申報前一日股價 ≥ $3、字數 > 2,000 等過濾）。
- **哈佛詞典的錯誤**：Harvard IV-4 負面詞 2,005 個字根（加變化形 4,187 個），在 10-K 中「**73.8% 的負面詞次數**來自在財經語境通常不負面的詞」，如 tax、cost(s)、capital、board、liability、foreign、vice。前 7 個詞（tax, costs, loss, capital, cost, expense, expenses）就佔全部「負面」次數超過四分之一。另有 mine、cancer、crude、tire 這類會**代理產業**，可能造成型 I 錯誤。
- **財經詞典的建法**：把 1994–2008 年所有 10-K 的詞頻表做出來，**逐一人工檢視出現在 ≥ 5% 文件中的詞**（含變化形）；變化形用明確列出而非詞幹還原（stemming），因為如 odd→odds 意義會變。刻意做成「很完整」的詞表而不是「從報酬回歸挑最有效的詞」，理由是後者有內生性：管理層知道了會刻意避開那些詞。
- **六類詞表與字數**（2011 年版）：Fin-Neg 負面 **2,337** 字（其中 1,121 與哈佛重疊）；Fin-Pos 正面 **353**；Fin-Unc 不確定 **285**；Fin-Lit 訴訟 **731**；MW-Strong 強情態 **19**；MW-Weak 弱情態 **27**。
- **「受限／限制（constraining）」不在 2011 年六類內**：它是 Bodnaruk, Loughran & McDonald (2015, JFQA 50(4):623–646)【摘要】後來加入；目前 LM Master Dictionary 官方頁面列出**七類情緒標籤**（negative、positive、uncertainty、litigious、strong modal、weak modal、constraining），最新更新為 2026 年 3 月、涵蓋 1993–2025 年【全文：sraf.nd.edu 頁面；該頁未列各類字數】。另有獨立的 complexity 欄位（不屬情緒類）。
- 否定處理：**只對正面詞處理否定**——正面詞前 3 個詞內出現 no、not、none、neither、never、nobody 之一就視為被否定；負面詞不處理（理由：「管理層幾乎不會用否定一個負面詞來表達正面訊息」，如 "not downgraded"）。

**分數公式**（LM 2011 式 (1)，tf-idf 加權、含文件長度調整）：

```
w(i,j) = [ (1 + log(tf_ij)) / (1 + log(a_j)) ] × log( N / df_i )     若 tf_ij ≥ 1
w(i,j) = 0                                                         否則
```
- N = 樣本文件總數；df_i = 含第 i 個詞的文件數；tf_ij = 詞 i 在文件 j 的次數；a_j = 文件 j 的平均字數。
- 簡單版：負面詞比例 = 負面詞數 ÷ 全文字數（"proportional weights"）。
- 動機：Zipf 定律——"loss" 出現 179 萬次、"aggravates" 只有 10 次，不應差 17.9 萬倍；"loss" 出現於 >90% 的文件，idf 項把它的權重再砍 90% 以上，而 "aggravates" 權重被放大約 8 倍。

**對齊與檢驗**：以 10-K 申報日起 **[0,3]（4 個交易日）買入持有超額報酬**（減 CRSP 價值加權市場報酬）為應變數，Fama-MacBeth 迴歸（60 個季度，Newey-West 一期落後），控制 log(size)、log(B/M)、log(turnover)、申報前 FF alpha、法人持股、NASDAQ 虛擬變數、Fama-French 48 產業。
- 比例加權：Harvard 負面詞 **不顯著**（t = −1.35）；Fin-Neg 顯著為負（t = −2.64）。
- tf-idf 加權：兩者都顯著且影響幾乎相同（t = −3.16 與 −3.11）。→ **加權後，哈佛詞典的缺點被大幅緩解，Fin-Neg 並不明顯勝出**。
- 平均調整 R² 僅約 **2.6%**，作者自承 "Textual analysis is not the ultimate key to the returns cipher."
- **多空交易策略**：自 1997 年起，每年 6 月依前一年 10-K 的 Fin-Neg 或 H4N-Inf 比例分五組，做多低負面、做空高負面，持有 12 個月，對 Fama-French 四因子迴歸：**alpha 皆為正但皆不顯著** → "not enough to warrant active trading"。
- **標準化／差分是否有用**：作者在 Internet Appendix 用「相對歷史基準的差分」重做，**結論相同，差分並未改善雜訊問題**（原文提到 Tetlock et al. 2008、Feldman et al. 2008 類似做法）。
- **新聞樣本（初步證據）**：審稿人用 Dow Jones 檔案 1979–2007 所有美國公司新聞，新聞當天（day 0）報酬與負面詞比例的相關係數：H4N-Inf **−0.039**、Fin-Neg **−0.044**；day 1 與 days [2,10] 降到約 **−0.008 至 −0.009**。→ 單篇新聞的詞典分數與後續報酬的相關極低。
- 其他：SEO 折價與 tone 相關 0.042（Harvard）／0.064（Fin-Neg）。

### 1.3 其他常見的分數公式（論文怎麼寫）

| 公式 | 出處 | 說明 |
|---|---|---|
| `Neg = 負面詞數 / 總詞數`；`neg = (Neg − μ_Neg) / σ_Neg`，μ、σ 取**前一個日曆年** | Tetlock, Saar-Tsechansky & Macskassy (2008) 式 (1)(2)【全文】 | 標準化是為了應付 Neg 非平穩（媒體改版改文風）。 |
| `(P − N)/(P + N)`、`log((1+P)/(1+N))` | 同上，在「未報告的檢驗」中結果與 Neg 相近；**單用正面詞結果弱很多** | 作者說這與 Tetlock (2007) 結論一致。 |
| `P_t = B_t − G_t`（負面詞比例減正面詞比例，皆除以總字數），再標準化成均值 0、標準差 1 | Garcia (2013) 工作稿【全文】 | 詞典用 Bill McDonald 的 LM 詞表。 |
| `(POS−NEG)/(POS+NEG)`，並「減去前 400 天的平均訊號」 | Feldman, Govindaraj, Livnat & Segal (2008 工作稿)，針對 MD&A【部分全文：只讀了方法與結果敘述】 | 這是「對自身歷史的 surprise」的另一種做法。 |
| LM 分數 = tf-idf 加權的正面詞 − tf-idf 加權的負面詞；同公司同日的多篇文章取平均 | Ke, Kelly & Xiu (2019) §3.7【全文】 | 用來與 SESTM、RavenPack 比較。 |
| ASVI = log(SVI_t) − log(Med(SVI_{t−1..t−8}))（搜尋量對前 8 週中位數的異常） | Da et al. (2011)【全文工作稿】 | 這是「關注度」的 surprise 公式。 |

### 1.4 分數如何對齊到「股票-日」

**論文實證**（各論文處理方式不一）：

- **Tetlock et al. (2008)**【全文】：S&P 500 成分股 1980–2004；文本來自 Factiva 的 Dow Jones News Service（DJNS，盤中即時）與 WSJ（約 35 萬篇、逾 1 億字）。
  - 將同一公司同一交易日所有合格文章合併為**單一合成文章**，再算 Neg。
  - 文章過濾：開頭 25 字內出現公司全名、全文至少出現公司通用名 2 次、至少 50 字、至少 5 個正負面詞且至少 3 個互異。
  - 時間對齊：DJNS 只用 **15:30 以前**（收盤前 30 分鐘）的文章（以「最後更新時間」為準，保守）；WSJ 當日晨報視為收盤前可得。預測的是**次一交易日（day +1）close-to-close** 報酬。
  - 交易策略：每日收盤時，把「前一交易日 00:00–15:30 的 DJNS 新聞」中 Neg 落在**前一年分布最低四分位（正面）**的公司買進、**最高四分位（負面）**賣出，等權，**持有 1 個交易日**。
- **Garcia (2013)**【全文工作稿】：NYT 兩個財經專欄（1905–2005）。報紙隔日見報的文章，以「寫作日 t」標記；休市日把收盤到次開盤之間的文章平均。預測 t+1 日的 close-to-close 與 post-open-to-close（含 11:00 起）報酬。
- **Ke, Kelly & Xiu (2019)**【全文】：只在**開盤時**形成部位；剔除 9:00–9:30 之間的文章（延續 Tetlock et al. 2008），假日／週末新聞對應下一個可交易日；報酬用 open-to-open；信號是「當日前 50 名正面買進、後 50 名負面賣出」的**截面排名**。
- **Loughran & McDonald (2011)**：事件日 = 10-K 申報日，[0,3] 窗口。

**【推論】**：沒有任何一篇用「T-1 盤後新聞 → T 日均價成交」這種對齊；最接近的是 Ke et al. 的 open-to-open（有 15–30 分鐘延遲的盤中版本），但那是用隔夜新聞在開盤成交，而非均價。

---

## 2. 分數如何進入選股、效果多久、集中在誰、只對負面有效嗎、發表後衰減

### 2.1 進入選股的三種做法

**論文實證**：

1. **原始水準回歸**：LM (2011) 的 Fama-MacBeth 迴歸（水準＋控制變數）。
2. **對自身歷史標準化（時間序列 z 分數）**：Tetlock (2007，VAR 中的「一個標準差」)、Tetlock et al. (2008，前一年均值／標準差)、Garcia (2013，全樣本 z 分數)、Feldman et al. (2008，減前 400 天均值)。LM 指出這需要「讀者記得前期詞頻」的假設，且差分並未改善結果。
3. **截面排名**：Ke-Kelly-Xiu 的每日前／後 50；Heston & Sinha 每日五分位（用 Thomson Reuters 神經網路情緒，非詞典）。
4. TSM (2008) 的混合：**時間序列 z 分數（前一年分布）決定正／負面標籤，但門檻是絕對分位數**，不是當日截面排名。

**【推論】**：對 5–10 日持有的選股，學界的標準流程是 (a) 先算每股每日的詞典分數，(b) 對該股自己過去一年做標準化以去除公司文風與媒體文風，(c) 再做截面排序或分位組。沒有任何論文證明「原始分數」就夠用；LM 的 tf-idf 與 TSM 的標準化是兩個互補的去雜訊手段。

### 2.2 效果多久

| 研究 | 文本／樣本 | 效果期間 | 數字 |
|---|---|---|---|
| Tetlock 2007【全文】 | WSJ 專欄；DJIA；1984–1999 | 次日下跌，**約一週內反轉** | 1 SD → 次日 −8.1 bp（t=3.94）；後 4 天 +6.8 bp；總和 −1.3 bp 不顯著 |
| Tetlock et al. 2008【全文】 | DJNS／WSJ；S&P 500；1980–2004 | **1–2 天** | 1 SD → 次日 FF 異常報酬 −3.20 bp（DJNS 顯著，WSJ 單獨不顯著）；12 日窗口內，DJNS 在 day 1 後仍有 16.8 bp 未反映、day 2 後 6.2 bp；WSJ 對應 7.5／2.4 bp |
| LM 2011【全文】 | 10-K；Dow Jones 新聞相關性 | 申報後 **0–3 天**；新聞 day 1 以後相關僅 −0.008～−0.009 | 見 1.2 |
| Ke-Kelly-Xiu 2019【全文】 | Dow Jones Newswires 等；2004–2017 樣本外 | LM 與 RavenPack 訊號 **2 天內**完全反映；SESTM 約 4 天 | 長短組合 1 天持有平均：SESTM 33 bp、RavenPack 18 bp、**LM 12 bp**（皆等權、每日 50 多 50 空） |
| Heston & Sinha 2016【部分全文】 | Thomson Reuters 新聞＋神經網路情緒；2003–2010；約 90 萬篇 | **日資料 1–2 天**；週彙總新聞可到**一季**；正面新聞快速反映、負面新聞「延遲很久」，延遲反應多集中在後續財報公告 | 五分位價差 day 1 = 0.17%、day 2 = 0.04%（皆在 95% 水準顯著）；此非詞典法，是專有 NN |
| Garcia 2013【全文工作稿】 | NYT 專欄；DJIA；1905–2005 | 次日；之後部分反轉 | 衰退期 1 SD → 12 bp／日；擴張期 3.5 bp |

**【推論】**：詞典法的訊號壽命在「日」的尺度（1–2 天），少數情況（小型股、延遲吸收的負面新聞）到數日；沒有任何一篇詞典法的論文證明 5–10 日的持有期還有穩定超額報酬。

### 2.3 集中在小型股還是大型股？

**論文實證**：

- **Ke-Kelly-Xiu**【全文】：EW 長短 Sharpe 4.29（SESTM）、**LM 的 EW Sharpe 1.71 vs VW 0.73**（價值加權把大型股權重拉高）；市值高於 NYSE 中位數的「大型股」對 SESTM 訊號的新聞反應為 **11 bp，一天內完成（day 2 不顯著）**，小型股第一個 15 分鐘就 52 bp、需 3 天。作者原文：「新聞情緒對小型股報酬的預測力更強」。
- **Tetlock 2007**：對 SMB（小減大）因子的預測較持久。
- **Chan 2003**【摘要＋Fang-Peress 轉述】：壞新聞後的漂移（drift）與無新聞大波動後的反轉，「主要出現在較小、較不流動的股票」。
- **Fang & Peress 2009**【全文】：「在最小的一組有強烈媒體效應，在**最大的一組沒有效應**」。
- **Da et al. 2011**【全文工作稿】：ASVI 的正向價格壓力「只存在於 Russell 3000 較小的那一半」（引自其 Internet Appendix，我未讀附錄本身）。
- **Tetlock et al. 2008**：只有 S&P 500，無大小比較，但效果量只有 3.20 bp／SD，且被約 8–9 bp 的往返成本吃光。

### 2.4 只對負面詞有效嗎？

**論文實證**：

- Tetlock 2007：因子主要由 Negative、Weak、Fail、Fall 構成；Positive 負相關但較弱。
- TSM 2008：「單獨使用正面詞，結果弱很多，尤其在控制負面詞之後」（未報告的檢驗）；理由引用心理學「負面資訊影響力更大、處理更徹底」。
- LM 2011／2016：正面詞很少有增量資訊，原因是**否定**（"did not benefit"）與正面詞被拿來包裝壞消息（舉例：通用汽車 2008-02-28 年報稱「全球汽車業銷售與營收成長強勁」，同年虧損 387 億美元）；LM 2016 結論「除非能解決否定問題，正面情緒最好不要測」。
- 反例：Garcia 2013（衰退期）正面詞也顯著（係數 0.085、t=3.4、1 SD → 8.5 bp）；Jegadeesh & Wu 2013【摘要，二手整理】聲稱正負面詞皆與市場反應顯著相關（用報酬推出每個詞的權重，需要訓練）；Heston & Sinha：正面新聞快速反映、**負面新聞延遲反應**。
- Ke et al.：多空組合中**做多腿 Sharpe 高於做空腿**（EW 2.12 vs 1.21，SESTM）——此為 SESTM，非 LM。

**【推論】**：對「只能做多」的基金，有意義的是「**少負面詞 → 買進**」或「**避開高負面詞股票**」，而不是做空；但學界的負面詞效果多半是**做空腿的資訊**，只能做多時等於放棄一半的訊號。

### 2.5 發表後有沒有衰減？

**論文實證**：

- **找不到**專門檢驗「詞典法新聞語調因子」在原論文發表後是否衰減的同儕審查研究（我搜尋了替換關鍵字，只找到一般性結果）。
- 一般性（非文字專用）：McLean & Pontiff (2016, JF)【全文，摘要＋引言】：97 個橫斷面預測變數，**樣本外報酬低 26%、發表後低 58%**（兩者之差 32% 歸因為發表後的套利交易）；高特質風險與低流動性的股票組合報酬較高。**這不是文字因子的證據**，只能當作先驗。
- 時間穩定性：Tetlock et al. (2008) 的策略 alpha 1980–1994 為 9.2 bp／天，1995–2004 為 11.8 bp／天（皆為發表前，樣本內，沒有衰減）；25 年中有 21 年為正。
- Ke et al.（2004–2017 樣本外，已在 Tetlock 兩篇發表後）仍顯示 LM 訊號有 12 bp／天（EW），但**沒有拆分發表前後**。
- 區制依賴：Garcia 2013——效果集中於 NBER 衰退期。

**【推論】**：發表後的「衰減」無法由本調查回答；已知的是效果量本來就小（個位數～十餘 bp／天）、又被交易成本侵蝕，所以不管有沒有衰減，可用性都有限。

### 2.6 「Jiang et al.」

使用者提到「Jiang et al.」，我無法確定是哪一篇；最可能是 Jiang, Lee, Martin & Zhou (2019, JFE 132(1):126–149)【摘要＋二手整理】：以 10-K／10-Q／電話會議文本的**加總語調**建經理人情緒指數，是**總體市場層級**的負向預測因子，月度樣本內／外 R² 為 **9.75%／8.38%**，亦「負向預測橫斷面報酬，尤其是難以估值且套利成本高的公司」。時間範圍、字典來源我只從二手整理看到（2003–2014，10-K／10-Q／電話會議），未驗證。若指的是別篇（例如姜富偉在中國市場的研究），請告知。

### 2.7 其他相關發現

- **舊聞（stale news）**：Tetlock (2011, RFS)【摘要】用與前十篇同公司文章的文字相似度衡量陳舊度；股價對舊聞反應較弱，但仍預測下週反轉，散戶對舊聞反應更大，反轉也更大。Ke et al.【全文】（SESTM 訊號）：舊聞的情緒與後續報酬僅「弱顯著」正相關，新聞的效果比舊聞「大 70%」；舊聞 2 天內反映完畢、新聞需 4 天。
- **事件類型比語調重要**：Boudoukh, Feldman, Kogan & Richardson (2012, NBER WP 18725)【全文：摘要與引言】用 Dow Jones 檔案、S&P 500、2000–2009，將新聞拆為「可辨識事件類型」與「不可辨識」。摘要：市場模型 R² 在「有／無新聞日」不再相同（16% vs 33%）；在極端報酬後，**無新聞日出現反轉、可辨識事件日出現延續**；加入語調後結果有些會更強。這是「**先抽事件類型，再看語調**」比單用語調更有效的直接證據。
- TSM (2008) 內部也顯示：含 "earn" 字根的故事，同日市場反應是其他負面詞的 **5 倍**，次日的延遲反應是其他故事的 **約 7 倍**（−11.97 bp vs −1.61 bp）。

---

## 3. 已知缺陷

### 3.1 否定句
- LM 2011：只對正面詞做「前 3 個詞內出現 6 個否定詞」的簡易處理，負面詞不處理。
- LM 2016 (JAR 54(4)) 調查文【全文】：「否定遠比看 no／not 在目標詞前面要複雜」，舉 SEC 對 BHP Billiton 的新聞稿例：「A 'check the box' compliance approach … is **not** enough to comply with the FCPA」，"not" 出現在 "compliance" 後 7 個詞，簡單規則抓不到。建議：「除非能令人信服地處理否定，否則正面情緒最好不要測」。
- 【推論】中文的否定（不、沒、未、無、難以）與雙重否定、「利空出盡」「利多不漲」這類慣用語，詞袋法更難處理；本調查未找到針對中文財經的否定處理實證。

### 3.2 財經語境
- LM 2011：73.8%（見 1.2）。LM 2016 還舉例 mine／cancer／crude／tire 代理產業。
- 但 LM 2011 同時指出：**加了 tf-idf 加權後，哈佛與 LM 負面詞表的差距大幅縮小**。這表示「換成財經詞典」與「做好加權」在效果上是部分替代的。Jegadeesh & Wu (2013, JFE)【摘要，二手】甚至主張「term weighting 的選擇至少與詞表的完整正確同等重要」。
- Boudoukh et al.：需要「短語層級」模式與事件辨識，不只是詞頻。

### 3.3 詞典過時、內生性
- 哈佛 GI 是 1960 年代起發展的（LM 2011 的歷史回顧）；LM 詞典在 2016 年自述為「每隔一年更新」，官方頁面顯示最新為 2026 年 3 月，每個詞有「加入年份」標籤，負號表示後來被移出。
- 內生性：LM 2011 擔心「若管理層知道哪些詞影響報酬就會避開」，所以刻意做成大而全的詞表（一種防禦）。
- 新詞／新語言（例如「生成式 AI」「關稅戰」）不在舊詞典內。這點為一般性推論，本調查未找到量化證據。

### 3.4 文本長度
- 長度會直接影響比例與次數：LM 式 (1) 用 `(1+log tf)/(1+log a_j)` 修正；TSM 2008 要求每篇至少 50 字、5 個正負面詞（至少 3 個互異）以限制離群值。
- Zipf：LM 2016 指出前 25 個負面詞就佔所有負面詞次數約 44%（10-K/10-Q 1994–2012）。
- 【摘要，二手】Henry & Leone (2016) 指出 tf-idf 未必改善他們的語調指標（轉引自 arXiv 綜述，我未見原文，標【未驗證】）。

### 3.5 模板／重複文字
- LM 2011 把 10-K 的表格與附件排除，因為附件模板含大量負面詞（例如 Exhibit 31.1 的 untrue、omit、weaknesses、fraud）。
- 新聞重複轉載：Ke et al.（舊聞效果小 70%）與 Tetlock 2011。TSM 2008 把同公司同日多篇合併，且排除新增進 S&P 500 後一週的文章。
- 【推論】台股新聞（如鉅亨網、經濟日報、工商時報）有大量「同一則新聞多家轉載」與「盤後整理類模板新聞」，若不去重，詞典分數會被重複放大。

### 3.6 其他
- 詞典分數與報酬的相關很低（LM Dow Jones 新聞 day 0 相關 −0.044；R² 約 2.6%）。
- 新聞常常是「股價已經動了之後的事後解釋」（Tetlock 2007 的專欄是收盤後寫；Heston & Sinha：新聞發布前 10 天的五分位價差就已為正，「報酬預測新聞，而不是反過來」）。因此 T-1 盤後的新聞語調，可能只是在重述 T-1 已發生的價格。

---

## 4. 新聞量／關注度

### 4.1 Fang & Peress (2009, JF 64(5):2023–2052)【全文】

- 樣本：1993–2002；全部 NYSE 公司＋隨機 500 家 NASDAQ；剔除股價 < $5。
- 關注度衡量：LexisNexis 中 **NYT、USA Today、WSJ、Washington Post** 四報文章數（相關度 ≥ 90% 的「主要提及」），以各報 2002 年發行量加權。
- 結論：**無媒體報導的股票報酬高於高報導**。月等權平均報酬：無報導 1.35%、低報導 1.11%、高報導 0.96%；無對高差 **0.39%／月（4.8%／年）**。五因子（含 Pastor-Stambaugh 流動性）後 alpha 為 **23 bp／月**（市場模型為 45 bp，約一半被已知風險因子吸收）。長短組合的 alpha **來自做多「無報導」那一腿**，不是做空高報導。
- 持有期：「至少 12 個月都很穩定」（以 1、3、6 個月形成期與 1–12 個月持有期的 Jegadeesh-Titman 重疊組合檢驗）。
- **大型股**：「在最小的一組有強效應，**在最大的一組沒有效應**」；在小型股、低分析師追蹤、高個人投資人持股、高特質波動子樣本，溢酬為 8%–12%／年。
- 作者的解釋：Merton (1987) 投資人認知假說（資訊不完全）；對已有許多資訊管道的大型股，媒體的角色有限。
- 與 Chan (2003)：作者強調「新聞」與「涵蓋」不同——92% 的高報導股有當日頭條新聞，**76% 的無報導股也有**。
- 反例：Hillert & Ungeheuer【讀了摘要與引言的 2016-03 工作稿】用 NYT 1924–2013 全市場，**控制市值後**，涵蓋「水準」正向預測報酬（前五分位比後五分位高 **2.76%／年**），他們認為 Fang-Peress 的結果來自樣本主要是大型股且沒有適當控制規模。涵蓋「變化」則是價格壓力（形成年 +10.68%，之後兩年 −5.04%）。

### 4.2 Barber & Odean (2008, RFS 21(2):785–818)【全文】

- 假說與結論：**散戶**淨買進「吸引注意」的股票——有新聞的、異常高成交量的、極端單日報酬（不論正負）的股票。原因是買進時要從數千檔搜尋，賣出時只賣已持有的。
- 資料：四份——大型折扣券商（78,000 戶，1991–1996）、小型折扣券商、大型全方位券商、Plexus Group（機構）。
- **大型股**：「吸引注意的買進行為，在大型股與小型股相似」。
- **機構**：「樣本中的機構投資人——尤其價值策略者——沒有注意力驅動的買進」。
- **結論**：這種買進**不帶來較高報酬**（"The attention-driven buying patterns we document here do not generate superior returns"）。本文是**交易行為**論文，不是報酬預測論文；其隱含的「價格壓力」由 Da et al. 後續檢驗。

### 4.3 Da, Engelberg & Gao (2011, JF 66(5):1461–1499)【全文，2010-12 工作稿】

- 資料：Russell 3000，2004 年 1 月–2008 年 6 月；每週 Google 搜尋量指數（SVI），用「股票代號」搜尋（避開公司名稱歧義，並手動排除約 7% 的通用字母代號如 GPS、DNA、A、B）。
- 公式：`ASVI_t = log(SVI_t) − log[Med(SVI_{t−1},…,SVI_{t−8})]`。
- 結果：ASVI 上升 → 「接下來兩週」特徵調整報酬超過 **30 bp**；1 個標準差的 ASVI → 下週 DGTW 異常報酬 **+18.7 bp**（第 2 週 +14.9 bp、第 3 週 +3.85 bp、第 4 週 −1.6 bp）；第 5–52 週累積 **−28.9 bp**（t=1.69，邊緣不顯著），即「初期價格壓力一年內幾乎完全反轉」。
- 集中處：**小型股**（工作稿正文：「正向價格壓力只存在於 Russell 3000 較小的那一半」）與**散戶比重高**的股票（用 Dash-5 資料衡量）。
- 與新聞量比較：同篇文章指出，作為注意力的另一個代理，新聞涵蓋量在 IPO 情境中**不會**導致反轉（引 Liu-Sherman-Zhang 2009）；SVI 領先「周轉率、絕對報酬、大宗新聞」等其他注意力代理。

### 4.4 Chan (2003, JFE 70(2):223–260)【摘要，二手整理與搜尋結果，無全文】

- 摘要層級結論：用公司頭條資料庫比較「有公開新聞」與「報酬相近但無新聞」的股票。**壞新聞後有明顯漂移（drift），表示投資人反應遲緩**；**無新聞的極端價格變動後出現反轉**。兩者在風險調整後仍存在，但「主要出現在較小、較不流動的股票」。
- 【未驗證】更多細節（樣本期間、新聞來源、持有月數）我沒拿到原文。Fang-Peress 轉述 Chan 的資料「含 Dow Jones Newswire，且偏重輸家股票、小型股與有盈餘新聞的股票」。

### 4.5 能不能在「大型股、做多、5–10 日」使用？

**論文實證能直接支持的部分極少**：
- Fang-Peress：最大的一組沒有效應；效果來自「無報導」這一腿。（論文中連 NYSE 股票在一般年份也有超過 25% 沒被四大報報導，但那是 1993–2002 年的紙本四大報。）**【推論，未驗證】** 150 檔台股大型股在今日網路財經新聞裡幾乎每月都有報導，「無新聞」那一腿在這個股票池大概買不到。
- Da et al.：價格壓力只在較小那半；持有 2 週後反轉；ASVI 本身需要 Google Trends 資料。
- Barber-Odean：描述散戶行為，而非可交易訊號；大型股的注意力買進「相似」，不等於可預測報酬。
- Chan：漂移／反轉在小型、不流動股票。

**可能的用法（【推論】）**：把新聞量當作「**資訊強度／不確定性的控制變數或權重**」（例如對異常高量新聞的股票降低倉位，避開散戶追高的價格壓力），而不是 alpha 因子。這個用法目前沒有一篇論文直接驗證。

---

## 5. 中文詞典與台股

### 5.1 通用中文情感詞典（非財經專用）

- **NTUSD（國立臺灣大學情感詞典）**：Ku & Chen (2007, JASIST) 建立，正負面詞表為簡體與繁體版。NTCIR-6 一文使用的 Ku 等人版本含 **2,812 個正面、8,276 個負面**（繁體）；COLING 2012 一文描述的擴充版含 **9,365 個正面、11,230 個負面**，每詞由多位標註者標註並經專家檢查【摘要＋搜尋結果的二手整理，未見原文：【未驗證】】。
- **ANTUSD**（Wang & Ku, LREC 2016）【摘要】：由 2006–2010 年多個標註計畫蒐集的統計彙整而成，共 **26,021 個詞**，每詞附 CopeOpi 數值分數與正／中／負／非意見／非詞的標註人數，並連結 E-HowNet；詞極性分類 F-score 98.21；可向中研院 NLPSA 實驗室免費申請。**這是通用領域詞典，不針對財經**。

### 5.2 中文財經情緒詞典

| 詞典 | 建法 | 品質證據 | 閱讀深度 |
|---|---|---|---|
| 林宜萱，台大會計所碩論 (2013)〈財經領域情緒辭典之建置與其有效性之驗證——以財經新聞為元件〉 | 把 **LM 英文詞典翻譯成中文**，用電腦比對新聞篩選，再用**團體共識**增刪詞；以 200 篇新聞驗證 | 摘要稱：能有效衡量新聞正負面情緒，且優於台大資工系的詞典。無相關係數或報酬數字 | 【摘要】；全文「未授權公開」 |
| 林勇光，政大會計所碩論 (2021)〈探討 MD&A 情緒分析與股價之關聯性〉 | 以**人工判讀**建「財經正負向情緒辭典」，詞袋法；台灣上市公司年報 MD&A | 摘要稱：負面情緒語調對 CAR 在短、中、長窗口影響最顯著。無窗口長度與統計量 | 【摘要】 |
| 姚加權、馮緒、王贊鈞、紀榮嶸、張維 (2021)《管理科學學報》24(5):26–46 | 「重組詞典」＋ **LSTM**，產出分別適用正式（年報）與非正式（社群）文本的兩套**簡體**詞典 | 摘要稱：年報語調與社群情緒預測報酬、成交量、波動率、非預期盈餘，優於其他常用詞典，亦可預測崩盤風險。無數字 | 【摘要】 |
| Du, Huang, Wermers & Wu (2022, Review of Finance 26(3):673–719)〈Language and Domain Specificity: A Chinese Financial Sentiment Dictionary〉 | 以 **Word2vec** 在 **310 萬篇**中文財經新聞上，由專家的種子情緒詞擴展 | 摘要：與人類閱讀全文的評分一致；報酬關聯檢驗中**優於並涵蓋**先前的中文財經詞典，包括**直接翻譯 LM**；發現一組中國特有的「政治相關正面詞」，與報酬關聯較弱，國營媒體多用這類詞、較少用負面詞→情緒偏誤；結論「詞典法的情感分析高度依賴語言與領域」 | 【摘要】（OUP 頁面付費牆，種子詞數、斷詞工具、樣本期皆未取得） |

**要點**：
- 中文財經詞典多半針對 A 股、簡體；**繁體、台股專用且公開、有檢驗的詞典，本調查未找到**（上述兩篇台灣碩論無公開全文或未能開啟）。
- Du et al. 的訊息對我們最重要：**直接翻譯 LM 不是好主意**，而且語言／領域的差異（例如政治化正面詞、國營媒體偏誤）會直接進入分數。

### 5.3 斷詞（jieba／CKIP）

- **ckiptagger**（中研院 CKIP）官方 README【全文頁面】：在 ASBC 4.0 測試集（50,000 句）上，詞性標註之前的斷詞 F1：**CkipTagger 97.33%**、舊版 CKIPWS 95.91%、**Jieba-zh_TW 89.80%**。這是維護者自己公布的數字，測試語料為一般文本，**不是財經文本**，且頁面未說明基準如何執行。
- ROCLING 2022（Yeh et al.）【摘要】比較 Jieba、CKIP、MONPA 在大型繁體語料上的斷詞、詞性、NER，結論偏重 MONPA 用 GPU 批次處理的速度，**無準確度數字**。
- 【未驗證】搜尋結果稱：Jieba 以簡體為主開發；在繁體文件或法律等專業領域表現較差，故有研究者人工檢視後改用 CKIPTagger。
- **斷詞對詞典法結果的影響**：本調查**找不到**量化比較「不同斷詞器對詞典法財經情緒/報酬預測」的實證。
- **【推論】**：詞典法比對的是「詞」。若斷詞把「跌破支撐」「利多出盡」「下修財測」這類複合詞切開，或未收錄新興詞，會直接漏判；jieba 可以載入自訂詞典以緩解。這是機制上的推論，需要小型人工標註實驗才能量化。

### 5.4 台灣有沒有人用詞典法對台股做過研究？

**可靠度分級**：
- 找到：Wei, Lu, Chen & Hsu (2017, North American J. of Economics and Finance 39:158–181)【摘要】，建構**全市場「聚合新聞情緒指數（ANSI）」**，來源為所有台灣上市公司的中文財經新聞；週、月 ANSI 在考慮指數分區後 Granger 領先市場報酬；當前期 ANSI 位於最高區間時，**大型市值、低 P/B、低週轉率**股票構成的價值加權組合報酬最高；結果在不同期間成立。摘要沒有說明用什麼詞典、樣本期間或計分方式；**我無法確認它是否為詞典法**。
- 找到：政大 MD&A 碩論 (2021)、台大財經詞典碩論 (2013)（見 5.2）。
- 搜尋結果提到（【未驗證】，僅經搜尋引擎摘要轉述，我未打開論文頁面）：政大多篇碩論用 SESTM（Ke et al. 2019）或 Word2Vec 做台股新聞情緒，稱新聞對台灣（以散戶為主）的影響與美國（以法人為主）明顯不同；另有一篇 2016 年政大碩論用 SVM＋改良 TF-IDF 預測股價趨勢，稱模型準確度不足，無法證明新聞內容與股價的關係。
- **沒找到**：以詞典法對台股**個股**做 5–10 日選股、經過同儕審查的研究。

---

## 6. 用在「大型股、只能做多、開盤後才成交」，哪些結論站得住、哪些不能搬

### 6.1 設定回顧
150 檔台股大型股；只能做多；持有 5–10 日；T 日 08:55 前下單、以 T 日**均價**成交；只能用 **T-1 盤後以前**的資訊。

### 6.2 站得住的（論文實證可類比）
1. **財經詞典優於通用詞典**（LM 2011），且**加 tf-idf 或標準化可大幅縮小差距**——這個結論與市場無關，屬測量層面。
2. **負面詞比正面詞更有用；正面詞有否定問題**（Tetlock 2007、TSM 2008、LM 2011/2016）。
3. **訊號壽命短、市值越大越快被吸收**（Ke et al.：大型股一天內完成）。
4. **事件類型比語調更重要**（Boudoukh et al.、TSM 的 "earn" 結果）——**這是支持現行「LLM 抽事件、不用情緒分數」設計的間接證據**。【推論】
5. **成本會吃掉利潤**（TSM 2008：往返成本 ≥ 約 9 bp 即轉負）。

### 6.3 不能直接搬的
1. **時序不匹配（最重要）**。所有可交易的證據都是「新聞發布後下一個交易日（或隔幾十分鐘）」的報酬。我們用 T-1 盤後新聞，在 T 日 08:55 前下單、以 T 日**均價**成交。均價包含了開盤後被資訊吸收的過程（Tetlock 2007 指出超過 25% 的 NYSE 日成交量發生在盤後與開盤前 30 分鐘；他的 10:00 起算檢驗顯示指數層級的影響至多縮小 25%，即影響並非只在開盤）——【推論】等於**我們買在「訊號已被部分反映之後」**。Ke et al.：LM 訊號 2 天內完成；SESTM 訊號在大型股 1 天內完成（大小分組只有 SESTM 的數字）。
2. **持有期 5–10 日**。詞典法論文中，持有 1 天最強；Tetlock 2007 在一週內反轉；Da et al. 的搜尋量在第 3–4 週就轉負。**沒有一篇證明詞典語調在 5–10 日還有淨超額報酬。**
3. **效果量與成本**。TSM 的 3.20 bp／SD、Ke et al. 的 LM 價值加權 5 bp／天，**遠小於台股的交易成本**【推論；台股手續費與證交稅我沒有在本次調查中驗證，請另查】。
4. **只能做多**。多數論文的收益來自多空價差；Ke et al. 的多腿 Sharpe 較高但那是 SESTM；LM 的年度組合在有做空時都不顯著。只做多只拿到一半訊號。
5. **大型股**。Fang-Peress「最大組沒有效應」、Da et al.「只存在較小那半」、Chan「主要在小型不流動」、Ke et al. 價值加權 Sharpe 只有 0.73。**這類注意力／新聞量因子的 alpha，本來就大多來自小型股。**
6. **市場結構差異**。所有證據都來自美國（散戶比重、做空限制、新聞供應商結構不同）；台股以散戶為主，Barber-Odean 的散戶注意力買進**可能更重要**，但我找不到台股直接證據。【推論】
7. **語言**。Du et al.：直接翻譯 LM 不如本地化詞典；繁體財經詞典缺乏經檢驗的版本。
8. **樣本期與資料源**。Tetlock 2008（DJNS 即時新聞，1980–2004）、Ke et al.（Dow Jones Newswires，美股）資料型態與台股新聞（鉅亨網、中央社、經濟日報等）完全不同；台股新聞多為轉載且發布時間不一。
9. **分數用於「年報／MD&A」的結果不能搬到日新聞**。LM 2011 主要在 10-K 申報事件窗口，與日頻新聞不同。

---

## 7. 對「大型股、做多、5–10 日」的適用性小結

| 面向 | 結論 | 證據等級 |
|---|---|---|
| 詞典法作為**測量工具**（把文字變成純量） | 技術上成熟，標準公式清楚（比例或 tf-idf；對自身歷史標準化） | 論文實證，全文 |
| 詞典法作為**5–10 日大型股 alpha** | **沒有文獻直接支持**；最佳證據顯示訊號 1–2 天內被吸收，大型股更快 | 論文實證＋推論 |
| 只做多能否使用負面詞 | 能用作「避開」濾網，但 alpha 主要在做空腿；長腿單獨效果未被詞典法論文檢驗 | 推論 |
| 新聞量（Fang-Peress 型） | 最大市值組無效；無報導腿在大型股池不存在 | 論文實證（全文） |
| 搜尋量（Da 型） | 兩週正報酬後反轉，只在較小股；需要台灣搜尋資料 | 論文實證（工作稿全文） |
| 與「LLM 抽事件」的關係 | 有間接支持：事件類型（Boudoukh；TSM 的 earn）比語調重要；詞典法的缺陷（否定、語境、模板、中文斷詞）正是 LLM 較能處理的 | 推論，需自己驗證 |
| 中文／台股 | 沒有成熟、經驗證的繁體財經詞典；斷詞影響未被量化 | 缺口 |

**【推論】** 若要在報告中解釋「為什麼不選詞典法」，可以用以下三點，每點都有對應出處：
1. 訊號壽命與持有期不匹配（Ke et al.；Tetlock 2007；TSM 2008）。
2. 大型股上的效果小到被成本吃掉（TSM 2008 的 Table IV；Ke et al. 價值加權）。
3. 中文與台股沒有被驗證的財經詞典，且翻譯 LM 被證明不如本地化詞典（Du et al.）。

不要寫成「詞典法無效」——學界結論是「**有統計顯著的短期預測力，但很小、很短、集中在小型股**」。

---

## 8. 最不確定的事（供你查證優先序）

1. **發表後衰減**：沒找到文字／語調因子專屬的衰減檢驗；只有 McLean-Pontiff 的一般性數字（26%／58%）。若需要論證「是否已被套利掉」，要再查（例如 Ke et al. 之後的樣本外複製、或 LM 詞典因子在 2010 年後的表現）。
2. **台股實證**：只讀到摘要層級的碩論與 Wei et al. (2017)，無法確認其詞典、樣本期、報酬預測期間與效果量；政大 SESTM／Word2Vec 碩論只經搜尋工具轉述，【未驗證】。
3. **Chan (2003) 與 Jiang et al. 的細節**：Chan 只有摘要；「Jiang et al.」的身分未確認，我讀的是 Jiang-Lee-Martin-Zhou (2019) 摘要。

另有幾項次要未驗證：Garcia (2013) 與 Da et al. (2011) 為工作稿而非定稿；Jegadeesh-Wu (2013)、Henry-Leone (2016) 為二手整理；Hillert-Ungeheuer 只讀了引言；ckiptagger 的 F1 為維護者自報。

---

## 9. 來源清單

【全文】= 取得 PDF 全文並讀關鍵章節；【摘要】= 僅摘要；【未驗證】= 僅二手轉述。

**詞典法**
1. Loughran & McDonald (2011), "When Is a Liability Not a Liability? Textual Analysis, Dictionaries, and 10-Ks", JF 66(1):35–65 — https://www.uts.edu.au/globalassets/sites/default/files/adg_cons2015_loughran-mcdonald-je-2011.pdf （SSRN：https://papers.ssrn.com/abstract=1331573）— 【全文】
2. Tetlock (2007), "Giving Content to Investor Sentiment: The Role of Media in the Stock Market", JF 62:1139–1168 — https://www.columbia.edu/~pt2238/papers/Tetlock_Media_Sentiment_JF.pdf — 【全文】
3. Tetlock, Saar-Tsechansky & Macskassy (2008), "More Than Words: Quantifying Language to Measure Firms' Fundamentals", JF 63(3):1437–1467 — https://www.uts.edu.au/globalassets/sites/default/files/adg_cons2015_tetlock-saar-tsechansky-macskassy-jf-2008.pdf — 【全文】
4. Garcia (2013), "Sentiment during Recessions", JF 68(3):1267–1300 — 作者站工作稿（2012-12-04）https://leeds-faculty.colorado.edu/garcia/media_v33.pdf — 【全文，工作稿】
5. Loughran & McDonald (2016), "Textual Analysis in Accounting and Finance: A Survey", JAR 54(4):1187–1230 — https://code.webartifex.biz/alexander/whu-textual-analysis/raw/branch/main/lectures/papers/Loughran_McDonald_RAS_2016.pdf （第三方代管的 PDF；DOI 10.1111/1475-679X.12123）— 【全文】
6. LM Master Dictionary 官方頁面 — https://sraf.nd.edu/loughranmcdonald-master-dictionary/ — 【全文頁面】
7. Bodnaruk, Loughran & McDonald (2015), "Using 10-K Text to Gauge Financial Constraints", JFQA 50(4):623–646 — https://ideas.repec.org/a/cup/jfinqa/v50y2015i04p623-646_00.html — 【摘要，經搜尋結果】
8. Feldman, Govindaraj, Livnat & Segal (2008 工作稿), "The Incremental Information Content of Tone Change in MD&A" — https://archive.nyu.edu/bitstream/2451/27580/2/SSRN-id1126962.pdf — 【部分全文】
9. Ke, Kelly & Xiu (2019), "Predicting Returns with Text Data", NBER WP 26186 — https://www.nber.org/system/files/working_papers/w26186/w26186.pdf — 【全文】
10. Heston & Sinha (2016/2017), "News vs. Sentiment: Predicting Stock Returns from News Stories", FEDS 2016-048 / FAJ 73(3):67–83 — https://www.federalreserve.gov/econresdata/feds/2016/files/2016048pap.pdf — 【部分全文】
11. Boudoukh, Feldman, Kogan & Richardson (2012), "Which News Moves Stock Prices? A Textual Analysis", NBER WP 18725 — https://www.nber.org/system/files/working_papers/w18725/w18725.pdf — 【全文，只讀摘要與引言與方法描述】
12. Jiang, Lee, Martin & Zhou (2019), "Manager Sentiment and Stock Returns", JFE 132(1):126–149 — https://ideas.repec.org/a/eee/jfinec/v132y2019i1p126-149.html — 【摘要＋二手整理】
13. Jegadeesh & Wu (2013), "Word Power: A New Approach for Content Analysis", JFE 110(3):712–729 — https://ideas.repec.org/a/eee/jfinec/v110y2013i3p712-729.html — 【摘要＋二手整理，未驗證】
14. Tetlock (2011), "All the News That's Fit to Reprint: Do Investors React to Stale Information?", RFS 24(5):1481–1512 — https://ideas.repec.org/a/oup/rfinst/v24y2011i5p1481-1512.html — 【摘要，經搜尋結果】
15. McLean & Pontiff (2016), "Does Academic Research Destroy Stock Return Predictability?", JF 71(1) — https://Www.Gwern.net/doc/economics/2016-mclean.pdf （第三方代管）— 【全文，只讀摘要與引言】

**新聞量／關注度**
16. Fang & Peress (2009), "Media Coverage and the Cross-Section of Stock Returns", JF 64(5):2023–2052 — https://www.insead.edu/sites/insead/files/assets/faculty-personal-site/lily-hua-fang/documents/media-coverage-and-the-cross-section-of-stock-returns.pdf — 【全文】
17. Barber & Odean (2008), "All That Glitters: The Effect of Attention and News on the Buying Behavior of Individual and Institutional Investors", RFS 21(2):785–818 — https://www.smallake.kr/wp-content/uploads/2020/12/allthatglitters_rfs_2008.pdf （第三方代管）— 【全文】
18. Da, Engelberg & Gao (2011), "In Search of Attention", JF 66(5):1461–1499 — 作者站 2010-12 工作稿 https://rady.ucsd.edu/faculty/directory/engelberg/pub/portfolios/GOOGLE.pdf — 【全文，工作稿】
19. Chan (2003), "Stock Price Reaction to News and No-News: Drift and Reversal after Headlines", JFE 70(2):223–260 — https://academicnewsletter.sufe.edu.cn/info/357702 — 【摘要，二手整理；原文未取得】
20. Hillert & Ungeheuer (2016 工作稿), "Ninety Years of Media Coverage and the Cross-Section of Stock Returns" — https://www.cfr-cologne.de/download/kolloquium/2016/HillertUngeheuer.pdf — 【摘要與引言】

**中文／台灣**
21. Du, Huang, Wermers & Wu (2022), "Language and Domain Specificity: A Chinese Financial Sentiment Dictionary", Review of Finance 26(3):673–719 — https://academic.oup.com/rof/article/26/3/673/6470575 — 【摘要】
22. 姚加權等 (2021),〈语调、情绪及市场影响：基于金融情绪词典〉，《管理科学学报》24(5):26–46 — https://jmsc.tju.edu.cn/jmsc/article/abstract/20210502 — 【摘要】
23. 林宜萱 (2013),〈財經領域情緒辭典之建置與其有效性之驗證——以財經新聞為元件〉，台大會計所碩論 — https://tdr.lib.ntu.edu.tw/handle/123456789/61226 — 【摘要】
24. 林勇光 (2021),〈探討管理階層討論與分析之情緒分析與股價之關聯性〉，政大會計所碩論 — https://ah.lib.nccu.edu.tw/item?item_id=155992 — 【摘要】
25. Wei, Lu, Chen & Hsu (2017), "Informativeness of the market news sentiment in the Taiwan stock market", NAJEF 39:158–181 — https://ideas.repec.org/a/eee/ecofin/v39y2017icp158-181.html — 【摘要】
26. Wang & Ku (2016), "ANTUSD: A Large Chinese Sentiment Dictionary", LREC 2016 — https://aclanthology.org/L16-1428/ — 【摘要】
27. Ku & Chen (2007) NTUSD 與 COLING 2012、NTCIR-6 對詞數的描述 — https://terpconnect.umd.edu/~oard/pdf/ntcir07.pdf 、 https://www.cs.cmu.edu/~tinghaoh/pdf/2012/2012_coling.pdf — 【未驗證】（只見搜尋結果轉述）
28. ckiptagger README（斷詞準確度） — https://github.com/ckiplab/ckiptagger — 【全文頁面；維護者自報】
29. Yeh, Hsieh, Chang & Hsu (2022), "Multifaceted Assessments of Traditional Chinese Word Segmentation Tool on Large Corpora", ROCLING 2022 — https://aclanthology.org/2022.rocling-1.24/ — 【摘要】
30. 政大 SESTM／Word2Vec／SVM 台股新聞碩論（搜尋結果轉述） — https://thesis.lib.nccu.edu.tw/detail/b388207d80ba366428d5c82a8b659da9/ 等 — 【未驗證】（頁面連線被重設，未讀到內容）

**排除**：arXiv 2312.14978 "On Quantifying Sentiments of Financial News"（Praxis Business School，印度新聞，品質不明；我只讀到摘要宣稱常用詞典可能不可靠），不引用結論。
