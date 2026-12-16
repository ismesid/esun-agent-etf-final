# 賽後分析

比賽結束前後新做的分析都放在這裡，每個分析一個資料夾。

## 流程

1. **開資料夾**：複製 [_template/](_template/README.md)，改名成 `NN_簡短名稱/`，編號依序遞增。
2. **先寫計畫**：在 README 填好「問題、資料、方法、判斷標準」，**commit 之後才開始寫程式**。這樣可以證明判斷標準是事先訂好的，不是看了結果才訂的。
3. **只在自己的資料夾裡工作**：
   - 不改 `competition/`、`research/`。要用正式系統的程式，就 import 或呼叫，不要複製一份來改。
   - 原始資料從 `data/` 讀取，不要複製進資料夾。
4. **輸出**：
   - 小的結果（表格、圖、摘要，單檔 < 5 MB）放 `outputs/`，進 git。
   - 大檔或含新聞原文的，放 `data/derived/NN_名稱/`，不進 git。
5. **結束**：填 README 的「結果」和「結論」，並在下表加一行。

## 進度報告

每次報告一個資料夾，放在這裡，方便前後對照。

| 資料夾 | 時間 | 負責 | 狀態 |
|---|---|---|---|
| [progress_report_1/](progress_report_1/README.md) | 2026-10-29 | TyrannosaurusR | 完成 |
| [progress_report_2/](progress_report_2/README.md) | 比賽中期（到 11/16） | Linda Lin | 04 待 11/19 停跑後分析，其餘完成 |
| [final_report/](final_report/README.md) | 期末（比賽結束後） | Linda Lin | 完成：PDF `paper/`、簡報與講稿 `deck/`；待錄影 |

報告裡的每一部分都照上面的流程走（先寫計畫、commit、再寫程式），子資料夾放在該報告的資料夾裡，例如 `progress_report_2/01_performance/`。

## 獨立分析列表

不屬於某次報告的分析，放 `NN_名稱/`。

| # | 名稱 | 問題 | 狀態 |
|---|---|---|---|
| — | （目前沒有） | | |
