# 已套用的更正（ERRATA_APPLIED）

每一項都寫出：舊說法 → 本輪處理 → 證據位置。

| # | 舊說法或狀態 | 本輪處理 | 證據 |
|---|---|---|---|
| 1 | 舊審計「改用 d 收盤估張數會有 228/1,585 天負現金」 | **撤回**，不再當作策略的實際違規率（那是舊審計器自身的前視錯誤）。原 compbt 用隔日成交價定張數的問題**仍已修復**：新引擎改用官方下單公式＋事前價格界限預算 | `reports/ENGINE_VALIDATION.md`；`src/engine/decide.py` |
| 2 | 第二輪 exante_sim「歷史零警告」 | 只適用於它建模的條件（全數成交、±10%、報酬差推估公司行動、無 AS、reinvest 股利）。新引擎在官方 DataPack 規則下重做：k=0／1 都是 0 警告，k=−1 不可行（522 次警告） | `outputs/p2/engine_scenarios.csv` |
| 3 | exante_sim 的 `Info` 持有全期陣列，`decide()` 觸及 `m` 與 `CB.target()` | 已追查並重寫：Snapshot 只複製 ≤d 的一列並設唯讀；decide.py 不匯入行情模組（AST 測試）；真實資料 30/30 日擾動後委託 hash 相同 | `tests/test_engine.py::test_decide_module_isolation`；`outputs/p2/R1_perturbation.csv` |
| 4 | 預算把可能沒有均價的賣單所得當作保證資金 | **風險已重現**（`test_sell_fails_buy_fills_naive_budget_can_go_negative`），而且官方 DataPack 證實「缺均價只排除該檔、其餘照常成交」。工程預設改為 k=1（容忍最大一筆賣單失敗）；完全不計賣單所得不可行 | `tests/test_engine.py`；ENGINE_VALIDATION §5 |
| 5 | 取消資格後仍往下跑；公司行動用報酬差推估；股利預設 reinvest | 取消資格後預設停止（診斷續跑的列標 `post_dq`）；公司行動改用參考價事件帳（不用 25% 閾值）；官方模式下現金股利記為應收、配股記為應收配股；長期研究回放明確標為 `research_total_return`。**既有結果不得稱為完整官方結算績效** | `src/engine/settle.py`；`outputs/p2_corpaction_events.csv` |
| 6 | 特徵洩漏只提到 SCORE_MAIN | 另外移除歷史列上的 `in_official150`、全期篩選後的欄位子集、與特徵同檔的未成熟標籤；以 allowlist 機器檢查；標籤附可得時間 | `reports/FEATURE_CONTRACT.md`；`tests/test_research.py` |
| 7 | 2018/7 名單前視「影響小」 | 已修：2018-08-01 以前無可選股（只暖機）；正式評估從 2020 起（walk-forward 暖機） | `src/engine/data.py::membership`；`test_universe_2018_jul_excluded` |
| 8 | SUE ±2 封頂「多為佔位值」；複審「修正後 IC 0.0198→0.0279」 | ±2 的盈虧轉折保留（383 筆）。佔位值改以來源簽章認定：非零常數 −2.42e-14，且 90% 的事件公布時分析師人數為 0。**共同樣本 IC：原始 0.0287、修正 0.0279 → 修正沒有增益**；複審看到的改善是樣本改變造成的 | `outputs/p3/sue_audit.json` |
| 9 | 安慰劑、PBO、bootstrap 的解讀 | 不得轉譯為「訊號必然真實」「未來獲利」「晉級機率」。本輪不計 PBO／DSR | `reports/STRATEGY_DECISION.md` §3 |
| 10 | 2025–26 結果 | 一律標「已查看診斷」，不當乾淨測試集 | `outputs/p5/pairs.csv`（family=viewed） |
| 11 | S4、MOM 的事後表現 | 只當唯一預註冊候選；DY 與 EP 同屬價值家族。結果：S4−F4 +0.01%/季，不換 | STRATEGY_DECISION §1 |
| 12 | 舊建議「提高 λ 追 P90」「隨機組合前 5% 等於晉級」「固定 +3% 估價即可保證安全」「AS 30% 是官方門檻」 | 全部不採用。λ 凍結為 1；預算改用交易所次日漲跌停價；AS 官方門檻是 15%（1005 更新），內部緩衝 20% 只是風控參數 | `configs/rules.yaml`；AS_COVERAGE_AND_LIMITS |
| 13 | 原審計 BT-010「AS 代理測試 59/1,585 天 <20%」 | 只適用舊規則與代理基準。用真實 30 檔 ETF（10/15–16）與 1005 規則計算：所有組合最小 AS ≥ 0.265 | `outputs/p4/as_summary.csv` |
| 14 | 規則：10/26、成交、股利、停牌估值 | 官方資料已解答（QA1018、DataPack v4.3、後台說明）：首日 10/27；缺均價只排除該檔；配股為應收、不計檔數；停牌以 0 計入 nav_tradable | `configs/rules.yaml`（rules-v2） |
| 15 | V3 報告的折外超額 +1.75% | 不可重現（副本 +2.17%，BT-007）；新引擎同一舊分數 +1.93%（k=1）／+2.04%（k=0）；舊 S_cv 本身不是乾淨的 OOS，已由 walk-forward 取代 | `baseline_metrics.csv`；`outputs/p2/engine_scenarios.csv` |
| 16 | 32 筆「疑似使用未公布季 EPS」 | 安慰劑窗口同樣有 32 筆吻合，屬於巧合量級；EP 遮蔽後 IC 幾乎不變。個案仍是 UNKNOWN（待人工對 MOPS） | `outputs/p3/pit_cases_summary.json` |
