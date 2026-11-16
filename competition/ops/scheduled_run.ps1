<#
排程自動送件（Windows 工作排程器呼叫；使用者 2026-10-25 授權自動送出，見交接文件「現況速查」）。
  scheduled_run.ps1 -Mode Evening   每天 22:00：有時窗才產生 D-Plan → 平台檢核全數通過才送出；資料包未結算就每 20 分鐘重試到 01:00；沒時窗只抓資料
  scheduled_run.ps1 -Mode Morning   每天 08:00：今天是交易日才早上複核；委託變了或前一晚沒送成才重送（08:55 前）
  -DryRun                           送出那步改成只上傳檢核，也不看時窗與時間（試繳、測試用；絕不按送出）
所有判斷都交給 run_daily.ps1（-Submit 自己會擋：不在時窗、檢核沒過、狀態未確認、同樣委託）。這裡只負責：決定今晚要不要跑、重試、通知、紀錄。
任何異常都不送出，跳 Windows 通知並寫進桌面「送件紀錄.txt」；每次 run_daily 的完整輸出存在 D:\esun-agent-fund\sched_logs\。
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet("Evening", "Morning")][string]$Mode,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8            # 子程序 (run_daily.ps1) 的中文輸出用 UTF-8 傳回來
$ROOT = "D:\esun-agent-fund"
$RV = Join-Path $ROOT "examination\remediation_v1"
$PY = "C:\Users\E2546\AppData\Local\Python\bin\python.exe"
$RUN = Join-Path $PSScriptRoot "run_daily.ps1"
$LOGDIR = Join-Path $ROOT "sched_logs"; New-Item -ItemType Directory -Force $LOGDIR | Out-Null
$BOOK = Join-Path ([Environment]::GetFolderPath("Desktop")) "送件紀錄.txt"
$TAG = $(if ($Mode -eq "Evening") { "晚上" } else { "早上" }) + $(if ($DryRun) { "（演練）" } else { "" })
$SEND = $(if ($DryRun) { "-Upload" } else { "-Submit" })

function Log($msg) { Add-Content -Path $BOOK -Value ("{0} [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $TAG, $msg) -Encoding UTF8 }
function Notify($title, $msg) {
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $x = New-Object Windows.Data.Xml.Dom.XmlDocument
        $esc = { param($s) [Security.SecurityElement]::Escape([string]$s) }
        $x.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$(& $esc $title)</text><text>$(& $esc $msg)</text></binding></visual></toast>")
        $app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))
    } catch { Log "（Windows 通知失敗：$($_.Exception.Message)）" }
}
function Problem($msg) { Log "需要處理：$msg"; Notify "玉山送件：需要處理" $msg }
function RunDaily([string[]]$a) {
    # 跑 run_daily.ps1（獨立程序，因為它用 exit 結束）；完整輸出存檔，回傳 (輸出, 結束碼, 檔案)
    $f = Join-Path $LOGDIR ("{0}_{1}{2}.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"), $Mode, (($a -join "") -replace "-", "_"))
    $out = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $RUN @a | Out-String)
    $code = $LASTEXITCODE
    Set-Content -Path $f -Value $out -Encoding UTF8
    return @($out, $code, $f)
}
function LastLine($out) { (@($out -split "`r?`n" | Where-Object { $_.Trim() -and $_ -notmatch "^Press any key" }) | Select-Object -Last 1).Trim() }

$mutex = New-Object System.Threading.Mutex($false, "Global\esun_agent_fund_sched")
if (-not $mutex.WaitOne(0)) { Log "另一個排程還在跑，這次跳過"; exit 0 }
try {
    # ---------------------------------------------------------------- 今天的交易日 T、時窗開了沒、今天是不是交易日、最近一個已收盤日
    $code = @"
import datetime as dt, os, sys
sys.path.insert(0, os.getcwd())
import pandas as pd
from src.live import daily as D
TD = D.trading_days(); now = dt.datetime.now(); today = pd.Timestamp(now.date())
T = today if (now.time() < dt.time(8, 55) and today in TD) else TD[TD > today][0]
opens = T - pd.Timedelta(days=1) + pd.Timedelta(hours=19, minutes=30); closes = T + pd.Timedelta(hours=8, minutes=55)
print(T.date(), int(opens <= pd.Timestamp(now) < closes), int(today in TD), TD[TD <= today][-1].date())
"@
    Set-Location $RV
    $info = ($code | & $PY -X utf8 - | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0 -or -not $info) { Problem "無法判斷交易日（Python 失敗）"; exit 1 }
    $T, $open, $isTD, $dLast = $info.Trim() -split " "
    $open = $open -eq "1"; $isTD = $isTD -eq "1"
    if ($DryRun) { $open = $true; $isTD = $true }         # 演練不按送出：不看時窗，試繳期間也能把整條流程跑完

    if ($Mode -eq "Evening") {
        if (-not $open) {                                    # 週五、週六晚上等：沒有時窗，只抓資料（存月營收快照，不花研究費）
            $o = (& $PY -X utf8 scripts/daily.py fetch --date $dLast | Out-String)
            Log ("今晚沒有繳交時窗（下一個交易日 {0}）：只抓 {1} 的資料{2}" -f $T, $dLast, $(if ($o -match "FAILED") { "，有來源失敗" } else { "" }))
            exit 0
        }
        $until = [datetime]::Parse($T).AddHours(1)                                         # 重試到 T 當天 01:00
        if ((Get-Date) -ge $until) { $until = [datetime]::Parse($T).AddHours(8).AddMinutes(20) }   # 排程補跑（開機晚）：重試到 08:20
        while ($true) {
            $out, $c, $f = RunDaily @()
            if ($c -eq 0 -and $out -match "可送件：") { break }
            if ($out -match "平台還沒提供" -and (Get-Date).AddMinutes(20) -lt $until) { Log "T=$T 資料包還沒結算，20 分鐘後重試"; Start-Sleep -Seconds 1200; continue }
            Problem ("T=$T 產生 D-Plan 停止，沒有送出：{0}（完整輸出 {1}）" -f (LastLine $out), $f); exit 1
        }
        $status = ([regex]::Match($out, "狀態 (\S+?)；")).Groups[1].Value
    } else {
        if (-not ($isTD -and $open -and ($DryRun -or (Get-Date).TimeOfDay -lt [TimeSpan]"08:55"))) { Log "今天不是交易日或已過 08:55，不做早上複核"; exit 0 }
        $out, $c, $f = RunDaily @("-Final")
        if ($c -ne 0) { Problem ("T=$T 早上複核停止（前一晚送出的版本仍有效）：{0}（{1}）" -f (LastLine $out), $f); exit 1 }
        if ($out -match "不用重傳") { Log "T=$T 早上複核：委託與已送出的版本相同，不重傳"; exit 0 }
        if ($out -match "上一次送出狀態未確認") { Problem "T=$T 上一次送出狀態未確認：請開 session 照規則 §4.5 查平台"; exit 1 }
        if ($out -notmatch "委託與已送出的版本不同|還沒有送件紀錄|查不到已送出版本") { Problem ("T=$T 早上複核結果看不懂，沒有重送：{0}（{1}）" -f (LastLine $out), $f); exit 1 }
        if (-not $DryRun -and (Get-Date).TimeOfDay -ge [TimeSpan]"08:50") { Problem "T=$T 早上需要重送，但已過 08:50，來不及（前一晚的版本仍有效）"; exit 1 }
        $status = "早上複核後重送"
    }

    # ---------------------------------------------------------------- 送出（-Submit 自己會擋：不在時窗、檢核沒過、狀態未確認、同樣委託）
    $out2, $c2, $f2 = RunDaily @($SEND)
    $sub = [regex]::Match($out2, "submission (\d+)").Groups[1].Value
    if ($c2 -eq 0 -and $out2 -match "已送出，平台確認收件") {
        Log "T=$T 已送出，平台確認收件（submission $sub；$status）"; Notify "玉山送件：已送出" "T=$T submission $sub（$status）"
        # 送出就更新網頁儀表板（使用者 10/26：送出就放 → 頁面只能私人）；另開程序、不等它，失敗由它自己記錄
        Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $PSScriptRoot 'publish_dashboard.ps1')`""
        exit 0
    }
    if ($c2 -eq 0 -and $out2 -match "不重傳") { Log "T=$T 與已送出的版本相同，不重傳"; exit 0 }
    if ($c2 -eq 0 -and $DryRun -and $out2 -match "平台檢核全數通過") { Log "T=$T 演練：平台檢核全數通過，沒有按送出（$status）"; Notify "玉山送件（演練）" "T=$T 檢核通過，沒有送出"; exit 0 }
    Problem ("T=$T 送出步驟停止：{0}（完整輸出 {1}）" -f (LastLine $out2), $f2); exit 1
} catch {
    Problem "排程腳本例外：$($_.Exception.Message)"; exit 1
} finally {
    $mutex.ReleaseMutex()
}
