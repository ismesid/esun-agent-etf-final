"""
Phase 2 資料: 從 TEJ 原始未調整股價檔 (唯讀) 補出 面板未保留的欄位, 並建立公司行動事件帳。
  next_ref  次日開盤參考價 (d 收盤後已知, 用於 d+1)
  next_up   次日漲停價      next_dn 次日跌停價   (交易所實際價格界限; 已含 tick 與除權息參考價)
事件帳 (ex-date t, 以 d=t−1 的次日參考價判定):
  gap = close_{t-1} − ref_t
  gap > 0  : 除權息。現金股利推定值 C_est = 現金股利率_{t-1}/100 × close_{t-1} (TEJ 現金股利率 = 近一年現金股利 / 股價)
             |gap − C_est| ≤ max(0.02×close, 2 個 tick) → type=cash_dividend, cash_per_share=gap
             否則 → type=unclassified (可能含股票股利、或 C_est 過期); 另算 stock_ratio_if_stock = close/ref − 1
  gap < 0  : 參考價高於前收 (減資/其他) → type=ref_up_unclassified
  不用 25% 閾值判斷事件種類 (ERRATA)。未分類事件於研究中做雙向敏感度。
輸出: outputs/p2_market_extra.pkl (dict of wide DF), outputs/p2_corpaction_events.csv
"""
import glob, os, numpy as np, pandas as pd, openpyxl
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ROOT = os.path.abspath(os.path.join(RV, "..", ".."))
SRC = os.path.join(ROOT, "tej_export")
COLS = {"代號": "code", "年月日": "date", "收盤價(元)": "close", "次日開盤參考價": "next_ref", "次日漲停價": "next_up",
        "次日跌停價": "next_dn", "漲跌停": "limit", "現金股利率": "dy", "成交量(千股)": "vol_k", "成交值(千元)": "amt_k", "市場別": "market"}


def read(f):
    ws = openpyxl.load_workbook(f, read_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True); hdr = next(it); idx = [hdr.index(c) for c in COLS]
    return pd.DataFrame([[r[k] for k in idx] for r in it], columns=list(COLS.values()))


PK = os.path.join(RV, "outputs", "p2_market_extra.pkl")
if not os.path.exists(PK) or "--reread" in os.sys.argv:
    files = sorted(glob.glob(os.path.join(SRC, "price_raw_*.xlsx")) + glob.glob(os.path.join(SRC, "x_price_raw_*.xlsx")))
    d = pd.concat([read(f) for f in files], ignore_index=True)
    d["code"] = d.code.astype(str).str.strip(); d["date"] = pd.to_datetime(d.date)
    d = d.drop_duplicates(["code", "date"]).sort_values(["code", "date"])
    for c in ["close", "next_ref", "next_up", "next_dn", "dy", "vol_k", "amt_k"]:
        d[c] = pd.to_numeric(d[c].replace("", np.nan), errors="coerce")
    for c in ["next_ref", "next_up", "next_dn"]:
        d.loc[d[c] <= 0, c] = np.nan                       # 0 = 供應商缺值, 不是價格
    W = {c: d.pivot(index="date", columns="code", values=c).sort_index() for c in ["next_ref", "next_up", "next_dn", "dy", "close"]}
    W["market"] = d.pivot(index="date", columns="code", values="market").sort_index()
    pd.to_pickle(W, PK)
W = pd.read_pickle(PK)
for c in ["next_ref", "next_up", "next_dn"]:
    W[c] = W[c].where(W[c] > 0)
pd.to_pickle(W, PK)
L = lambda k: W[k].stack(future_stack=True).rename(k)
d = pd.concat([L("close"), L("next_ref"), L("next_up"), L("next_dn"), L("dy")], axis=1).reset_index()
d.columns = ["date", "code", "close", "next_ref", "next_up", "next_dn", "dy"]
d = d.dropna(subset=["close"]).sort_values(["code", "date"])


def tick(p):
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


g = d.groupby("code")
d["prev_close"] = g.close.shift(); d["ref"] = g.next_ref.shift(); d["prev_dy"] = g.dy.shift()
ev = d[d.ref.notna() & d.prev_close.notna() & ((d.ref - d.prev_close).abs() > 1e-6)].copy()
ev["gap"] = ev.prev_close - ev.ref
ev["c_est"] = ev.prev_dy / 100 * ev.prev_close
tol = np.maximum(0.02 * ev.prev_close, 2 * tick(ev.prev_close.to_numpy()))
material = ev.gap.abs() > np.maximum(0.005 * ev.prev_close, 2 * tick(ev.prev_close.to_numpy()))
is_cash = (ev.gap > 0) & ((ev.gap - ev.c_est).abs() <= tol) & (ev.c_est > 0)
ev["type"] = np.select([is_cash, ~material, ev.gap < 0], ["cash_dividend", "ref_noise", "ref_up_unclassified"], "unclassified")
# 同一股票同一年 >4 筆「非現金股利、重大」參考價差 → 參考價序列本身不可靠 (逐日重複出現, 非公司行動) → ref_series_noise
nc = ev.type.isin(["unclassified", "ref_up_unclassified"]); ev["y"] = ev.date.dt.year
cnt = ev[nc].groupby(["code", "y"]).size().rename("cnt"); ev = ev.join(cnt, on=["code", "y"])
ev.loc[nc & (ev.cnt > 4), "type"] = "ref_series_noise"
ev["cash_per_share"] = np.where(ev.type == "cash_dividend", ev.gap, np.nan)
ev["stock_ratio_if_stock"] = ev.prev_close / ev.ref - 1
ev = ev[["code", "date", "prev_close", "ref", "gap", "c_est", "type", "cash_per_share", "stock_ratio_if_stock"]]
ev.to_csv(os.path.join(RV, "outputs", "p2_corpaction_events.csv"), index=False, encoding="utf-8-sig")
print("rows", len(d), "events", len(ev)); print(ev.type.value_counts().to_string())
print("material non-cash by |rel| quantiles:", (ev[ev.type.isin(["unclassified", "ref_up_unclassified"])].gap.abs() / ev.prev_close).quantile([.1, .5, .9]).round(4).to_dict())
# sanity: next_up/next_dn vs ref ±10%
x = d.dropna(subset=["next_ref", "next_up", "next_dn"])
print("up/ref median", float((x.next_up / x.next_ref).median()), "dn/ref median", float((x.next_dn / x.next_ref).median()),
      "share up/ref>1.105", float((x.next_up / x.next_ref > 1.105).mean()), "missing bounds share", float(d.next_up.isna().mean()))
