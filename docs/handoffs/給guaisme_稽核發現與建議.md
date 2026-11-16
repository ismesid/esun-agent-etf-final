# 給 guaisme：remediation_v1 稽核發現與建議（2026-10-19）

> 圖探勘組（E2546）寫。**我們沒有改你的任何程式**；以下都要你決定改不改。之後每日流程會在 E2546 的機器上跑，你那台當備援。
> 怎麼核對的：我們在 E2546 的機器重建了你 repo 外的輸入（`panel.pkl` 由 TEJ 匯出重建，與你交接檔的 DY、標籤逐格相同），離線重跑 10/19 dry-run，委託 sha256 與你的四次 dry-run 相同（`6ddb5d78…`）；你的 68 項測試在這台過 67 項（失敗的那項需要 `funnel_result.pkl`）。另外派了一個沒有背景的 Agent 獨立稽核（只讀、不連網、不呼叫 API）。標「實測」的是實際跑過；標「讀碼」的是只讀程式碼推論。

## 要修的（依嚴重度）

| # | 問題 | 位置 | 證據 | 建議 |
|---|---|---|---|---|
| 1 | **外資持股表（MI_QFIIS）缺時，所有上市股變成不可選** | `src/live/factors.py:69`（上市股發行股數只來自 QFIIS）、`src/live/daily.py:127`（可選池要求市值 > 0） | 實測：首日（無持股）只缺 `twse_qfiis` → DEGRADED、22 檔**全是櫃買股**、自檢全過＝**可以送出**；持 22 檔時 → 要賣光 21 檔上市股，自檢擋下（BLOCKED_SELFCHECK），當晚交不出。RUNBOOK 寫「F_HOLD z=0、DEGRADED」與實際不符 | 發行股數缺時沿用前一日；可選池比前一日縮水 > 30% 就 BLOCK；補「有持股」的測試。我們的一鍵腳本已先擋：備註含 `qfii` 就不放進送件資料夾 |
| 2 | **LLM 文字層的防捏造數字檢查擋不住新數字** | `src/live/llm.py:47-51`（`_num_ok`：整數 ±0.5、×100、÷100） | 實測：用 10/19 D-Plan 的 321 個允許數字，「預期下月上漲 15%」「目標報酬 12%」「預期年化報酬 8%」「上漲 99%」都通過，只有 63% 被擋。已產生的兩份 LLM 版 D-Plan 逐欄比對沒有捏造 | 數字要對到「該欄位對應的事實」（同股票、同指標、同位數），不要用全域集合加容差。在修好前，我們的一鍵腳本預設**不用** `--llm` |
| 3 | D-Plan 出清／新建倉的理由，和引擎實際規則不一致 | `src/live/dplan.py:57,59,74`（用綜合分數排名），`src/engine/decide.py:108`（用傾斜權重排名） | 實測：分數排第 5、傾斜排第 46 的持股被出清，理由寫「排名 5 已跌出續抱緩衝（前 32 名）」 | 文字改用傾斜權重排名，或寫明是傾斜排名 |
| 4 | `fetch(refresh=True)` 會用任何「200 且 > 50 bytes」的回應覆蓋好的快取 | `src/live/feeds.py:63-92` | 讀碼。晚上抓一次、清晨再跑一次時，若交易所回「查無資料」或限流頁，好快取會被洗掉，sha 也跟著更新 | 解析成功才覆蓋；失敗保留舊檔 |
| 5 | 自檢第 5 項寫死通過；沒有比對資料包收盤價與行情收盤價 | `src/live/dplan.py:135` | 讀碼 | 至少逐檔比對 DataPack `close_price` 與行情收盤，差太多就 BLOCK |
| 6 | 上市股「無償配股率」單位未驗證 | `src/live/feeds.py:178`（TWSE 沒除 1000）vs `:187`（TPEx 除 1000） | 讀碼；快取裡 TWSE 的 `stock_ratio` 全為 0，無樣本可驗 | 找一筆有配股的上市除權息確認單位 |
| 7 | `code_version` 會隨換行字元改變 | `src/live/daily.py: code_version()` 直接雜湊檔案位元組 | 實測：同樣的程式，你的工作目錄（CRLF）是 `rv1:33a93661294e`，我們 git checkout（LF）是 `rv1:a66dd64323bc`；`STATUS.json` 還寫 `rv1:0ad5a164760d` | 雜湊前把 CRLF 換成 LF，或在 repo 加 `.gitattributes` 統一換行。複賽要用 `code_version` 對程式 |

| 8 | D-Plan 的「事實」與引用的出處對不上 | `src/live/dplan.py` 的 observations、`daily.py: sources_from_provs`（只列官方日資料） | 實測（10/20 演練 D-Plan）：殖利率實際是「TEJ 10/14 每股股利 ÷ 收盤」，卻引用證交所 `BWIBBU_d`；21 檔中 4 檔與證交所數字差 > 0.05 個百分點（2330：D-Plan 1.033%、證交所 0.91%；2382：4.664% vs 4.96%）。REV_YOY_Z 用 TEJ 月營收，`sources` 沒有 TEJ | `sources` 加一筆 TEJ（`authority: vendor`），殖利率、營收的事實引用它；或 statement 寫明「每股股利取自 TEJ（10/14）」 |

次要：`decide.py:121` 的 `floor(… + 1e-9)` 與官方純 floor 在整數邊界可能差一張；`decide.py` 的 posture 後處理永遠不會觸發；`tests/test_research.py:56` 缺檔時沒有 skip；ETF 快照註解寫 7 日、程式是 14 日；AS 若為 NaN 會靜默通過；`STATUS.json`（62 項）與 `RELEASE_MANIFEST`（68 項）不一致。

## 研究結果（給你參考，正式策略維持 F4）

| 實驗 | 結果 | 檔案 |
|---|---|---|
| F4＋三個圖因子 | 每季 −0.18 個百分點，換手 1.4 倍 → 不採用 | `archive/TZZ/圖譜特徵/圖因子walkforward結果_v1.md` |
| 10 日版圖因子、每 5 天調一次 | 都不通過；10 日版 −0.01（持平） | `archive/TZZ/圖譜特徵/圖因子walkforward結果_v2.md` |
| **F4 每 5 天調一次（F4_w5）** | 與每天調幾乎相同（+0.007，不顯著），**成本每季少 0.04 個百分點** | 同上 §2 |
| **F4 的 λ 從 1 改 2** | 2020–2024 每季 +0.28（登記的 6 條件都過），但 2025–26 每季 **−0.47**、勝率 29% → 我們建議**不採用**（樣本內擬合被放大） | `archive/TZZ/策略檢驗/結果_F4_lambda2.md` |

這些都用你的引擎、你的 F4 權重，F4 與 E0 的 48 季與你的 p5 相差 < 1e-16。

## 我們這邊的變更（都不在你的資料夾裡）

- 一鍵執行：`TZZ/系統建置/run_daily.cmd`（照你的 RUNBOOK 依序呼叫 `scripts/daily.py`）。
- 外部輸入重建：`TZZ/系統建置/rebuild_rv1_inputs.py`、`verify_rv1_inputs.py`，放在 `D:\esun-agent-fund\`，用目錄連結指向 repo 的 `remediation_v1`。
