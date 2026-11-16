<#
更新 Claude 網頁上的儀表板：每天 09:05，以及每次排程送出成功後（使用者 2026-10-26 決定：送出就放 → 頁面只能私人、只分享給隊友）。
  0. fetch_official.py 唯讀抓平台官方淨值、持股、排名
  1. public_dashboard.py 產生資料（只放正式送件；理由裡的 TEJ 衍生數值移除）
  2. 無介面的 claude -p 把 6 個 JSON 上傳到儀表板、更新各資料來源指向新檔（只開放 Artifact 工具）
成功、失敗都寫進桌面「送件紀錄.txt」；失敗跳 Windows 通知。不影響送件。
#>
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$URL = "https://claude.ai/artifact/35kFYf4NV3turJGiP4UNsq"
$PY = "C:\Users\E2546\AppData\Local\Python\bin\python.exe"
$DATA = "D:\esun-agent-fund\public_dash"
$BOOK = Join-Path ([Environment]::GetFolderPath("Desktop")) "送件紀錄.txt"
$LOG = Join-Path "D:\esun-agent-fund\sched_logs" ("{0}_dashboard.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"))
function Log($msg) { Add-Content -Path $BOOK -Value ("{0} [儀表板] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $msg) -Encoding UTF8 }
function Notify($title, $msg) {
    try {
        [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
        $x = New-Object Windows.Data.Xml.Dom.XmlDocument
        $x.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$([Security.SecurityElement]::Escape($title))</text><text>$([Security.SecurityElement]::Escape($msg))</text></binding></visual></toast>")
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))
    } catch { }
}
function FetchOfficial {
    # bh（獨立無頭 Chrome）唯讀抓官方數據；登入過期時用 save_login.ps1 存的 DPAPI 帳密自動登入；結束一定 bh --stop
    $cred = "D:\esun-agent-fund\secret\platform_login.xml"
    if (Test-Path $cred) { $c = Import-Clixml $cred; $env:ESUN_LOGIN_EMAIL = $c.UserName; $env:ESUN_LOGIN_PASS = $c.GetNetworkCredential().Password }
    $env:PYTHONUTF8 = "1"
    try { $o = & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh < 'D:/esun-agent-fund/tools/fetch_official.py'" }
    finally { Remove-Item env:ESUN_LOGIN_PASS, env:ESUN_LOGIN_EMAIL -ErrorAction SilentlyContinue; & "C:\Program Files\Git\bin\bash.exe" -c "~/.claude/scripts/bh --stop" | Out-Null }
    $line = @($o | Where-Object { $_ -like "RESULT *" }) | Select-Object -Last 1
    if ($line) { return $line.Substring(7) | ConvertFrom-Json } else { return $null }
}
try {
    $off = FetchOfficial
    if (-not ($off -and $off.ok)) { Log ("官方數據沒抓到，沿用上一次的（{0}）" -f $(if ($off) { "$($off.stage) $($off.bad -join ',')" } else { "bh 沒有回傳" })) }
    $gen = (& $PY -X utf8 (Join-Path $PSScriptRoot "public_dashboard.py") | Out-String)
    if ($LASTEXITCODE -ne 0) { throw "產生資料失敗：$gen" }
    $now = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss") + "+08:00"
    $prompt = @"
更新儀表板 $URL 的資料，只做下面這些事，不要改頁面或其他文件：
1. 對 nav、days、orders、events、holdings、status 這 6 個 id，各用一次 Artifact 工具 action=upload_asset 上傳 $DATA\<id>.json 到 $URL（每個檔案一次呼叫）。
2. 用一次 Artifact 工具 action=write_db、db_op=batch，對每個 id 做 op=update、collection=datasets、doc_id=<id>，data 為 {"source": {"kind": "file", "url": <該檔上傳回覆的 url 原樣>, "name": "<id>.json"}, "updated": {"at": "$now", "by": "Claude（每日自動發布）"}}。
3. 全部成功只回覆一行 OK；任何一步失敗回覆一行 FAIL: 原因。
"@
    Set-Location "D:\esun-agent-fund"
    # 只給 Artifact 與 Read 兩個工具（上傳要讀檔），沒有 shell、寫檔、網路、其他連接器。上傳需要批准、非互動只能 bypass，
    # 所以用拒絕規則（bypass 下仍有效）擋住所有放機密的地方：資料裡有新聞與公告引文，萬一夾帶指令，也讀不到金鑰與帳密。
    # repo 與其連結（.env、TEJ 資料）、平台帳密、TEJ 匯出、使用者家目錄（Claude 登入、瀏覽器設定檔）。10/27 實測：讀這些地方的探針檔都被拒絕
    $deny = @("Read(//d/esun-agent-fund/examination/**)", "Read(//d/esun-agent-fund/secret/**)", "Read(//d/esun-agent-fund/tej_export/**)",
              "Read(//d/課業/**)", "Read(//c/Users/**)")
    Set-Location $DATA
    $env:CLAUDE_CODE_ENTRYPOINT = "claude-vscode"       # 10/27 實測：Artifact 工具只在這個進入點出現；從工作排程啟動時沒有這個變數 → 沒有發布工具
    $out = (& claude -p $prompt --tools Artifact Read --strict-mcp-config --disallowedTools @deny --permission-mode bypassPermissions --model sonnet | Out-String)
    Set-Content -Path $LOG -Value ($gen + "`n---`n" + $out) -Encoding UTF8
    $last = (@($out -split "`r?`n" | Where-Object { $_.Trim() }) | Select-Object -Last 1).Trim()
    if ($last -match "^OK") { $g = $gen | ConvertFrom-Json; Log "已更新網頁儀表板（送件 $($g.days) 天、官方 $($g.official)）"; exit 0 }
    throw "claude 回覆：$last（完整輸出 $LOG）"
} catch {
    Log "需要處理：網頁儀表板沒更新：$($_.Exception.Message)"; Notify "玉山儀表板：沒更新" $_.Exception.Message; exit 1
}
