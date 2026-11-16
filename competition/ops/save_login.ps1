<#
存平台帳密給自動重新登入用（使用者 2026-10-25 選擇）。由使用者本人在自己的終端機執行一次：
  powershell -NoProfile -ExecutionPolicy Bypass -File D:\esun-agent-fund\tools\save_login.ps1
跳出 Windows 帳密視窗輸入「玉山 AI 競技場」的 Email 與密碼；以 Windows DPAPI 加密存到 D:\esun-agent-fund\secret\platform_login.xml，
只有這台電腦的這個 Windows 帳號解得開。檔案在 repo 外，不進 git；Claude 不讀、不印這個檔。改密碼後重跑一次即可。
#>
$ErrorActionPreference = "Stop"
$dir = "D:\esun-agent-fund\secret"; New-Item -ItemType Directory -Force $dir | Out-Null
$c = Get-Credential -Message "玉山 AI 競技場（esun-ai-challenge.tw）的登入 Email 與密碼"
if (-not $c -or -not $c.UserName -or -not $c.GetNetworkCredential().Password) { Write-Host "沒有輸入，未儲存" -ForegroundColor Yellow; exit 1 }
$c | Export-Clixml -Path (Join-Path $dir "platform_login.xml")
Write-Host "已加密儲存（只有這個 Windows 帳號能讀）：$dir\platform_login.xml" -ForegroundColor Green
