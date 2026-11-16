"""
Step 13: 第六輪 (漏斗 v1) 的交付檔

main_factors.csv      主要因子 (程式規則產生): 定義、方向、證據、D-Plan 可核對的原始量
selected_factors.csv  漏斗結果精簡版 (每個因子一列: 角色、各關結果、對照欄)
features_YYYY-YYYY.csv.gz  給模型組: 時點正確池 (每年當時前 150 大), 主要因子 + 第 3b 關通過的因子 + 先驗族 + 合成分數 + label
"""
import json, numpy as np, pandas as pd
from common import load_factors, eligible
import funnel_config as C

P = pd.read_pickle("panel.pkl"); F = load_factors()
T = pd.read_csv("funnel_factor_table.csv", index_col=0)
S = json.load(open("funnel_summary.json", encoding="utf-8"))
R = pd.read_pickle("funnel_result.pkl")
main = S["main"]

RAW = {  # D-Plan observations 可核對的原始量 (骨架第 6→7 關)
    "REV_YOY_Z": "最近 13 個月的單月營收年增率 (公開資訊觀測站月營收)",
    "REV_YOY": "最新單月營收與去年同月營收 (月營收)",
    "REV_3_12": "近 3 月與近 12 月累計營收年增率 (月營收)",
    "REV_ACCEL3": "近 3 月累計營收年增率, 本月與 3 個月前 (月營收)",
    "CNTD60": "過去 60 個交易日的收盤價 (上漲天數、下跌天數)",
    "CNTP60": "過去 60 個交易日的收盤價 (上漲天數)",
    "RSQR60": "過去 60 個交易日的收盤價",
    "QTLU10": "過去 10 個交易日的收盤價",
    "T_HOLD_CHG20": "投信持股比率, 今日與 20 個交易日前",
}
DEF = {
    "REV_YOY_Z": "營收驚喜: (本月營收年增率 − 過去 12 個月年增率平均) ÷ 過去 12 個月年增率標準差",
    "REV_YOY": "最新單月營收年增率",
    "CNTD60": "過去 60 日上漲天數比例 − 下跌天數比例",
}
rows = []
for n in main:
    r = T.loc[n]
    rows.append({"factor": n, "定義": DEF.get(n, r["說明"]), "方向": "越大越好" if r.sign_used > 0 else "越小越好",
                 "家族": r["家族"], "經濟邏輯": r["經濟邏輯"], "產生方式": r["主要因子_產生方式"],
                 "IC5_開發期": r.IC5, "NW_t5": r.t5_NW, "IC20_開發期": r.IC20, "五分組單調性": r.monotonic_signed,
                 "入選折數(7)": r["第5關_入選折數(7)"], "IC5_固定2026名單": r.IC5_official, "IC5_AI硬體近似池": r.IC5_theme,
                 "IC5_終審窗(已看過)": r["IC5_終審窗_已看過"], "D-Plan可核對的原始量": RAW.get(n, "")})
pd.DataFrame(rows).to_csv("main_factors.csv", index=False, encoding="utf-8-sig")

keep = ["家族", "角色", "經濟邏輯", "可核對", "先驗族", "文獻預期方向", "文獻來源", "說明", "sign_used",
        "IC1", "IC5", "IC10", "IC20", "ICIR5", "t5_NW", "t20_NW", "p5", "AC5", "spread_Q5_Q1_signed", "monotonic_signed",
        "gate3a_reject", "gate3b_pass", "gate4_cluster_rep", "gate4_marginal_t", "gate4_kept", "第5關_入選折數(7)", "第5關_方向一致",
        "主要因子", "主要因子_產生方式", "單因子選股超額_開發期", "單因子選股IR_開發期",
        "IC5_official", "IC20_official", "t5_official", "IC5_theme", "IC20_theme", "t5_theme", "換池IC5掉一半以上_official", "換池IC5掉一半以上_theme",
        "IC5_終審窗_已看過", "終審窗方向一致_已看過"]
Sel = T[keep].copy()
Sel["漏斗結果"] = np.select([Sel.主要因子, Sel.gate4_kept, Sel.gate3b_pass, Sel.gate3a_reject],
                         ["主要因子", "第4關入選", "第3b關通過", "第3a關剔除"], "第3b關未過")
Sel.sort_values(["主要因子", "gate4_kept", "gate3b_pass", "t5_NW"], key=lambda s: s.abs() if s.name == "t5_NW" else s,
                ascending=False).to_csv("selected_factors.csv", encoding="utf-8-sig")

# 特徵檔
el = eligible(P, next_day=False, universe=C.UNIVERSE)                   # 特徵檔: 時點正確池 (含那 110 檔)
el_off = eligible(P, next_day=False, universe="official")
feat = list(dict.fromkeys(main + S["full_selected"] + list(T.index[T.gate3b_pass]) + list(C.PRIOR)))
AV = P["avwap"]
cols = {n: F[n].where(el).stack() for n in feat}
dates, codes = P["close"].index, P["close"].columns
cols["SCORE_MAIN"] = pd.DataFrame(R["S_main"], index=dates, columns=codes).where(el).stack()
cols["SCORE_PRIOR"] = pd.DataFrame(R["S_prior"], index=dates, columns=codes).where(el).stack()
cols["in_official150"] = el_off.where(el).astype(float).stack()   # 1 = 也在比賽 150 檔 (實盤只交易這些)
for h in [5, 10, 20]:
    cols[f"label_fwd{h}"] = (AV.shift(-1 - h) / AV.shift(-1) - 1).where(el).stack()
X = pd.DataFrame(cols); X.index.names = ["date", "code"]
X = X.dropna(how="all", subset=feat).reset_index()
for a, b in [("2018", "2020"), ("2021", "2022"), ("2023", "2024"), ("2025", "2026")]:
    X[(X.date >= f"{a}-01-01") & (X.date <= f"{b}-12-31")].to_csv(f"features_{a}-{b}.csv.gz", index=False, float_format="%.6g")
pd.DataFrame({"column": feat, "角色": ["主要因子" if n in main else "第4關入選" if n in S["full_selected"] else
                                     "先驗族" if n in C.PRIOR and not T.gate3b_pass[n] else "第3b關通過" for n in feat]}
             ).to_csv("features_columns.csv", index=False, encoding="utf-8-sig")
print("main", main); print("features", X.shape, "columns", len(feat))
last = X[X.date == X.date.max()]
print("last date", X.date.max(), "stocks", len(last))
print(last.nlargest(20, "SCORE_MAIN")[["code", "SCORE_MAIN"] + main].round(3).to_string(index=False))
