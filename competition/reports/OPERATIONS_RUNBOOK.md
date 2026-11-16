# 每日操作手冊（OPERATIONS_RUNBOOK）

適用：初賽 2026-10-27..11-27（24 個交易日）。第一次繳交窗口 **10/26 19:30 ~ 10/27 08:55**。
所有命令都在 `D:\esun-agent-fund\examination\remediation_v1`（連結路徑）用 PowerShell 執行；下文的 `python` 指 `C:\Users\E2546\AppData\Local\Python\bin\python.exe -X utf8`（本機的 `python` 是壞掉的 Store 捷徑）。
產生 D-Plan 的程式不會上傳任何東西；上傳與「送出」可以由人在平台上操作，或用 10/25 起的自動上傳：
- `daily.cmd -Upload`：用 bh（獨立無頭 Chrome，須先 `bh --login` 登入平台）上傳送件資料夾那份，只看平台檢核、**不按送出**。
- `daily.cmd -Submit`：平台檢核全數通過才按「送出繳交」，再用平台 API 確認收件，然後自動 `-Record`。
- 任何異常都不送出，截圖存在 `runs\<T>\<id>\upload\`：沒登入、不在正式時窗、檢核不是全數通過、找不到按鈕。按了送出卻沒等到收件確認時，會記 `unknown`，之後不會盲目重送。
- 不論手動或自動，都不得修改檔案內容（辦法六(一)）。
2026-10-20 起主機改為 E2546 的機器：一行 `D:\esun-agent-fund\daily.cmd` 會依序做下面的步驟 1、3–5，送出後 `D:\esun-agent-fund\daily.cmd -Record` 做步驟 7（說明見 repo 根目錄的 `系統交付文件_20261020.md` §3）。

## 每日流程（交易日 T，前一交易日 d = T−1）

| 時間 (+08:00) | 動作 | 命令 |
|---|---|---|
| d 19:30 之後 | 1. 抓 d 日官方資料（盤後資料約 15:00–18:00 公布；外資持股可能較晚），並存一份今天的官方月營收快照 | `python scripts/daily.py fetch --date <d>` |
| | 2. （已停用）主動 ETF 持股不再每日抓取（MoneyDJ 條款禁止 AI 用途，D4-2），AS 沿用最後一份快照 | — |
| | 3. 平台「文件繳交」頁下載資料包，存成 `inbox\DataPack_<T>.json` | （人工） |
| | 4. 產生 D-Plan（首日加 `--first-day`，不用資料包） | `python scripts/daily.py run --trade-date <T> --datapack inbox\DataPack_<T>.json` |
| | 5. 看輸出：`status` 必須是 `OK` 或 `DEGRADED`，且 9 項自檢加 schema 全部 PASS | （畫面） |
| | 6. 上傳 `runs\<T>\<id>\D-Plan_TEAM_11586_<T>.json`，確認「收件層檢核全數通過」，按**送出繳交** | （人工，平台） |
| | 7. 記錄送出（status：送出後若平台顯示成功用 `confirmed`，不確定就用 `unknown`） | `python scripts/daily.py record --trade-date <T> --decision-id <id> --submitted-at <時間> --status confirmed` |
| T 08:00–08:35 | 9. 早上複核（事件層）：重掃官方清單，文件沒變就沿用前一晚的 AI 提案；與已送出版本委託不同才重傳並重做步驟 6–7。早上沒人時，前一晚送出的版本就是答案 | `D:\esun-agent-fund\daily.cmd -Final`（＝ `run ... --events enabled --layers A,B --phase final`） |
| T 收盤後（約 19:00） | 8. 下載下一份資料包，與本系統試算對帳 | `python scripts/daily.py reconcile --trade-date <T> --datapack-next inbox\DataPack_<T+1>.json` |

2026-10-23 起步驟 4 預設帶事件層（`--events enabled --layers A,B`），見下方「AI 事件層」。

## 狀態與處理

| status | 意義 | 處理 |
|---|---|---|
| OK | 資料齊全、自檢全過 | 上傳送出 |
| DEGRADED | 部分來源缺（看 notes）、AS 快照缺或超過 45 日、或 AS 算出 NaN。檔案仍合法 | 可送出；在截止前重抓缺的來源後重跑（輸入改變 → 新 decision_id） |
| BLOCKED_DATAPACK | 資料包缺前日結算（`missing: prev_settlement`）、交易日不符、已取消資格，或淨值與「現金＋持股×收盤」差超過 1%（持股清單可能不完整，10/24 起） | **不要自行建倉**。等平台結算後重新下載資料包再跑 |
| BLOCKED_PRICES | 決策日收盤價缺 | 重跑 `fetch`；到 08:55 仍缺就不送（記一次「未繳交」警告），記錄在事件紀錄。**不得自己拼湊「不交易」版本或手改 JSON**（等於人工決定交易內容，辦法六(一)） |
| BLOCKED_POOL | 可選池少於官方 150 檔的 70%（資料缺漏，正常約 149 檔） | 重跑 `fetch`；仍不足就不送新委託，記錄在事件紀錄 |
| BLOCKED_SELFCHECK | D-Plan 自檢失敗（含第 9 項：持股的資料包收盤價與官方行情收盤價差超過 1 個升降單位） | 不得上傳 `.NOT_SUBMITTABLE.json`；看 `result.json` 的 self_check 細節，回報修正（屬阻斷錯誤）。第 9 項失敗時先確認資料包與行情是不是同一個 as_of_date |
| BLOCKED_AS | 任一 ETF、任一算法 AS < 15% | 不得上傳；需要合法性投影後重跑（目前三算法最小值約 0.28，屬預期外事件） |
| BLOCKED_EVENTS | 事件層 enabled：AI 方案、「F4＋生效中限制」、純 F4 **三個**都沒通過自檢或 AS（＝程式錯誤；10/24 起兩個不過時程式會自動改用純 F4） | 不得上傳，**也不要改用 `-NoEvents`**；前一晚已送出的版本仍有效。看 `runs\<T>\<id>\event_overlay\summary.json` 的 `variants.*.checks` 並回報修正 |
| DEGRADED（事件層） | 事件研究失敗、逾時或官方事件來源不完整（notes 以「事件層:」開頭）；或 AI 方案與「F4＋限制」都沒過檢查，程式**自動改用純 F4**（notes 寫「依預定規則改用純 F4」，被限制的股票當天可能被買回，限制隔天照常延續） | 可送出。研究失敗時同一晚重跑同一行指令會**自動重新研究**（10/24 起）。早上複核失敗時沿用前一晚的提案 |

## 冪等、重送、次數

- 同樣的輸入（資料包、各來源檔案雜湊、程式版本、設定）重跑 → 回傳同一個 `decision_id`，不會重算。例外（10/24 起）：事件研究失敗的 run，重跑會重新研究。
- 每日最多送出 25 次，截止前**最後一次送出**為準；只上傳沒按送出 = 未完成。
- 不確定上一次是否送出成功（例如網路中斷）時，`record` 會用 `unknown` 記錄；之後 `record` 會**拒絕**新的送出，必須先到平台「繳交狀態」確認，再用 `python scripts/daily.py resolve --trade-date <T> --received yes|no` 記錄查證結果（10/25 起；`no` 的那筆不算送出，之後可以重送）。
- `runs\.lock` 防止同時執行兩個 daily run（30 分鐘後視為過期）。

## 比賽規則提醒（10/24 稽核，出處：比賽辦法 1005 版、平台公告）

- **週一的上傳時窗從週日 19:30 開**（辦法例：「10/26 的繳交時間為 10/25 19:30~10/26 08:55」）。週五晚上產生的週一檔傳不上去，**週一的檔在週日晚上跑、晚上傳**。
- **漏交一天就記一次警告，累積 3 次取消資格**（「至少 22 天」只是排名門檻）。值班以「警告合計 ≤ 2」為準。
- 平台無法上傳時：在時窗內把 .json 寄到 intelligent-finance@esunbank.com（每隊每日限一封；累計二次以上無正當理由用信箱會被取消資格）。
- 不得手改 D-Plan JSON、不得現場挑方案；遇到 BLOCKED 照上表處理（辦法六(一)(三)：決策與繳交內容須由 AI Agent 產生）。
- 平台在檢核未過時會顯示「文件檢查未通過」，送出鈕不能按；按下「送出繳交」**沒有確認對話框**，會直接送出。

## 資料源與降級（事先寫定）

| 來源 | 用途 | 缺時 |
|---|---|---|
| TWSE MI_INDEX、TPEx dailyQuotes | 收盤、均價、次日參考價與漲跌停價、CNTD60 | BLOCKED_PRICES |
| TWSE BWIBBU_d、TPEx peQryDate | 殖利率監控（DY 本身以 TEJ 每股股利錨定 ÷ 收盤） | 只影響監控 |
| TWSE MI_QFIIS、TPEx insti/qfii | F_HOLD；上市股發行股數（市值、可選池） | F_HOLD 缺值的股票以其餘因子計分；發行股數沿用前一個有資料的官方日、再缺用 TEJ 流通在外股數（可選池不縮水）→ DEGRADED |
| TWSE TWT48U、TPEx exDailyQ | 上市股次日參考價（除權息）、公司行動 | 上市股參考價退回前收（漲跌停可能偏差）→ DEGRADED |
| TWSE OpenAPI t187ap05_L、TPEx OpenAPI mopsfin_t187ap05_O（2026-10-20 起取代 mopsov，D4-1） | 月營收；只有最新一期，所以每晚存一份當天快照。可用日 = max(次月 11 日, 第一次出現在快照的日期)；10 月營收約 11/11 起進入 REV_YOY_Z | 某晚沒抓到 = 那天沒看到（不回填）；REV_YOY_Z 沿用上一個月份，超過 75 天變缺 |
| 主動 ETF 持股快照（MoneyDJ 已停用，D4-2） | AS 監控；沿用最後一份快照（`outputs\p4`，資料日 10/16），45 日內有效，超過 14 日在 notes 加註 | 超過 45 日或沒有快照 → AS 未檢查 → DEGRADED |
| TWSE announcement/notice、punish，TPEx bulletin/attention、disposal（2026-10-21 起，方案 A） | 注意／處置清單：只寫進 D-Plan 的事實與反方證據（注意＝d 往前 5 個交易日內公告；處置＝期間涵蓋 T 或 d 日公布），**不影響委託** | 4 個來源缺任一個 → 整份不揭露，notes 寫「注意／處置清單未取得」，狀態不變。notes 寫「注意清單最新公告日早於資料日」→ 可能抓得太早，稍後重跑 |

| TWSE OpenAPI t187ap04_L、TPEx OpenAPI mopsfin_t187ap04_O（重大訊息），TWSE/TPEx 處置與注意 OpenAPI（事件層） | 事件層的一手證據（減碼／出場只能用這類） | 來源不完整 → 事件層 DEGRADED；仍可送出。**這兩個 OpenAPI 落後一天**（晚上只看得到前一個交易日的公告），所以有早上複核 |
| 鉅亨網列表 API、中央社 RSS、Claude `web_search`（只限中央社、鉅亨網）（事件層） | 新聞證據（只能用於暫緩買進） | 抓不到 → 覆蓋標示不足，不當作「沒有事件」。兩家條款都限制全文重製，使用者 10/23 知悉並接受 |
| `configs\calendar_closures.json` | 臨時休市（颱風等）。**依證交所正式公告手動登記**；交易日與資料日 d 會自動往前推 | 漏登記 → 決策日判錯 → BLOCKED_PRICES。已登記 2026-10-23 |

快取在 `data_live\raw\<來源>\<日期>.raw`，旁邊的 `.meta.json` 記錄 URL、抓取時間與 sha256；讀快取時會驗證雜湊，竄改即報錯。

## 事件紀錄

每次 BLOCKED、MISMATCH、重送、程式變更都寫入 `runs\INCIDENTS.md`（沒有就建立；日期、現象、處理、是否換 code_version）。對帳 MISMATCH 時，下一次決策**一律以官方資料包為準**（系統本來就從資料包讀狀態）。

## 程式變更（凍結後）

只修阻斷錯誤。改任何 `src\` 或 `configs\` 檔案都會改變 `code_version`。改完先跑 `python -m pytest tests -q`，再跑 `python scripts/make_release.py` 產生新的 release zip 與 `RELEASE_MANIFEST.json`，並在 INCIDENTS 記錄原因。

## Claude（AI 文字層）

- **金鑰**：把 `.env.example` 複製成 `.env`，填入 `ANTHROPIC_API_KEY`。`.env` 已在 `.gitignore`；**不要**放進 `configs\`（會被雜湊進 code_version，也會被打包進 release zip）。
- **ETF 投資策略說明文件**（10/21–10/26，截止前可覆蓋）：`python scripts/daily.py strategy-doc` 會產生 `runs\strategy_doc\<時間>\ETF_策略說明文件.docx`；有 Word 時也會產生 PDF，沒有就用 Word 開啟後另存 PDF。之後每天的 D-Plan 文字會引用這份文件的主題與理念。
- **每日 D-Plan 文字**：`run` 加 `--llm`。Claude 只改寫文字欄位；委託、決策、權重、observations 數值若有任何不同，或文字出現事實以外的新數字，就退回模板。API 失敗或被拒時也退回模板，不阻擋繳交。模板版本另存為 `template_D-Plan_*.json`，方便對照。
- **模型**：預設 `claude-opus-5-5`（`.env` 可用 `RV1_LLM_MODEL` 改）。已開啟伺服器端 fallback（`fallbacks: "default"`）：遇到拒答時由 API 自動改用其他模型。

## AI 事件層（2026-10-27 起參與決策）

- **做什麼**：AI 讀官方公告與新聞，只能提「暫緩買進」（A，每日至多 3 檔）、「減碼／出場」（B，只限持股、只限一手公告確認的嚴重事件）、「解除限制」（LIFT，需新的一手公告）。不能換股。代號、動作類別與逐字引文之外的東西一律不採用；股數、比例、權重全部由規則算（`src\events\restrict.py`）。
- **持久限制**：核准後延續 10 個交易日（同時至多 5 檔），期間不買回、不加碼；出場與減碼在「每日事件賣出 ≤ 淨值 10%」內分天執行。隔天的限制以**最後一次 `-Record` 的那一份**為準；當天沒有紀錄會改用最新一次 run，並在 notes 提醒。所以**每次送出後都要 `-Record`**。
- **開關**：`configs\event_overlay.json` 的 `allow_enabled`。`false` → 自動降為 shadow（待上傳檔是純 F4，AI 方案另存 `event_overlay\SHADOW_NOT_FOR_UPLOAD_*.json`）；`true` → 待上傳檔就是 AI 方案。改設定會換 `code_version`，改完跑測試與 `make_release.py`。
- **關掉**：`daily.cmd -NoEvents`（只供測試／重現，**比賽期間不要用**）。注意：限制會失效，F4 可能把被限制的股票買回；現場改用它等於人工選方案。
- **看結果**：一行指令的青色段落；或 `python scripts/daily.py events-status --trade-date <T>`。細節在 `runs\<T>\<id>\event_overlay\`：`summary.json`（方案、核准、拒絕、股數計畫）、`validation.json`（每張論點卡的檢查）、`restrictions.json`（今天生效的限制）、`restrictions_delta.json`（今天新增／解除）、`MEMORY.md`（給 AI 的記憶，程式產生、AI 唯讀）。研究原始資料在 `data_live\events\research\<T>\<draft|final>_<時間>\`（新聞全文快照不進 git）。
- **成本與時間**（實測 10/23）：晚上研究約 US$2、3–4 分鐘；早上複核文件沒變時 US$0、約 10 秒，有新文件時約 US$1.2。同一輸入重跑沿用舊結果，不再花錢（研究失敗的除外，會重新研究）；`--force` 會再花。
- **截止**：晚上研究最多 1500 秒；早上複核到 08:35，超過就沿用前一晚的提案。
- **方案與回退**：AI 方案（限制＋今日核准）→ 沒過自檢或 AS 就退「F4＋生效中限制」（DEGRADED）→ 再不過就**自動退純 F4**（DEGRADED；使用者 10/24 決定由程式依預定規則處理，不由人現場選方案）→ 純 F4 也不過才 `BLOCKED_EVENTS`（程式錯誤）。事件層處理研究結果時丟例外，當作研究失敗處理。
