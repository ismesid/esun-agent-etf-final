<#
建立（或重建）兩個 Windows 工作排程，呼叫 scheduled_run.ps1：
  玉山送件_晚上  每天 22:00（-Mode Evening），10/27 起（10/26 晚第一次正式送出由 Claude 陪跑）
  玉山送件_早上  每天 08:00（-Mode Morning），10/27 起
  玉山儀表板_發布  每天 09:05（publish_dashboard.ps1）
  玉山官方數據_抓取  每天 19:10（fetch_official.ps1，排行榜全部頁數），11/18 起
設定：喚醒電腦執行（筆電要插電；電源計畫的喚醒計時器 AC 已開）、錯過就在開機後補跑、不同時跑兩個、只在使用者登入時執行（bh 要用這個帳號的 Chrome 設定檔）。
用法：powershell -NoProfile -ExecutionPolicy Bypass -File D:\esun-agent-fund\tools\install_schedule.ps1     移除：加 -Remove
#>
param([switch]$Remove)
$ErrorActionPreference = "Stop"
$script = "D:\esun-agent-fund\tools\scheduled_run.ps1"
$dash = "D:\esun-agent-fund\tools\publish_dashboard.ps1"
$official = "D:\esun-agent-fund\tools\fetch_official.ps1"
$jobs = @(
    @{ Name = "玉山送件_晚上"; Args = "-File `"$script`" -Mode Evening"; At = [datetime]"2026-10-27 22:00"; Limit = (New-TimeSpan -Hours 4) },
    @{ Name = "玉山送件_早上"; Args = "-File `"$script`" -Mode Morning"; At = [datetime]"2026-10-27 08:00"; Limit = (New-TimeSpan -Hours 1) },
    @{ Name = "玉山儀表板_發布"; Args = "-File `"$dash`""; At = [datetime]"2026-10-27 09:05"; Limit = (New-TimeSpan -Minutes 30) },    # 08:55 截止收件後才公開當天委託
    @{ Name = "玉山官方數據_抓取"; Args = "-File `"$official`""; At = [datetime]"2026-11-18 19:10"; Limit = (New-TimeSpan -Minutes 15) }  # 排行榜全部頁數（官方約 18:51 更新），11/18 加
)
foreach ($j in $jobs) {
    if (Get-ScheduledTask -TaskName $j.Name -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $j.Name -Confirm:$false }
    if ($Remove) { "已移除 $($j.Name)"; continue }
    $act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden $($j.Args)"
    $trg = New-ScheduledTaskTrigger -Daily -At $j.At
    $set = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit $j.Limit
    $pri = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $j.Name -Action $act -Trigger $trg -Settings $set -Principal $pri -Description "玉山 Agent 基金經理人自動化（$($j.Args)）" | Out-Null
    "已建立 $($j.Name)：每天 $($j.At.ToString('HH:mm'))，$($j.At.ToString('yyyy-MM-dd')) 起"
}
