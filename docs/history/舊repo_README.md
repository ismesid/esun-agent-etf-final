# DataMiningFinalProject2026

AI CUP 2026 玉山「Agent 基金經理人」比賽，隊伍 `TEAM_11586`。

**從這裡開始讀：[系統交付文件_20261020.md](系統交付文件_20261020.md)**（目前狀態的唯一入口：怎麼跑、已知問題、待辦）。

## 資料夾

| 位置 | 是什麼 |
|---|---|
| [remediation_v1/](remediation_v1/README.md) | 正式每日決策系統（guaisme）：官方資料 → F4 → 引擎 → D-Plan v4.3 → 自檢 → 送件紀錄 → 對帳 |
| [TZZ/系統建置/](TZZ/系統建置/) | 一鍵產生 D-Plan（`run_daily.cmd`）、重建與驗證 repo 外的輸入 |
| [TZZ/每日交易系統上線規劃.md](TZZ/每日交易系統上線規劃.md) | 整套系統的規劃、待決事項、各資料源 |
| [TZZ/競賽繳交/](TZZ/競賽繳交/)、[TZZ/比賽官方文件/](TZZ/比賽官方文件/) | 官方規格（D-Plan schema／撰寫指南 v4.3、DataPack 規格、說明書格式、比賽辦法） |
| `TZZ/隊友給的資料/` | TEJ、彭博資料（授權限制，不進 git） |
| [text_mining/](text_mining/README.md) | 文字探勘（gracee1109），研究模式，沒有接進決策 |
| [archive/](archive/README.md) | 已封存：圖探勘、λ2 檢驗、調查與理論筆記、舊交接文件、隊友早期版本 |

## 一行指令產生當天的 D-Plan（Windows PowerShell，或直接雙擊）

```
D:\esun-agent-fund\daily.cmd           # 晚上 19:30 後：產生下一個交易日的 D-Plan，放進 D:\esun-agent-fund\送件\
D:\esun-agent-fund\daily.cmd -Record   # 在平台上傳並按「送出」之後：記錄已送件
```

10/27（首日）以前沒有資料包，會自動用首日模式；10/28 起先到平台「文件繳交」頁下載資料包（存到「下載」資料夾即可）。`daily.cmd` 只是呼叫 `TZZ\系統建置\run_daily.ps1`（經由目錄連結 `D:\esun-agent-fund\tools`）。需要 repo 外的執行環境 `D:\esun-agent-fund\`（見系統交付文件 §2.2、§3）。
