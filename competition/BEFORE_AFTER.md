# BEFORE / AFTER（三種改進分開呈現）

## A. 錯誤修復（正確性）

| 項目 | 修復前 | 修復後 | 證據 |
|---|---|---|---|
| 下單張數 | compbt 用隔日成交均價定張數；不足時事後縮單 | 官方公式 `floor(w×前日淨值÷前日收盤÷1000)×1000`，事前以交易所次日漲停價做預算 | `tests/test_engine.py`；擾動未來資料 30/30 委託雜湊相同 |
| 決策可觸及未來 | exante_sim 的 Info 持有全期陣列 | Snapshot 只含 ≤d 的唯讀資料；AST 測試 decide 的匯入 | `test_decide_module_isolation` |
| 賣單沒成交時的資金 | 假設全數成交 | 依官方 DataPack 規則（缺均價只排除該檔），預算容忍一筆賣單失敗 | ENGINE_VALIDATION §5 |
| 股利／配股 | 報酬差推估、再投入 | 參考價事件帳；現金股利為應收、期末加回；配股為應收、不可賣 | `p2_corpaction_events.csv` |
| 第三次警告後 | 繼續計績效 | 停止（診斷續跑另外標記） | `test_third_warning_dq_stops` |
| 同值排序 | argsort 不穩定，結果不可重現 | 依（分數、代號）穩定排序 | `test_tie_break_stable...` |
| 特徵洩漏 | SCORE_MAIN、in_official150、全期欄位、未成熟標籤 | 四類檔分開、allowlist、標籤可得時間 | FEATURE_CONTRACT |
| 年分塊 CV 用未來年份 | 是 | 只用過去資料的 expanding walk-forward，截斷不變 | `truncation_check.json` |
| 2018/7 名單前視 | 納入評估 | 只暖機 | `test_universe_2018_jul_excluded` |
| SUE 佔位值 | 全部 ±2 視為錯誤 | 依來源簽章（−2.42e-14）移除；共同樣本下修正沒有增益 | `sue_audit.json` |

## B. 工程可靠性（新能力）

| 項目 | 修復前 | 修復後 |
|---|---|---|
| 規則 | 散在文件 | `configs/rules.yaml`（rules-v2；每條有來源、status） |
| 每日資料 | TEJ 一次性匯出 | 10 個官方來源的 adapter，附快取、雜湊、竄改偵測；與 TEJ 對照驗收 |
| 每日決策 | Agent 用不同策略，且從 held=[] 建倉 | DataPack（官方結算）→ 決策 → D-Plan v4.3，含 8 項自檢與 schema 驗證；冪等、鎖、降級狀態 |
| AS | 無資料（代理測試） | 30 檔真實 ETF 快照；三算法；每日抓取；合法性投影 |
| 對帳、提交 | 無 | reconcile、提交紀錄、25 次上限、狀態未確認時禁止重送 |
| 版本 | 無 | 內容雜湊 code_version＝D-Plan code_version；release zip＋RELEASE_MANIFEST |
| 測試 | 第二輪 4 項 | 62 項（引擎 30、研究 13、AS 7、每日管線故障 12） |

## C. 研究績效（同引擎、同成本、同限制；不得與 A 的修復混為一談）

| 比較（2020–2024，48 個 24 日賽季） | 每季平均差 | 統計 |
|---|---|---|
| F4（固定四因子）− λ=0 可交易基準 | +0.71% | Holm p<0.001，但選擇期與評估期重疊 |
| V3 選擇機制（只用過去資料）− 基準 | +0.25% | Holm p=0.085，不過門檻 |
| S4 − F4 | +0.01% | 不換策略 |

舊報告的「v3 折外超額 +1.75%／年」無法重現，而且來自有前視的引擎與舊分數，不再引用。
