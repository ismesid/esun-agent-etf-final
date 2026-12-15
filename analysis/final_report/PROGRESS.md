# 期末 v2 進度（額度中斷時照此接續）

計畫：`PLAN_v2.md`。原始討論：scratchpad 的 astra_*_final.txt（不進 git）。

| 步驟 | 狀態 |
|---|---|
| 計畫 v2 定稿 commit | ✅ 12/15 |
| astra 第二次審查 | ✅ 改完 5 項必改（修訂一，`afb699b`），不需第三審 |
| 融資抓取（背景） | 進行中，log `data/derived/final_report/fetch_margin.log`；中斷就重跑 `python -u analysis/final_report/data_fetch/fetch_margin.py` |
| bridge 接線＋重現 P5 | ✅ 96/96 季完全一致（`lib/check_reproduce_p5.py`） |
| 連續 E0（開發） | ✅ 1,564 天、0 警告 |
| E3／E4 開發 | ✅ `e3e4_strategies.py dev`（50 季，無 DQ） |
| E1 開發 | ✅ `e1_factor_roles.py` |
| E2 開發（主、ret 族） | ✅；融資族待融資抓完重跑 `e2_market_stress.py dev` |
| A | ✅ `a_risk_reward.py`（實盤 15 天 vs 開發各季前 15 天） |
| 2025 驗證全流程 | ✅ E3／E4 val（10 季無 DQ）；E2 val 待融資 |
| 公司行動暴露（x） | ✅ dev／val 皆 0 筆（重疊的 5876、6669 事件在 2018–19，持有在 2020 後） |
| 凍結＋開 2026 | 待做 |
