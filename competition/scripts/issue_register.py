"""
問題對照表的唯一來源 → issue_register.csv。
狀態 (進度): TODO / IN_PROGRESS / IMPLEMENTED_UNVERIFIED / VERIFIED / BLOCKED_EXTERNAL / DEFERRED
規則有效性另欄: PASS / FAIL / UNKNOWN / N/A (只對規則類項目填)
用法: python issue_register.py
"""
import csv, os
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = "audit_inlcude_bloombreg/FACTOR_SELECTION_AUDIT_MASTER.md"; B = "audit_inlcude_bloombreg_2ndo/SECOND_OPINION_REVIEW.md"; S = "second_opinion_20261017/SECOND_OPINION.md"
# (new_id, audit_ids, title, evidence, fix_location, depends, priority, regression_test, command, output, status, rule_validity)
I = [
 # ---------------- 交易/結算引擎
 ("RM-01", "BT-003;S1", "compbt 以 d+1 VWAP 定張數與事後縮單", f"{A} BT-003; {B} §3", "src/engine/decide.py (官方公式 floor(w×NAV/close/1000)×1000 + 事前預算)", "", "P1", "tests/test_engine.py::test_future_perturbation*, test_probe_*", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-02", "S1(2ndo 新)", "exante_sim 的 Info 持有全期陣列, decide() 經 m/CB.target 可觸及未來", "ERRATA_APPLIED.md #3", "src/engine/snapshot.py (只複製 ≤d 列, 唯讀陣列) + decide 只收 Snapshot", "RM-01", "P1", "test_snapshot_no_future_rows, test_decide_signature_isolation", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-03", "2ndo 新", "預算把隔日可能無 VWAP 的賣單所得當保證資金", "ERRATA_APPLIED.md #4", "src/engine/decide.py robust_sell_failures=k; settle 情境 fill_policy", "RM-01", "P1", "test_sell_fails_buy_fills_*", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "UNKNOWN"),
 ("RM-04", "2ndo 新", "價格界限一律前收 ±10%, 未用次日參考價/升降單位", "ERRATA_APPLIED.md", "src/engine/pricebounds.py (TEJ 次日開盤參考價 + tick)", "RM-01", "P1", "test_tick_*, test_ref_price_exdiv", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-05", "BT-005", "N=20 無持股數緩衝", f"{A} BT-005", "configs/engine.yaml N=22 工程預設, N=20 對照", "RM-01", "P1", "test_n_boundary_*", "python scripts/p5_run_experiments.py", "outputs/p5/", "IMPLEMENTED_UNVERIFIED", "N/A"),
 ("RM-06", "BT-004;2ndo 新", "股利預設 reinvest; 公司行動以報酬差推估並用 25% 閾值分類", f"{A} BT-004; ERRATA #5", "src/engine/corpactions.py (參考價事件帳 + DY 推定現金股利; official 模式期末加回)", "RM-07", "P1", "test_dividend_once_*, test_ca_and_invalid_same_day", "python -m pytest tests", "outputs/tests/pytest.log", "IMPLEMENTED_UNVERIFIED", "UNKNOWN"),
 ("RM-07", "2ndo 新", "公司行動缺事件來源 (現金/股票股利/減資無法分開)", "outputs/p2_corpaction_events.csv", "src/engine/corpactions.py; OPEN_QUESTIONS Q7", "", "P2", "test_ca_classification_*", "python scripts/p2_build_market.py", "outputs/p2_corpaction_events.csv", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-08", "2ndo 新", "第三次警告後仍續跑並混入績效", "ERRATA #5", "src/engine/settle.py: dq 後停止有效績效 (診斷續跑另欄)", "RM-01", "P1", "test_third_warning_dq_stops", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-09", "BT-006", "價格超限 5 日寬限/買進超限立即警告", f"{A} BT-006", "src/engine/settle.py validate()", "RM-01", "P1", "test_cap_px_5d_6d, test_cap_by_buy_immediate, test_cap_timer_reset", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "PASS"),
 ("RM-10", "BT-009", "出清賣出零股 (辦法不進行零股交易)", f"{A} BT-009", "src/engine/decide.py 只下整張; 零股殘餘保留並估值", "RM-06", "P3", "test_odd_lot_never_ordered", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "UNKNOWN"),
 ("RM-11", "BT-007;FAC-007;STAT", "np.argsort 同值不穩定 (CNTD60 78% 天同值)", f"{A} BT-007", "src/engine/decide.py: lexsort (分數, 代號) 穩定排序; 不加市值次序", "", "P2", "test_tie_break_stable_by_ticker, test_shuffle_columns_same_orders", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-12", "BT-008", "成交均價口徑 (TEJ 成交值/量) 未經主辦方確認", f"{A} BT-008", "rules.yaml vwap_definition (指南: 成交金額÷成交股數 = 相同口徑); ±0.3% 敏感度", "", "P2", "p5 敏感度", "python scripts/p5_run_experiments.py", "outputs/p5/", "IMPLEMENTED_UNVERIFIED", "PASS"),
 ("RM-13", "2ndo 新", "無效日回沖、費用、公司行動同日只處理一次", "ERRATA", "src/engine/settle.py", "RM-06", "P1", "test_invalid_day_revert_*, test_ca_and_invalid_same_day", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "UNKNOWN"),
 ("RM-14", "2ndo 新", "停牌無新報價時 NaN 被靜默填值", "", "src/engine/settle.py valuation_policy=last_close 明示 + 旗標", "", "P2", "test_halt_valuation_flagged, test_nan_never_zero", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "UNKNOWN"),
 ("RM-15", "2ndo 新", "手算微型帳本與引擎對帳", "", "tests/test_engine.py::test_hand_ledger", "RM-01", "P1", "test_hand_ledger", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-16", "D-Plan 指南", "官方下單公式與 posture/現金區間宣告一致性", "esun-agent-fund/docs/official/D-Plan_撰寫指南_v4.2.md §⑥ §③", "src/engine/decide.py + src/engine/dplan_checks.py", "RM-01", "P1", "test_official_formula_*, test_posture_*", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "PASS"),
 # ---------------- 規則
 ("RM-20", "S(10/26)", "2026-10-26 休市與初賽首日/文件期限重疊", f"{B}; evidence/twse_holidaySchedule_115.json", "rules.yaml calendar; OPEN_QUESTIONS Q1", "", "P0", "test_calendar_*", "python scripts/p1_calendar.py", "outputs/p1_trading_calendar.csv", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-21", "辦法 vs 指南", "全數成交 (辦法) vs 無成交價不成交 (指南)", "rules §六(四); 指南 §⑥", "rules.yaml fill_policy 兩情境", "", "P1", "test_sell_fails_buy_fills_*", "python -m pytest tests", "outputs/tests/pytest.log", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-22", "辦法", "股票股利零股如何處理 (只能整張下單)", "rules §六(十)(十二)", "OPEN_QUESTIONS Q6", "", "P2", "", "", "", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-23", "辦法", "費用/稅額取整單位", "Agent config cash_rounding_confirmed=false", "rules.yaml fees.rounding=unknown; 引擎不取整 (float) 並報告上限差", "", "P3", "", "", "", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-24", "辦法", "提交次數 25/日、有效繳交 ≥22/24 日", "rules §二(八) §四(三)", "rules.yaml submission", "", "P2", "", "", "", "VERIFIED", "PASS"),
 # ---------------- 資料/PIT/洩漏
 ("RM-30", "S(2018/7);PIT", "2018/7 使用月底才知道的名單", f"{B} d01 [1]", "src/research/universe.py: 2018-01..07 只暖機, 正式評估 ≥2018-08-01", "", "P1", "test_universe_2018_jul_excluded", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-31", "S(leak)", "特徵檔含全期 SCORE_MAIN", f"{B}; {S}", "src/research/feature_contract.py allowlist", "", "P1", "test_allowlist_rejects_*", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-32", "S(leak)", "特徵檔歷史列含 2026 in_official150", f"{B}", "deployment_metadata 分檔; allowlist 拒收", "RM-31", "P1", "test_allowlist_rejects_in_official150", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-33", "S(leak)", "特徵欄位集合為全期篩選結果", f"{B}", "outputs/p3/predictors 提供全部候選原始欄位 + 選擇歷史揭露", "RM-31", "P1", "test_candidate_set_not_selected_on_future", "python scripts/p3_build_features.py", "outputs/p3/", "VERIFIED", "N/A"),
 ("RM-34", "S(leak)", "標籤未成熟 (≤2024 的列用 2025 價格)", f"{B} d01 [3]", "labels 加 label_start/end/available_at; 訓練要求 available_at ≤ cutoff", "", "P1", "test_immature_label_excluded", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 ("RM-35", "STAT-007", "年分塊 CV 用未來年份訓練", f"{A} STAT-007", "src/research/walkforward.py expanding + purge by label overlap", "RM-34", "P1", "test_walkforward_train_before_test, test_purge_overlap", "python scripts/p3_walkforward.py", "outputs/p3/fold_manifest.csv", "VERIFIED", "N/A"),
 ("RM-36", "S_cv 重用", "舊 S_cv 不可當乾淨 OOS", "", "由修正管線重產 S_wf", "RM-35", "P1", "test_truncation_invariance_scores", "python scripts/p3_walkforward.py", "outputs/p3/", "VERIFIED", "N/A"),
 ("RM-37", "PIT-008", "F_HOLD 公布時點無時間戳", f"{A} PIT-008", "FEATURE_CONTRACT: 保守 d 日盤後可用 → 只在 d+1 下單 (已是); 標 UNKNOWN", "", "P2", "", "", "", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-38", "PIT-005;S14", "彭博週六戳記不能證明未回補", f"{B}", "FEATURE_CONTRACT: 週資料延 1 交易日 + 賽中快照", "", "P2", "", "", "", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-39", "PIT-002;2ndo d01[4]", "32 筆 TEJ 隱含 EPS4 疑似含未公布季", f"{B} d01 [4]", "outputs/p3/pit_case_closure.csv 逐筆核對 + EP 隔離敏感度", "", "P2", "", "python scripts/p3_pit_cases.py", "outputs/p3/pit_case_closure.csv", "IMPLEMENTED_UNVERIFIED", "UNKNOWN"),
 ("RM-40", "主報告 20 筆報酬異常", "TEJ 報酬率異常改寫 (01_build_panel bad 規則)", "repro_logs/01_build_panel.log", "outputs/p3/pit_case_closure.csv (逐筆對參考價)", "", "P2", "", "python scripts/p3_pit_cases.py", "outputs/p3/pit_case_closure.csv", "IMPLEMENTED_UNVERIFIED", "UNKNOWN"),
 ("RM-41", "SUE-001;S(SUE)", "SUE 佔位值: 近零不足以證明缺值", f"{B} d01 [2]", "src/research/sue_fix.py: 只標記, 不進策略; 共同樣本 IC", "", "P3", "", "python scripts/p3_sue_audit.py", "outputs/p3/sue_*", "IMPLEMENTED_UNVERIFIED", "UNKNOWN"),
 ("RM-42", "PIT-012", "SUE 同日多筆取最新期別 (決定性)", f"{A} PIT-012", "sue_fix: 依公告時間+期別穩定排序", "RM-41", "P3", "", "python scripts/p3_sue_audit.py", "outputs/p3/", "IMPLEMENTED_UNVERIFIED", "N/A"),
 ("RM-43", "PIT-009", "產業分類用現況套歷史", f"{A} PIT-009", "_IN 因子不進正式候選; 曝險分解標限制", "", "P3", "", "", "", "DEFERRED", "N/A"),
 ("RM-44", "OPS-001", "因子缺值 → 全現金", f"{B} OPS-001", "src/engine/decide.py: 缺分數 → 維持持股/基準權重, 不全現金", "", "P1", "test_missing_scores_no_all_cash", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "N/A"),
 # ---------------- AS
 ("RM-50", "BT-010", "無真實 30 檔主動 ETF 前十大", f"{A} BT-010", "src/compliance/active_share.py + data/etf_snapshots (缺)", "", "P1", "test_as_*", "python -m pytest tests", "outputs/tests/pytest.log", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-51", "BT-010", "AS 口徑 (原始權重 vs 前十正規化)", "rules §六(十三)", "A/B/C 三算法並列; OPEN_QUESTIONS Q3", "RM-50", "P1", "test_as_methods_*", "python -m pytest tests", "outputs/tests/pytest.log", "BLOCKED_EXTERNAL", "UNKNOWN"),
 ("RM-52", "2ndo", "合法性投影 (現金/檔數/單股/整張/AS 聯合)", "", "src/compliance/projection.py", "RM-50", "P1", "test_projection_*", "python -m pytest tests", "outputs/tests/pytest.log", "IMPLEMENTED_UNVERIFIED", "N/A"),
 # ---------------- 統計/策略
 ("RM-60", "STAT-001/002", "終審窗與開發期折外重複使用", f"{A} STAT-001", "EXPERIMENT_PREREGISTRATION.md (hash) 先於結果", "", "P1", "", "", "reports/EXPERIMENT_PREREGISTRATION.md", "VERIFIED", "N/A"),
 ("RM-61", "STAT-003/004/005;S7,S8", "PBO/bootstrap/placebo 不得解讀為獲利或晉級機率", f"{B} S7 S8", "ERRATA_APPLIED.md; STRATEGY_DECISION.md 措辭", "", "P2", "", "", "", "VERIFIED", "N/A"),
 ("RM-62", "FAC-008;2ndo e01", "S4/MOM 事後表現不構成換策略依據", f"{B} §4", "預註冊: 至多 1 個候選 (S4), 標明事後提出", "RM-60", "P2", "", "python scripts/p5_run_experiments.py", "outputs/p5/", "IMPLEMENTED_UNVERIFIED", "N/A"),
 ("RM-63", "FAC-005", "F_HOLD 與 SIZE 相關, 經濟依據弱", f"{A} FAC-005", "Phase 5 曝險分解與消融", "RM-60", "P2", "", "python scripts/p5_run_experiments.py", "outputs/p5/", "IMPLEMENTED_UNVERIFIED", "N/A"),
 ("RM-64", "STAT-006", "單季訊噪比低; 季節模擬須從現金、不重疊", f"{A} STAT-006", "src/research/seasons.py", "RM-01", "P1", "test_season_reset", "python scripts/p5_run_experiments.py", "outputs/p5/", "IMPLEMENTED_UNVERIFIED", "N/A"),
 # ---------------- 營運 (Phase 6-8 只提案)
 ("RM-70", "Agent", "Agent 未接共用引擎 / 從 held=[] 建倉", "BASELINE_INVENTORY §1", "PHASE6_8_PROPOSAL.md", "RM-01", "P1", "", "", "", "DEFERRED", "N/A"),
 ("RM-71", "Agent", "提交 dry-run、冪等、對帳、重啟恢復", "", "PHASE6_8_PROPOSAL.md", "RM-70", "P1", "", "", "", "DEFERRED", "N/A"),
 ("RM-72", "Agent", "端到端演練、凍結、GO/NO-GO", "", "PHASE6_8_PROPOSAL.md", "RM-71", "P1", "", "", "", "DEFERRED", "N/A"),
]
# ---- 最終狀態 (2026-10-18, 依實際測試與輸出; 覆寫上方草稿欄位) ----
FINAL = {
 "RM-01": ("VERIFIED", "PASS", "官方公式 + 次日漲跌停預算; 30/30 真實日擾動相同"),
 "RM-02": ("VERIFIED", "N/A", "AST 隔離 + Snapshot 唯讀"),
 "RM-03": ("VERIFIED", "PASS", "風險已重現; DataPack 證實會發生; 預設 k=1 (0 警告), k=-1 不可行"),
 "RM-04": ("VERIFIED", "PASS", "TEJ 次日漲跌停價; 缺值以參考價+tick 推算"),
 "RM-05": ("VERIFIED", "N/A", "N22 0 警告 vs N20 4 警告 (48 季)"),
 "RM-06": ("IMPLEMENTED_UNVERIFIED", "UNKNOWN", "事件帳由參考價+現金股利率推定; 366 筆未分類做雙向敏感度; 無官方事件表"),
 "RM-07": ("BLOCKED_EXTERNAL", "UNKNOWN", "需官方除權息/減資事件表; 減資處理 Q7"),
 "RM-08": ("VERIFIED", "PASS", ""), "RM-09": ("VERIFIED", "PASS", "BACKEND 5.2/5.3 一致"),
 "RM-10": ("VERIFIED", "PASS", "官方模式配股為應收 → 賽期內無零股"),
 "RM-11": ("VERIFIED", "N/A", "lexsort(-tilt, code); 欄位重排逐字相同"),
 "RM-12": ("VERIFIED", "UNKNOWN", "成本 +0.3% 敏感度方向不變; 均價口徑 Q12"),
 "RM-13": ("VERIFIED", "UNKNOWN", "作廢日費用 Q4 (假設不計)"),
 "RM-14": ("VERIFIED", "PASS", "DataPack: 查無收盤價以 0 計入 nav_tradable"),
 "RM-15": ("VERIFIED", "N/A", "21 檔手算帳本誤差 < 0.01 元"),
 "RM-16": ("VERIFIED", "PASS", "宣告權重 = 計算權重 (8 位); posture 計算"),
 "RM-20": ("VERIFIED", "PASS", "QA1018: 首日 10/27, 10/26 19:30 起繳交"),
 "RM-21": ("VERIFIED", "PASS", "DataPack: 缺均價只排除該檔"),
 "RM-22": ("VERIFIED", "PASS", "DataPack: 應收配股不可賣、不計檔數"),
 "RM-23": ("BLOCKED_EXTERNAL", "UNKNOWN", "Q5"), "RM-24": ("VERIFIED", "PASS", "BACKEND 4.3 截止前最後一次送出"),
 "RM-30": ("VERIFIED", "N/A", ""), "RM-31": ("VERIFIED", "N/A", ""), "RM-32": ("VERIFIED", "N/A", ""), "RM-33": ("VERIFIED", "N/A", "全部 271 候選 + 折內選欄"),
 "RM-34": ("VERIFIED", "N/A", "標籤可得時間; 2024 末未成熟 300/900/1650/3150 列"),
 "RM-35": ("VERIFIED", "N/A", "expanding WF + 截斷不變"), "RM-36": ("VERIFIED", "N/A", "wf_scores.pkl 取代 S_cv"),
 "RM-37": ("BLOCKED_EXTERNAL", "UNKNOWN", "需 MI_QFIIS 公告時間"), "RM-38": ("BLOCKED_EXTERNAL", "UNKNOWN", "需賽中每日快照"),
 "RM-39": ("BLOCKED_EXTERNAL", "UNKNOWN", "安慰劑同量級 (32 vs 32) → 無前視證據; 個案需人工對 MOPS; EP IC 0.0298→0.0295"),
 "RM-40": ("VERIFIED", "N/A", "20/20 與參考價一致"),
 "RM-41": ("VERIFIED", "N/A", "來源簽章 -2.42e-14; 共同樣本 IC 無增益; SUE 不進策略"),
 "RM-42": ("VERIFIED", "N/A", "同日 119 筆依 (公布時間, 期別) 穩定處理"),
 "RM-43": ("DEFERRED", "N/A", "_IN 只作診斷"), "RM-44": ("VERIFIED", "N/A", ""),
 "RM-50": ("VERIFIED", "UNKNOWN", "30 檔真實快照 + 每日 fetch-etf 管線 (MoneyDJ 第三方); 決策只用抓取日 ≤ 交易日的快照"),
 "RM-51": ("BLOCKED_EXTERNAL", "UNKNOWN", "1005: 前 15 大、15%; 權重分母未定 Q3'"),
 "RM-52": ("VERIFIED", "N/A", "投影測試 2 項; 實際組合 0 次調整"),
 "RM-60": ("VERIFIED", "N/A", "預註冊 sha256 61036d42…"), "RM-61": ("VERIFIED", "N/A", ""),
 "RM-62": ("VERIFIED", "N/A", "S4−F4 +0.01%/季, 不換"), "RM-63": ("VERIFIED", "N/A", "F_HOLD 與市值相關 0.31; 空頭年 IC 負"),
 "RM-64": ("VERIFIED", "N/A", "48 季從現金起始"),
 "RM-70": ("VERIFIED", "N/A", "src/live 每日管線以 DataPack 官方狀態起算, 共用引擎; 原 Agent repo 未修改 (設計選擇)"),
 "RM-71": ("VERIFIED", "N/A", "dry-run、冪等、鎖、25 次上限、未確認不重送、對帳; tests/test_live.py 12 項"),
 "RM-72": ("IMPLEMENTED_UNVERIFIED", "N/A", "20 日錄製回放 + 1 日真實 dry-run + release 凍結; 自然時間影子 0/5 待執行"),
}
NEW = [
 ("RM-17", "本輪發現", "官方股利模式多年回放對總報酬基準落後約 2%/年", "outputs/p2/engine_scenarios.csv", "長期研究用 research_total_return; 官方模式只用於 24 日季", "", "P2", "", "python scripts/p2_engine_validation.py", "outputs/p2/", "VERIFIED", "N/A", "ENGINE_VALIDATION §5-1"),
 ("RM-18", "本輪發現", "零股殘餘佔用 30 檔上限 (研究模式 83 次警告)", "outputs/p2/engine_scenarios.csv", "decide: n_eff = min(N, 30 − 零股檔數); 官方模式配股為應收", "RM-10", "P2", "test_stock_dividend_becomes_receivable_official", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "PASS", ""),
 ("RM-19", "本輪發現", "選擇機制只用過去資料時無可證明增益; F4 增益約 2/3 可能為事後選擇", "outputs/p5/pairs.csv", "STRATEGY_DECISION: 保留 F4, 不用 WF 賽中重選", "RM-35", "P1", "", "python scripts/p5_run_experiments.py", "outputs/p5/", "VERIFIED", "N/A", "H2 p=0.085; H3 −0.47%/季"),
 ("RM-25", "DataPack v4.3", "每日狀態須取自官方 DataPack (nav_tradable/shares)", "evidence/official_1018", "src/live/datapack.py", "RM-70", "P1", "test_datapack_*", "python -m pytest tests", "outputs/tests/pytest.log", "VERIFIED", "PASS", "缺結算 → BLOCKED_DATAPACK"),
 ("RM-73", "Phase 6.3", "賽中官方資料源與 TEJ 一致性", "outputs/p6/parity_summary.json", "src/live/feeds.py, factors.py", "", "P1", "", "python scripts/p6_parity.py", "outputs/p6/", "VERIFIED", "N/A", "DY 改 TEJ 每股股利錨定 (0.992); F4 分數 Spearman 0.994"),
 ("RM-74", "Phase 7 發現", "預算悲觀 (漲停價) 造成首日 ~9% 現金與隔日現金補足的小額連續加碼", "outputs/p7/replay_days.csv", "GO_NO_GO 已知行為", "", "P3", "", "", "", "DEFERRED", "N/A", "合法; 改動需另建版本"),
 ("RM-75", "Phase 6.3", "研究用 TEJ 均價有千位取整誤差 (中位 0.007%, 最大 0.8%)", "outputs/p6/parity_daily.csv", "賽中用官方 成交金額/成交股數", "", "P3", "", "python scripts/p6_parity.py", "outputs/p6/", "VERIFIED", "N/A", "研究回測小量雜訊、無偏"),
]
for r in NEW: I.append(r[:12]); FINAL[r[0]] = (r[10], r[11], r[12])
I = [tuple(list(r[:10]) + list(FINAL.get(r[0], (r[10], r[11], "")))) for r in I]
I.sort(key=lambda r: r[0])
COLS = ["new_id", "audit_ids", "title", "evidence", "fix_location", "depends", "priority", "regression_test", "command", "output", "status", "rule_validity", "note"]
if __name__ == "__main__":
    with open(os.path.join(RV, "issue_register.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(COLS); w.writerows(I)
    from collections import Counter
    print(len(I), Counter(r[10] for r in I))
