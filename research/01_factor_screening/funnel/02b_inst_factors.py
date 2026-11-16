"""
Step 2b: 三大法人籌碼因子 (TEJ 三大法人買賣超(日))

時點: 證交所/櫃買中心於 d 日盤後公布 d 日法人買賣超 → d+1 日 08:55 前可用, 所以 d 日因子用 d 日資料 OK
單位: 買賣超、流通在外股數 皆為千股; 持股率為 %
輸入: inst_long.pkl (00_load_xlsx.py 產生), panel.pkl
輸出: factors_inst.pkl, factor_meta_inst.csv
"""
import numpy as np, pandas as pd
from factor_ops import ts_sum, ts_mean, delta, cs_rank, EPS

P = pd.read_pickle("panel.pkl")
d = pd.read_pickle("inst_long.pkl")
idx, cols = P["close"].index, P["close"].columns

def wide(col, fill0=False):
    v = pd.to_numeric(d[col].replace("", np.nan), errors="coerce")
    w = d.assign(v=v).pivot(index="date", columns="code", values="v").reindex(index=idx, columns=cols)
    w = w.where(P["listed"])
    if fill0:
        w = w.fillna(0).where(P["listed"])   # 有上市但沒有法人交易 = 0
    return w

NF = wide("外資買賣超(千股)", True)
NT = wide("投信買賣超(千股)", True)
ND = wide("自營自行買賣超(千股)", True)
NA = wide("合計買賣超(千股)", True)
SH = wide("流通在外股數(千股)").ffill()
FH = wide("外資總投資股率%")
TH = wide("投信持股率%")
VOL = P["vol_k"].where(P["halt"] == 0)
RET = P["ret_adj"]

F, META = {}, []
def add(name, df, note):
    F[name] = df.replace([np.inf, -np.inf], np.nan).astype("float32")
    META.append((name, "INST", note))

for n in [5, 20, 60]:
    add(f"F_NET{n}", ts_sum(NF, n) / SH * 1e4, f"外資 {n} 日買賣超 / 流通股數 (bps)")
    add(f"T_NET{n}", ts_sum(NT, n) / SH * 1e4, f"投信 {n} 日買賣超 / 流通股數 (bps)")
for n in [5, 20]:
    add(f"D_NET{n}", ts_sum(ND, n) / SH * 1e4, f"自營商(自行) {n} 日買賣超 / 流通股數 (bps)")
add("ALL_NET20", ts_sum(NA, 20) / SH * 1e4, "三大法人合計 20 日買賣超 / 流通股數")
add("F_NETVOL20", ts_sum(NF, 20) / (ts_sum(VOL, 20) + EPS), "外資 20 日買賣超 / 20 日成交量")
add("T_NETVOL20", ts_sum(NT, 20) / (ts_sum(VOL, 20) + EPS), "投信 20 日買賣超 / 20 日成交量")
add("F_HOLD", FH, "外資持股率 (%)")
add("F_HOLD_CHG20", delta(FH, 20), "外資持股率 20 日變化")
add("F_HOLD_CHG60", delta(FH, 60), "外資持股率 60 日變化")
add("T_HOLD", TH, "投信持股率 (%)")
add("T_HOLD_CHG20", delta(TH, 20), "投信持股率 20 日變化")
add("T_HOLD_CHG60", delta(TH, 60), "投信持股率 60 日變化")
add("F_BUYDAYS20", ts_mean((NF > 0).astype(float).where(NF.notna()), 20), "20 日內外資買超天數比例")
add("T_BUYDAYS20", ts_mean((NT > 0).astype(float).where(NT.notna()), 20), "20 日內投信買超天數比例")
add("FT_SYNC20", ts_mean(((NF > 0) & (NT > 0)).astype(float).where(NF.notna()), 20), "20 日內外資投信同步買超天數比例")

# 投信連續買超天數 (上限 20)
buy = (NT > 0).astype(int).to_numpy()
streak = np.zeros_like(buy, dtype=float)
for i in range(len(buy)):
    streak[i] = (streak[i - 1] + 1) * buy[i] if i else buy[i]
add("T_STREAK", pd.DataFrame(np.minimum(streak, 20), index=idx, columns=cols).where(P["listed"]), "投信連續買超天數 (上限20)")

add("F_ACC", (ts_sum(NF, 5) - ts_sum(NF, 20) / 4) / SH * 1e4, "外資買超加速: 5日 - 20日/4")
add("T_ACC", (ts_sum(NT, 5) - ts_sum(NT, 20) / 4) / SH * 1e4, "投信買超加速: 5日 - 20日/4")
ret20 = ts_sum(RET, 20)
add("T_DIVERGE20", cs_rank(ts_sum(NT, 20) / SH) - cs_rank(ret20), "投信買超排名 - 股價漲幅排名 (價跌投信買)")
add("F_DIVERGE20", cs_rank(ts_sum(NF, 20) / SH) - cs_rank(ret20), "外資買超排名 - 股價漲幅排名")

pd.to_pickle(F, "factors_inst.pkl")
pd.DataFrame(META, columns=["factor", "group", "note"]).to_csv("factor_meta_inst.csv", index=False, encoding="utf-8-sig")
print(len(F), "inst factors")
