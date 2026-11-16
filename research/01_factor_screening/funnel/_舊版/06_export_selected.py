"""
Step 6: 輸出選出的因子清單 (含定義) 與模型用特徵檔

selected_factors.csv : 選出的因子、類別、方向、公式、各期 IC
features_selected.csv.gz : 長表 (date, code, 各因子, label_fwd5, label_fwd20), 給模型直接讀
    label_fwdH = d+1 日 VWAP 買進、持有 H 日後 VWAP 賣出的報酬 (比賽口徑, 未扣成本)
"""
import numpy as np, pandas as pd

DEF = {
    # 慢速
    "CNTD60": "過去60日上漲天數比例 - 下跌天數比例",
    "CNTP30": "過去30日上漲天數比例",
    "CNTN30": "過去30日下跌天數比例 (越低越好)",
    "SUMP60": "過去60日 上漲幅度總和 / 漲跌幅度絕對值總和 (RSI 類)",
    "SUMD30": "過去30日 (上漲幅度總和 - 下跌幅度總和) / 漲跌幅度絕對值總和",
    "MOM_12_1": "20日前收盤 / 250日前收盤 - 1 (12-1 月動能, 跳過最近一個月)",
    "MOM_6_1": "20日前收盤 / 120日前收盤 - 1 (6-1 月動能)",
    "RSQR60": "60日收盤對時間迴歸的 R² (趨勢平滑度)",
    "IMAX60": "60日最高價出現的位置 / 60 (越接近 1 = 高點越近)",
    "IMIN60": "60日最低價出現的位置 / 60 (越低越好 = 低點越久以前)",
    "MIN60": "60日最低價 / 今日收盤 (越低越好 = 離低點越遠)  ⚠偏誤",
    "STD30": "30日收盤標準差 / 今日收盤 (高波動)  ⚠偏誤",
    "SIZE": "log(市值) (越小越好)  ⚠偏誤",
    "EP": "1 / TEJ本益比 (虧損為缺值)",
    "DY": "TEJ 現金股利率",
    # 快速
    "A101_032": "Alpha#32: scale((7日均價-收盤)/收盤) + 20*scale(corr(vwap, 5日前收盤, 230日))",
    "A101_024": "Alpha#24: 100日均線走平時 -(收盤-100日最低)/收盤, 否則 -3日漲跌/收盤",
    "MA5": "5日均價 / 收盤 (短線反轉)",
    "A101_033": "Alpha#33: 截面排名 (開盤/收盤 - 1)  (今日收黑者越高)",
    "A101_041": "Alpha#41: (sqrt(最高*最低) - VWAP) / 收盤",
    "RESI60": "60日收盤對時間迴歸, 今日殘差 / 收盤 (越低越好)",
    "A101_013": "Alpha#13: -rank(cov(rank(收盤), rank(成交量), 5))",
    "A101_055": "Alpha#55: -corr(rank(12日隨機指標), rank(成交量), 6)",
    "CORR10": "corr(收盤, log(成交量), 10) (越低越好)",
    "A101_056": "Alpha#56: -(rank(10日報酬和/(2日報酬和的3日和)) * rank(報酬*市值))",
    "IMAX5": "5日最高價出現位置 / 5 (越低越好)",
    "A101_044": "Alpha#44: -corr(最高價, rank(成交量), 5)",
    "MAX5": "5日最高價 / 收盤  ⚠偏誤",
    "A101_019": "Alpha#19: -sign(7日漲跌) * (1 + rank(250日報酬和))",
    "SKEW60": "60日日報酬偏態 (越低越好)",
    "RESI5": "5日收盤對時間迴歸, 今日殘差 / 收盤 (越低越好)",
    "MIN5": "5日最低價 / 收盤",
    "RSQR20": "20日收盤對時間迴歸的 R²",
    "RSQR30": "30日收盤對時間迴歸的 R²",
    "HIGH0": "今日最高 / 今日收盤 (上影線)",
}

from common import PILLARS, PILLAR_COL, pillar_scores, combined_score
R = pd.read_csv("factor_eval_all.csv")
R["selected"] = R["selected"].fillna("")
CORE = [f for v in PILLARS.values() for f in v]
R.loc[R.factor.isin(CORE) & (R.selected == ""), "selected"] = "SLOW"   # 核心因子即使被去重也保留 (支柱內平均用)
S = R[R.selected != ""].copy()
from common import load_meta
import re
A158 = {"ROC": "{d}日前收盤 / 今日收盤", "MA": "{d}日均價 / 收盤", "STD": "{d}日收盤標準差 / 收盤",
        "BETA": "{d}日收盤對時間迴歸斜率 / 收盤", "RSQR": "{d}日收盤對時間迴歸的 R²", "RESI": "{d}日迴歸今日殘差 / 收盤",
        "MAX": "{d}日最高價 / 收盤", "MIN": "{d}日最低價 / 收盤", "QTLU": "{d}日收盤 80 分位 / 收盤",
        "QTLD": "{d}日收盤 20 分位 / 收盤", "RANK": "今日收盤在過去{d}日的百分位", "RSV": "{d}日隨機指標 (收盤-最低)/(最高-最低)",
        "IMAX": "{d}日最高價出現位置 / {d}", "IMIN": "{d}日最低價出現位置 / {d}", "IMXD": "({d}日最高位置 - 最低位置) / {d}",
        "CORR": "corr(收盤, log 成交量, {d}日)", "CORD": "corr(日漲幅, log 量變化, {d}日)", "CNTP": "{d}日上漲天數比例",
        "CNTN": "{d}日下跌天數比例", "CNTD": "{d}日上漲天數比例 - 下跌天數比例", "SUMP": "{d}日上漲幅度占漲跌幅總和比例",
        "SUMN": "{d}日下跌幅度占漲跌幅總和比例", "SUMD": "{d}日(上漲-下跌)幅度 / 漲跌幅總和", "VMA": "{d}日均量 / 今日量",
        "VSTD": "{d}日成交量標準差 / 今日量", "WVMA": "{d}日 |報酬|×量 的變異係數 (量價波動)",
        "VSUMP": "{d}日量增占量變化總和比例", "VSUMN": "{d}日量減占量變化總和比例", "VSUMD": "{d}日(量增-量減)/量變化總和"}
def a158(n):
    m = re.fullmatch(r"([A-Z]+?)(\d+)", n)
    if m and m.group(1) in A158: return A158[m.group(1)].format(d=m.group(2))
    if n in ("OPEN0", "HIGH0", "LOW0", "VWAP0"): return {"OPEN0": "開盤", "HIGH0": "最高", "LOW0": "最低", "VWAP0": "成交均價"}[n] + " / 收盤 (當日)"
    if n.startswith("A101_"): return f"WorldQuant Alpha#{int(n[5:])} (見 101alphas.pdf, 價差已除以收盤)"
    return None
meta_note = load_meta().set_index("factor")["note"].replace("", np.nan)
S["definition"] = S.factor.map(DEF).fillna(S.factor.map(meta_note)).fillna(S.factor.map(a158))
S["direction"] = np.where(S.sign > 0, "越大越好", "越小越好")
# 核心因子 (三個支柱): 三期方向都一致、沒有偏誤旗標 (見 README)
# 第五輪 (時點正確股票池): 四支柱, 見 common.PILLARS / 08_pillars.py
PILLAR = {f: k for k, v in PILLARS.items() for f in v}
S["core_pillar"] = S.factor.map(PILLAR).fillna("")
S["P3_一致"] = np.where(S.selected == "SLOW", S.P3_same_sign20, S.P3_same_sign5)
keep = ["factor", "selected", "core_pillar", "group", "direction", "definition", "IC20_SEL", "IR20_SEL", "IC20_P1", "IC20_P2", "IC20_P3",
        "IC5_SEL", "IR5_SEL", "IC5_P1", "IC5_P2", "IC5_P3", "AC5", "turnover_wk", "XS_net_SEL", "XS_net_P3",
        "P3_一致", "bias_flag", "corr_SIZE", "corr_VOL20"]
S = S[keep].sort_values(["selected", "IR20_SEL"], key=lambda s: s if s.name == "selected" else -s.abs(), ascending=[False, True])
S.to_csv("selected_factors.csv", index=False, encoding="utf-8-sig")
assert S.definition.notna().all(), S[S.definition.isna()].factor.tolist()
print(S[["factor", "selected", "direction", "IR20_SEL", "IR5_SEL", "P3_一致", "bias_flag"]].to_string())

# 特徵檔
import sys
if "--features" in sys.argv:
    from common import load_factors
    P = pd.read_pickle("panel.pkl"); F = load_factors()
    AV = P["avwap"]; halt = P["halt"].fillna(1) > 0
    from common import eligible
    elig = eligible(P, next_day=False)   # 最後一天也輸出 (label 為空), 實盤就是用這一天
    cols = {n: F[n].where(elig).stack() for n in S.factor}
    PS = pillar_scores(F, R.set_index("factor"), elig)
    for k, c in PILLAR_COL.items():
        cols[c] = PS[k].stack()
    cols["SCORE_4P"] = combined_score(PS, elig).stack()
    cols["in_universe"] = elig.astype(float).stack()
    for h in [5, 20]:
        cols[f"label_fwd{h}"] = (AV.shift(-1 - h) / AV.shift(-1) - 1).where(elig).stack()
    X = pd.DataFrame(cols)
    X.index.names = ["date", "code"]
    X = X.dropna(how="all", subset=list(S.factor))
    X = X.reset_index()
    # 拆四個檔 (每個 < 25MB, 方便傳輸); 模型讀的時候合併即可
    for a, b in [("2018", "2020"), ("2021", "2022"), ("2023", "2024"), ("2025", "2026")]:
        X[(X.date >= f"{a}-01-01") & (X.date <= f"{b}-12-31")].to_csv(f"features_{a}-{b}.csv.gz", index=False, float_format="%.6g")
    print("features:", X.shape)
