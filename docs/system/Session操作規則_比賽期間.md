# Session 操作規則（比賽期間 2026-10-26 ～ 11-27）

> 寫給：接手送件、平台、`remediation_v1` 工作的 Claude session。2026-10-25 寫，依據 10/23–10/25 的實測；同日由兩個沒有背景的 Sonnet 紙上演練（共 8 個情境）後修訂。
> 本檔管**怎麼做**。另外三個來源，衝突時以日期較新的為準：
> - 現況、使用者授權、最後看過的公告：`交接文件_比賽進行中_20261027.md` 頂端「現況速查」（10/27 起；更早的歷史在 `交接文件_事件層實作完成_20261023.md`）。
> - 每個狀態怎麼處理（OK、DEGRADED、各種 BLOCKED）：`remediation_v1/reports/OPERATIONS_RUNBOOK.md`「狀態與處理」。
> - 環境規則：`系統交付文件_20261020.md` §3.2。
> 每一步都有**完成條件**：沒達到就不算做完，不要往下一步走。

## 怎麼下指令（照抄前先看）

- **PowerShell 工具**：跑 `daily.cmd`、Python、pytest。
  - `daily.cmd` 的任何參數一律寫成 `Set-Location C:\; cmd /c "D:\esun-agent-fund\daily.cmd <參數> < nul"`，**`timeout` 給 600000**。一般模式實測 374 秒，工具預設逾時只有 2 分鐘。逾時被殺掉時，`-Submit` 可能已經按了送出卻沒記錄，這時照 §4.5 查平台。
  - 結尾的 `pause` 會印「Press any key…」，要看的「最後一行」是它的前一行。
- **Python**（PowerShell）：先 `Set-Location D:\esun-agent-fund\examination\remediation_v1`，再 `& C:\Users\E2546\AppData\Local\Python\bin\python.exe -X utf8 scripts/daily.py <子命令>`。下文簡寫為「`daily.py <子命令>`」。本機的 `python` 是壞掉的 Store 捷徑。
- **Bash 工具**：跑 `~/.claude/scripts/bh` 與 `curl`。PowerShell 的 `curl` 是別名，不一樣。bh 執行瀏覽器指令的寫法：
  ```
  PYTHONUTF8=1 ~/.claude/scripts/bh <<'PY'
  new_tab("https://...")
  PY
  ```
- **看訊息時比對子字串**（腳本實際印出的字）：
  - 「可送件：」「平台檢核全數通過」「已送出，平台確認收件」
  - 「不用重傳」「不重傳」「委託與已送出的版本不同」「還沒有送件紀錄」「查不到已送出版本」
  - 「上一次送出狀態未確認」「平台還沒提供」

## 自動排程（10/26 起，平常不需要 session）

- **兩個 Windows 工作排程**（建立／重建：`TZZ/系統建置/install_schedule.ps1`）：
  - 「玉山送件_晚上」22:00：做 §1。沒時窗只抓資料；資料包沒結算就每 20 分鐘重試到 01:00。
  - 「玉山送件_早上」08:00：做 §2。
  - 兩個都會喚醒電腦（要插電）、錯過時在開機後補跑。
- **腳本與紀錄**
  - 腳本：`TZZ/系統建置/scheduled_run.ps1`。`-DryRun` 只上傳檢核、不看時窗，用來測試。
  - 每次結果寫進桌面「送件紀錄.txt」，完整輸出在 `D:\esun-agent-fund\sched_logs\`。
  - 送出成功跳「玉山送件：已送出」；異常不送，跳「玉山送件：需要處理」。
- **平台登入約兩天會過期**
  - `bh_common.login()` 會用使用者存的帳密自動登入。帳密由使用者執行 `save_login.ps1`，以 DPAPI 加密存在 `D:\esun-agent-fund\secret\`。
  - **不要讀、不要印這個資料夾**。帳密錯了請使用者重跑 `save_login.ps1`。
- **網頁儀表板**：https://claude.ai/artifact/35kFYf4NV3turJGiP4UNsq
  - **只能私人、只分享給隊友**。使用者 10/26 決定送出就放，不等 08:55；公開的話，別隊在截止前就看得到我們的下單。
  - 內容：只放正式送件（不放賽前演練）；淨值、持股、排名用平台官方數據；理由裡的 z 值、殖利率數值移除。
  - **更新時機**：每天 09:05（「玉山儀表板_發布」），以及每次排程送出成功後，都執行 `publish_dashboard.ps1`：
    1. `fetch_official.py` 唯讀抓官方數據，存到 `D:\esun-agent-fund\official\`。
    2. `public_dashboard.py` 產生 `D:\esun-agent-fund\public_dash\*.json`。
    3. 無介面的 `claude -p`（只開放 Artifact 與 Read）上傳這些檔，並更新資料來源。
  - **官方 API 欄位**：有資料後的實際欄位要 10/27 晚才能實測，所以程式用幾個常見欄位名容錯。10/28 第一次有官方數據時，要檢查淨值、持股、排名有沒有正確顯示。
  - **Artifact 工具的開關**：`claude -p` 只有在 `CLAUDE_CODE_ENTRYPOINT=claude-vscode` 時才有 Artifact 工具（10/27 實測：清空變數、`=cli`、只設 `SESSION_ATTENDED` 都沒有）。從工作排程啟動沒有這個變數，所以 `publish_dashboard.ps1` 自己設定它。少了它，發布會失敗並回報「沒有 Artifact 工具」。
  - **安全**：`claude -p` 只開 Artifact、Read 兩個工具，並用 `--disallowedTools` 拒絕讀取機密所在的位置：repo 與其連結、`secret`、`tej_export`、`C:\Users`。這是因為上傳必須 bypass，而資料裡有新聞引文。10/27 用探針檔實測：四處都讀不到，`public_dash` 讀得到。改這支腳本時，拒絕清單不可拿掉。
  - **頁面原始檔**：`D:\esun-agent-fund\dashboard_src\`。
  - **改頁面**：store 的文件要帶 `if_version` 才能覆寫，互動 session 的 Artifact 工具送不出這個參數。改用無介面的 `claude -p`：先 `read_db` 取 version，再 `write_db set` 並帶 `if_version`（10/26 的做法）。
  - 舊網址 `7T6vCjNvcayokfg72xFetu` 屬於另一個帳號，停在 10/22，不再更新。
- **使用者開 session 時的流程**
  1. 先看「送件紀錄.txt」最後幾行與 platform_status.py。
  2. 「需要處理」的照該行訊息與 §4 辦。
  3. 手動補跑：`powershell -NoProfile -ExecutionPolicy Bypass -File D:\esun-agent-fund\tools\scheduled_run.ps1 -Mode Evening`（或 `Morning`），或者照 §1、§2 逐步做。

## 0. 開工（每個 session 都先做）

1. 讀交接文件頂端「現況速查」：使用者授權、最後看過的公告、目前 release。
2. Bash `date`，對下表決定現在是哪個**時段**：

   | 時段（台灣時間） | 該做 |
   |---|---|
   | T 的**前一個日曆日** 19:30 起（週一的 T＝週日晚上；補假後的 T＝補假日晚上） | §1 晚上送件；10/26 晚先做 §3 |
   | 00:00–08:00，而且今天是交易日 T | 時窗還開著，可以補做 §1 |
   | T 當天 08:00–08:55 | §2 早上複核 |
   | 交易日 08:55–19:30 | 不能送件，只做 §5 維護 |
   | 週五晚、週六整天、週日 19:30 前 | 沒有時窗，**不跑 `daily.cmd`**（它會把 T 判成週一並花研究費）。只抓資料，存月營收快照、不花 API：`daily.py fetch --date <最近一個已收盤的交易日>`。使用者要求「跑今天的」也一樣，並說明下一個時窗是週日 19:30 |
   | 證交所已公告休市的交易日（含它的前一晚） | 不送件、不跑 `daily.cmd`；照 §4.3 |

3. 看平台狀態（Bash，唯讀）：`PYTHONUTF8=1 ~/.claude/scripts/bh < D:/esun-agent-fund/tools/platform_status.py; ~/.claude/scripts/bh --stop`
   - 印「未登入」→ §4.1。
4. 看公告（Bash）：`curl -s https://esun-ai-challenge.tw/api/events/fundaiagent/announcements/`
   - 「現況速查」記的 updated_at 以前的公告都已讀過。只有比它新的才要讀全文，讀完更新那一行。
   - 牽涉規則、時窗、休市 → 先告訴使用者再往下做。
5. `git status` 只看、不動。這個 repo 有大量未 commit 的工作；不要 checkout、reset、stash。

**完成條件**：能說出下列六件事。
- 現在的時段，以及 T 是哪一天。
- 平台有沒有登入。
- T 今天已送幾次。
- 說明書狀態。
- 有沒有新公告。
- 使用者有沒有授權自動送出。

## 1. 晚上送件

1. 確認 T 沒有臨時休市（§4.3）。
2. 產生 D-Plan：`daily.cmd`（不帶參數）。
   - 事件層研究約 US$2。
   - 10/28 起資料包會用 bh 自動從平台下載。看到「平台還沒提供 <T> 的資料包」＝前一交易日還沒結算：20–30 分鐘後重跑同一行。
   - 到 T 08:30 還是沒有資料包 → §4.9。
3. 讀輸出的三段：狀態行、備註、事件層段落。照 RUNBOOK「狀態與處理」辦。
   **完成條件**：輸出有「可送件：」。
4. 上傳檢核：`daily.cmd -Upload`。
   **完成條件**：「平台檢核全數通過」。
5. 送出：`daily.cmd -Submit`。
   - 「現況速查」沒有授權時：送出前先問使用者，附上 T、decision_id、狀態、委託筆數、事件層核准了哪些 A／B。使用者到 08:45 都沒回 → §4.10。
   - 有授權時不用問（範圍見 §6）。
   - 畫面有「不重傳」＝已經送過同樣的委託，也算完成。
   - **完成條件**：畫面有「已送出，平台確認收件：submission N」，而且 record 印出一筆 `confirmed`。再跑一次 platform_status.py，要看到 `今日 D-Plan` 的 `status = received`。
   - 停在 `window`、`button` 或 `page` → §4.8。
6. 向使用者回報：狀態、事件層動作、花費。
   - 遇到異常，記進 `remediation_v1\runs\INCIDENTS.md`，沒有就建立。記日期、現象、處理、有沒有換 code_version。
   - 狀態是 DEGRADED、而且原因是研究失敗：送出後可以再跑一次 `daily.cmd`（會自動重新研究，再花約 US$2）。委託變了才重做步驟 4–5。

## 2. 早上複核（T 當天 08:00–08:55）

1. `daily.cmd -Final`：不抓資料，只重掃官方公告；文件沒變就沿用前一晚的 AI 提案，花 US$0、約 1 分鐘。08:35 之後跑的話直接沿用前一晚的提案。
2. 照最後一行處理：

   | 訊息含有 | 做法 |
   |---|---|
   | 「不用重傳」 | 完成 |
   | 「委託與已送出的版本不同」 | §1 步驟 4–5 |
   | 「還沒有送件紀錄」 | §1 步驟 4–5（前一晚沒送成） |
   | 「查不到已送出版本」 | 當作不同：§1 步驟 4–5 |
   | 「上一次送出狀態未確認」 | 先 §4.5，再依結果走上面對應的列 |

   上面需要送的情況，都要在 **08:55 前**做完。
3. 08:55 之後什麼都不送：腳本會把 T 判成下一個交易日，這是正確的防護。
4. 10/27、10/28 早上順便記錄：櫃買重大訊息 OpenAPI（`mopsfin_t187ap04_O`）幾點換成前一交易日的公告（交接文件 §3 第 2 點，未驗證）。

**完成條件**：平台上 T 最後一次送出的版本，委託跟最新一次 run 相同。

## 3. 10/26 晚上線（只做一次；不受 §5 夜間限制）

使用者 10/23 決定 10/27 起事件層一律 enabled。動手前先列出下面的步驟 1–3 給使用者確認：
- 使用者說「開始上線」「照規則做」之類的話，就算同意步驟 1–3。
- 送出仍照 §1 步驟 5。

1. 把 `remediation_v1/configs/event_overlay.json` 的 `"allow_enabled": false` 改成 `true`。用 Edit 工具，只改這一個值。
2. 跑全套測試（PowerShell，在連結路徑）：`& C:\Users\E2546\AppData\Local\Python\bin\python.exe -X utf8 -m pytest -q -p no:cacheprovider --basetemp D:\esun-agent-fund\pytest_tmp tests`（timeout 600000）。
   - 只改了一個設定值，所以只需要 pytest＋發版。交付文件 §3.3 其餘五步不受這個值影響；10/25 已確認開關兩種值測試都過。
   - **完成條件**：`175 passed, 1 skipped` 以上，0 失敗。
3. 發版：`$env:TEMP='D:\esun-agent-fund\pytest_tmp'; $env:TMP=$env:TEMP`，再跑 `& C:\Users\E2546\AppData\Local\Python\bin\python.exe -X utf8 scripts/make_release.py`。然後更新 `STATUS.json` 的 `release`、`tests`、`updated_at`，以及交接文件「現況速查」的目前 release。
   **完成條件**：`releases/rv1_<新版號>.zip` 存在，兩處都寫了新版號。
4. 照 §1。T=10/27 會自動走首日模式（全現金，不用資料包；10/25 驗證過，跟平台首日資料包產生的委託相同）。
   **完成條件**：事件層段落寫「模式 enabled」，送出方案是 AI；如果退到 R 或 F4，備註會寫原因。
5. 交接文件頂端記下第一次送出的 submission id。

## 4. 出狀況

**4.1 未登入（`-Upload`／`-Submit` 停在 `login`、platform_status 印「未登入」、資料包下載 HTTP 401）**
0. `-Upload`、`-Submit`、資料包下載，以及排程，都會先用存好的帳密自動登入。仍停在 `login` 代表帳密錯或沒存 → 請使用者重跑 `save_login.ps1`。platform_status.py 本身不登入，所以印「未登入」時，先跑一次 `daily.cmd -Upload` 試試自動登入。
1. Bash 跑 `~/.claude/scripts/bh --login`。
2. 用 bh 執行 `new_tab("https://esun-ai-challenge.tw/login?next=/events/fundaiagent")`（10/24 用過）。
3. 請使用者在那個視窗登入。密碼一律由使用者自己輸入。
4. 使用者說好了 → `~/.claude/scripts/bh --stop`，跑 platform_status.py。
   **完成條件**：platform_status.py 不再印「未登入」。
5. 重跑原本那一步。

**4.2 停在 `validate`（平台檢核沒過）**
- 看 `runs\<T>\<id>\upload\` 的截圖和畫面上列出的項目。程式有錯就照 §5 修。
- 08:55 前來不及：前一晚已送的版本有效；沒有的話這天就是漏交（記一次警告）。

**4.3 颱風、臨時休市**
- 怎麼查：
  - WebSearch「證交所 休市 <日期>」，以證交所網站原文為準。
  - 平台公告；平台確認休市後也會關閉那天的時窗，platform_status 會看到。
- 還沒公告：照常送件（送了不吃虧；真的休市時平台會作廢）。送件前，以及隔天 07:30–08:00，各再查一次。
- 已公告：
  1. 休市日不送件。告訴使用者，請他同意登記 `configs/calendar_closures.json`。這要在**下一次跑 `daily.cmd` 之前**完成，否則下一晚的資料日會判錯（變成 BLOCKED_PRICES）。
  2. 登記會換 code_version：跑 pytest＋發版（同 §3 步驟 2–3）。夜間也可以做。
  3. 已送出的會被平台作廢；登記後，系統也會自動不把那天的事件限制算進去。

**4.4 平台壞了、傳不上去**
- 截圖，告訴使用者可以寄信備援：時窗內寄 .json 到 intelligent-finance@esunbank.com，說明原因並附截圖（公告 #16）。
- 只有使用者能寄；每日限一封；無正當理由累計兩次會取消資格。

**4.5 送出狀態「未確認」（`-Submit` 停在 `confirm`，或逾時被殺）**
1. 跑 platform_status.py，對照兩處：
   - `今日 D-Plan` 的 `attempts_used`、`submitted_at`。
   - `繳交紀錄` 裡最新一筆 D-Plan 的 `submitted_at`。
2. 判斷：平台有一筆 `submitted_at` **晚於**這次按送出的時間（`daily.py status` 列出的 unknown 那筆的 `submitted_at`）→ 收到了，否則沒收到。
   - 早上重送時，前一晚的那一筆本來就是 received，不要拿它當成這次收到。
3. 經使用者同意，記錄查證結果：`daily.py resolve --trade-date <T> --received yes`（或 `no`）。
4. 選 `no` 的話，時窗內再跑 `daily.cmd -Submit`。

**完成條件**：`daily.py status` 最後一筆不是 `unknown`。

**4.6 bh 卡住**：`~/.claude/scripts/bh --stop`，再用 `--status` 確認是 down。

**4.7 Sonnet 子 agent 撞到用量上限**：自己接手。收它工作目錄留下的半成品，重跑它的腳本確認結果。

**4.8 自動上傳不能用（停在 `window`、`button`、`page`、`attempts`）**
- `window` 但現在確實在時窗內：正式時窗的欄位格式要到 10/26 晚才第一次實測，可能跟試繳期間不同。
- 改由使用者手動：
  1. 使用者用自己的瀏覽器，上傳 `D:\esun-agent-fund\送件\D-Plan_TEAM_11586_<T>.json`。
  2. 確認平台顯示「收件層檢核全數通過」，按「送出繳交」。
  3. 使用者說送出了 → Claude 跑 `daily.cmd -Record`，再用 platform_status.py 確認 `received`。
- 回報原因，白天照 §5 修腳本。

**4.9 資料包到 08:30 還沒有（平台一直沒結算）**
- 不能自己建倉（RUNBOOK：BLOCKED_DATAPACK）。這天可能漏交。
- 告訴使用者：這是平台的問題（非可歸責），可以照 §4.4 聯絡主辦。

**4.10 需要問使用者，但到 08:45 都沒回應**
- 不送。前一晚已送出的版本就是答案；沒有的話這天漏交。
- 不要自己決定改設定或改程式。

## 5. 改程式

1. 先取得使用者同意，再先寫會失敗的測試，然後修。
2. 只改 `configs/` 的值：pytest＋發版。
3. 改 `src/`：交付文件 §3.3 七步全跑，然後發版。
   - 第 3 步回放會重寫 `runs_replay/`、`outputs/p7/`，先備份 `outputs/p7` 再比對。
   - 第 4 步跑完要還原 `check.log`。
   - 第 7 步的 `-Offline -TradeDate` 會改掉 `last_run.json`，跑完要再跑一次一般模式。
4. 改 `TZZ/系統建置/` 的腳本（不影響 code_version）：
   - 用試繳或唯讀方式實測。
   - `.ps1` 要保留 BOM，並用 PowerShell 的 Parser 檢查語法。
5. 更新 `STATUS.json` 和交接文件「現況速查」。
6. 每個送出過的 code_version 都要有對應的 release zip（12/2 繳交程式碼要用）。
7. 時段：19:30–08:55 只修阻斷送件的錯誤；§3 上線與 §4.3 休市登記不受此限。其他改動留到白天。

**完成條件**：該跑的步驟全過並貼出實際輸出；新版號寫進交接文件。

## 6. 先取得使用者明確同意的動作

- **按「送出繳交」**
  - 使用者明確說出「之後送出不用問我」之類的話之後，把日期和原話寫進「現況速查」的「使用者授權」一行；之後的 session 看到就不再逐次詢問。
  - 授權涵蓋 §1、§2 的所有 `-Submit`：OK、DEGRADED、退到 R 或純 F4 的方案、早上委託變了的重送。
  - 授權不涵蓋：任何 BLOCKED、§4 的狀況、改設定或程式。這些照常停下回報。
  - 沒有排程；每晚仍要有人開 session 叫 Claude 做。
- 改 `configs/`（`allow_enabled`、休市登記）、改 `src/`、發版。
- commit、push（只推 `system-skeleton`）。
- 重新產生或重傳說明書：已繳交 submission 878。再跑 `strategy-doc` 會覆蓋 `latest.json`，之後 D-Plan 的文字就跟已繳交的版本對不上。
- 策略、因子、參數的任何變動（交付文件 §4 是已定決定）。
- 補記送件狀態（§4.5）。
- 刪除檔案，或清理 `runs/`、`data_live/`。

對外的事（寄信給主辦、在 Slack 發問）由使用者做。

## 7. 這幾天踩到的坑（交付文件 §3.2 以外）

- **瀏覽器**
  - 平台只用 `~/.claude/scripts/bh`（獨立無頭 Chrome，登入狀態存在它自己的 profile）；跑完 `bh --stop`。
  - `claude-in-chrome` 操作的是使用者自己的 Chrome，平台工作用 bh。
  - bh 腳本要設 `PYTHONUTF8=1`。中文輸出先寫成檔案再讀。
- **SSO 轉址競態（10/25 實測，8 次中 5 次）**
  - 後台頁先載入在 `fundaiagent` 主機，之後才可能經 `esun-ai-challenge.tw/sso` 轉一圈。這時打 `/api` 會拿到 404。
  - `TZZ/系統建置/bh_common.py` 的 `settle()`（頁面連續 3 秒停在後台主機）與 `api()`（非 200 就重試）處理這件事。新的平台腳本一律用它。
- **平台 API**（實測）：
  - `/api/submissions/today/`：時窗、今日次數、說明書狀態。
  - `/api/submissions/`：繳交紀錄。
  - `/api/data-pack/`：當日資料包。
  - 公告：`https://esun-ai-challenge.tw/api/events/fundaiagent/announcements/`，公開、不用登入。
  - 「送出繳交」按下去**沒有確認框**。
- **資料包下載**：每次下載 `generated_at` 都不同，會換 decision_id、重花研究費。所以腳本只在缺檔或還沒結算時才下載。
- **`last_run.json`**：`-Offline`、`-TradeDate` 的 run 會改掉 `送件\last_run.json`。`-Submit` 只送它指的那一份；時窗檢查會擋下錯日期的檔。
- **送件紀錄**：`runs\submissions.jsonl` 只能經由 `record`、`resolve`、`-Submit`、`-Record` 寫入。它決定隔天的持久限制，所以測試一律用暫存目錄。
- **PowerShell 5.1**
  - `.ps1` 要有 UTF-8 BOM。自己寫的臨時 `.ps1` 沒有 BOM，路徑就用 ASCII 的 `D:\esun-agent-fund\tools\...`。
  - 原生程式的中文輸出會亂碼，所以腳本之間用純 ASCII 的 JSON 傳結果。
- **Bash 的 `sed`、heredoc** 會吃掉反斜線：含 Windows 路徑的檔案用 Write、Edit 工具改。
- **成本**：輸入一變，事件研究就約 US$2；每日上限 US$6。不要寫成迴圈一直重跑。
