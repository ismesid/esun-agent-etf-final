"""
Step 2c: 月營收因子 (TEJ 月營收)

時點: 用「營收發布日」對齊。d 日因子只用 發布日 <= d 的營收 (d 日當天或盤後公布, d+1 早上已可用)
      每檔股票在 d 日使用「當時已公布的最新月份」; 上市時一次補發的舊月份不會蓋掉較新的月份
      缺發布日的 5 筆直接丟掉 (不猜)
月層級的衍生欄位 (加速度、z-score、連續成長月數) 只用該月及以前的月份計算
輸入: tej_export/revenue_*.xlsx (或 revenue_long.pkl), panel.pkl
輸出: factors_rev.pkl, factor_meta_rev.csv
"""
import os, sys, glob, numpy as np, pandas as pd, openpyxl

SRC = sys.argv[1] if len(sys.argv) > 1 else "../tej_export"
P = pd.read_pickle("panel.pkl")
idx, cols = P["close"].index, P["close"].columns

dfs = []
for f in sorted(glob.glob(os.path.join(SRC, "revenue_*.xlsx")) + glob.glob(os.path.join(SRC, "x_revenue_*.xlsx"))):
    if os.path.basename(f).startswith("~$"): continue
    it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
    hdr = next(it); dfs.append(pd.DataFrame(list(it), columns=hdr))
d = pd.concat(dfs, ignore_index=True)
d["code"] = d["代號"].astype(str).str.strip()
d["ym"] = pd.to_datetime(d["年月"].astype(str) + "/01")
d["rel"] = pd.to_datetime(d["營收發布日"].replace("", np.nan), errors="coerce")
d = d.drop_duplicates(["code", "ym"]).dropna(subset=["rel"])
num = lambda c: pd.to_numeric(d[c].replace("", np.nan), errors="coerce")
d["yoy"] = num("單月營收成長率％")
d["mom"] = num("單月營收與上月比％")
d["yoy3"] = num("近3月累計營收成長率")
d["yoy12"] = num("近12月累計營收成長率")
d["vs_high"] = num("與歷史最高單月營收比%")
d["newhigh_n"] = num("創 N月新高/低 (月數)")
d["high1y"] = d["創新高/低(近一年)"].fillna("").astype(str).str.strip().map({"H": 1.0, "L": -1.0}).fillna(0.0)
d["rev"] = num("單月營收(千元)")

# ---- 月層級衍生 (只看過去) ----
d = d.sort_values(["code", "ym"])
g = d.groupby("code")
d["accel3"] = d["yoy3"] - g["yoy3"].shift(3)                       # 近3月成長率 vs 3個月前
d["yoy_3_12"] = d["yoy3"] - d["yoy12"]                              # 成長在加速還是放緩
m12 = g["yoy"].transform(lambda s: s.shift(1).rolling(12, min_periods=6).mean())
s12 = g["yoy"].transform(lambda s: s.shift(1).rolling(12, min_periods=6).std())
d["yoy_z"] = (d["yoy"] - m12) / (s12 + 1e-9)                        # 本月年增率相對自己過去12個月 (營收驚喜)
pos = (d["yoy"] > 0).astype(int)
d["yoy_streak"] = pos.groupby([d["code"], (pos != pos.groupby(d["code"]).shift()).cumsum()]).cumsum() * pos
d["rev12_high"] = d["rev"] / g["rev"].transform(lambda s: s.rolling(12, min_periods=6).max())  # 單月營收 / 近12月最高

FEAT = {
    "REV_YOY": ("yoy", "最新單月營收年增率"),
    "REV_YOY3": ("yoy3", "近3月累計營收年增率"),
    "REV_YOY12": ("yoy12", "近12月累計營收年增率"),
    "REV_MOM": ("mom", "最新單月營收月增率"),
    "REV_ACCEL3": ("accel3", "近3月年增率 - 3個月前的近3月年增率 (成長加速)"),
    "REV_3_12": ("yoy_3_12", "近3月年增率 - 近12月年增率"),
    "REV_YOY_Z": ("yoy_z", "本月年增率相對過去12個月的 z-score (營收驚喜)"),
    "REV_STREAK": ("yoy_streak", "連續年增月數"),
    "REV_VS_HIGH": ("vs_high", "單月營收與歷史最高比 (%)"),
    "REV_NEWHIGH_N": ("newhigh_n", "創 N 月新高(+)/新低(-) 月數"),
    "REV_HIGH1Y": ("high1y", "近一年新高=1 / 新低=-1"),
    "REV_12HIGH": ("rev12_high", "單月營收 / 近12月最高單月營收"),
}

# ---- 對齊到交易日: 只保留「推進最新月份」的發布紀錄 ----
d = d.sort_values(["code", "rel", "ym"])
d["ym_max"] = d.groupby("code")["ym"].cummax()
d = d[d["ym"] == d["ym_max"]].drop_duplicates(["code", "rel"], keep="last")

F, META = {}, []
days = pd.DataFrame({"date": idx})
for code in cols:
    pass
out = {k: pd.DataFrame(np.nan, index=idx, columns=cols) for k in FEAT}
age_m = pd.DataFrame(np.nan, index=idx, columns=cols)
for code, x in d.groupby("code"):
    if code not in cols: continue
    x = x.sort_values("rel")
    m = pd.merge_asof(days, x, left_on="date", right_on="rel", direction="backward")
    for k, (c, _) in FEAT.items():
        out[k][code] = m[c].to_numpy()
    age_m[code] = (m["date"] - m["rel"]).dt.days.to_numpy()

# 太舊的營收 (超過 75 天沒有新月份) 視為缺值
stale = age_m > 75
for k, (c, note) in FEAT.items():
    F[k] = out[k].where(P["listed"] & ~stale).astype("float32")
    META.append((k, "REV", note))
# 剛公布 10 天內的營收驚喜 (其餘為 0): 捕捉公布後的價格反應
fresh = (age_m <= 14) & ~stale
F["REV_FRESH_Z"] = out["REV_YOY_Z"].where(fresh, 0).where(P["listed"] & ~stale).astype("float32")
META.append(("REV_FRESH_Z", "REV", "公布 14 天內的營收驚喜 z-score, 其他日子為 0"))

pd.to_pickle(F, "factors_rev.pkl")
pd.DataFrame(META, columns=["factor", "group", "note"]).to_csv("factor_meta_rev.csv", index=False, encoding="utf-8-sig")
print(len(F), "revenue factors; coverage:", {k: round(float(v.notna().mean().mean()), 3) for k, v in list(F.items())[:3]})
