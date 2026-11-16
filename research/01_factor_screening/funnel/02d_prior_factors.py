"""
Step 2d: 骨架 M3 §3a 事前證據表裡有、但前幾輪沒做的因子

  IMOM60: 過去 60 日「日內」報酬累計 = Σ log(收盤/開盤)          Ho, Hsiao, Lo & Yang (2023, PBFJ 82): 台股日內動能為正
  OMOM60: 過去 60 日「隔夜」報酬累計 = Σ log(今開盤/昨收盤, 調整價)  同上: 台股隔夜動能為負
  骨架原文: 「20–60 日動能拆成 overnight／intraday」(中等證據)。窗口取 60 日 (骨架範圍上緣, 事前決定, 不另試 20 日)。
停牌日 (成交量 0) 不計入; 有效天數不足 40 天 = 缺值。
"""
import numpy as np, pandas as pd
from factor_ops import ts_sum

P = pd.read_pickle("panel.pkl")
live = P["halt"] == 0
intraday = np.log(P["close"] / P["open"]).where(live)                       # 同日比值, 用原始價即可
overnight = np.log(P["aopen"] / P["aclose"].shift()).where(live)            # 跨日, 必須用調整價
n_ok = ts_sum(intraday.notna().astype(float), 60)
F = {
    "IMOM60": ts_sum(intraday.fillna(0), 60).where(n_ok >= 40).astype("float32"),
    "OMOM60": ts_sum(overnight.fillna(0), 60).where(n_ok >= 40).astype("float32"),
}
for k in F:
    F[k] = F[k].replace([np.inf, -np.inf], np.nan).where(P["listed"])
pd.to_pickle(F, "factors_prior.pkl")
pd.DataFrame([("IMOM60", "PRIOR", "60 日日內報酬累計 Σlog(收/開)"),
              ("OMOM60", "PRIOR", "60 日隔夜報酬累計 Σlog(開/前收), 調整價")],
             columns=["factor", "group", "note"]).to_csv("factor_meta_prior.csv", index=False, encoding="utf-8-sig")
print({k: round(float(v.notna().mean().mean()), 3) for k, v in F.items()})
