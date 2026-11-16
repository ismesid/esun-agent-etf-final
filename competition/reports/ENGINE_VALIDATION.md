# Phase 2：決策與結算引擎驗證

程式：`src/engine/`（`market.py`、`snapshot.py`、`decide.py`、`settle.py`、`run.py`、`data.py`）。
資料：`scripts/p2_build_market.py` 從 TEJ 原始檔唯讀讀出**次日漲停價、次日跌停價、次日參考價**，並建立公司行動事件帳 `outputs/p2_corpaction_events.csv`。
規則：`configs/rules.yaml`（rules-v2，已納入 2026-10-18 的官方 DataPack、指南 v4.3、後台說明與問答）。

## 1. 架構與因果隔離

| 層 | 能看到什麼 | 保證方式 |
|---|---|---|
| `build_asof_snapshot(md, i, scores, trade_date)` | 第 i（=d）列：最近有效收盤（只用過去資料前向填補）、d 停牌、市值、可選池、分數、**d+1 漲停/跌停價**（d 收盤後即公布） | 只複製一列並設為唯讀；Snapshot 不保留 MarketData 參照 |
| `decide(snapshot, state, cfg)` | Snapshot ＋ 有效帳本 | AST 測試：decide.py 不匯入 market/settle/run，也不出現 `MarketData`／`vwap` |
| `settle(state, frozen, md, i1)` | d+1 成交均價、收盤、公司行動 | 唯一讀未來列的地方 |
| `simulate` | 逐日 snapshot → decide → settle | 取消資格後預設停止；診斷續跑時每列標 `post_dq` |

舊 `exante_sim` 的 `Info` 持有全期陣列，`decide` 又透過 `CB.target(m, …)` 觸及 `m`。新版已移除這條路徑（RM-02）。

## 2. 決策規則（與舊版差異）

- **官方下單公式**（G43 ⑥）：`floor(w × 前日淨值 ÷ 前日收盤 ÷ 1000) × 1000 − 現有整張`。宣告的 `target_weight` 先取 8 位小數，再用同一數值算股數，所以主辦方可以逐字重算（測試 `test_official_formula_and_whole_lots` 先抓到過「宣告值與計算值不一致」，已修正）。
- **事前預算**：`現金 + Σ賣量×次日跌停價×(1−賣費)［扣掉最大 k 筆賣單］ − Σ買量×次日漲停價×(1+買費) − 保留 ≥ 0`。不滿足時，對所有買進的權重增量乘上 s，二分搜尋最大可行的 s。價格界限直接用交易所的次日漲跌停價（已含升降單位與除權息參考價）；缺值時才由參考價 ±10% 並依升降單位取整推算；兩者都沒有就不下單。
- **穩定排序**：主鍵是 −傾斜權重，次鍵是股票代號；不加市值次序（RM-11）。
- **缺分數**：可選池中有分數比例 < 50% 時，有持股就不換股，只修正超限；沒有持股就用 λ=0 基準建倉。**絕不全現金**（RM-44）。個股缺分數取 z=0，數量記在 evidence。
- **零股**：永遠不下零股單。只剩零股的部位會佔用 30 檔上限，選股數自動降為 min(N, 30−零股檔數)（見 §4 發現 3）。

## 3. 測試（全部實跑）

`python -m pytest tests -q` → 輸出 `outputs/tests/pytest.log`。合成市場測試 30 項，對應 Phase 2「必要測試」1–8：

| 要求 | 測試 |
|---|---|
| 1 未來擾動、三組賣價探針 | `test_future_perturbation_synthetic`、`test_probe_three_sell_prices[90/100/110]`、`test_snapshot_no_future_rows`、`test_decide_module_isolation`、`test_tie_break_stable_by_ticker_and_column_shuffle` |
| 2 賣不掉但買成交、停牌、界限 | `test_sell_fails_buy_fills_naive_budget_can_go_negative`（重現風險）、`test_sell_fails_buy_fills_robust_budget_safe`、`test_no_vwap_excludes_only_that_order`、`test_halted_today_no_order_and_missing_bounds_no_order`、`test_tick_and_limit_prices`、`test_budget_uses_limit_up_bound` |
| 3 費稅、整張、零股、超賣、當沖 | `test_fees_and_tax`、`test_odd_lot_never_ordered_and_residual_kept`、`test_no_oversell_and_no_daytrade` |
| 4 首日、25% 現金、20/30 檔、分母同跌 | `test_first_day_build_valid_and_counts`、`test_cash_25_boundary_and_n_boundary`、`test_weight_denominator_falls_together` |
| 5 超限第 5／6 日、加碼立即、重新計時 | `test_cap_px_day5_ok_day6_warn_and_reset`、`test_cap_by_buy_immediate` |
| 6 無效回沖、第 3 次警告、股利一次、同日公司行動 | `test_invalid_day_revert_fees_and_ca_once`、`test_third_warning_dq_stops`、`test_dividend_official_added_once_at_end`、`test_stock_dividend_becomes_receivable_official` |
| 7 停牌估值 | `test_halt_valuation_flagged_both_modes`（官方以 0 計；研究模式用最近收盤；兩者都計 stale） |
| 8 手算帳本 | `test_hand_ledger`（21 檔建倉：現金與 NAV 誤差 < 0.01 元） |
| 其他 | `test_missing_scores_no_all_cash`、`test_posture_declared_consistent` |

金額容忍度事先設為 0.01 元（手算帳本）與 1e-6（其餘恆等式）。

## 4. 真實資料驗證（`scripts/p2_engine_validation.py` → `outputs/p2/`）

分數只是**輸入樣本**：使用舊 V3 `S_cv`，它不是乾淨的 OOS（RM-36）。本節驗證引擎，不選策略。期間 2018-08-01..2024-12-31（1,564 個結算日），長期比較用 `research_total_return` 股利模式（原因見發現 1）。

**R1 真實日期擾動**：從真實持股狀態（2019-06-30 後，22 檔）出發，隨機取 30 個決策日，把 d+1 之後的價格、停牌、可選池、公司行動、分數全部打亂 → **30/30 委託 sha256 相同**（`R1_perturbation.csv`）。

**R2 情境表**（`engine_scenarios.csv`）：

| 情境 | 年化 | 對理想化受限市值加權 | 警告 | 預算縮放日 | 若新買全失敗會 <20 檔的日數 |
|---|---|---|---|---|---|
| N22，無均價不成交（官方），k=0 | 17.26% | +2.04% | 0 | 340 | 19 |
| **N22，官方，k=1（建議預設）** | 17.15% | +1.93% | 0 | 439 | 19 |
| N22，官方，k=−1（完全不計賣單所得） | 9.60% | +0.75% | **522（2020-01-07 取消資格）** | 836 | 530 |
| N20，官方，k=0 | 17.19% | +1.96% | 0 | 336 | **309** |
| N20，官方，k=1 | 17.20% | +1.98% | 1 | 446 | 309 |
| N22，k=0，**官方股利模式** | 15.30% | +0.08% | 0 | 338 | 19 |
| N22，未分類事件視為配股（研究模式） | 17.43% | +3.01% | 83 | 385 | 2 |
| **同引擎 λ=0 可交易基準**，N22 | 13.16% | −2.06% | 0 | 12 | 1 |

全數成交（REG 字面）與無均價不成交的結果在 k≥0 時幾乎相同：開發期只有 0–1 筆單因隔日無均價被排除。

## 5. 發現

1. **官方股利模式不適合多年回放**：現金股利記為應收、期末才加回、不再投入。6 年下來應收配息累積，對總報酬基準每年落後約 2%（+0.08% vs +2.04%）。官方模式只用於 24 日賽季；長期比較改用 `research_total_return` 並明確標示，或改對同模式的 λ=0 基準。
2. **完全不信任賣單所得不可行**（k=−1）：現金累積超過 25%，522 次警告並取消資格。k=1（容忍任一筆賣單失敗）在兩種成交政策下都是 0 警告，代價約每年 0.1%。**工程預設改為 k=1**。這是有限歷史的結果，不是數學保證：同日兩筆以上大額賣單同時無均價，仍可能資金不足而整批作廢。
3. **零股殘餘會吃掉檔數上限**（研究模式、未分類事件視為配股）：出清後留下的零股無法合法賣出，最多 15 檔零股殘餘導致檔數 31–33，83 次警告。官方 DataPack 已說明配股在賽期內是「應收配股」，不計檔數。所以官方模式下這個風險只剩減資（Q7）；引擎在官方模式把配股放入 `receivable_shares`，並保守地以 min(N, 30−零股檔數) 選股。
4. **N=22 的緩衝有效**：若新買單全部失敗，持股跌破 20 檔的日數從 309（N20）降為 19（N22）。剩下 19 天的原因是當日新進檔數多；不是保證。
5. **λ=0 可交易基準比理想化受限市值加權低 2.06%/年**（22 檔截斷、整張、成本、現金拖累）。因此「對理想化指數的超額」會高估策略能力約 2%/年；Phase 5 的主要比較改對同引擎 λ=0 基準。
6. 和舊 exante_sim（N20：+2.24%）相比，新引擎 N20 k=0 為 +1.96%，相差 −0.28%/年。原因是官方公式取整、次日漲跌停價取代 ±10%、事件帳取代報酬差推估。

## 6. 尚未覆蓋（不得宣稱）

- 真實 AS（Phase 4）；減資處理（Q7）；費用取整（Q5）；作廢日費用（Q4，假設不計）。
- 公司行動分類：現金股利以 TEJ 現金股利率推定值比對（4,439 筆）；366 筆無法分類的重大事件做雙向敏感度；5,198 筆參考價雜訊排除。規則見 `p2_build_market.py` 文件字串。這不是官方事件表。
