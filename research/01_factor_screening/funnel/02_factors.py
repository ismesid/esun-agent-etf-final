"""
Step 2: 計算候選因子
  A. Alpha158 (qlib Alpha158DL 的完整 158 個公式, 用調整後價量)
  B. Alpha101 子集 (17 個; 價格差一律除以收盤價, 避免台股價位 20~7000 元的價位效應)
  C. 台股價量/估值因子 (只用 price_raw 已有的欄位)
所有因子在 d 日只用到 d 日收盤 (含) 以前的資料。
輸出: factors.pkl = {name: wide DataFrame (float32)}, factor_meta.csv
"""
import sys, numpy as np, pandas as pd
from factor_ops import *
from factor_ops import _linreg

P = pd.read_pickle(sys.argv[1] if len(sys.argv) > 1 else "panel.pkl")
OUT = sys.argv[2] if len(sys.argv) > 2 else "factors.pkl"

O, H, L, C = P["aopen"], P["ahigh"], P["alow"], P["aclose"]
live = P["halt"] == 0
V = P["avolume"].where(live)          # 停牌日成交量=0 → 設缺值, 避免 x/0
VW = P["avwap"]
AMT = P["amount"].where(live)
RET = P["ret_adj"].where(P["halt"] == 0)
C1 = ref(C, 1)

F, META = {}, []

def add(name, df, group, note=""):
    df = df.replace([np.inf, -np.inf], np.nan)
    F[name] = df.astype("float32")
    META.append((name, group, note))

# 同一天內的價格比值 (K棒) 用原始價: 調整因子當天相同, 比值一樣, 但沒有浮點誤差
dO, dH, dL, dC, dVW = P["open"], P["high"], P["low"], P["close"], P["vwap"]

# ================= A. Alpha158 =================
add("KMID", (dC - dO) / dO, "A158-kbar")
add("KLEN", (dH - dL) / dO, "A158-kbar")
add("KMID2", (dC - dO) / (dH - dL + EPS), "A158-kbar")
add("KUP", (dH - np.maximum(dO, dC)) / dO, "A158-kbar")
add("KUP2", (dH - np.maximum(dO, dC)) / (dH - dL + EPS), "A158-kbar")
add("KLOW", (np.minimum(dO, dC) - dL) / dO, "A158-kbar")
add("KLOW2", (np.minimum(dO, dC) - dL) / (dH - dL + EPS), "A158-kbar")
add("KSFT", (2 * dC - dH - dL) / dO, "A158-kbar")
add("KSFT2", (2 * dC - dH - dL) / (dH - dL + EPS), "A158-kbar")
for nm, x in [("OPEN0", dO), ("HIGH0", dH), ("LOW0", dL), ("VWAP0", dVW)]:
    add(nm, x / dC, "A158-price")

absd = (C - C1).abs()
vchg = V - ref(V, 1)
wv = (C / C1 - 1).abs() * V
lv = np.log(V + 1)
cord_x = C / C1
cord_y = np.log(V / ref(V, 1) + 1)
# 漲跌判斷用報酬率 (避免調整價浮點誤差把平盤日判成漲/跌)
up = (P["ret_adj"] > 1e-9).astype(float).where(C1.notna())
dn = (P["ret_adj"] < -1e-9).astype(float).where(C1.notna())

for d in [5, 10, 20, 30, 60]:
    g = "A158-rolling"
    add(f"ROC{d}", ref(C, d) / C, g)
    add(f"MA{d}", ts_mean(C, d) / C, g)
    add(f"STD{d}", ts_std(C, d) / C, g)
    slope, r2, resi = _linreg(C, d)
    add(f"BETA{d}", slope / C, g)
    add(f"RSQR{d}", r2, g)
    add(f"RESI{d}", resi / C, g)
    mx, mn = ts_max(H, d), ts_min(L, d)
    add(f"MAX{d}", mx / C, g)
    add(f"MIN{d}", mn / C, g)
    add(f"QTLU{d}", ts_quantile(C, d, 0.8) / C, g)
    add(f"QTLD{d}", ts_quantile(C, d, 0.2) / C, g)
    add(f"RANK{d}", ts_rank(C, d), g)
    add(f"RSV{d}", (C - mn) / (mx - mn + EPS), g)
    imax, imin = ts_argmax(H, d), ts_argmin(L, d)
    add(f"IMAX{d}", imax / d, g)
    add(f"IMIN{d}", imin / d, g)
    add(f"IMXD{d}", (imax - imin) / d, g)
    add(f"CORR{d}", ts_corr(C, lv, d), g)
    add(f"CORD{d}", ts_corr(cord_x, cord_y, d), g)
    cp, cn = ts_mean(up, d), ts_mean(dn, d)
    add(f"CNTP{d}", cp, g); add(f"CNTN{d}", cn, g); add(f"CNTD{d}", cp - cn, g)
    sa = ts_sum(absd, d) + EPS
    sp, sn = ts_sum((C - C1).clip(lower=0), d), ts_sum((C1 - C).clip(lower=0), d)
    add(f"SUMP{d}", sp / sa, g); add(f"SUMN{d}", sn / sa, g); add(f"SUMD{d}", (sp - sn) / sa, g)
    add(f"VMA{d}", ts_mean(V, d) / (V + EPS), g)
    add(f"VSTD{d}", ts_std(V, d) / (V + EPS), g)
    add(f"WVMA{d}", ts_std(wv, d) / (ts_mean(wv, d) + EPS), g)
    va = ts_sum(vchg.abs(), d) + EPS
    vp, vn = ts_sum(vchg.clip(lower=0), d), ts_sum((-vchg).clip(lower=0), d)
    add(f"VSUMP{d}", vp / va, g); add(f"VSUMN{d}", vn / va, g); add(f"VSUMD{d}", (vp - vn) / va, g)

n158 = sum(1 for m in META if m[1].startswith("A158"))
assert n158 == 158, n158

# ================= B. Alpha101 子集 =================
g = "A101"
adv20 = ts_mean(AMT, 20)
# 截面排名 (cs_rank) 的價量「水準」一律用未調整原始值, 才是當天真實可見的數字
rO, rC, rH, rVW, rV = P["open"], P["close"], P["high"], P["vwap"], P["vol_k"].where(P["halt"] == 0)
vol20 = ts_mean(V, 20)
add("A101_002", -ts_corr(cs_rank(delta(np.log(V), 2)), cs_rank((dC - dO) / dO), 6), g)
add("A101_003", -ts_corr(cs_rank(rO), cs_rank(rV), 10), g)
add("A101_006", -ts_corr(O, V, 10), g)
add("A101_013", -cs_rank(ts_cov(cs_rank(rC), cs_rank(rV), 5)), g)
add("A101_019", -sign((C - ref(C, 7)) + delta(C, 7)) * (1 + cs_rank(1 + ts_sum(RET, 250))), g)
cond24 = (delta(ts_mean(C, 100), 100) / ref(C, 100)) <= 0.05
add("A101_024", (-(C - ts_min(C, 100))).where(cond24, -delta(C, 3)) / C, g, "價差/收盤")
add("A101_028", cs_scale(ts_corr(adv20, L, 5) + ((H + L) / 2 - C) / C), g, "價差/收盤")
add("A101_032", cs_scale((ts_mean(C, 7) - C) / C) + 20 * cs_scale(ts_corr(VW, ref(C, 5), 230)), g, "價差/收盤")
add("A101_033", cs_rank(-(1 - dO / dC)), g)
add("A101_039", -cs_rank(delta(C, 7) / C * (1 - cs_rank(decay_linear(V / vol20, 9)))) * (1 + cs_rank(ts_sum(RET, 250))),
    g, "volume/adv 改成同單位(股)")
add("A101_041", (np.sqrt(dH * dL) - dVW) / dC, g, "價差/收盤")
add("A101_044", -ts_corr(H, cs_rank(rV), 5), g)
add("A101_050", -ts_max(cs_rank(ts_corr(cs_rank(rV), cs_rank(rVW), 5)), 5), g)
add("A101_052", ((-ts_min(L, 5) + ref(ts_min(L, 5), 5)) / C) * cs_rank((ts_sum(RET, 240) - ts_sum(RET, 20)) / 220)
    * ts_rank(V, 5), g, "價差/收盤")
stoch12 = (C - ts_min(L, 12)) / (ts_max(H, 12) - ts_min(L, 12) + EPS)
add("A101_055", -ts_corr(cs_rank(stoch12), cs_rank(rV), 6), g)
add("A101_056", -(cs_rank(ts_sum(RET, 10) / ts_sum(ts_sum(RET, 2), 3)) * cs_rank(RET * P["mcap_m"])), g)
add("A101_101", (dC - dO) / ((dH - dL) + 0.001 * dC), g, "分母 0.001 改為 0.001*收盤")

# ================= C. 台股價量 / 估值 (price_raw 內有的欄位) =================
g = "TW"
pe, pb, ps = P["pe"], P["pb"], P["ps"]
add("EP", (1 / pe).where(pe > 0), g, "TEJ 本益比倒數 (虧損=缺)")
add("BP", (1 / pb).where(pb > 0), g, "TEJ 股價淨值比倒數")
add("SP", (1 / ps).where(ps > 0), g, "TEJ 股價營收比倒數")
add("DY", P["dy"], g, "現金股利率")
add("SIZE", np.log(P["mcap_m"]), g, "log 市值")
add("LOGPRICE", np.log(P["close"]), g, "未調整股價 (彩券效應)")
tov = P["turnover"].where(P["halt"] == 0)
add("TURN20", ts_mean(tov, 20), g, "20日平均週轉率")
add("TURN_5_60", ts_mean(tov, 5) / (ts_mean(tov, 60) + EPS), g, "週轉率 5日/60日")
add("AMT_5_60", ts_mean(AMT, 5) / (ts_mean(AMT, 60) + EPS), g, "成交值 5日/60日")
add("MOM_12_1", ref(C, 20) / ref(C, 250) - 1, g, "12-1 月動能")
add("MOM_6_1", ref(C, 20) / ref(C, 120) - 1, g, "6-1 月動能")
add("MOM_3", C / ref(C, 60) - 1, g, "3 月動能")
add("HIGH52", C / ts_max(H, 250), g, "距 52 週高點")
mkt = RET.mean(axis=1)
mktdf = pd.DataFrame(np.repeat(mkt.values[:, None], RET.shape[1], 1), index=RET.index, columns=RET.columns)
beta60 = ts_cov(RET, mktdf, 60) / ts_std(mktdf, 60) ** 2
add("BETA_MKT60", beta60, g, "對等權市場 beta")
resid = RET - beta60 * mktdf
add("IVOL60", ts_std(resid, 60), g, "特質波動")
add("VOL20", ts_std(RET, 20), g, "20日報酬波動")
add("MAXRET20", ts_max(RET, 20), g, "20日最大單日報酬")
add("SKEW60", ts_skew(RET, 60), g, "60日報酬偏態")
add("AMIHUD20", ts_mean(RET.abs() / (AMT + 1), 20) * 1e9, g, "非流動性")
add("LIMITUP20", ts_sum((RET >= 0.095).astype(float).where(RET.notna()), 20), g, "20日漲停次數")
add("ATTN20", ts_sum(P["flag_attn"].fillna(0) + P["flag_disp"].fillna(0), 20), g, "20日注意/處置次數")
add("RET_REL_MKT20", ts_sum(RET, 20) - ts_sum(mktdf, 20), g, "20日相對市場報酬")

pd.to_pickle(F, OUT)
meta = pd.DataFrame(META, columns=["factor", "group", "note"])
meta.to_csv("factor_meta.csv", index=False, encoding="utf-8-sig")
print(meta.group.value_counts())
print("total factors:", len(F))
