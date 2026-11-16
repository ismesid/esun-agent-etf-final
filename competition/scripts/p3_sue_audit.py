"""
SUE 資料層修正與稽核 (RM-41/42)。SUE 不新增為正式策略; 本檔只修資料、輸出原因與覆蓋率。
佔位值證據: 彭博匯出中 |值|<1e-10 的 eps_est/eps_comp/eps_actual 幾乎全是同一個非零常數 SENTINEL = -2.4245362661989844e-14
  (est 8,099/8,104; comp 4,006/4,026; actual 4,492/4,494) → 來源層級的填補值簽章。精確 0.0 (5/20/2 筆) 保留為合法零值。
  佐證: 公布日當時 (≤ ann_date 最近一筆) 分析師人數 N_BUY+N_HOLD+N_SELL。
修正: 只移除 eps_est 或 eps_comp 等於 SENTINEL 的事件; 盈虧轉折 (異號非零) 保留。
同日多筆: 同一 code、同一 ann_date 的事件皆在同一天公布 → 依 (ann_time, 期別) 穩定排序取最後一筆 (當天皆已公開, 不使用未來資訊)。
IC: 原始 vs 修正, 全樣本與「兩者皆有值」的共同樣本分開報告 (避免樣本改變冒充增益)。
輸出 outputs/p3/sue_audit.json, outputs/p3/sue_event_flags.csv
"""
import os, sys, json, importlib.util, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import V3R
OUT = os.path.join(RV, "outputs", "p3")
SENT = -2.4245362661989844e-14
cwd = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
from common import inp, eligible
P = pd.read_pickle(inp("panel.pkl")); B = pd.read_pickle("bbg_long.pkl")
spec = importlib.util.spec_from_file_location("bb", "02e_bloomberg_factors.py"); bb = importlib.util.module_from_spec(spec); spec.loader.exec_module(bb)
os.chdir(cwd)
e = B["earn"].copy()
e["sent_est"] = e.eps_est == SENT; e["sent_comp"] = e.eps_comp == SENT; e["sent_act"] = e.eps_actual == SENT
an = B["analyst"]; cov = an[an.field.isin(["N_BUY", "N_HOLD", "N_SELL"])].groupby(["code", "date"]).value.sum().reset_index().sort_values("date")
e = e.sort_values("ann_date"); e["ann_date"] = e.ann_date.astype("datetime64[ns]"); cov["date"] = cov.date.astype("datetime64[ns]")
e = pd.merge_asof(e, cov.rename(columns={"date": "cov_date", "value": "n_analysts"}), left_on="ann_date", right_on="cov_date", by="code", direction="backward")
flag = e.sent_est | e.sent_comp
def per_key(p):
    s = str(p); y = int(s[:4]) if s[:4].isdigit() else 0; q = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, ":A": 4}
    return y * 10 + next((v for k, v in q.items() if k in s), 0)
e2 = e[~flag].copy(); e2["pk"] = e2.period.map(per_key); e2["t"] = e2.ann_time.fillna("99:99").astype(str)
e2 = e2.sort_values(["code", "ann_date", "t", "pk"]).drop_duplicates(["code", "ann_date"], keep="last")
B2 = dict(B); B2["earn"] = e2[B["earn"].columns]
S0 = pd.read_pickle(os.path.join(V3R, "factors_bbg.pkl"))["SUE_BBG"].astype(float)
S1 = bb.build(P, B2)["SUE_BBG"].astype(float)
el = eligible(P, universe="pit"); AV = P["avwap"]; lab = (AV.shift(-6) / AV.shift(-1) - 1).where(el)
dev = (P["close"].index >= "2018-08-01") & (P["close"].index <= "2024-12-31")
def ic(f, m=None):
    f = f.where(el & lab.notna()); f = f.where(m) if m is not None else f
    l = lab.where(f.notna()); r = f.rank(axis=1).corrwith(l.rank(axis=1), axis=1); return r.where(f.notna().sum(1) >= 30)
common = S0.notna() & S1.notna()
res = dict(sentinel=SENT, events=len(e), flagged_events=int(flag.sum()),
           flagged_with_zero_analysts=int(((e.n_analysts.fillna(0) == 0) & flag).sum()),
           flagged_n_analysts_median=float(e.loc[flag, "n_analysts"].median()) if flag.any() else None,
           unflagged_n_analysts_median=float(e.loc[~flag, "n_analysts"].median()),
           exact_zero_kept=int(((e.eps_est == 0) | (e.eps_comp == 0)).sum()),
           sign_flip_kept=int(((np.sign(e.eps_comp) * np.sign(e.eps_est) < 0) & ~flag).sum()),
           same_day_duplicates_resolved=int((~flag).sum() - len(e2)),
           IC5_dev_original_full=float(ic(S0)[dev].mean()), IC5_dev_fixed_full=float(ic(S1)[dev].mean()),
           IC5_dev_original_common=float(ic(S0, common)[dev].mean()), IC5_dev_fixed_common=float(ic(S1, common)[dev].mean()),
           cells_dev_original=int(S0.where(el)[dev].notna().sum().sum()), cells_dev_fixed=int(S1.where(el)[dev].notna().sum().sum()),
           policy="SUE 不進正式策略 (延後項目); 只作資料修正與診斷")
json.dump(res, open(os.path.join(OUT, "sue_audit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
e.assign(placeholder=flag)[["code", "period", "ann_date", "ann_time", "eps_actual", "eps_comp", "eps_est", "n_analysts", "placeholder"]].to_csv(
    os.path.join(OUT, "sue_event_flags.csv"), index=False, encoding="utf-8-sig")
print(json.dumps(res, ensure_ascii=False, indent=1))
