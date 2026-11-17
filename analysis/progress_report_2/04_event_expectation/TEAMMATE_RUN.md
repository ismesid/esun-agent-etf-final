# 協助執行說明：04 遮名組（v2）＋Opus 比較

> 給 guaisme 與其 AI 助手。請**完整讀完再動手**，只照本檔的步驟做。
> 負責人：Linda Lin。有任何不符合本檔描述的情況（檔案雜湊不對、程式報錯），**停下來回報 Linda**，不要自行修改程式或規格。
> 11/18 更新：第一版遮名的洩漏檢查猜中 40/50，判定失效（`leak_status.txt`）。改用加強版「遮名 v2」，**由你先重跑洩漏檢查，通過才跑遮名組**。

## 這是什麼實驗、你要做哪一段

04 把每檔股票最近 30 天的公告與新聞交給 Claude Sonnet 5.5，請它預測接下來股價漲或跌，再用事後報酬評分。設計與判定規則已在跑之前寫死（見本資料夾 `README.md`），不能改。

| | Linda（帳號 2） | 你 |
|---|---|---|
| 04 不遮名組 1,053 筆 | ✔ | |
| **洩漏檢查 v3（50 筆）** | | ✔ 第一步 |
| **遮名組 v2（1,053 筆，跑多少算多少）** | | ✔ 洩漏檢查通過才跑 |
| **Opus 比較 50 筆 × 2 組** | | ✔ 遮名組全部跑完、還有時間才做 |

**停止時間：2026-11-19 03:00（台灣時間）**。到時不論跑到哪都停；程式依固定的隨機順序跑，停在哪裡都可以分析。

## 需要的額度

- 洩漏檢查：50 次，約 85 萬 token（Pro 每週額度約 2%）。
- 遮名組：每筆約 1.6 萬 token；全部 1,053 筆約 1,700 萬 token。Pro 一個 5 小時窗口約 370 萬 token（約 230 筆、每週額度約 8%）。**跑不完沒關係**，跑多少算多少。
- 額度用完時程式每 20 分鐘自動重試，不用盯著；電腦不要睡眠。

## 步驟

### 1. 準備（約 10 分鐘）

```bash
git clone https://github.com/ismesid/esun-agent-etf-final.git
cd esun-agent-etf-final
git checkout -b teammate/04-masked
pip install pandas pyarrow numpy scipy
```

- 安裝並登入 Claude Code CLI（`claude` 指令可用）。若 `claude` 不在 PATH，設定環境變數 `CLAUDE_BIN` 指向執行檔。
- 從 Linda 分享的雲端硬碟下載**兩個**檔案，放到 `data/derived/progress_report_2/04/`（`data/` 不進 git，資料夾不存在就建立）：
  - `units.parquet`
  - `units_masked_v2.parquet`
- 驗證雜湊，必須完全相同，不同就停下來回報：
  ```bash
  python -c "import hashlib;[print(f, hashlib.sha256(open('data/derived/progress_report_2/04/'+f,'rb').read()).hexdigest()) for f in ('units.parquet','units_masked_v2.parquet')]"
  ```
  - `units.parquet`：`45b5b60c68e90936bf5a8d6177da22b4ec0b44046a6589cd32686a93fa9d0ac8`
  - `units_masked_v2.parquet`：`1f3e718bcd6f50b9aa7f6c5fa1fa067ebf6ddc5f3120e7eeeba88af58e89380f`

### 2. 洩漏檢查 v3（在 `analysis/progress_report_2/04_event_expectation/` 資料夾內）

```bash
cd analysis/progress_report_2/04_event_expectation
python -u step4_call.py leak --mask v2 --wait --until "2026-11-19 03:00" >> leak_v3_run.log 2>&1
python leak_check.py leak_v3
```

- 最後一行印出 `ok` → 繼續第 3 步。
- 印出 `fail k/50` → **不要跑遮名組**，直接跳到第 5 步交回洩漏結果，並通知 Linda。

### 3. 跑遮名組 v2

```bash
python -u step4_call.py queue --group masked_v2 --start 0 --end 1053 --wait --until "2026-11-19 03:00" >> masked_run.log 2>&1
```

- 中斷了就**重跑同一行**，已完成的會自動跳過。
- **不要**改 `--start`、跳過任何一筆、或改順序。
- **跑完前不要打開結果看方向**；只看 log 有沒有「失敗」字樣。

### 4. 遮名組全部跑完、而且還沒到 03:00，才跑 Opus

```bash
python -u step4_call.py opus --mask v2 --prompt v1 --wait --until "2026-11-19 03:00" >> opus_run.log 2>&1
```

### 5. 交回結果（03:00 停止後，或全部跑完時，或洩漏檢查 fail 時）

```bash
python export_results.py leak_v3 test_sonnet_v1/masked_v2 test_opus_v1
git add results/ leak_status_leak_v3.txt
git commit -m "04：洩漏檢查 v3、遮名組 v2 與 Opus 結果（協助執行）"
git push -u origin teammate/04-masked
```

然後通知 Linda。

## 規矩（請 AI 助手嚴格遵守）

1. **只新增** `analysis/progress_report_2/04_event_expectation/results/` 底下的檔案與 `leak_status_leak_v3.txt`；本機的 `*_run.log` 不要 commit。不修改、不刪除、不格式化 repo 裡任何其他檔案。
2. 不改程式、提示詞（`prompts/v1.txt`）、`test_order.csv`、`companies_short.json`、README。程式報錯就停下來回報。
3. 只推 `teammate/04-masked` 分支，**不要推 main**、不要 merge、不要 rebase main。
4. 不要上傳 `data/` 底下任何檔案。
5. 不要分析或解讀結果；分析由 Linda 用 `step5_analyze.py` 做。
