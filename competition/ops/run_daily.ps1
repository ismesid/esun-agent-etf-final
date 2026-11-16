<#
一鍵產生當天的 D-Plan（照 remediation_v1 的 OPERATIONS_RUNBOOK 依序呼叫 scripts/daily.py）。

  run_daily.cmd                               # 平常：自動判斷交易日 T、抓 d 日資料、找資料包、產生 D-Plan（模板文字）
  run_daily.cmd -FirstDay                     # 強制首日模式（10/27 以前沒有資料包時會自動進入，不用加）
  run_daily.cmd -TradeDate 2026-10-28         # 指定交易日
  run_daily.cmd -NoLlm                        # 不用 Claude 寫判斷文字（預設開啟；數字逐欄位檢查，被退回的欄位用模板；API 失敗整份用模板，不影響交件）
  run_daily.cmd -SkipFetch                    # 不重抓，只用快取（重抓失敗不會覆寫好的快取，稽核 #4 已修）
  run_daily.cmd -Offline                      # 不連網，只用快取（重現、測試）
  run_daily.cmd -Record                       # 已在平台按「送出」後：記錄剛剛放進「送件」資料夾的那份 D-Plan
  run_daily.cmd -Upload                       # 用 bh 上傳送件資料夾那份到平台，只看檢核、不按送出（試繳期間也能用）
  run_daily.cmd -Submit                       # 用 bh 上傳，檢核全數通過才按「送出繳交」，平台確認收件後自動 -Record
  run_daily.cmd -Final                        # 早上複核（T 日 08:00 後）：不抓資料、事件層 --phase final、不更新模擬帳本與儀表板；最後比對委託與已送出的版本是否相同
  run_daily.cmd -NoEvents                     # 不帶事件層參數（只供測試／重現；比賽期間不要用：會買回被限制的股票，也等於人工選方案）。-Offline 也一律不帶事件層（離線不能呼叫 Claude API）

預設會帶 --events enabled --layers A,B；是否真的啟用由 remediation_v1\configs\event_overlay.json 的 allow_enabled 決定（false 時程式自動降為 shadow，待上傳檔仍是純 F4）。

會做的事：環境檢查 → 決定 T 與 d → daily.py fetch（d 日證交所、櫃買 8 個來源 + 注意／處置清單 4 個 + 今天的官方月營收快照；依 D4 不連 mopsov、MoneyDJ）
→ 找資料包（inbox，沒有就到「下載」資料夾找）→ run → 讀「這一次」的結果 → 檢查狀態、自檢 → 把可送件的檔複製到 D:\esun-agent-fund\送件\ 並開啟資料夾
→ 更新模擬帳本（10/19 起算）與儀表板（只在平常模式；指定 -TradeDate 或 -Offline 時不更新）。
不會上傳、不會按送出（官方沒有 API，必須人工）。
#>
param(
    [string]$TradeDate = "",
    [switch]$FirstDay,
    [switch]$Offline,
    [switch]$NoLlm,
    [switch]$SkipFetch,
    [switch]$Record,
    [switch]$Final,
    [switch]$NoEvents,
    [switch]$Upload,
    [switch]$Submit,
    [string]$DataPack = ""
)
$ErrorActionPreference = "Stop"
$ROOT = "D:\esun-agent-fund"
$RV = Join-Path $ROOT "examination\remediation_v1"          # 一定要用連結路徑（隊友程式由此推算外部檔）
$PY = "C:\Users\E2546\AppData\Local\Python\bin\python.exe"
$TEAM = "TEAM_11586"
$FIRST_CONTEST_DAY = "2026-10-27"
$SHADOW_START = "2026-10-19"                                  # 模擬帳本第一天（使用者 10/21：持續以 10/19 為第一天累加）
$OUTBOX = Join-Path $ROOT "送件"
$LAST = Join-Path $OUTBOX "last_run.json"

function Say($msg, $color = "Gray") { Write-Host $msg -ForegroundColor $color }
function Fail($msg) { Write-Host "停止：$msg" -ForegroundColor Red; exit 1 }
function Py([string[]]$a) {
    $o = (& $PY -X utf8 @a | Out-String)    # stdout only: in PowerShell 5.1, 2>&1 turns Python warnings into terminating errors
    if ($LASTEXITCODE -ne 0) { Write-Host $o; Fail ("python " + ($a -join " ") + " 失敗（exit $LASTEXITCODE）") }
    return $o
}
function Bh([string]$name, [hashtable]$vars) {
    # 用 bh（獨立無頭 Chrome，不碰使用者的 Chrome）跑本資料夾的瀏覽器腳本；回傳它最後一行 RESULT 的物件（沒有就 $null）；結束一定 bh --stop
    foreach ($k in $vars.Keys) { Set-Item "env:$k" $vars[$k] }; $env:PYTHONUTF8 = "1"
    $cred = Join-Path $ROOT "secret\platform_login.xml"                # save_login.ps1 存的 DPAPI 帳密：登入過期時 bh_common.login() 自動登入
    if (Test-Path $cred) { $c = Import-Clixml $cred; $env:ESUN_LOGIN_EMAIL = $c.UserName; $env:ESUN_LOGIN_PASS = $c.GetNetworkCredential().Password }
    $script = (Join-Path $PSScriptRoot $name) -replace "\\", "/"
    try { $out = & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh < '$script'" }
    finally {
        Remove-Item env:ESUN_LOGIN_PASS, env:ESUN_LOGIN_EMAIL -ErrorAction SilentlyContinue
        & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh --stop" | Out-Null
    }
    $line = @($out | Where-Object { $_ -like "RESULT *" }) | Select-Object -Last 1
    if (-not $line) { Write-Host ($out -join "`n"); return $null }
    return $line.Substring(7) | ConvertFrom-Json
}
function Get-Sent([string]$td) {
    # 這個交易日最後一次有效送出：submissions.jsonl → decision_id、platform_status；registry.jsonl → 它的委託雜湊。壞行、平台查證沒收到（not_received）的略過；沒有 → $null
    $read = { param($p) if (Test-Path $p) { foreach ($ln in Get-Content $p -Encoding UTF8) { try { $ln | ConvertFrom-Json } catch { } } } }
    $s = @(& $read (Join-Path $RV "runs\submissions.jsonl") | Where-Object { $_.trade_date -eq $td -and $_.platform_status -ne "not_received" }) | Select-Object -Last 1
    if (-not $s) { return $null }
    $g = @(& $read (Join-Path $RV "runs\registry.jsonl") | Where-Object { $_.decision_id -eq $s.decision_id -and $_.orders_sha256 }) | Select-Object -Last 1
    return [pscustomobject]@{ id = $s.decision_id; status = $s.platform_status; orders_sha = $(if ($g) { $g.orders_sha256 } else { $null }) }
}

# ---------------------------------------------------------------- 0. 環境檢查
Say "== 0. 環境檢查" Cyan
if (-not (Test-Path $PY)) { Fail "找不到 Python：$PY" }
if (-not (Test-Path (Join-Path $RV "scripts\daily.py"))) { Fail "找不到 $RV（目錄連結）。先跑 TZZ\系統建置\rebuild_rv1_inputs.py links" }
$need = @(
    "examination\audit_inlcude_bloombreg\repro\factor_research\panel.pkl",
    "examination\audit_inlcude_bloombreg_2ndo\evidence\twse_holidaySchedule_115.json",
    "factor_research\pit_universe.csv",
    "factor_research\official_universe_2026.csv",
    "esun-agent-fund\config\active_etfs.csv",
    "tej_export\revenue_0.xlsx",
    "examination\remediation_v1\outputs\p2_market_extra.pkl"
)
foreach ($n in $need) { if (-not (Test-Path (Join-Path $ROOT $n))) { Fail "缺外部輸入：$ROOT\$n（見 TZZ\系統建置\rebuild_rv1_inputs.py）" } }
$Llm = -not $NoLlm -and -not $Offline                       # 離線重現不呼叫 API
if ($Llm -and -not (Test-Path (Join-Path $RV ".env"))) { Say "找不到 $RV\.env（API 金鑰）：這次不用 Claude，判斷文字用模板" Yellow; $Llm = $false }
$Events = -not $NoEvents -and -not $Offline                 # 離線重現不呼叫 Claude API，一律不帶事件層；是否真的 enabled 由 allow_enabled 決定
Set-Location $RV

# ---------------------------------------------------------------- 送出後記錄（只記剛放進送件資料夾的那一份）
if ($Record) {
    if (-not (Test-Path $LAST)) { Fail "沒有 $LAST：先跑一次產生 D-Plan" }
    $l = Get-Content $LAST -Raw -Encoding UTF8 | ConvertFrom-Json
    $sha = (Get-FileHash -Algorithm SHA256 (Join-Path $OUTBOX $l.dplan_file)).Hash.ToLower()
    if ($sha -ne $l.dplan_sha256) { Fail "送件資料夾裡的 $($l.dplan_file) 被改過，不記錄" }
    $now = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss") + "+08:00"
    Say "記錄送出：$($l.trade_date)  $($l.decision_id)  $now" Cyan
    Write-Host (Py @("scripts/daily.py", "record", "--trade-date", $l.trade_date, "--decision-id", $l.decision_id, "--submitted-at", $now, "--status", "confirmed"))
    exit 0
}

# ---------------------------------------------------------------- 自動上傳（步驟 13；bh 獨立無頭 Chrome，要先 bh --login 登入過平台）
# -Upload 只上傳看平台檢核、不按送出；-Submit 檢核全數通過才按「送出繳交」，平台確認收件後自動 -Record。都只處理 last_run.json 那一份
if ($Upload -or $Submit) {
    if (-not (Test-Path $LAST)) { Fail "沒有 $LAST：先跑一次產生 D-Plan" }
    $l = Get-Content $LAST -Raw -Encoding UTF8 | ConvertFrom-Json
    $file = Join-Path $OUTBOX $l.dplan_file
    if ((Get-FileHash -Algorithm SHA256 $file).Hash.ToLower() -ne $l.dplan_sha256) { Fail "送件資料夾裡的 $($l.dplan_file) 被改過，不上傳" }
    if ($Submit) {                                            # 同一份或同樣委託不重送；上一次狀態未確認就不盲目再送（與 daily.py record 的規則相同）
        $sent = Get-Sent $l.trade_date
        $cur = (Get-Content (Join-Path (Join-Path $RV $l.run_dir) "result.json") -Raw -Encoding UTF8 | ConvertFrom-Json).orders_sha256
        if ($sent -and $sent.status -eq "unknown") { Fail "上一次送出狀態未確認（$($sent.id)）：先查平台，再用 daily.py resolve --trade-date $($l.trade_date) --received yes|no 記錄結果" }
        if ($sent -and $sent.id -eq $l.decision_id) { Say "這份（$($l.decision_id)）已送出並記錄過，不重傳" Green; exit 0 }
        if ($sent -and $sent.orders_sha -eq $cur) { Say "委託與已送出的版本（$($sent.id)）相同，不重傳" Green; exit 0 }
    }
    $shots = Join-Path $RV (Join-Path $l.run_dir "upload")
    Say "== 上傳 $($l.dplan_file)（$($l.decision_id)；$(if ($Submit) { '檢核通過就送出' } else { '只檢核、不送出' })）" Cyan
    $res = Bh "submit_dplan.py" @{ DPLAN_PATH = $file; DPLAN_MODE = $(if ($Submit) { "submit" } else { "check" }); DPLAN_SHOTS = $shots }
    if (-not $res) { Fail "上傳腳本沒有回傳結果，沒有送出（截圖在 $shots）" }
    if ($res.rows) { Say ("  平台檢核：" + (@($res.rows) -join "；")) }
    if (-not $res.ok) {
        if ($res.stage -eq "confirm") {                      # 已按送出但沒等到收件確認：記 unknown，之後不會盲目重送
            $now = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss") + "+08:00"
            Write-Host (Py @("scripts/daily.py", "record", "--trade-date", $l.trade_date, "--decision-id", $l.decision_id, "--submitted-at", $now, "--status", "unknown"))
        }
        Fail "上傳停在 $($res.stage)：$($res.detail)（截圖 $($res.shot)）"
    }
    if ($res.stage -eq "checked") { Say ("平台檢核全數通過（{0}），沒有按送出" -f $(if ($res.rehearsal) { "試繳" } else { "正式時窗" })) Green; exit 0 }
    $at = ([datetime]::Parse($res.submitted_at)).ToLocalTime().ToString("yyyy-MM-ddTHH:mm:ss") + "+08:00"
    Say "已送出，平台確認收件：submission $($res.submission_id)，$at，今日第 $($res.attempts_used) 次" Green
    Write-Host (Py @("scripts/daily.py", "record", "--trade-date", $l.trade_date, "--decision-id", $l.decision_id, "--submitted-at", $at, "--status", "confirmed"))
    exit 0
}

# ---------------------------------------------------------------- 1. 決定 T 與 d
Say "== 1. 決定交易日" Cyan
$code = @"
import datetime as dt, os, sys
sys.path.insert(0, os.getcwd())
import pandas as pd
from src.live import daily as D
TD = D.trading_days(); now = dt.datetime.now(); today = pd.Timestamp(now.date())
arg = sys.argv[1] if len(sys.argv) > 1 else ''
if arg:
    T = pd.Timestamp(arg)
    assert T in TD, f'{arg} 不是交易日'
elif now.time() < dt.time(8, 55) and today in TD:
    T = today
else:
    T = TD[TD > today][0]
print(T.date(), TD[TD < T][-1].date())
"@
$out = $code | & $PY -X utf8 - $TradeDate
if ($LASTEXITCODE -ne 0) { Fail "無法決定交易日" }
$T, $d = ($out | Select-Object -Last 1).Trim() -split " "
if (([datetime]$T -le [datetime]$FIRST_CONTEST_DAY) -and -not $DataPack) { $FirstDay = $true }   # 10/27 以前（演練與首日）平台沒有資料包
Say "交易日 T = $T；決策用 d = $d 收盤後資料；首日模式 = $FirstDay；Claude 文字層 = $([bool]$Llm)；事件層 = $Events；早上複核 = $([bool]$Final)"
if (-not $Offline -and -not $TradeDate) {
    $h = (Get-Date).Hour * 100 + (Get-Date).Minute
    if ($h -ge 855 -and $h -lt 1930) { Say "提醒：現在不在繳交窗口（d 19:30 ~ T 08:55），d 日資料可能還沒定稿" Yellow }
}

# ---------------------------------------------------------------- 2. 抓資料
if ($Offline -or $SkipFetch -or $Final) { Say "== 2. 不抓資料，只用快取" Cyan }
else {
    # 單一抓取入口 daily.py fetch（10/20 起只連證交所、櫃買：8 個盤後來源 + 注意／處置清單 4 個（10/21 起，只寫進 D-Plan 文字）+ 今天的 OpenAPI 月營收快照；不連 mopsov、MoneyDJ，D4）。
    # 解析失敗的回應不會覆蓋好的快取（稽核 #4），同一晚重跑也安全。AS 沿用最後一份 ETF 快照（45 日內有效）。
    Say "== 2. 抓 $d 證交所、櫃買盤後資料、注意／處置清單與今天的官方月營收快照" Cyan
    $f = Py @("scripts/daily.py", "fetch", "--date", $d)
    Write-Host $f
    if ($f -match "FAILED") { Say "有來源抓取失敗（見上，已保留原有快取）。可稍後用同一指令重抓" Yellow }
}

# ---------------------------------------------------------------- 3. 資料包
$runArgs = @("scripts/daily.py", "run", "--trade-date", $T)
if ($FirstDay) { Say "== 3. 首日模式：不用資料包" Cyan; $runArgs += "--first-day" }
else {
    Say "== 3. 找資料包" Cyan
    $inbox = Join-Path $RV "inbox"; New-Item -ItemType Directory -Force $inbox | Out-Null
    $target = Join-Path $inbox "DataPack_$T.json"
    if ($DataPack) { Copy-Item $DataPack $target -Force }
    elseif (-not (Test-Path $target)) {
        $dl = Join-Path $env:USERPROFILE "Downloads"
        foreach ($f in (Get-ChildItem $dl -Filter *.json -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 30)) {
            try { $j = Get-Content $f.FullName -Raw -Encoding UTF8 | ConvertFrom-Json } catch { continue }
            if ($j.doc_type -eq "DataPack" -and $j.trade_date -eq $T -and $j.team_id -eq $TEAM) { Copy-Item $f.FullName $target; Say "用下載資料夾的 $($f.Name)"; break }
        }
    }
    # 沒有、或前日結算還沒好 → 用 bh 從平台下載（10/25 起）。已有完整的就不再下載：每次下載 generated_at 都不同，會換 decision_id、重花研究費
    $settled = { param($p) try { $j = Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json; ($null -ne $j.account) -and -not (@($j.missing) -contains "prev_settlement") } catch { $false } }
    if (-not $DataPack -and -not $Offline -and -not ((Test-Path $target) -and (& $settled $target))) {
        $tmp = Join-Path $inbox "DataPack_${T}.download.json"
        $dr = Bh "fetch_datapack.py" @{ DATAPACK_OUT = $tmp }
        if ($dr -and $dr.ok -and $dr.trade_date -eq $T -and $dr.team_id -eq $TEAM) { Move-Item $tmp $target -Force; Say "已從平台下載 $T 的資料包（缺前日結算：$(@($dr.missing) -contains 'prev_settlement')）" }
        else {
            Remove-Item $tmp -Force -ErrorAction SilentlyContinue
            Say ("平台下載資料包沒成功：{0}" -f $(if ($dr -and $dr.ok) { "平台目前給的是 $($dr.trade_date) 的資料包，不是 $T（前一交易日可能還沒結算，稍後重跑）" }
                                                elseif ($dr) { "HTTP $($dr.http)：$($dr.detail)" } else { "bh 沒有回傳（登入過期？請使用者執行 bh --login）" })) Yellow
        }
    }
    if (-not (Test-Path $target)) {
        if ($dr -and $dr.ok) { Fail "平台還沒提供 $T 的資料包（前一交易日可能還沒結算）：20–30 分鐘後重跑同一行指令，會自動再下載" }
        Fail "找不到 $T 的資料包。自動下載沒成功（見上一行）；也可以到平台「文件繳交」頁下載，存到「下載」資料夾後再跑一次"
    }
    $runArgs += @("--datapack", $target)
}
if ($Offline) { $runArgs += "--offline" }
if ($Llm) { $runArgs += "--llm" }
if ($Events) { $runArgs += @("--events", "enabled", "--layers", "A,B") }
if ($Final) { $runArgs += @("--phase", "final") }

# ---------------------------------------------------------------- 4. 產生 D-Plan（只讀這一次 run 印出的結果）
Say "== 4. 產生 D-Plan" Cyan
# 先把送件資料夾裡同一天的舊檔移走：這次沒成功，就不會留下可能被誤傳的舊 D-Plan
$stale = Join-Path $OUTBOX "D-Plan_${TEAM}_$T.json"
if (Test-Path $stale) { Remove-Item $stale -Force; Say "已移除送件資料夾裡 $T 的舊檔" }
if ((Test-Path $LAST) -and ((Get-Content $LAST -Raw -Encoding UTF8 | ConvertFrom-Json).trade_date -eq $T)) { Remove-Item $LAST -Force }
$runOut = Py $runArgs
$m = [regex]::Match($runOut, '(?ms)^\{.*?^\}')
if (-not $m.Success) { Write-Host $runOut; Fail "讀不到 run 的結果" }
$r = $m.Value | ConvertFrom-Json
if (-not $r.run_dir) { Fail ("狀態 {0}：{1}（沒有產生委託；處理方式見 OPERATIONS_RUNBOOK「狀態與處理」）" -f $r.status, ($r.notes -join "；")) }
$resPath = Join-Path (Join-Path $RV $r.run_dir) "result.json"
$full = Get-Content $resPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($full.decision_id -ne $r.decision_id) { Fail "result.json 與這次 run 的 decision_id 不一致" }

# ---------------------------------------------------------------- 5. 檢查與送件準備
Say "== 5. 結果" Cyan
$bad = @($full.self_check | Where-Object { -not $_.ok })
Say ("狀態 {0}；委託 {1} 筆；預估現金 {2:P1}；自檢未過 {3} 項；decision_id {4}{5}" -f $full.status, $full.n_orders, [double]$full.est_cash_ratio, $bad.Count, $full.decision_id, $(if ($r.reused) { "（同輸入，沿用先前結果）" } else { "" }))
if ($full.notes) { Say ("備註：" + ($full.notes -join "；")) Yellow }
if ($full.llm) { Say ("Claude 文字層：" + $(if ($full.llm.used) { "已採用" } else { "未採用，退回模板" })) }
if ($full.event_overlay) {                                   # 先印事件層結果，再判斷狀態（BLOCKED_EVENTS 時才看得到發生什麼事）
    $eo = $full.event_overlay
    $names = { param($xs) $t = @($xs | Where-Object { $_ } | ForEach-Object { if ($_.ticker) { $_.ticker } else { "$_" } }); if ($t.Count) { $t -join "、" } else { "無" } }
    Say ("事件層：模式 {0}；層級 {1}；狀態 {2}；送出方案 {3}" -f $eo.mode, (@($eo.layers) -join ","), $eo.status, $eo.submittable_variant) Cyan
    Say ("  生效限制：" + (& $names $eo.active)) Cyan
    Say ("  今日核准  A（暫緩買進）：{0}；B（減碼／出場）：{1}；LIFT（解除）：{2}；驗證器拒絕 {3} 項" -f (& $names $eo.accepted.A), (& $names $eo.accepted.B), (& $names $eo.accepted.LIFT), $eo.n_rejected) Cyan
    if ($eo.notes) { Say ("  事件層備註：" + (@($eo.notes) -join "；")) Cyan }
}
if ($full.status -eq "BLOCKED_EVENTS") {
    Fail ("狀態 BLOCKED_EVENTS：AI 方案、「F4＋生效限制」、純 F4 都沒通過檢查（程式錯誤）。不可送出，也不要改用 -NoEvents；前一晚已送出的版本仍有效。看 {0}\event_overlay\summary.json 並回報修正。見 remediation_v1\reports\OPERATIONS_RUNBOOK.md「狀態與處理」" -f $r.run_dir)
}
if ($full.status -notin @("OK", "DEGRADED") -or $bad.Count) {
    Fail "狀態 $($full.status)，不可送出。處理方式見 remediation_v1\reports\OPERATIONS_RUNBOOK.md「狀態與處理」"
}
if (@($full.notes | Where-Object { $_ -match "qfii" }).Count) {
    Say "外資持股表缺：上市股 F_HOLD 以其餘因子計分，發行股數改用前一日／TEJ（稽核 #1 已修，可選池不縮水）。可送出；截止前建議稍後重跑 D:\esun-agent-fund\daily.cmd（會重抓）" Yellow
}
New-Item -ItemType Directory -Force $OUTBOX | Out-Null
$src = Join-Path (Split-Path $resPath) $full.dplan_file
$dst = Join-Path $OUTBOX $full.dplan_file
Copy-Item $src $dst -Force
$sha = (Get-FileHash -Algorithm SHA256 $dst).Hash.ToLower()
[pscustomobject]@{ trade_date = $T; decision_id = $full.decision_id; run_dir = $r.run_dir; dplan_file = $full.dplan_file; dplan_sha256 = $sha;
                   status = $full.status; staged_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss") + "+08:00" } |
    ConvertTo-Json | Set-Content -Path $LAST -Encoding UTF8
Say "可送件：$dst" Green
if (-not $Final) { Say "下一步：平台上傳這個檔 → 確認「收件層檢核全數通過」→ 按「送出繳交」→ 再執行  D:\esun-agent-fund\daily.cmd -Record（或用 daily.cmd -Submit 自動完成這三步）" Green }
else {
    # 早上複核：這個 T 最後一次送出的版本 → 它的委託雜湊 → 和這次 run 的 orders_sha256 比。比對不了只警告，不影響送件檔
    $sent = Get-Sent $T
    if (-not $sent) { Say "這個交易日還沒有送件紀錄：請 daily.cmd -Submit（或手動上傳後 -Record）" Yellow }
    elseif ($sent.status -eq "unknown") { Say "上一次送出狀態未確認（$($sent.id)）：先查平台並用 daily.py resolve 記錄結果，再決定要不要送（不能當作已送出）" Yellow }
    elseif (-not $sent.orders_sha) { Say "查不到已送出版本（$($sent.id)）的委託雜湊：無法比對，請當作委託不同：daily.cmd -Submit（或手動上傳後 -Record）" Yellow }
    elseif ($sent.orders_sha -eq $full.orders_sha256) { Say "與已送出的版本委託相同，不用重傳（已送出 $($sent.id)；這次 $($full.decision_id)）" Green }
    else { Say "委託與已送出的版本不同：請 daily.cmd -Submit（或手動上傳後 -Record）（已送出 $($sent.id)；這次 $($full.decision_id)）" Yellow }
}

# ---------------------------------------------------------------- 6. 模擬帳本與儀表板（只在平常模式）
# 指定 -TradeDate 或 -Offline（重現、測試）時不更新，免得帳本被截短到舊日期；-Final（早上複核）也不更新。這一步失敗只警告：送件檔已經放好，不受影響。
if (-not $Offline -and -not $TradeDate -and -not $Final) {
    Say "== 6. 更新模擬帳本（$SHADOW_START 起算到 $d）與儀表板" Cyan
    $o = (& $PY -X utf8 (Join-Path $PSScriptRoot "shadow_run.py") $SHADOW_START $d | Out-String)
    $lastDay = @($o -split "`r?`n" | Where-Object { $_ -match "^\d{4}-\d{2}-\d{2} " })[-1]
    if ($LASTEXITCODE -eq 0) { $o = (& $PY -X utf8 (Join-Path $PSScriptRoot "dashboard.py") | Out-String) }
    if ($LASTEXITCODE -eq 0) { Say "最新一天：$lastDay"; Say "儀表板已更新：$ROOT\儀表板.html" Green }
    else { Write-Host $o; Say "模擬帳本或儀表板沒有更新（見上）。不影響送件，可稍後手動重跑 shadow_run.py、dashboard.py" Yellow }
}
if (-not $Offline) { Start-Process explorer.exe $OUTBOX }
exit 0
