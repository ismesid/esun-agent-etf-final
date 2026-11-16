# P9 計畫偏離紀錄（計畫 sha256 8032daa3…721f）

## D1：R1 既有測試 64/68（2026-10-21，Linda 決定記為揭露的偏離後進入 S3）

- 計畫 §8.1 R1 要求 `pytest tests --ignore=tests/test_p9_audit.py` 全部通過。
- 實際：64 passed、4 failed（`outputs/p9/logs/S2c_01_pytest.log`）。
- 失敗的 4 項：`tests/test_live.py` 的 test_first_day_ok_and_idempotent、test_foreign_feed_missing_degrades_but_valid、test_quotes_missing_blocks_prices、test_dplan_tamper_detected。
- 原因：每日實盤管線 `src/live/factors.py:96 load_tej_revenue_yoy` 需讀 `Data Mining\tej_export\revenue_*.xlsx`（TEJ 月營收，授權資料），隊友打包時未包含（隊友回覆已說明）。
- 範圍：只涉及 `src/live`（每日實盤管線）；P9 研究流程使用的 `src/engine`、`src/research`、引擎與特徵測試全部通過。R2–R5 全部通過。
- 過程中另補：從證交所公開 API 取得 `twse_holidaySchedule_115.json`（放在 repo 根目錄 `audit_inlcude_bloombreg_2ndo\evidence\`，已加入本機 `.git/info/exclude`），使另外 8 項中的 4 項通過；並安裝 pytest、jsonschema、openpyxl、python-docx、anthropic、pyyaml、requests。
- S2 執行紀錄：第 1 次 FAIL（R1 未安裝 pytest；R3b 子集實作漏 IC/AC5 欄位，已修正），第 2 次 FAIL（只剩 R1）。

## D2：ElasticNet／Lasso 改用 `precompute=True`（2026-10-21，任何績效產生前）

- 計畫 §5.4 寫 `precompute=False`。
- 實測（S3 前的 smoke test，2020 折、子訓練 33,612 列 × 235 因子）：LightGBM 6 組網格共 28 秒；ElasticNet 13 個 α 超過 10 分鐘仍未完成（小 α 時座標下降每輪掃全部列、常跑到 max_iter=10000）。照原設定，S3 約 100 次整折重訓加 S5 會超過一天。
- 改為 `precompute=True`：座標下降改在預先計算的 Gram 矩陣（235×235）上進行，最佳化的是同一個目標函數；α 網格、l1_ratio、tol、max_iter、selection、fit_intercept 都不變；差異只在 tol 收斂容忍範圍內。輸入轉為 float64。
- 此偏離只影響 EN_SCORE、EN_SEL（描述性比較），不影響決策族與研究族（LightGBM）以及原漏斗。
- smoke test 期間只看到 2020 折的訓練／驗證資訊（LGB 驗證 IC、選出的因子），沒有任何測試窗輸出。
