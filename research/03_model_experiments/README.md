# 模型實驗 P9–P12（Linda Lin）

問題：F4 是從 235 個候選因子篩出的四因子，用歷史 IC 加權。**有沒有更好的挑因子或加權方式？**

每一輪都照同一個流程：先凍結計畫（記 sha256），再凍結程式，然後跑一次密封評估，最後才開封看結果。作廢的試驗保留紀錄但不開啟。

| 輪 | 計畫 | 結果 |
|---|---|---|
| v1（P9）：機器學習挑因子、機器學習直接打分 vs F4 | [reports/MODEL_EXPERIMENT_PLAN_v1.md](reports/MODEL_EXPERIMENT_PLAN_v1.md) | [reports/MODEL_EXPERIMENT_RESULT_v1.md](reports/MODEL_EXPERIMENT_RESULT_v1.md) |
| v2（P10）：近期加權、換手控制 | [reports/MODEL_EXPERIMENT_PLAN_v2.md](reports/MODEL_EXPERIMENT_PLAN_v2.md) | [reports/MODEL_EXPERIMENT_RESULT_v2.md](reports/MODEL_EXPERIMENT_RESULT_v2.md)、[v2_C](reports/MODEL_EXPERIMENT_RESULT_v2_C.md) |
| v3（P11）：LightGBM 交易時機疊加 | [reports/MODEL_EXPERIMENT_PLAN_v3.md](reports/MODEL_EXPERIMENT_PLAN_v3.md) | [reports/MODEL_EXPERIMENT_RESULT_v3.md](reports/MODEL_EXPERIMENT_RESULT_v3.md) |
| P12：激進程度分析 | — | [reports/AGGRESSION_ANALYSIS.md](reports/AGGRESSION_ANALYSIS.md) |

## 資料夾

| 位置 | 內容 |
|---|---|
| `reports/` | 計畫與結果報告 |
| `scripts/`、`src/research/`、`tests/`、`configs/` | 實驗程式 |
| `outputs/p9`–`p12/` | 檢驗紀錄、密封結果（`sealed/`）、試驗日誌 |

`sealed/trial_1/` 是作廢的試驗，從未開啟，原因寫在各輪結果報告裡。有效的是 `trial_2`（P10 是 `A_trial_1`、`C_trial_1`）。

## 怎麼重跑

這些檔案原本是疊加在 `remediation_v1/` 上執行的（引擎版本是舊 repo commit `a1e110f`）。程式裡的 sha256 凍結檢查是針對原始路徑，所以**不要在這裡改路徑**。要重跑的話，到舊 repo 切到 `linda/model-experiments-p9-p12` 分支，在 `remediation_v1/` 底下執行。輸入資料（TEJ 面板等）放在本機 `data/`。
