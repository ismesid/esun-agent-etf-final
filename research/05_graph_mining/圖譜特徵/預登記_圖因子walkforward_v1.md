# 預登記：圖因子加進 F4 的 walk-forward（v1）

> 2026-10-19 寫。**在算出任何圖因子與時點正確池報酬的關係、跑出任何 F4＋圖的模擬之前寫成。**使用者：「因為有不同的因子，所以也要重新 walk forward 一次，看看圖探勘的三個因子有沒有用」。規格由 Claude 代為決定。
> 可執行的規格就是 [wf_graph.py](wf_graph.py)；本檔與程式不一致時，以本檔為準並視為程式錯誤。
> **凍結時點**：W1、W2 重現閘門（§4）通過後、第一次完整執行前，把本檔的 SHA-256 寫進 `outputs/wf_v1/PREREG_SHA256.txt`。凍結前只允許為了「載入隊友的檔案」與「通過 W1、W2」修改程式，每次修改記在 §9；這些修改不會看到任何圖因子的結果（W1、W2 只用 F4）。

## 0. 一句話

在 guaisme 的 `remediation_v1` 引擎裡，用和 F4 **完全相同**的 walk-forward 程序（每折以訓練期 |IC5| 當權重、時點正確池、48 季、同一套成本與規則），比較 **F4** 與 **F4＋三個圖因子（F4G）**，並用「打亂圖因子值、保留覆蓋」的安慰劑排除「有沒有圖因子」本身帶來的假增益。

## 1. 已經看過什麼

| 看過 | 內容 | 影響 |
|---|---|---|
| 圖特徵檢定 v1–v3（150 檔、Fama–MacBeth 斜率） | `tech_peer`、`group_peer`、`supply_down_r5` 通過；後者是事後提出 | 三個因子是看過這些結果才選的；方向（＋）也來自它們 |
| 圖特徵檢定 v4（另一個 session，10/19 下午完成；本檔初版與 `export_wf_factors.py` 寫成之後才看到） | 年報補到 FY2012 後（`integration_v3`），`supply_down_r5` 為 +0.0117、t＝+2.71（v3 用 `integration_v2` 時 t＝+3.52）；`text_peer` 弱證據；帳本累計 60 | **本實驗仍用 `integration_v2`**：那是三個因子通過時的邊，也是看到 v4 之前就定下的；v3 邊的 `supply_down_r5` 較弱，照實揭露 |
| remediation_v1 的 p3、p5 結果 | F4 對 λ=0（E0）每季 +0.71%（48 季、Holm p＜0.001）；每折 F4 的 IC5_train（`fold_factor_table.csv`） | 基準的表現已知 |
| 260 檔的圖因子覆蓋（只數格子，[export_wf_factors.py](export_wf_factors.py)） | 2020–2024 每天有值的檔數：官方 150 檔 `tech_peer` 75–83、`group_peer` 66–71、`supply_down_r5` 49–62；另外 110 檔分別只有 11–15、20–23、5–8 | **覆蓋明顯偏向 2026 年那 150 檔**（邊是圍繞它們建的），見 §8 第 1 點 |
| 合成資料自檢（`tests/test_wf_graph.py`） | 植入的圖訊號在引擎裡勝過 F4 與打亂版；打亂版不勝過 F4 | 只驗證接線 |

**沒看過**：圖因子在時點正確池上與標籤的任何關係（IC）、任何 F4G 或變體的模擬結果。

## 2. 規格

| 項目 | 內容 |
|---|---|
| 策略 | **F4**（DY、F_HOLD、REV_YOY_Z、CNTD60）、**F4G**（F4＋`tech_peer`、`group_peer`、`supply_down_r5`）；次要：F4＋各一個圖因子（3 個）；對照：E0（λ=0）、F4G 安慰劑 |
| 圖因子定義 | 與檢定時相同（[圖探勘交付文件](../圖探勘交付文件.md) §3）；邊 `integration_v2`（其 `tech_peer`、`same_group` 與 v1 逐列相同）；殘差 `values_long`；只到 2024-12-31 |
| 日期 | 我們的 t 列放到 `asof_date`＝t 的前一交易日，對上 remediation_v1 的 `date＝d`（標籤從 d+1 起）。檔案：`outputs/graph_factors_wf_v1.parquet` |
| 股票池 | remediation_v1 的 `load_market("pit", "cash")`：每年 7 月底名單的時點正確池（2018-08 起）、上市滿 120 日、當日未停牌 |
| 折 | `fold_manifest.csv` 的 5 個正式折（測試年 2020–2024，截止＝前一年 12-31）。**2025–26 的「已查看」折不跑**：那是圖因子的終審窗，另依 S0 登記 |
| 權重 | F4 四個：`fold_factor_table.csv` 的 \|IC5_train\|（他們的值，不改）。圖因子：同一批訓練列（d ≥ 2018-08-01 且 d ≤ 截止日索引 − 21）上的 \|IC5\|，IC5＝每日橫斷面 Spearman（可選池、兩者都有值、至少 3 檔）的平均，標籤＝`labels.parquet` 的 h=5 |
| 方向 | 全部 +1（F4 照他們的 `FIXED_SIGN`；圖因子照 v1–v3 的結果）。訓練期 IC 為負也照 \|IC\| 給權重、方向不變（與 F4 規則一致，會揭露） |
| 分數 | remediation_v1 `score_from_factors` 的一般化：每個因子在可選池中有值者的百分位排名 → z＝(r − 0.5)／0.2887；對該股有的因子加權平均；有值因子的權重合計 < 總權重一半 → 缺 |
| 引擎 | `EngineConfig(lam=1.0, n=22, robust_sell_failures=1)`、官方股利、取消資格即停；成本照預設（買 0.1425%、賣 0.4425%） |
| 窗口 | p5 的 MAIN：2019-12-31 起每 25 個交易日一季，到 2024-12-31，48 季 |
| 統計 | 成對季差 F4G − F4；p5 的區塊 bootstrap（B＝10000、區塊 4、種子 20261018），單尾 p＝P(平均 ≤ 0)；前 24 季、後 24 季各自的平均差 |
| 安慰劑 | 每個測試日，把圖因子的值在「可選且有值」的股票之間隨機重排（覆蓋與權重完全不變），重跑 F4G；40 次，種子 20261019；p_placebo＝(1＋安慰劑平均差 ≥ 真實平均差的次數)／41 |

## 3. 凍結的輸入（SHA-256）

| 檔案 | SHA-256 |
|---|---|
| `outputs/graph_factors_wf_v1.parquet` | `9953bed1a9b29dacef8c439e5ebbbf05793642b446bd1dcf0f52b649b50b4075` |
| `integration_v2/edges_all.csv` | `c54737b7d3fed4154ead2dfe2880e3b88427e693cd590619ecec499d5d932b9e` |
| `values_long/residual_return.parquet` | `c64866befa99e7c97d358355505a9dc91c32189432d9c39735a8a6d6c505ea9f` |
| `export_wf_factors.py` | `be1f185b0622b4885060df6c0d45cb7c0e983b582813ba51fb0e4a7ee2ba6abc` |
| `wf_graph.py` | `dc2658e21595caed8751db2ca57db1f5872cf06a8c004c777016c76f5d2a83bf` |
| `panel.pkl`（重建，`TZZ/系統建置/`） | `56d0eb1ef838274a420998e55b82c9c9c96806ececbafb9d35b5bb2ac898ae9e` |
| `pit_universe.csv`（由交接檔反推） | `9bbd56ef497d1f34aef7faa115d8c4f09bd19daf127e975a95caf2a9ca4d01d3` |
| `official_universe_2026.csv` | `2baa26afdfce85388deb3617ace277683f653520d786501dcd84b10567bfac48` |
| `p2_market_extra.pkl`（guaisme 的 zip） | `2c9b0a62edb3c22a623254971a6321ce618880aaa0560b07ca0dfded4314ce23` |
| `predictors_2018–2026.parquet`（依檔名排序串接） | `57bbf8cc763d138a430b576790e0888ba8c7a35627106767f000acea6f146cde` |
| `labels.parquet` | `b07b9bf5865c85c5fcb522748bd703d222e9924394b5c251a459a1a39f92323d` |
| `p2_corpaction_events.csv` | `adc6136fa064ac21c7cf78161815e3326446df760bd7febc46dc9e674a7d7fef` |
| `p3/fold_manifest.csv`、`p3/fold_factor_table.csv`、`p5/seasons.csv` | `981d8c03…50a1`、`189ee853…134c`、`0e43a3f6…ce91` |
| `src/engine/` data、decide、market、run、settle、snapshot | `180031ad…`、`59d7d379…`、`af948c3e…`、`f97d9932…`、`62880c22…`、`7844348b…`（repo checkout，LF 換行） |

## 4. 重現閘門（只用 F4，不看任何圖因子結果）

| 閘門 | 內容 | 通過條件 |
|---|---|---|
| W1 | 我們重建的 F4 分數與 E0，在他們的引擎跑 48 季 | 每季報酬與 `outputs/p5/seasons.csv` 相同（\|差\| < 1e-9），季數相同 |
| W2 | 我們的 IC5 算 DY、F_HOLD、CNTD60 在 5 折的訓練期（驗證 IC 的算法）；REV_YOY_Z 只報告不卡關（§9） | 與 `fold_factor_table.csv` 的 IC5_train 相差 < 1e-9 |

任何一個不過 → **停止，不跑圖因子**，回報差異。允許的修正只有：載入方式、IC 的實作細節（例如每日最少檔數、缺值處理）**以重現 F4 的 IC5_train 為唯一目標**；修正不得參考任何圖因子的數字。

## 5. 判定規則

「圖因子在 F4 之上有增益」＝ 下列**全部**成立：

1. W1、W2 通過（否則結論為「無法判定」）。
2. F4G − F4 的平均季差 > 0，且區塊 bootstrap 單尾 p < 0.05。
3. 安慰劑 p_placebo < 0.05（增益來自圖因子的值，不是來自覆蓋模式）。
4. 前 24 季與後 24 季的平均差都 > 0。
5. F4G 在 48 季中沒有任何警告或取消資格。

另外報告（不影響判定）：F4G − E0；三個單因子變體 − F4（Holm 校正）；換手比 F4G／F4；各折的圖因子權重與覆蓋（官方 150 檔 vs 其他）。p 是否低於團隊層級門檻 0.05／64 ≈ 0.00078 也一併標示；只過 0.05 不過團隊門檻＝**弱證據**。

通過也**不等於**可以上線：還要 (a) 終審窗（2025 以後）依 S0 登記再驗、(b) guaisme 同意並在他的 repo 另開版本、(c) 勝過 λ=0 基準（MODEL_TEAM_HANDOFF 的規則）。不通過 → 圖因子維持研究模式。

## 6. 試驗次數

圖特徵帳本 60 → **64**（主要 1＋次要 3；安慰劑與 E0 比較不計）。初版寫 58 → 62，是因為當時還不知道 v4 已經加了 2 次。remediation_v1 的 p5 有自己的家族，本實驗不改他們的帳本，但結果要告訴他們。

## 7. 預期

- 不知道會不會通過。F4 四個因子的訓練期 IC5 約 0.023–0.038；圖因子在 150 檔上的 Rank IC 約 0.006–0.017，權重會比 F4 小；而且每天只有約一半股票有圖因子。預期增益小，48 季可能不夠看出來。
- 若通過，最可能的來源是 `group_peer` 與 `tech_peer`（覆蓋較高）。

## 8. 限制（先寫下來）

1. **覆蓋帶著事後名單資訊。**邊是圍繞 2026 年 150 檔建的，所以在 2020 年的時點正確池裡，「有沒有圖因子」幾乎等於「後來有沒有進 2026 年名單」，而後來進名單的股票事後表現較好（選樣偏誤）。分數只在有值者之間排名、缺的因子不計入平均，不會直接加分，但會改變這些股票分數的分散程度。**所以第 3 條安慰劑是必要條件**：打亂值、保留覆蓋，若增益還在，就是覆蓋造成的。
2. 時點正確池假設是官方 150 檔＋TEJ 匯出的 110 檔；`md.codes` 中不在這 260 檔的股票沒有圖因子（執行時報數字）。
3. 圖因子的 IC5 由我們的程式算；只能用 W2 確認它和他們算 F4 的方式一致。
4. 2025–26 不跑：F4 的 2025–26 已被看過，圖因子的 2025–26 是終審窗。
5. 引擎參數、λ、持股數、成本都沿用 F4 的，不為圖因子調整。

## 9. 結果會寫去哪、修訂紀錄

- 輸出：`outputs/wf_v1/`（`W1_season_replication.csv`、`W2_ic5_replication.csv`、`weights_by_fold.csv`、`seasons.csv`、`pairs.csv`、`placebo.csv`、`coverage_by_fold.csv`、`summary.json`、`run.log`）；解讀另寫 `圖因子walkforward結果_v1.md`。
- 執行：需要 guaisme 的打包檔（在我們的機器上，把 `remediation_v1` 放在 `<ROOT>\examination\remediation_v1`、打包檔解壓到 `<ROOT>`），或請 guaisme 在他的機器上跑 `python wf_graph.py --rv <他的 remediation_v1>`。
- 修訂紀錄：
  - 2026-10-19：初版（未凍結）。
  - 2026-10-19：載入修正（未看任何結果）。使用者決定之後全部在 E2546 的機器上跑；隊友程式從自己的路徑往上推算外部輸入，所以要用目錄連結（junction）重建他的資料夾結構。`wf_graph.py` 原本用 `Path.resolve()`，會穿過連結找錯位置，改成 `os.path.abspath`。
  - 2026-10-19：得知 v4 完成（§1 補一列），帳本基準改 60、門檻改 0.05／64。規格、邊、程式都不變。凍結輸入的三個雜湊在此時重新核對過，相同。
  - 2026-10-19 晚：**外部輸入改為自己重建**（使用者同意）：`panel.pkl` 由 TEJ 匯出重建、`pit_universe.csv` 由交接檔反推、交易日曆向證交所下載（`TZZ/系統建置/`）。`verify_rv1_inputs.py` 全部通過：DY 與 1、5 日標籤逐格相同（29.9 萬格，最大差 0），CNTD60 99.998% 相同。
  - 2026-10-19 晚：**W2 規則修正（第一次 `--check-only` 之後、還沒算任何圖因子結果）**。W1 通過（F4、E0 的 48 季與 p5 相差 < 1e-16）。W2 原規則（F4 四個因子差 < 5e-4）不過：DY、F_HOLD、CNTD60 在 5 折都相差 < 1e-16，只有 REV_YOY_Z 相差 0.0014、0.0008、0.0006、0.0005、0.0004（2020→2024 折）。差 × 訓練天數在 5 折幾乎相同（0.471、0.477、0.481、0.481、0.480），表示差異固定在第一折的訓練列（2018-08～2019-12）裡，是交接檔的 REV_YOY_Z 與他研究時用的值在這段不同（2018-08 交接檔覆蓋只有 77%），不是 IC 算法不同；改 IC 實作修不好。W2 的目的是驗證 IC 算法（用來算圖因子權重），所以改為只用三個值相同的因子把關、門檻收緊到 1e-9，REV_YOY_Z 照列不卡關。F4 的權重本來就用他的 `fold_factor_table`，不受影響。
