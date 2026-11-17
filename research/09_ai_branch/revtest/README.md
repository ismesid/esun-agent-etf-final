# 月營收方向題（hybrid 第一層驗證）

規格與判定標準：`PREREG.md`（2026-11-09 跑之前寫死；`FROZEN.sha256` 是提示詞、schema、輸入組裝程式的雜湊）。

```
python -X utf8 revtest\run.py --tag sonnet      # 4 個決定日，可續跑
python -X utf8 revtest\run.py --tag opus
python -X utf8 revtest\evaluate.py               # 11/11 以後（10 月營收公布齊）→ reports\verdict.md
python -X utf8 -m pytest -q tests\test_revtest.py   # 防偷看
```
（python = C:\Users\E2546\AppData\Local\Python\bin\python.exe）

- 資料：月營收同正式系統（`daily._rev_history`）；新聞用 `cache\cnyes`（已補到 6/28）。
- 隔離同組 B（`run_cli.call`，`--tools ""`，空資料夾 cwd）。
- `evaluate.py` 若 10 月營收少於 145 檔會拒絕判定；刪掉 `cache\rev_2026-11-11.pkl` 再跑。

## 結果與偏離紀錄（2026-11-17）
- 判定：**未通過**（`reports\verdict.md`）。Sonnet 582 個預測命中 83.0%，B1 延續 81.1%（AI 對 B1 錯 39／B1 對 AI 錯 28，p = 0.111）；引用 20/22 < 95%。Opus 參考：82.1%，引用 38/38。
- 偏離 1：7–9 月於 11/09 提前計算（`early_eval.py` → `reports\early_jul_sep.txt`）；當時 10 月預測已鎖住（`FROZEN.sha256`、各 `meta.json`）。
- 偏離 2：答案資料日 `EVAL_ASOF` 原訂 11-11，當天官方 OpenAPI 只有 49 檔 10 月營收 → 改 11-16。
- 偏離 3：`MIN_COVER` 原訂 145 → 137。11 家金控與 6919、3718 的 10 月營收不在官方 OpenAPI 營收資料（9 月以前由 TEJ 提供），依 PREREG「答案算不出就排除」。
- 探索（非判定）：`diag_info.py`——延續猜錯的 77 個反轉，AI 抓到 29 個，新聞多寡與抓到率無關。
