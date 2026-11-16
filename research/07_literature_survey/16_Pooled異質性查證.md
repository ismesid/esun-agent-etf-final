<!-- 原始研究報告，勿改內文；修正請另記於 交接文件.md -->
> **主題**：理論基礎｜查證「Pooled 模型如何處理股票間異質性（產業、市值）」
> **產出**：2026-10-01，Claude 子 agent 網路調查（WebSearch/WebFetch），未經人工逐條查證。標記：【未驗證】【僅摘要】【二手】【未找到】。下文的「你」指委託查證的主 session。
> **索引**：見 [../交接文件.md](../交接文件.md)；整理後的筆記版見 [../額外知識準備.md](../設計與理論筆記/額外知識準備.md) §8.1

---

## 被查證的說法

> 「Pooled 假設同一套規則適用於所有股票，但台積電和金融股的邏輯可能不一樣。常見的補法是把產業別、市值這類資訊也當成特徵放進去。樹模型（LightGBM）會自己學出『如果是半導體，營收動能的影響比較大』這類分支，所以不用為每個產業各訓練一個模型。」

## 1. 判決

**對的部分**
- Pooled 確實是主流。GKX 原文寫明 "The g(·) function depends neither on i nor t"，用意是 "leverages information from the entire panel"。
- 把產業和市值當特徵，正是 GKX 的做法：74 個 SIC 兩碼 dummy，加上市值 mvel1。
- 樹確實能用「先依產業切、再依某個特徵切」這種分支來表示交互作用。GKX 也寫到樹 "naturally accommodates categorical and numerical data"，而且 "a tree of depth L can capture (L-1)-way interactions"。

**不精確的部分**
1. **「會自己學出」講太滿。** 樹能表示這種規則，不代表在小樣本下能可靠學到。
   - GKX 在月頻下，sic2（產業 dummy）的重要性排在後段，只有年頻例外。排在前面的是產業動能 indmom，它是從產業算出來的數值特徵，不是產業代碼本身。
   - Choi 等人發現，在觀測數少的市場，樹模型輸給線性模型（細節見問題 6）。
2. **「所以不用分產業訓練」這個結論在你們的規模下可以接受，但理由不對。** 文獻對「pooled 好還是分組好」並沒有定論（見問題 4）。150 檔不分組的真正理由是樣本切不起，不是因為樹一定學得到。
3. **「同一套規則」要講精確一點。** Pooled 是所有股票共用同一個函數，但這個函數會吃特徵。所以股票之間的差異，只能透過你放進去的特徵來表達。

**漏掉的部分**
- 產業內標準化，或產業相對特徵。
- 標籤要不要扣掉產業平均（這取決於比賽怎麼計分）。
- 怎麼驗證產業資訊到底有沒有幫上忙。

## 2. 問題 1–6

**問題 1：GKX 2020（[全文](https://dachxiu.chicagobooth.edu/download/ML.pdf)）**
- **是否 pooled：** 是，所有股票共用一個模型，金融股也包含在內（見註腳 28）。
- **特徵：** 94 個股票特徵 × (8 個總經變數 + 常數)，再加上 74 個產業 dummy，合計 94×(8+1)+74 = 920 個。每期都把特徵做截面排序，映射到 [-1,1]。產業 dummy 沒有和總經變數交乘。
- **大型股／小型股：** 有檢驗，但不是分開訓練。他們用全樣本訓練的模型，分別評估市值前 1,000 檔和後 1,000 檔。在大型股中，樹和神經網路的 R²oos 是 0.52%–0.70%。

**問題 2：增益是否來自交互作用**
- GKX 摘要："trace their predictive gains to allowing nonlinear predictor interactions missed by other methods"。
- 不過這是間接推論。他們的依據是：GLM 加了 spline，有非線性但沒有交互作用，結果 "fails to robustly outperform the linear specification"。
- 另有兩篇得出相同結論：[Drobetz & Otto（歐洲）](https://ssrn.com/abstract=3640631)（讀了全文首頁），以及 [Hanauer & Kalsbach（新興市場）](https://ideas.repec.org/a/eee/ememar/v55y2023ics1566014123000274.html)【僅摘要】。

**問題 3：LightGBM 類別特徵（[Advanced Topics](https://lightgbm.readthedocs.io/en/latest/Advanced-Topics.html)、[Features](https://lightgbm.readthedocs.io/en/latest/Features.html)、[Parameters](https://lightgbm.readthedocs.io/en/latest/Parameters.html)）**
- **處理方式：** 不做 one-hot。每次分裂時，依各類別的 `sum_gradient / sum_hessian` 排序，再找最佳的二分切法（Fisher 1958）。類別數 ≤ `max_cat_to_onehot`（預設 4）時，改用 one-vs-other。
- **官方原文提醒：** "Use `min_data_per_group`, `cat_smooth` to deal with over-fitting (when #data is small or #category is large)"。類別很多時，"often works best to treat the feature as numeric"。
- **預設值：** `min_data_per_group`=100、`cat_smooth`=10、`cat_l2`=10、`max_cat_threshold`=32。
- **其他注意：** 類別要編成從 0 開始的連續非負整數；預測時遇到訓練沒看過的類別會當成缺值；類別特徵不能加單調限制。

**問題 4：處理異質性的做法**
- **(a) 產業、市值當特徵：** GKX 的做法，證據如上。
- **(b) 中性化：**
  - 注意，Qlib 內建的 `CSZScoreNorm` / `CSRankNorm` 是依日期 `groupby("datetime")` 做全市場標準化，**不是產業中性**（我讀了[原始碼](https://github.com/microsoft/qlib/blob/main/qlib/data/dataset/processor.py)）。你原本把它歸在產業中性化，這點要更正。
  - Numerai 的 neutralization 是對特徵或因子做正交化；Signals 的計分目標則對 country、sector、beta、momentum、size 做中性（[docs](https://docs.numer.ai/numerai-signals/scoring)）。
  - Alphalens 有 `binning_by_group`、`group_adjust`（依組去平均報酬）、`by_group`（分組算 IC）（[原始碼](https://github.com/quantopian/alphalens/blob/master/alphalens/utils.py)）。
  - 證據有正有反：[Asness, Porter & Stevens 2000](https://www.aqr.com/Insights/Research/Working-Paper/Predicting-Stock-Returns-Using-IndustryRelative-Firm-Characteristics) 認為產業相對特徵比較有用【僅摘要】；但廣發金工報告說 LightGBM「不管對哪些特徵進行中性化處理，都會顯著降低所得因子表現」【[二手轉載](https://www.sohu.com/a/906200563_122014422)】。
  - Barra 的產業因子結構【僅搜尋摘錄，原文 403】。
- **(c) 分產業或分組各訓練一個模型：** 直接比較的研究如下，結論不一致。
  - [Evgeniou, Guecioueur & Prieto](https://www.mbs.miami.edu/_assets/pdfs/faculty-research/business-conferences/machine-learning/ahmed-guecioueur.pdf)（JFQA 2023，讀全文；JFQA 出版資訊僅由搜尋確認）：用的是線性加正則化，美股 10 個 SIC 大類。分產業模型在多數產業勝過 pooled，但農業和礦業例外。最好的是「先跑 pooled，再對殘差逐組做 Ridge」的兩階段模型。沒有正則化的 OLS 分組反而更差。
  - [Howard（FAJ 2024）](https://rpc.cfainstitute.org/research/financial-analysts-journal/2024/choices-matter-when-training-machine-learning-models-for-return-prediction)【僅摘要】：依市值分組訓練有增益。而把標籤扣掉組內中位數，效果和分組訓練相近（[Quantpedia 二手摘要](https://quantpedia.com/less-is-more-reducing-biases-and-overfitting-in-machine-learning-return-predictions/)）。
  - Hanauer & Kalsbach：分子區域訓練的模型輸給 pooled，而且機器學習模型、子區域越小，輸得越多【僅搜尋摘錄，原文 403】。
  - 台股和陸股：**沒找到** pooled 對比分產業的直接研究。
- **(d) IPCA：** 讓因子負荷是特徵的線性函數。摘要寫的是 5 個因子（搜尋摘要寫 4 個是錯的）（[摘要](https://ideas.repec.org/a/eee/jfinec/v134y2019i3p501-524.html)）。它是月頻的因子定價模型，不是直接拿來做短期排名的工具。
- **(e) MoE 等：** Qlib 的 [TRA](https://arxiv.org/abs/2106.12950) 在 CSI300 上把 IC 從 0.053 提升到 0.059；[MIGA](https://arxiv.org/abs/2410.02241) 是陸股的 MoE 模型。兩篇都只讀到摘要，而且都是神經網路，不是 LightGBM。

**問題 5：因子效果因產業而異**
- [Fama-French 1992](https://static1.squarespace.com/static/5c64407877b903bc8cbe88f7/t/5d1a0ac85c6f7a0001003595/1561987810076/1992-FamaAndFrench-ValueAndSmall.pdf)（讀全文）排除金融股，理由是金融業的高槓桿 "probably does not have the same meaning"。
- 台股方面：
  - [Hung, Lu & Yang 2025](https://doi.org/10.1007/s11156-025-01434-0)：台股有月營收動能，在套利成本高的股票更強。摘要沒有分產業【僅摘要】。
  - [吳幸姬、李顯儀 2006](https://www.airitilibrary.com/Publication/alDetailedMesh?docid=P20190109003-200612-201902250014-201902250014-61-74)：用產業層級的 VAR，只有金融業的月營收能預測該產業報酬，電子業不能【僅摘要】。這是產業整體的時間序列，不是個股截面。
- 「營收動能在科技股比較強」這個說法，我**沒找到台股一手證據**【未驗證】。

**問題 6：小樣本**
- [Choi, Jiang & Zhang](https://abfer.org/media/abfer-events-2023/annual-conference/papers-investment/AC23P3084-Alpha-Go-Everywhere-Machine-Learning-and-International-Stock-Returns.pdf)（讀全文，樣本含台灣）：在觀測數多的那一半市場，樹的等權 Sharpe 勝過線性的比例是 81%；在觀測數少的那一半，只剩 38%。原文："RT models need more data"。
- **最小樣本數：** 文獻中**沒找到**公認門檻【未找到】。
- 我的推論：`min_data_per_group`=100 算的是資料列數，不是股票數。15 檔 × 上千天很容易超過 100，所以這個參數擋不住過擬合。真正的資訊量是每天十幾檔、而且 5–10 日標籤彼此重疊，有效樣本遠少於列數。
- **SHAP interaction values：** 可以分出主效應和交互效應（[Lundberg 等](https://arxiv.org/abs/1905.04610)【僅摘要】、[shap 文件](https://shap.readthedocs.io/en/latest/generated/shap.TreeExplainer.html)）。但它只能看出模型用了什麼，不能證明樣本外有效。

## 3. 對你們的含意

**先警告：** [Chang & Chiu（2026 工作論文）](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7397641)【僅摘要】發現，台股樹模型的增益集中在難交易的小型股；只看可交易的股票時，AUC 約 0.50。那篇是年頻，但對前 150 大的預期要保守。

**建議做法**
1. **基線：** 一個 pooled LightGBM。特徵每天做全市場截面排序。
2. **產業資訊：**
   - 用少數幾個大類，不要用細產業。這是我的建議，例如半導體、其他電子、金融、傳產，類別數 ≤ 4 時 LightGBM 會走 one-vs-other。
   - 加入產業動能、產業內排序的特徵，但當作**新增特徵**，不要取代原始特徵。
3. **標籤：** 先確認比賽計分方式。如果是跨全部 150 檔排名，押對產業也會得分，標籤就不要完全扣掉產業平均。可以試「扣一半」或多加一個輔助標籤。
4. **不要分 10 個產業模型。** 真要分組，就學 Evgeniou 的兩階段做法：先跑 pooled，再只對大組的殘差做 Ridge。

**怎麼驗證**
- **切分方式：** walk-forward，用 purge/embargo 留至少 10 日間隔（López de Prado 2018 第 7 章，見 [purgedcv](https://github.com/eslazarev/purged-cross-validation)；我沒讀到書本身）。
- **指標：** 每日 Rank IC 和 top-k 超額報酬。用同一批測試日，對各版本做成對比較：無產業、加產業、產業相對特徵、扣產業平均的標籤。
- **檢查產業交互作用是否真的有用：**
  - 用 `interaction_constraints` 禁止產業特徵和其他特徵交互，和不禁止的版本比較樣本外表現。如果沒有差，就代表「樹自己學到產業交互作用」沒有發生。
  - 把產業標籤在股票之間打亂（保持各組檔數）做置換檢定。
- **分產業檢查：** 用 Alphalens 的 `by_group` 看各產業的 IC。SHAP interaction values 要跨多個滾動窗和隨機種子都穩定，才算數。
