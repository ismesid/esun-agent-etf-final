# 模型實驗計畫 v1（修訂 r3）：不含彭博的原漏斗 vs LightGBM（含流程檢驗）

- 撰寫：2026-10-21（Asia/Taipei），Claude 依 Linda 的需求撰寫。
- 狀態：**草稿 r3，尚未凍結**。凍結程序見 §7 S0；凍結後不得修改，要改就另開 v2 並揭露差異。
- 讀者：之後要檢查實驗設計的人（隊友、助教），以及跑完實驗後回來自我檢驗的 Claude。

## 修訂紀錄

| 版本 | 日期 | 內容 |
|---|---|---|
| r1 | 2026-10-21 | 初稿 |
| r2 | 2026-10-21 | 依第一輪獨立審查（F1–F3、M1–M8、m1–m10）與文獻查證修訂（附錄 A） |
| r3 | 2026-10-21 | 依第二輪獨立審查（N1–N15、遺漏項）修訂（附錄 B）；Linda 決定：兩族並列、V3_TEJ 維持原 237 個 TEJ 因子池 |

## 0. 一頁摘要

| 項目 | 內容 |
|---|---|
| 問題 | (1) 原 V3 漏斗只用 TEJ 因子時會選出什麼？(2) LightGBM 選因子或直接打分，是否勝過 F4，以及不含彭博的原漏斗？ |
| 與既有結果的關係 | E0、F4、V3_WF 直接沿用既有分數，逐季須與 Phase 5 完全相同（R2）。原漏斗以 exec 原程式逐字執行，只換候選池（R3a、R3b）。文獻查證帶來的調整**只影響新模型與統計層**（§1.4） |
| 候選因子 | 原漏斗 V3_TEJ：原 237 個 TEJ 因子（忠於原設計）。新模型：235 個（再排除 2 個截斷檢查差異大的因子，§3） |
| 驗證方式 | expanding walk-forward，折設定同 Phase 3（測試年 2020–2024，每年重訓）；官方引擎、官方交易規則、48 個 24 日賽季 |
| 方法依據 | 前處理與調參依 Gu, Kelly & Xiu (2020)；多重比較用 Holm 分族；洩漏檢驗用截斷不變性、前綴不變性、打亂標籤、正向對照 |
| 決策族 | H1 LGB_SCORE − F4、H2 LGB_SEL − F4（Holm），決定是否換策略 |
| 研究族 | H3 LGB_SCORE − V3_TEJ、H4 LGB_SEL − V3_TEJ（另一族 Holm），只作研究結論。兩族並列，對外結論的總錯誤率約 10%，報告時揭露 |
| 統計力 | 顯著門檻約 +0.36–0.43%／季；要有 80% 檢定力，效果需 +0.52–0.61%／季；真實效果 +0.20% 時，檢定力約 15–19%（§10） |
| 有效前提 | §8 流程檢驗全部通過；績效在事後檢驗通過前密封 |
| 部署 | **不改動 10/27 開賽的正式策略**；通過者只能進入之後的版本（§6.4） |

## 1. 背景

### 1.1 現行策略
正式策略 F4 由 DY、F_HOLD、REV_YOY_Z、CNTD60 四個 TEJ 因子組成。打分方式：每個因子在可選池內轉成百分位，z = (r − 0.5)/0.2887 × 方向，再以訓練期 |IC5| 加權（`src/live/factors.py`）。這四個因子是用 2018-07 到 2024-12 的全期資料選出的**事後凍結集合**（`reports/STRATEGY_DECISION.md`）。Phase 5 的 V3_WF − F4 為 −0.47%／季，可視為事後選擇優勢的量級。

### 1.2 原漏斗（V3）
程式：`11_funnel.py`、`11_funnel_v3.py`、`funnel_config.py`（`Data Mining\examination\…\v3_比賽回測\`）。

| 關卡 | 規則（數值在 `funnel_config.py`） |
|---|---|
| 3a | \|IC5\| 與 \|IC10\| 都小於 0.005 → 剔除；排名 5 日自相關小於 0.20 → 剔除 |
| 3b | Newey-West t（h=5、lag 4）、五分組 Q5−Q1（乘方向）> 0；先驗族 Holm 5%（方向須符合文獻），探勘族 BH 10% |
| 4 | 截面排名相關 ≥ 0.70 歸為同群，每群留 \|t\| 最大的；再依序檢查「控制已入選因子後」的殘差 IC5，NW t ≥ 1.96 才保留。角色為「輔助」的因子也會進入 kept，因此會影響其他因子的殘差 t |
| 5 | 訓練期按年分塊重跑 3–4 關（purge 21、embargo 60）；入選次數 ≥ ceil(5/7 × 塊數)，且方向一致 |
| 主要因子（v3） | 只從「主要候選」且「可核對」的因子挑；須通過頂部條件；每個家族大類取 \|t\| 最大的一個，**沒有上限**；不足 3 個時才用備援補。實際各折入選數為 0、1、3、3、3（2024 經 MOM 判斷）、4 |
| MOM A/B | 用引擎比較加不加 MOM_12_1 |
| 權重 | 訓練期 \|IC5\|，取自快取 `IC[("pit",5)]` |

- **事前與事後**：3a–5 關的門檻是事前寫的。v3 的「家族大類」與「頂部條件」，原檔 `funnel_config.py:142-143` 自己標為看過 v2 與終審窗之後才加的「事後修正」（見 `BASELINE_INVENTORY.md` §4）。
- **原漏斗的 IC 不讀 `labels.parquet`**：IC 取自 `funnel_cache.pkl`，由 `10_funnel_stats.py` 從 panel 均價自行算出。快取只存逐日序列，全期彙總是 `run_gates` 依 train mask 取子集時才算，所以沒有前視（兩輪審查都已確認）。
- **快取 IC 的可選池**：用 `eligible(next_day=True)`（`10_funnel_stats.py:21`），含 d+1 是否停牌的資訊。但標籤本身就需要 d+1 有成交均價，所以 IC 與五分組實際上不受影響；它只用在訓練期統計，不構成洩漏。這一點與新模型的可選池定義（只用 d 日資訊）不同，列為揭露事項。
- **Alpha101**：`funnel_config.py:72` 把 `A101_*` 的角色定為「輔助」（理由：論文沒有個別經濟解釋，常數疑似最佳化）；第 111 行把「可核對」硬寫為 `not base.startswith("A101_")`。公式公開於 Kakushadze (2016), *101 Formulaic Alphas*（Wilmott 84）。注意：本專案的實作有修改原式（例如價差除以收盤價、加 0.001×收盤價，見 `02_factors.py`），因此可以「引用並說明修改處」，但不等於原式。

### 1.3 過去的資料洩漏與殘餘風險

| 編號 | 問題 | 狀態 | 本計畫的防護 |
|---|---|---|---|
| RM-02 | 舊模擬器下單時可觸及未來資料 | 已修 | 只用 `src/engine`（decide 只收 ≤ d 的快照；AST 隔離測試） |
| RM-30 | 2018 年 7 月用了月底才知道的名單 | 已修 | 從 2018-08-01 起；正式測試從 2020 開始 |
| RM-31/32/33 | 特徵檔含全期分數、2026 名單、全期篩選的欄位子集 | 已修 | 只讀 handoff 檔；T1 欄位白名單 |
| RM-34 | 標籤未成熟 | 已修 | `training_rows(cutoff)` 加上 `assert_training_frame`；T5 依 `label_available_at` 遮蔽 |
| RM-35/36 | 年分塊 CV 用未來年份；舊 S_cv | 已修 | 只用 expanding walk-forward；T10 檢查分數範圍 |
| RM-37 | F_HOLD 沒有公告時間戳 | 未解（外部） | 殘餘風險，揭露 |
| RM-39 | 32 筆 TEJ EPS 疑似含未公布季 | 未解（外部） | EP 殘餘風險，揭露 |
| RM-43 | 產業分類非時點正確 | 延後 | 排除全部 `_IN` |
| 截斷檢查 | 原作者 `09_lookahead_check.py` 把資料截在 2023-06-30 重算 237 個因子，結果在 `lookahead_check.csv`。共 17 個因子有差異：A101_055 173 格（2.7%）、A101_028 63 格（1.0%）、A101_044 5 格、CORR60 2 格，其餘 13 個各 1 格；另有 CORR5 1 格缺值不一致 | 原因未查 | **規則：差異比例 > 0.5% 的因子從新模型中排除**，即 A101_055、A101_028。其他差異屬零星的數值誤差量級，予以揭露。V3_TEJ 維持原 237 個（忠於原漏斗） |
| 組成偏誤 | panel 的 260 檔是「歷年曾入前 150 大＋2026 官方名單」，屬事後決定的集合。以下因子用全部欄位做截面排名或取平均，比較對象含未來資訊：A101_002、003、013、019、028、032、033、039、044、050、052、055、056（`cs_rank`／`cs_scale`）、F_DIVERGE20、T_DIVERGE20、BETA_MKT60、IVOL60（`mkt = RET.mean(axis=1)`）、RET_REL_MKT20（`mktdf = RET.mean(axis=1)`，`02_factors.py:151`）。截斷檢查不截欄位，所以驗不到 | 未量化 | 揭露；以 LGB_SCORE_noCS 做敏感度分析 |
| 營收修正 | `02c_revenue_factors.py:26` 以 (code, ym) 去重；若 TEJ 存的是事後修正值，這種前視沒有被檢查 | 未量化 | 揭露 |

`LOGPRICE` 已查核：`02_factors.py:130` 用的是**未調整**收盤價。

### 1.4 文獻查證帶來的調整影響哪些結果

| 調整 | 只影響 | 既有漏斗與基準結果 |
|---|---|---|
| 排名到 [−1, 1]、缺值補中位數、訓練／驗證切分、調參網格、LightGBM 決定性設定 | LGB_*、EN_*、ENS | 不受影響：原漏斗以 exec 逐字執行，用它自己的百分位排名與關卡 |
| 決策族／研究族、SPA | 比較的統計層 | 不受影響：E0、F4、V3_WF 用既有 `wf_scores.pkl`，R2 要求逐季與 Phase 5 相同 |
| 洩漏檢驗、密封 | 驗證流程 | 不受影響 |
| 排除 A101_055、A101_028 | 只限新模型 | V3_TEJ 維持原 237 個 |

## 2. 資料與輸入

| 輸入 | 位置 | 用途 |
|---|---|---|
| 特徵 | `outputs/p3/handoff/predictors_YYYY.parquet`（2018-08-01..2026-10-14；每日 150 列＝時點池且上市滿 120 日，**含 d 日停牌股**） | 新模型輸入 |
| 標籤 | `outputs/p3/handoff/labels.parquet`，只用 h=5 | 新模型目標 |
| 既有分數 | `outputs/p3/wf_scores.pkl`（V3_WF、F4…） | 基準 |
| Phase 5 結果 | `outputs/p5/seasons.csv`（sha256 在 S1 固定，換行統一為 LF 後計算） | R2、A4 的參照 |
| 引擎資料 | `Data Mining\examination\…\factor_research\panel.pkl`、`Data Mining\factor_research\pit_universe.csv`、`official_universe_2026.csv`（隊友打包，清單 `rv1_inputs_20261021_MANIFEST.json`） | 引擎回測 |
| V3 程式與快取 | `Data Mining\examination\…\v3_比賽回測\`（.py、`funnel_cache.pkl`） | 原漏斗 |
| **V3 補件** | 從 `Data Mining\Yushan_Project_1017\examination\audit_inlcude_bloombreg\repro\factor_research\` **唯讀複製**到 `Data Mining\examination\…` 的相同相對路徑。上一層：`factors.pkl`、`factors_inst.pkl`、`factors_prior.pkl`、`factors_rev.pkl`、`factor_meta.csv`、`factor_meta_inst.csv`、`factor_meta_prior.csv`、`factor_meta_rev.csv`、`pit_universe.csv`、**`official_universe_2026.csv`**、`lookahead_check.csv`。`v3_比賽回測\`：`factors_bbg.pkl`、`factors_in.pkl`、`factor_meta_bbg.csv`、`factor_meta_in.csv`、`funnel_result.pkl` | 原漏斗的 `load_factors()`、`eligible()→membership()`（`common.py:116,122` 必讀 official）、`tests/test_research.py:56` |

**輸入驗證（R4）**：
- 有紀錄的檔案：sha256 必須等於 `outputs/p0_inventory.json` 或 `manifest.json` 的紀錄（factors e3462bb8…、inst a003d812…、prior c1d24c29…、rev 18bb4d3d…、bbg ec4cf2a9…、in 52964c37…、funnel_result 04dcaea3…、pit_universe 8dd038f6…、official f93fcdd6…、wf_scores c520602e…、labels b07b9bf5…）。
- 沒有紀錄的檔案（`factor_meta*.csv`、`lookahead_check.csv`）：sha256 必須等於 Yushan 來源檔，並記入 `inputs_manifest.json`。
- 不符合者不得使用。
- 補件全部放在 repo 外，不進 git。
- `inputs_manifest.json` 同時記錄 Python、pandas、numpy、pyarrow、LightGBM、scikit-learn、scipy、arch 的版本。

## 3. 候選因子

| 集合 | 數量 | 用於 |
|---|---|---|
| TEJ 池：271 − 14 個 `_IN` − 17 個彭博 − 3 個新聞 | 237 | V3_TEJ、V3_TEJ_A101（與上一層 `funnel_config.py:101` 的 `N_FACTORS = 237` 一致） |
| 新模型池：TEJ 池 − A101_055、A101_028 | 235 | LGB_*、EN_*、ENS |
| noCS 池：新模型池 − 16 個組成偏誤因子（A101_002、003、013、019、032、033、039、044、050、052、056、F_DIVERGE20、T_DIVERGE20、BETA_MKT60、IVOL60、RET_REL_MKT20） | 219 | LGB_SCORE_noCS |

排除清單：
- `_IN`（14 個）：BP_IN、CNTD60_IN、DY_IN、EP_IN、EREV13_IN、F_HOLD_IN、MOM_12_1_IN、MOM_6_1_IN、REV_3_12_IN、REV_VS_HIGH_IN、REV_YOY_Z_IN、SKEW60_IN、SP_IN、SUE_BBG_IN。
- 彭博（17 個）：COVER、COVER_CHG13、EREV4、EREV13、SREV4、SREV13、TGT_REV4、TGT_REV13、RATING、REC_CHG4、NET_UPGR4、BUY_SHARE、FSP、SUE_BBG、USX_F3_5、USX_F3_10、USX_F3_20。
- 新聞（3 個）：NEWS_HEAT_AB、NEWS_SENT7、NEWS_SENT28。

三份清單排序後存成 `configs/p9_features_tej237.txt`、`p9_features_model235.txt`、`p9_features_nocs219.txt`，並記錄 sha256。

## 4. 比較集合

全部使用同一個引擎、同一個股票池、同一套賽季與成本。

| ID | 內容 | 角色 |
|---|---|---|
| E0 | λ=0 受限市值加權（可交易基準） | 基準（既有） |
| F4 | 正式策略 | 基準（既有分數） |
| V3_WF | 原漏斗含彭博（Phase 3 既有） | 參考 |
| **V3_TEJ** | 原漏斗，以原程式的 `pool=` 介面把候選限制為 237 個 TEJ 因子；其他規則完全不改（Alpha101 仍為「輔助」） | **研究族對照** |
| V3_TEJ_A101 | 同 V3_TEJ，但 `A101_*` 改為「主要候選、可核對」，家族大類為「Alpha101」。**看過 A101_032 的表現後才設計**（§9） | 描述 |
| **LGB_SEL** | 每折以 LightGBM 的 gain 取前 K=4 個因子（只取 gain > 0；不足 4 個就少取，0 個則視為空折）；方向與權重同 F4 的來源（§5.5）；打分方式同 F4 | **決策族＋研究族** |
| **LGB_SCORE** | 每折以 LightGBM 的預測值直接當分數 | **決策族＋研究族** |
| EN_SEL | 每折以 Lasso 取 \|係數\| 前 K=4 個（只取非零；0 個則視為空折）；打分同 LGB_SEL | 描述 |
| EN_SCORE | 每折以 ElasticNet 的預測值當分數 | 描述 |
| ENS | F4 與 LGB_SCORE 的當日百分位平均（一方缺值時用另一方，兩方都缺則為 NaN） | 描述 |
| LGB_SCORE_noCS | 同 LGB_SCORE，但用 noCS 池（219 個） | 敏感度（描述） |

- **K = 4**：與 F4 的因子數相同，且在原漏斗實際入選數（0–4）的範圍內。
- **檢定族**：決策族 {H1, H2} 與研究族 {H3, H4} **並列**，各自做 Holm（α = 0.05，單尾）。兩族合計，對外結論的總錯誤率約 10%，報告須揭露。其他比較只作描述。
- **補充（描述）**：Hansen (2005) SPA 檢定。集合為 8 個非基準策略（V3_TEJ、V3_TEJ_A101、LGB_SEL、LGB_SCORE、EN_SEL、EN_SCORE、ENS、LGB_SCORE_noCS），基準為 F4，以成對季差為損失差；用 `arch` 的 SPA，stationary bootstrap，平均區塊長 4 季，10,000 次，種子 20261018。`arch` 在 S0 前安裝並記錄版本；裝不了就略過，報告中註明。

## 5. 新模型設計細節（凍結後不得改）

### 5.1 前處理
1. **可選池** = 引擎的 `md.eligible[d]`（時點池 ∧ 上市滿 120 日 ∧ d 日未停牌，只用 d 日資訊；`src/engine/data.py:46`），與引擎、F4 相同。當日可選股少於 30 檔則該日不使用（不訓練、不打分）。
2. **排名映射**：每個交易日 d，只在可選池內對每個因子取平均名次 rank ∈ [1, n]（n 為該因子當日非缺值的檔數），x = 2 × (rank − 1)/(n − 1) − 1 ∈ [−1, 1]；n < 2 時記為 0。**先排名，後合併標籤**；不在可選池的列不排名、不打分。
3. **缺值**：補 0（即截面中位數，依 GKX），所有新模型一致。
4. **不使用任何跨日期的統計量**；沒有在全樣本上 fit 的 scaler、imputer 或 selector。
5. **標籤**：h=5 標籤（d+1 均價 → d+6 均價，調整後）。在當日可選池中有標籤的列內，以同一公式映射到 [−1, 1]。用排名標籤可降低極端報酬的影響，作用類似 GKX 的 Huber loss。
6. **樣本權重**：每列等權（每日的列數大致相同，約 150 列）。

### 5.2 Walk-forward 折
與 `outputs/p3/fold_manifest.csv` 相同：

| 折 | 訓練截止 | 測試窗 | 性質 |
|---|---|---|---|
| 2020 | 2019-12-31 | 2020 全年 | 正式 |
| 2021 | 2020-12-31 | 2021 全年 | 正式 |
| 2022 | 2021-12-31 | 2022 全年 | 正式 |
| 2023 | 2022-12-31 | 2023 全年 | 正式 |
| 2024 | 2023-12-31 | 2024 全年 | 正式 |
| 2025-26 | 2024-12-31 | 2025-01-01..2026-10-14 | 已查看診斷，不參與決策 |

訓練日 d 必須同時滿足：d ≥ 2018-08-01；d 不晚於 cutoff 前第 21 個交易日（同 `p3_walkforward.train_mask`，讓各方法的訓練日一致）；h=5 標籤的 `label_available_at` ≤ cutoff。每年重訓一次，訓練窗為 expanding。

### 5.3 訓練／驗證切分
- **原則（依 GKX）**：依時間順序切開、互不重疊；驗證集只用來調參；不做 K-fold；最終模型就是在子訓練集上 fit、驗證最佳的那個模型，**不再用整個訓練窗重訓**（GKX 也沒有把驗證集併回訓練）。
- **長度（本計畫自訂，不是 GKX 的規則）**：GKX 用固定 12 年並逐年往前滾動的驗證集，本資料只有 1.3–6.4 年的訓練日，無法照做。因此設驗證集 = 訓練日中最後 V 個交易日，V = max(60, round(0.25 × 訓練日數))；子訓練集 = 驗證集第一日往前推 21 個交易日以前的所有訓練日（purge）。
- **2020 折**：訓練 328 日 → V = 82，子訓練約 225 日。照實執行並報告。
- **偏誤註記**：early stopping 與網格選擇共用同一個驗證集，驗證 IC 會偏樂觀。這不影響測試期，A7 報告時會註明。

### 5.4 超參數與調參
**目標函數**：驗證期的每日 Spearman IC 平均。每日在可選池內計算預測值與 h=5 標籤的秩相關；有效檔數少於 30 的日子不計入；預測值全為常數時，當日 IC 記為 0。同分時取較簡單的設定（深度小、學習率大、α 大）。

| 模型 | 固定設定 | 網格（在驗證集上選） |
|---|---|---|
| LightGBM 4.7（LGB_SEL 與 LGB_SCORE 共用同一個模型） | `objective=regression`、`metric="None"`（只用自訂 feval，即上述每日 IC）、`min_data_in_leaf=500`、`feature_fraction=0.5`、`bagging_fraction=0.7`、`bagging_freq=1`、`lambda_l2=10`、`max_bin=63`、`seed=20261021`、`deterministic=true`、`force_col_wise=true`、`num_threads=8`、`verbosity=-1`；迭代上限 1000，early stopping 100；預測與重要度都用 `best_iteration` | `max_depth` ∈ {1, 2, 3}（`num_leaves` = 2^depth）× `learning_rate` ∈ {0.01, 0.1} |
| ElasticNet（EN_SCORE） | `l1_ratio=0.5`、`fit_intercept=True`、`precompute=False`、`tol=1e-4`、`max_iter=10000`、`selection='cyclic'`；收斂警告記入 log，不中止 | α ∈ 10^{−5, −4.75, …, −2}（13 個） |
| Lasso（EN_SEL） | `l1_ratio=1`，其他同上 | 同上 |

- 網格依據：LightGBM 參考 GKX 的 GBRT（depth 1–2、樹 1–1000、LR {0.01, 0.1}），本資料每日約 150 檔，比 Qlib 的 CSI300 範例小很多，所以採淺樹並加 depth 3 作上限。ElasticNet 參考 GKX 的 ρ = 0.5；但 GKX 的 λ ∈ (10⁻⁴, 10⁻¹) 是針對原始報酬的尺度，本計畫的標籤是 [−1, 1] 的排名（標準差約 0.58），單因子 IC 約 0.03，α = 10⁻¹ 時係數大致會全部變成 0。因此網格往下移到 10⁻⁵–10⁻²：**範圍參考 GKX，尺度不同**。
- **重要度**：最終模型（`best_iteration`）的 total gain；只取 gain > 0 的因子；並列時依因子名稱排序。

### 5.5 LGB_SEL、EN_SEL 的方向與權重
沿用 F4 與原漏斗的來源：快取 `funnel_cache.pkl` 的 `IC[("pit",5)]`，在該折 train mask 上取平均。方向取正負，權重取絕對值。平均為 0 或 NaN 的因子不納入。打分沿用 `score_from` 的公式。

### 5.6 V3_TEJ 的實作
- 以 exec 逐字載入原程式（同 `scripts/p3_walkforward.py` 的做法），**不改原檔**。
- 候選限制：原程式本來就有 `run_gates(train, detail, pool)`（`11_funnel.py:80-104`）。pool 限制 3b 關的 Holm 族與 BH 族（:97、:102），`pass3b.reindex(names).fillna(False)`（:104）讓非 pool 因子進不了第 4 關，也進不了 `pick_main_v3` 的備援。`POOL` = 237 個 TEJ 因子。
- p9 自行改寫 `inner_gate5`，在內部的 `run_gates` 也傳入 `POOL`（原版 `p3_walkforward.py:49-61` 沒有 pool 參數）。
- `MAINC` 與 `POOL` 取交集；`ROLE`、`MAINC`、`GRP`、`prior_names`、`explore_names` 在 `exec(blk)` 前依交集重建。`TT` 由 `exec(blk)` 依 `MAINC` 產生（`11_funnel_v3.py:45-47`）。
- V3_TEJ_A101：在 exec 前覆寫 `C.LOGIC` 中 `^A101_` 的角色為「主要候選」，並把 `C.logic_of` 換成可核對判斷不排除 A101 的版本（`family_group` 以全域名稱呼叫 `logic_of`，所以替換會生效），再重建上述物件。
- V3_TEJ 與 V3_TEJ_A101 **分開在不同行程執行**，避免模組的全域狀態互相干擾。
- 開跑前 assert：2018-08-01 以後，`EL_SEL`（`eligible(next_day=False)`）等於引擎的 `md.eligible`。
- 空折（選不出因子）：分數為 NaN，引擎依 Phase 5 的既有規則 fallback（`decide.py:149-156`），與 V3_WF 2020 折的處理相同；報告列出空折。EN_SEL、LGB_SEL 的空折也比照處理。

## 6. 評估與決策

### 6.1 引擎與賽季（與 Phase 5 相同）
- 引擎：`src/engine.run.simulate`，λ=1、N=22、`robust_sell_failures`=1、`fill_policy=no_vwap_no_fill`、`dividend_mode=official`、時點池、未分類公司行動以 `cash` 處理。
- 交易規則（rules-v2）：
  - 目標股數 = floor(w × 前日淨值 ÷ 前日收盤 ÷ 1000) × 1000
  - 以當日成交均價成交；手續費 0.1425%、證交稅 0.3%
  - 單檔上限：2330 為 25%，其他為 10%；持股 22 檔
  - 事前預算用漲停價，並容忍一筆賣單失敗
- 主要窗：48 季。第一個決策日是 2019-12-31，之後每 25 個交易日一季，每季從 10 億現金開始，最後一季結束於 2024-12-06。
- 診斷窗：2025-01-01..2026-10-14，共 17 季，已查看過。
- 成本敏感度：與 Phase 5 的實作相同，`buy_cost = 0.001425 + 0.003`、`sell_cost = 0.004425 + 0.003`（`p5_run_experiments.py:41`）。

### 6.2 統計
- 成對季差以 `ret` 計算（NAV = (1 + ret) × 1e9）。
- 移動區塊 bootstrap：區塊 4 季、10,000 次、種子 20261018。報告 90%／95% 信賴區間與單尾 p。
- p 值算法沿用 Phase 5：bootstrap 平均差 ≤ 0 的比例。這是百分位法，沒有以虛無假設置中，48 季下略偏寬鬆，報告時註明。
- Holm 分族執行（§4）。SPA 見 §4。

### 6.3 門檻與結論措辭（沿用 Phase 5 預註冊，不另加新條件）
**決策族（H1、H2）換策略門檻**：以下全部成立才通過。
1. 對 F4 平均季差 ≥ +0.20%，且 Holm 調整後 p < 0.05
2. 成對差 P10 ≥ −1.0%，且最差季差 ≥ −3.0%
3. 警告總數不多於 F4，且年化換手 ≤ 1.5 × F4
4. 成本 +0.3% 時，平均季差仍 > 0

兩個都通過時選 **LGB_SEL**（因子少，容易在 D-Plan 說明）。都不通過則保留 F4。

**研究族（H3、H4）門檻**：沿用 Phase 5 的「選擇機制有效」條件（`EXPERIMENT_PREREGISTRATION.md:43`）：平均 ≥ +0.20%、Holm 調整後 p < 0.05、P10 ≥ −1.0%。

**結論措辭（事先寫定）**：
| 情況 | 寫法 |
|---|---|
| H1 或 H2 通過 | 「LightGBM（直接打分／選因子）在 2020–2024 的 walk-forward 中優於 F4」 |
| H1 或 H2 未通過 | 「沒有證據顯示 LightGBM（…）優於 F4」。不得寫成「比較差」 |
| H3 通過 | 「LightGBM 直接打分優於原漏斗（不含彭博）」 |
| H4 通過 | 「LightGBM 選因子優於原漏斗（不含彭博）」 |
| H3 或 H4 未通過 | 「沒有證據顯示 LightGBM（…）優於原漏斗」 |
| 任一主要比較的 95% 信賴區間完全低於 0 | 可加寫「觀察到低於對照」；對 F4 時須註明 F4 有事後選擇優勢 |
| 描述性比較 | 只能寫「觀察到」，不得寫「有效」或「顯著」 |

**解讀限制**：
- F4 是事後選出的。
- V3_TEJ 的 v3 主要因子規則是事後修正。
- LightGBM 的設定也是在看過資料後才寫定的。

所以 H3、H4 也不是完全乾淨的比較。V3_TEJ 在 2020 折很可能是空折（V3_WF 在 2020 折也是空的），引擎會以 λ=0 建倉後不交易；因此 2020 年的 H3、H4 實際上是 LightGBM 對近似 E0 的被動部位，報告會分年列出。

### 6.4 部署
比賽在 10/27 開始。目前只有 F4 的四個因子有每日管線與一致性測試，235 個因子的即時計算並不存在。因此本計畫的任何結果都**不改動 10/27 的正式策略**；通過者只能進入之後的版本，並另外完成 TEJ 每日資料、因子一致性測試、D-Plan 說明、主動比率（AS）投影與 release。

### 6.5 診斷輸出（開封後才產生，不作決策）
逐年 IC5、前 22 檔對全池的 5 日超額、因子排名 5 日自相關、每折 LightGBM 重要度前 20、各折選出的因子、V3_TEJ 與 V3_WF 的選擇差異，以及各候選在最後一個有 ETF 快照日期的 AS 投影。

## 7. 執行步驟

**原則**：只新增檔案，不修改既有程式、設定、輸出與每日管線。重跑上限見 §8.5。所有雜湊都在換行統一為 LF、以 UTF-8 編碼後計算。

| 步驟 | 指令（在 `remediation_v1` 下） | 產出 | 前置條件 |
|---|---|---|---|
| S0 凍結計畫 | Linda 確認 → 安裝 `arch` → 計算本檔 sha256 → commit 本檔 | `outputs/p9/PLAN_SHA256.txt` | Linda 同意 |
| S1 補件與清單 | `python scripts/p9_inputs.py` | 依 §2 複製補件；`inputs_manifest.json`（含套件版本）；三份因子清單；`seasons.csv` 的 sha256 | S0 |
| S2 回歸檢驗 | `python -m pytest tests -q --ignore=tests/test_p9_audit.py`；`python scripts/p9_regression.py` | `outputs/p9/regression.json` | S1 |
| S3 流程審查 | `python -m pytest tests/test_p9_audit.py -q` | `outputs/p9/audit_pre.json`；**凍結程式雜湊** `CODE_SHA256.json`（範圍：全部 p9 程式、`src/engine/*.py`、`src/research/*.py`、V3 外部的 `.py`） | S2 全過 |
| S4 原漏斗 | `python scripts/p9_v3_tej.py --variant tej`；`python scripts/p9_v3_tej.py --variant tej_a101`（兩個行程） | 各折選擇紀錄、分數 | S3 全過 |
| S5 新模型 | `python scripts/p9_models.py` | 各折紀錄（不含任何測試窗 IC）、`scores.pkl`、`importance.csv`、`tuning.csv`（只含驗證 IC） | S3 全過 |
| S6 引擎評估（密封） | `python scripts/p9_evaluate.py --trial k` | **只寫入** `outputs/p9/sealed/trial_k/`；畫面只印進度與筆數 | S4、S5 |
| S7 事後自我檢驗 | `python scripts/p9_audit.py --trial k` | `outputs/p9/AUDIT_trial_k.json`、`.md`（不讀 `sealed/` 的績效欄位；A4 例外，只比較基準） | S6 |
| S8 開封與報告 | S7 全過才開啟 `sealed/trial_k/`；先跑 A7 與 §6.5 診斷，再由 Claude 撰寫報告 | `reports/MODEL_EXPERIMENT_RESULT_v1.md` | S7 全過 |

**R1 的 skip 規則**：只有 `tests/test_live.py` 在缺少每日快取時的整檔 skip 可以視為通過，其他 skip 一律視為失敗。

**預估時間**：
- S3 約 1–2 小時：T5、T6、T9 跑 LGB、EN 與 V3_TEJ；T7、T7+ 只跑 LGB；合計約 80–90 次整折重訓，每次包含完整調參。
- S4 約 5–15 分鐘。
- S5 約 30–60 分鐘。
- S6 約 10–20 分鐘。

全部在背景執行。**試驗紀錄**：每次執行（含失敗、作廢）都追加一列到 `outputs/p9/trial_log.csv`，欄位有時間、步驟、程式 sha256、輸入 sha256、結果、是否作廢與原因。

## 8. 流程檢驗（審查標準）

原則：
- 檢驗的對象是**訓練流程**，不是因子的好壞。
- 執行前檢驗（S2、S3）沒有全部通過，不得進入 S4–S6。
- 事後檢驗（S7）沒有全部通過，績效維持密封，該次試驗作廢。
- 每一項都寫成自動測試或腳本，輸出「通過／失敗」與證據。
- 標「追查」的項目失敗時，暫停並寫書面結論，不自動作廢。

### 8.1 執行前：回歸檢驗（S2）
| ID | 檢查 | 通過條件 |
|---|---|---|
| R1 | 既有測試 | `pytest tests --ignore=tests/test_p9_audit.py` 全部通過（含原 62 項）；skip 依 §7 的規則判定 |
| R2 | 引擎與資料 | 用既有 `wf_scores.pkl` 重跑 E0、F4、V3_WF 的 48＋17 季，`ret` 與 `outputs/p5/seasons.csv` 逐季差 < 1e-9；`seasons.csv` 的 sha256 等於 S1 記錄的值 |
| R3a | 原漏斗重現 | 不傳 `pool` 時（完整候選），各折 `gate4_selected`、`final_factors`、`weights` 與 `fold_manifest.csv` 完全相同 |
| R3b | pool 篩選正確 | 用 237 個因子跑兩種實作：(i) `pool=` 介面；(ii) 把 `names`、`Q`、`CORR` 依位置同步取子集，並重建 `prior_names`、`explore_names`。兩者每折的 3–5 關結果與最終因子逐項相同。另抽 5 個因子，比對 Q 與 CORR 子矩陣和由 RK 重算的結果（差 < 1e-6） |
| R3c | A101 覆寫生效 | V3_TEJ_A101 中，所有 A101 候選的 `ROLE` 都是主要候選且可核對；`TT` 存在且不是全部 NaN |
| R4 | 輸入雜湊 | 依 §2 的規則 |
| R5 | 計畫凍結 | 本檔的 sha256 等於 `PLAN_SHA256.txt` |

### 8.2 執行前：流程審查（S3，以 2022 折與 2024 折實測）
| ID | 類別 | 檢查 | 通過條件 |
|---|---|---|---|
| T1 | 欄位 | 新模型的輸入等於對應清單（235 或 219 個）；不含 `label*`、`SCORE*`、`*official*`、`*fwd*`、`_IN`、彭博、新聞欄位；p9 程式不讀 `deployment_metadata.csv`（AST 檢查）；V3_TEJ 的 `POOL` 等於 237 清單 | assert |
| T2 | 時間 | 每折訓練日滿足 §5.2 的三個條件；測試日全部晚於 cutoff；兩者沒有交集 | 每折 `assert_training_frame` 加自訂 assert |
| T3 | 驗證切分 | 驗證集在訓練日之內；子訓練集最後一日與驗證集第一日相隔 ≥ 21 個交易日；最終模型只用子訓練集 | assert |
| T4 | 可選池 | 排名用的列等於 `md.eligible[d]`；排名在合併標籤之前完成 | assert ＋ T5 |
| T5 | 截斷不變性 | 把 `label_available_at` 晚於 cutoff 的標籤全部設為 NaN 後重跑 → 測試窗分數逐位相同；改成隨機打亂後重跑 → 同樣相同。這也能抓到「合併標籤後才排名」與「同列標籤滲入特徵」 | 差 = 0 |
| T6 | 前綴不變性 | 在測試窗內隨機取 20 個日期 d；每次把「資訊時間晚於 d 收盤」的資料（日期 > d 的特徵，以及 `label_start_date` > d 的全部標籤，含 d 列本身的標籤）換成亂數後重跑 → d 日分數逐位相同 | 20/20 差 = 0 |
| T7 | 打亂標籤（追查） | 訓練標籤在每日截面內隨機打亂（20 個種子），其餘流程不變 → 20 次測試窗平均 IC5 的平均值，以 20 次之間的標準差算 t。檢查流程是否會產生假訊號（例如位置或日期資訊外洩），**不是**檢查特徵洩漏 | \|t\| < 2；未通過就追查 |
| T7+ | 正向對照 | 注入人造洩漏特徵 = 當列 h=5 標籤的排名 + N(0, 0.5²) 雜訊（映射到 [−1, 1] 前加入），確認三件事：(a) T5 失敗；(b) T6 失敗；(c) T8 標記它，且模型的測試 IC > 0.3。結束後移除 | (a)(b)(c) 全部觸發 |
| T8 | 因子異常（追查） | 用 p9 自己的特徵矩陣與 `labels.parquet`，只在各折**訓練期**計算單因子的每日 Spearman IC：\|IC5\| > 0.06（開發期最大約 0.053）或 \|IC1\| > 0.10 → 列為嫌疑 | 嫌疑清單為空，或每一個都已結案。結案條件：寫出因子定義（程式行號）與資料可得時間的證據，說明高 IC 的原因，寫入 `outputs/p9/suspects.md`。沒有結案的因子從新模型中排除（V3_TEJ 不變，並揭露） |
| T9 | 決定性 | 同一折重跑兩次，分數 sha256 相同 | 相同 |
| T10 | 分數範圍 | 分數只出現在各折測試窗，其他日期都是 NaN；非空折的測試窗可選股日涵蓋率 ≥ 95%（空折依 §5.6） | assert |
| T11 | 選擇不看測試 | 所有決定（超參數、K 個因子、方向、權重）只讀子訓練集、驗證集與訓練期快取 | 程式審閱 ＋ T5 ＋ T6 |

### 8.3 執行中：每折自動斷言
每折開始前，`p9_models.py` 與 `p9_v3_tej.py` 都呼叫同一個 `check_fold()`（T1–T4）。失敗就中止並寫入 trial log，不得用 try/except 略過。S5 的畫面輸出與 log 不得包含任何測試窗 IC。

### 8.4 事後自我檢驗（S7，`p9_audit.py`；Claude 跑完後必須回來執行並逐項回報）
| ID | 檢查 | 通過條件 |
|---|---|---|
| A1 | 計畫與程式未被改動 | 本檔 sha256 等於 `PLAN_SHA256.txt`；程式 sha256 等於 `CODE_SHA256.json` |
| A2 | 所有候選都跑完 | 11 個比較集合 × (48 + 17) 季，每一格都有結果；沒有季被刪除 |
| A3 | 分數範圍 | 用正式產出重做 T10 |
| A4 | 基準未變 | 本次 E0、F4、V3_WF 的季報酬與 `seasons.csv` 逐季相同 |
| A5 | 重現性 | 隨機抽一折一模型重跑，分數 sha256 相同 |
| A6 | 交易規則 | 引擎設定與 §6.1 相同（比對 `EngineConfig` 實際值、成本參數）；列出各候選的警告、無效日、取消資格季數（只列次數，不列報酬） |
| A8 | 排除因子 | 新模型的輸入不含 §3 排除的因子，也不含未結案的 T8 嫌疑因子；V3_TEJ 的 POOL 等於 237 清單 |
| A9 | 統計設定 | bootstrap 區塊 4、10,000 次、種子 20261018；決策族 {H1,H2}、研究族 {H3,H4}；SPA 設定同 §4 |
| A10 | 試驗紀錄 | trial log 完整；報告列出試驗總數、作廢次數與原因 |
| A11 | 2025–26 隔離 | 2025–26 結果只出現在「已查看診斷」，沒有參與任何選擇或決策 |
| A12 | 揭露 | 結果報告包含 §9 污染揭露、§10 統計力、§6.3 結論措辭與解讀限制、兩族並列的總錯誤率 |
| A13 | 密封 | S5、S6 的 stdout 與 log 不含任何報酬、IC 或統計量（以 regex 檢查數字欄位）；`sealed/trial_k/` 內檔案的 mtime 都落在 S6 執行期間；作廢試驗的資料夾從不開啟（記入 trial log） |

**開封後（S8）才執行**：

| ID | 檢查 | 通過條件 |
|---|---|---|
| A7 | 過擬合訊號（描述） | 每折報告 LightGBM 的子訓練 IC、驗證 IC（註明偏樂觀）、測試 IC；子訓練 IC 減測試 IC > 0.03，或測試 IC ≤ 0 的折，加以標註並在報告中說明 |

### 8.5 失敗處理與重跑上限
- 任何一項失敗：該次試驗標「作廢」並寫明原因；修正後重跑受影響的全部步驟，用新的 `trial_k`。
- **修正必須在開封前完成**：修正內容寫入 trial log，重新凍結 `CODE_SHA256.json`。
- **重跑上限：完整的 S4–S7 最多 3 次。** 第 3 次仍未通過就停止，報告「流程未能通過檢驗」，不開封。
- 開封後發現錯誤：不得只修正後重新報告；必須另開 v2 計畫，並揭露已看過 v1 的結果。

## 9. 污染揭露
1. 2020–2024 已被 V3 研究者在全期篩選中反覆查看；F4 的四因子由全期資料選出。walk-forward 只能排除「程式內」的未來資訊，不能排除研究者的選擇偏誤。
2. 2025–26 被看過多次，只作診斷。
3. Claude 在撰寫本計畫前已看過：
   - 24 個因子在 2018–2026 的逐年 IC5、前 22 檔超額與自相關（17 個 Alpha101、F4 四因子、MIN5、CORR20、MOM_12_1）
   - Phase 5 全部的季結果與成對差（`outputs/p5`）
   - `fold_factor_table.csv` 各折的關卡結果

   **V3_TEJ_A101 是看過 A101_032 的表現（t 4.5–5.6）之後才設計的**，因此只作描述。LightGBM 的設定也是在看過以上數字之後才寫定。
4. V3 原作者已做過「不含彭博」的漏斗對照（Yushan 樹 `inlcude_bloombreg/funnel_folds_main_compare.csv`、`funnel_folds_compare.csv`；舊年分塊 CV、v2 規則），所以問題 (1) 已被部分回答過。Claude 尚未開啟這兩個檔案；本實驗是以 v3 規則加 walk-forward 重做。
5. v3 主要因子規則中的家族大類與頂部條件，本身就是事後修正（§1.2）。
6. 真正的樣本外只有比賽期間（2026-10-27 起）。

## 10. 統計力與限制
- 由 Phase 5 的 `seasons.csv` 算出的成對季差標準差：F4−E0 1.29%、V3_WF−F4 1.51%、S4−F4 1.51%。48 季的平均差標準誤約 0.19–0.22%。
- 每族 2 個假設，Holm 第一步的單尾 α = 0.025（z ≈ 1.96）：
  - **顯著門檻**（檢定力約 50%）：平均差約 1.96 × SE ≈ +0.36–0.43%／季；
  - **80% 檢定力的最小可偵測效果**：2.80 × SE ≈ +0.52–0.61%／季；
  - 真實效果 +0.20% 時，檢定力約 15–19%。
- LightGBM 與 F4 的相關可能低於 V3_WF 與 F4，若如此，成對差的標準差更大，檢定力更低。
- 結論：最可能的結果是「沒有候選顯著勝過 F4」。實驗仍能回答原漏斗不含彭博時選什麼，以及 LightGBM 對原漏斗有沒有方法上的優勢（H3、H4，受 §6.3 的解讀限制）。
- 每日約 150 檔，截面小，彈性模型容易過擬合（A7）。
- 2020 折只有 328 個訓練日，模型可能不穩；照實報告。
- 組成偏誤與營收修正值的前視無法完全排除（§1.3）。noCS 只提供部分敏感度。
- 不計算 Deflated Sharpe 或 PBO（理由同 Phase 5），改為完整報告試驗數（A10）與 SPA 檢定（§4）。

## 11. 人工檢核清單（給審查者）
- [ ] 三份因子清單與排除理由（§3、`configs/p9_features_*.txt`）
- [ ] 決策族 {H1,H2}、研究族 {H3,H4} 並列，揭露總錯誤率；門檻與 Phase 5 相同（§4、§6.3）
- [ ] 調參網格與目標函數已寫定（§5.4）；驗證集只在訓練日內，最終模型不重訓（§5.3）
- [ ] `regression.json`：R1–R5 全過
- [ ] `audit_pre.json`：T1–T11 全過，T7+ 三項都觸發
- [ ] `AUDIT_trial_k.md`：A1–A6、A8–A13 全過；開封後有 A7
- [ ] trial log：試驗總數、作廢紀錄、完整重跑 ≤ 3 次
- [ ] 結果報告：污染揭露、統計力、事先寫定的結論措辭與解讀限制

## 12. 參考依據

| 主題 | 本計畫的做法 | 依據 |
|---|---|---|
| 樣本切分 | 依時間順序切分、互不重疊；驗證集只用來調參；每年重訓；expanding 訓練窗；不做 K-fold；最終模型不併入驗證集 | Gu, Kelly & Xiu (2020), *Empirical Asset Pricing via Machine Learning*, RFS 33(5)：18 年訓練、12 年驗證（固定長度、逐年滾動）、30 年測試；每年重訓；不使用交叉驗證以維持時間順序。驗證集長度 V 是本計畫自訂 |
| 前處理 | 每期截面排名映射到 [−1, 1]；缺值以截面中位數替代 | 同上（NBER 版第 25 頁註 29 與正文） |
| 超參數 | ENet ρ = 0.5；GBRT depth 1–2、1–1000 棵樹、LR {0.01, 0.1} | 同上 Table A.5（α 尺度依本資料調整，見 §5.4） |
| LightGBM 業界範例 | Qlib Alpha158＋LightGBM（CSI300，MSE、LR 0.2、210 leaves、depth 8、強 L1/L2；train 2008–2014／valid 2015–2016／test 2017–2020） | microsoft/qlib `examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml` |
| 可重現性 | `deterministic=true` 搭配 `force_col_wise` | LightGBM Parameters 文件 |
| 標籤重疊 | 訓練與測試之間 purge 至少涵蓋標籤長度；embargo 用於「測試在訓練之前」的情形 | López de Prado (2018), *Advances in Financial Machine Learning*, ch. 7 |
| 多重檢定 | 新因子的 t 門檻約 3.0；需要多重比較校正 | Harvey, Liu & Zhu (2016), RFS 29(1) |
| 分族與總錯誤率 | 主要／次要假設分族；並列時須揭露總錯誤率 | FDA *Multiple Endpoints in Clinical Trials*（2017 草案、後續定稿） |
| 「挑最好的」偏誤 | 多個候選對同一基準 | White (2000), Econometrica 68(5)；Hansen (2005), JBES 23(4)；Romano & Wolf (2005), Econometrica 73(4)；實作用 `arch` |
| 置換檢驗 | 打亂標籤建立虛無分布 | Ojala & Garriga (2010), *Permutation Tests for Studying Classifier Performance*, JMLR 11 |
| Alpha101 | 公式公開；本專案實作有修改 | Kakushadze (2016), *101 Formulaic Alphas*, Wilmott 84；`02_factors.py` |

## 附錄 A：第一輪審查對照（r2）

| 審查 | 處理 | 位置 |
|---|---|---|
| F1 輸入檔不在路徑 | 從 Yushan 樹唯讀複製，雜湊對照 | §2、R1、R4 |
| F2 只篩 names 會悄悄算錯 | 改用 `pool=` 介面；R3b、R3c | §5.6、R3 |
| F3 T7 原理與門檻錯誤 | 20 次打亂、\|t\| < 2、改為追查；加正向對照 T7+ | T7、T7+ |
| M1 可選池未定義 | 可選池 = `md.eligible[d]`；先排名後合併標籤 | §5.1、T4 |
| M2 T5、T6 範圍不足 | T5 依 `label_available_at`；T6 改為前綴不變性 | T5、T6 |
| M3 截斷檢查與組成偏誤 | 引用 `lookahead_check.csv`；排除規則；組成偏誤揭露與 noCS | §1.3、§3 |
| M4 F4 事後選擇、統計力 | 統計力數字；結論措辭 | §6.3、§10 |
| M5 族與決策規則 | 分族；刪除新增的對 E0 條件；空折依既有 fallback | §4、§5.6、§6.3 |
| M6 事實錯誤 | 修正 | §1.2、§1.3 |
| M7 自由度與重跑 | 寫定細節；密封；程式雜湊；重跑上限 | §5、§7、§8.5 |
| M8 污染揭露 | 補充 | §9 |
| m1–m10 | 各項修正 | 見 r2 |

## 附錄 B：第二輪審查對照（r3）

| 審查 | 處理 | 位置 |
|---|---|---|
| N1 缺 `official_universe_2026.csv` | 加入補件；加 `EL_SEL == md.eligible` 斷言 | §2、§5.6 |
| N2 T6 抓不到同列標籤；T7+ 觸發條件不成立 | T6 改以「資訊時間晚於 d 收盤」為界（含 d 列標籤）；T7+ 的觸發改為 T5、T6、T8；T8 改用 p9 自己的特徵與標籤；寫定雜訊大小 | T5、T6、T7+、T8 |
| N3 密封漏洞 | A7 移到開封後；S5、S7 不輸出測試 IC；每次試驗一個 `sealed/trial_k/`；A13 改為檢查 stdout/log 與 mtime | §7、§8.3、§8.4 |
| N4 H3、H4 沒有通過條件、措辭不一致 | 沿用 Phase 5「選擇機制有效」的三項門檻；措辭表分 H3、H4，未通過寫「沒有證據顯示優於」 | §6.3 |
| N5 宣稱有 gatekeeping | 改為兩族並列並揭露總錯誤率約 10%（Linda 決定） | §0、§4、§12 |
| N6 截斷排除規則、組成偏誤清單 | 規則改為差異比例 > 0.5%；組成清單補 A101_044、RET_REL_MKT20；noCS 明列 16 個 | §1.3、§3 |
| N7 LGB_SEL 可能選到 gain 為 0 的因子 | 只取 gain > 0；不足就少取；0 個視為空折 | §4、§5.4 |
| N8 early stopping 的指標 | `metric="None"` 加自訂 feval；使用 `best_iteration`；註明驗證 IC 偏樂觀 | §5.3、§5.4 |
| N9 統計力標示 | 分開寫顯著門檻、80% 最小可偵測效果、+0.20% 的檢定力 | §0、§10 |
| N10 α 網格的尺度 | 網格下移到 10⁻⁵–10⁻²，說明「範圍參考 GKX、尺度不同」；寫定 ENet 參數 | §5.4 |
| N11 執行面缺口 | pytest `--ignore`；skip 規則；程式雜湊涵蓋 engine、research、V3 外部程式；固定 `seasons.csv` 雜湊；兩個漏斗變體分行程；EN_SEL 空折 | §7、§5.6、R1、R2 |
| N12 S3 的範圍與時間 | 寫明各檢驗適用的模型與時間估計 | §7 |
| N13 H3、H4 過度宣稱「乾淨」 | 改寫解讀限制；揭露 2020 空折 | §6.3 |
| N14 措辭不對稱 | 加入信賴區間完全低於 0 時的寫法 | §6.3 |
| N15 參考依據的細節 | 寫明 GKX 的驗證集是固定 12 年滾動、V 是本計畫自訂；改引置換檢定論文與 White、Hansen、Romano–Wolf 原文；說明 Alpha101 實作有修改 | §1.2、§5.3、§12 |
| 遺漏：排名公式、每日最少檔數、樣本權重、IC 為 0 或 NaN、ENS 缺值、檢驗適用範圍、T8 結案判準、SPA 設定、成本實作、套件版本 | 全部寫定 | §5.1、§5.5、§4、§7、T8、§6.1、§2 |

## 附錄 C：參考連結

### C.1 本次網頁搜尋取得（2026-10-21）

| 主題 | 連結 | 本計畫用到的內容 |
|---|---|---|
| Gu, Kelly & Xiu (2020) | [NBER w25398（PDF）](https://www.nber.org/papers/w25398.pdf)、[NBER 摘要頁](https://nber.org/papers/w25398)、[SSRN](https://papers.ssrn.com/abstract=3159577) | 樣本切分、截面排名到 [−1, 1]、缺值補中位數、Table A.5 超參數（已讀原文 PDF 第 10、25、26、66 頁） |
| Qlib LightGBM Alpha158 | [workflow_config_lightgbm_Alpha158.yaml](https://raw.githubusercontent.com/microsoft/qlib/main/examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml) | 業界範例參數與資料切分 |
| LightGBM 參數 | [Parameters（v4.1.0）](https://lightgbm.readthedocs.io/en/v4.1.0/Parameters.html)、[Parameters（stable）](https://lightgbm.readthedocs.io/en/stable/Parameters.html) | `deterministic`、`force_col_wise` |
| Harvey, Liu & Zhu (2016) | [NBER w20592](https://www.nber.org/papers/w20592)、[SSRN](https://papers.ssrn.com/abstract=2513152) | 新因子 t 門檻約 3.0 |
| Harvey-Liu-Zhu 的後續反駁 | [arXiv 2206.15365](https://arxiv.org/pdf/2206.15365) | 參考：認為多數橫斷面可預測性發現可能為真 |
| Purge／embargo、CPCV、DSR | [Purged cross-validation（Wikipedia）](https://en.wikipedia.org/wiki/Purged_cross-validation) | 標籤重疊的處理（二手來源，原始出處為 López de Prado 2018） |
| SPA、Reality Check、StepM | [arch：Multiple comparison 文件](https://arch.readthedocs.io/en/latest/multiple-comparison/multiple-comparison-reference.html)、[On the Size Control of the Hybrid Test（arXiv 2008.02318）](https://arxiv.org/pdf/2008.02318) | 「挑最好的」偏誤、實作套件 |
| 多重終點與分族 | [RAPS：FDA 多重終點指引說明](https://www.raps.org/resource/multiple-endpoints-in-clinical-trials-fda-issues.html)、[Dmitrienko gatekeeping 簡報（NISS）](https://www.niss.org/sites/default/files/event_attachments/Alex%20Dmitrienko%27s%20slides.pdf) | 主要／次要假設分族、gatekeeping 與總錯誤率 |
| 打亂標籤的洩漏檢驗（非學術來源） | [temporalcv shuffled target test](https://temporalcv.readthedocs.io/en/stable/auto_examples/01_leakage_detection.html)、[MQL5：訓練前抓出前視偏誤](https://www.mql5.com/en/blogs/post/777715) | 只在截面內打亂、保留時間結構；全樣本標準化是常見洩漏來源 |

### C.2 原始文獻（本次搜尋未逐一開啟，依書目資訊補上，使用前請核對）

| 文獻 | 連結 |
|---|---|
| White, H. (2000). A Reality Check for Data Snooping. *Econometrica* 68(5) | [doi:10.1111/1468-0262.00152](https://doi.org/10.1111/1468-0262.00152) |
| Hansen, P. R. (2005). A Test for Superior Predictive Ability. *JBES* 23(4) | [doi:10.1198/073500105000000063](https://doi.org/10.1198/073500105000000063) |
| Romano, J. P. & Wolf, M. (2005). Stepwise Multiple Testing as Formalized Data Snooping. *Econometrica* 73(4) | [doi:10.1111/j.1468-0262.2005.00615.x](https://doi.org/10.1111/j.1468-0262.2005.00615.x) |
| Ojala, M. & Garriga, G. C. (2010). Permutation Tests for Studying Classifier Performance. *JMLR* 11 | [jmlr.org/papers/v11/ojala10a](https://jmlr.org/papers/v11/ojala10a.html) |
| Kakushadze, Z. (2016). 101 Formulaic Alphas. *Wilmott* 84 | [arXiv 1601.00991](https://arxiv.org/abs/1601.00991) |
| López de Prado, M. (2018). *Advances in Financial Machine Learning*. Wiley, ch. 7 | 書籍（無公開連結） |
| Gu, Kelly & Xiu (2020) 期刊版. *RFS* 33(5) | [doi:10.1093/rfs/hhaa009](https://doi.org/10.1093/rfs/hhaa009) |
| Harvey, Liu & Zhu (2016) 期刊版. *RFS* 29(1) | [doi:10.1093/rfs/hhv059](https://doi.org/10.1093/rfs/hhv059) |
