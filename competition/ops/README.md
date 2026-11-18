# ops：排程、抓資料與送件腳本

原本放在舊 repo 的 `TZZ/系統建置/`，比賽期間在隊友電腦上由 Windows 工作排程呼叫。

| 檔案 | 用途 |
|---|---|
| `scheduled_run.ps1`、`install_schedule.ps1` | 每天 22:00 產生並送出 D-Plan；08:00 早上複核；`install_schedule.ps1` 也建 09:05 儀表板、19:10 官方數據兩個排程 |
| `run_daily.ps1`、`run_daily.cmd` | 一鍵產生當天的 D-Plan（呼叫 `../scripts/daily.py`） |
| `fetch_datapack.py`、`fetch_official.py` | 下載平台資料包、官方資料（11/18 起另存排行榜全部頁數 `ranking_all`） |
| `fetch_official.ps1` | 每天 19:10 只抓官方數據（含排行榜全部頁數），不發布儀表板、不碰送件（11/18 加） |
| `submit_dplan.py`、`platform_status.py`、`save_login.ps1` | 平台上傳、送件、查狀態 |
| `dashboard.py`、`public_dashboard.py`、`publish_dashboard.ps1` | 儀表板 |
| `rebuild_rv1_inputs.py`、`verify_rv1_inputs.py` | 重建與驗證 repo 外的輸入檔 |
| `shadow_run.py` | 影子演練 |

**注意：這些腳本寫死了隊友電腦的路徑**（`D:\esun-agent-fund`、Python 安裝位置），在其他電腦上要先改路徑才能用。回測和分析不需要這些腳本，直接用 `../scripts/daily.py` 和 `../src/`。
