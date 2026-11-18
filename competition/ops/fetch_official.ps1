<#
排行榜全部頁數的專用抓取（Linda 11/18 請求：11/18～11/27 每個交易日都要有；平台不給過去的榜，漏一天就補不回來）。
每天 19:10 由工作排程「玉山官方數據_抓取」執行（官方約 18:51 更新、19:00 前結算完）；只抓資料，不發布儀表板、不碰送件。
22:10 送件成功後與 09:05 儀表板那兩次也會跑同一支 fetch_official.py；這裡多一次機會，不靠送件成功。
結果寫進桌面「送件紀錄.txt」；沒抓齊就跳 Windows 通知。
#>
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$BOOK = Join-Path ([Environment]::GetFolderPath("Desktop")) "送件紀錄.txt"
function Log($msg) { Add-Content -Path $BOOK -Value ("{0} [官方數據] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $msg) -Encoding UTF8 }
function Notify($title, $msg) {
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $x = New-Object Windows.Data.Xml.Dom.XmlDocument
        $x.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$([Security.SecurityElement]::Escape($title))</text><text>$([Security.SecurityElement]::Escape($msg))</text></binding></visual></toast>")
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))
    } catch { }
}
try {
    # 帳密由 save_login.ps1 存的 DPAPI 檔放進環境變數（登入過期時 bh_common 自動登入），用完即刪；bh 結束一定 --stop
    $cred = "D:\esun-agent-fund\secret\platform_login.xml"
    if (Test-Path $cred) { $c = Import-Clixml $cred; $env:ESUN_LOGIN_EMAIL = $c.UserName; $env:ESUN_LOGIN_PASS = $c.GetNetworkCredential().Password }
    $env:PYTHONUTF8 = "1"
    try { $o = & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh < 'D:/esun-agent-fund/tools/fetch_official.py'" }
    finally { Remove-Item env:ESUN_LOGIN_PASS, env:ESUN_LOGIN_EMAIL -ErrorAction SilentlyContinue; & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh --stop" | Out-Null }
    $line = @($o | Where-Object { $_ -like "RESULT *" }) | Select-Object -Last 1
    if (-not $line) { throw "bh 沒有回傳" }
    $r = $line.Substring(7) | ConvertFrom-Json
    if ($r.stage) { throw "平台登入失敗（$($r.stage)）" }
    $n, $cnt = "$($r.ranking_all)" -split "/"
    if (@($r.ranking_all_err).Count -gt 0 -or $cnt -eq "None" -or $n -ne $cnt) { throw "排行榜全頁不完整：$($r.ranking_all) $(@($r.ranking_all_err) -join ',')" }
    Log ("{0} 排行榜全部 {1} 隊已存{2}" -f $r.date, $cnt, $(if ($r.ok) { "" } else { "（其他項目失敗：$(@($r.bad) -join ',')）" }))
} catch {
    Log "需要處理：排行榜全頁沒抓到：$($_.Exception.Message)"; Notify "玉山官方數據：排行榜沒抓到" $_.Exception.Message; exit 1
}
