# 協助執行說明：04 遮名組＋Opus 比較

> **⚠ 2026-11-18 00:38 起暫停，請不要執行。** 洩漏檢查猜中 40/50（門檻 20%），遮名判定失效；是否修遮名後重跑由 Linda 決定，屆時會更新本檔。

> 給 guaisme 與其 AI 助手。請**完整讀完再動手**，只照本檔的步驟做。
> 負責人：Linda Lin。有任何不符合本檔描述的情況（檔案雜湊不對、程式報錯、洩漏檢查失敗），**停下來回報 Linda**，不要自行修改程式或規格。

## 這是什麼實驗、你要做哪一段

04 把每檔股票最近 30 天的公告與新聞交給 Claude Sonnet 5.5，請它預測接下來股價漲或跌，再用事後報酬評分。設計與判定規則已在跑之前寫死（見本資料夾 `README.md`），不能改。

工作分兩邊，**互不重疊**：

| | Linda（帳號 2） | 你 |
|---|---|---|
| 04 不遮名組 1,053 筆 | ✔ | |
| 04 洩漏檢查 50 筆 | ✔（11/18 00:31 起） | |
| **04 遮名組 1,053 筆** | | ✔ 第一優先 |
| **04 Opus 比較 50 筆 × 2 組** | | ✔ 遮名組跑完才做 |

**停止時間：2026-11-19 03:00（台灣時間）**。到時不論跑到哪都停；程式會依固定的隨機順序跑，停在哪裡都可以分析。

## 需要的額度（請先確認你的帳號夠用）

- 遮名組：1,053 次呼叫，每次輸入約 1.6 萬 token，**合計約 1,700 萬 token**（Sonnet 5.5）。
- Opus 比較：100 次呼叫，約 160 萬 token（Opus 5.5，額度消耗比 Sonnet 重）。
- 換算（Linda 的 Claude Pro 實測，僅供參考）：一個 5 小時窗口約 370 萬 token、約占每週額度 8%。所以遮名組約需 **4～5 個 5 小時窗口、每週額度約 40%**；加上 Opus 約再 6～10%。Max 方案會快很多。
- 每次呼叫約 5 秒，額度才是瓶頸；額度用完時程式會每 20 分鐘自動重試，不用盯著。

## 步驟

### 1. 準備（約 10 分鐘）

```bash
git clone https://github.com/ismesid/esun-agent-etf-final.git
cd esun-agent-etf-final
git checkout -b teammate/04-masked
pip install pandas pyarrow numpy scipy
```

- 安裝並登入 Claude Code CLI（`claude` 指令可用、已用你的訂閱帳號登入）。若 `claude` 不在 PATH，設定環境變數 `CLAUDE_BIN` 指向執行檔。
- 從 Linda 分享的雲端硬碟下載 `units.parquet`，放到 **`data/derived/progress_report_2/04/units.parquet`**（`data/` 不進 git，資料夾不存在就建立）。
- 驗證雜湊，必須完全相同，不同就停下來回報：
  ```bash
  python -c "import hashlib;print(hashlib.sha256(open('data/derived/progress_report_2/04/units.parquet','rb').read()).hexdigest())"
  ```
  應為：`45b5b60c68e90936bf5a8d6177da22b4ec0b44046a6589cd32686a93fa9d0ac8`

### 2. 確認洩漏檢查通過（11/18 00:45 之後）

```bash
git pull origin main
cat analysis/progress_report_2/04_event_expectation/leak_status.txt
```

- 內容是 `ok` → 繼續第 3 步。
- 內容以 `fail` 開頭，或檔案還不存在 → **不要跑遮名組**，等 Linda 通知。

### 3. 跑遮名組（在 `analysis/progress_report_2/04_event_expectation/` 資料夾內）

```bash
cd analysis/progress_report_2/04_event_expectation
python -u step4_call.py queue --group masked --start 0 --end 1053 --wait --until "2026-11-19 03:00" >> masked_run.log 2>&1
```

- 中斷了就**重跑同一行**，已完成的會自動跳過。
- **不要**改 `--start`、跳過任何一筆、或改順序。
- **跑完前不要打開結果看方向**（規格要求停跑前不看結果）；只看 log 有沒有「失敗」字樣。

### 4. 遮名組全部跑完、而且還沒到 03:00，才跑 Opus

```bash
python -u step4_call.py opus --prompt v1 --wait --until "2026-11-19 03:00" >> opus_run.log 2>&1
```

### 5. 交回結果（03:00 停止後，或全部跑完時）

```bash
python export_results.py test_sonnet_v1/masked test_opus_v1
git add results/
git commit -m "04：遮名組與 Opus 結果（協助執行）"
git push -u origin teammate/04-masked
```

然後通知 Linda。

## 規矩（請 AI 助手嚴格遵守）

1. **只新增** `analysis/progress_report_2/04_event_expectation/results/` 底下的檔案；本機的 `masked_run.log`、`opus_run.log` 不要 commit。不修改、不刪除、不格式化 repo 裡任何其他檔案。
2. 不改程式、提示詞（`prompts/v1.txt`）、`test_order.csv`、README。程式報錯就停下來回報。
3. 只推 `teammate/04-masked` 分支，**不要推 main**、不要 merge、不要 rebase main。
4. 不要上傳 `data/` 底下任何檔案。
5. 不要分析或解讀結果；分析由 Linda 用 `step5_analyze.py` 做。
