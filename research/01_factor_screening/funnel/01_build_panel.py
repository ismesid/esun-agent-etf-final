"""
Step 1: 從 TEJ 未調整股價(日) 建立乾淨的面板資料。

輸入:  tej_export/price_raw_*.xlsx (2026 名單 150 檔) + x_price_raw_*.xlsx (歷年曾在前150大的另外 110 檔)
輸出:  panel.pkl  — dict of wide DataFrames (index=日期, columns=代號)

重點:
- 三個檔有重疊月份 → 依 (代號, 日期) 去重
- 調整價: 用 TEJ「報酬率％」(含除權息、分割) 逐日累乘還原
  * 少數現金增資事件 TEJ 報酬率異常 (例: 鴻勁 2025-11-27 +96%)
    規則: |TEJ報酬| > 10.5% 且 |價格變動| <= 16% 且 兩者差 > 10% → 改用 收盤/前日次日開盤參考價 - 1
- VWAP = 成交值 / 成交量 (比賽成交價), 截在 [最低, 最高] 之間
- 成交量 0 (停牌) → 價量設 NaN, 不補值
"""
import sys, glob, os
import numpy as np, pandas as pd, openpyxl

SRC = sys.argv[1] if len(sys.argv) > 1 else "tej_export"
OUT = sys.argv[2] if len(sys.argv) > 2 else "panel.pkl"

COLS = {
    "開盤價(元)": "open", "最高價(元)": "high", "最低價(元)": "low", "收盤價(元)": "close",
    "成交量(千股)": "vol_k", "成交值(千元)": "amt_k", "報酬率％": "ret_tej",
    "週轉率％": "turnover", "流通在外股數(千股)": "shares_k", "市值(百萬元)": "mcap_m",
    "成交筆數(筆)": "trades", "本益比-TEJ": "pe", "股價淨值比-TEJ": "pb",
    "股價營收比-TEJ": "ps", "現金股利率": "dy", "次日開盤參考價": "next_ref",
    "注意股票(A)": "flag_attn", "處置股票(D)": "flag_disp", "全額交割(Y)": "flag_full",
    "漲跌停": "limit", "市場別": "market",
}


def read_xlsx(f):
    wb = openpyxl.load_workbook(f, read_only=True)
    it = wb.worksheets[0].iter_rows(values_only=True)
    hdr = next(it)
    return pd.DataFrame(list(it), columns=hdr)


def main():
    files = sorted(glob.glob(os.path.join(SRC, "price_raw_*.xlsx")) + glob.glob(os.path.join(SRC, "x_price_raw_*.xlsx")))
    print("files:", files)
    d = pd.concat([read_xlsx(f) for f in files], ignore_index=True)
    d["code"] = d["代號"].astype(str).str.strip()
    d["date"] = pd.to_datetime(d["年月日"])
    d = d.drop_duplicates(["code", "date"]).rename(columns=COLS)
    for c in ["open", "high", "low", "close", "vol_k", "amt_k", "ret_tej", "turnover", "shares_k",
              "mcap_m", "trades", "pe", "pb", "ps", "dy", "next_ref"]:
        d[c] = pd.to_numeric(d[c].replace("", np.nan), errors="coerce")
    for c in ["flag_attn", "flag_disp", "flag_full"]:
        d[c] = d[c].fillna("").astype(str).str.strip().ne("").astype(float)
    d = d.sort_values(["code", "date"])

    # --- 調整報酬 ---
    g = d.groupby("code")
    pc = g["close"].shift()
    pref = g["next_ref"].shift()
    r_px = d["close"] / pc - 1
    r_ref = d["close"] / pref.where(pref > 0) - 1
    r = d["ret_tej"] / 100
    # 異常: TEJ 報酬超過漲跌幅, 但價格本身沒有大變動 (排除分割: 分割時 r_px 很大, r_tej 正常)
    bad = (r.abs() > 0.105) & (r_px.abs() <= 0.16) & ((r - r_px).abs() > 0.10) & pc.notna()
    fix = np.where(r_ref.notna() & (r_ref.abs() < 0.16), r_ref, r_px)
    r = r.where(~bad, fix)
    r = r.where(pc.notna(), 0.0)  # 上市首日
    d["ret_adj"] = r
    print("fixed abnormal TEJ return events:", int(bad.sum()))
    print(d.loc[bad, ["code", "date", "ret_tej"]].assign(ret_new=r[bad] * 100).to_string())

    # --- 停牌 ---
    halt = d["vol_k"].fillna(0) <= 0
    for c in ["open", "high", "low"]:
        d.loc[halt, c] = np.nan
    d["open"] = d["open"].fillna(d["close"].where(~halt))

    d["vwap"] = (d["amt_k"] / d["vol_k"]).where(~halt)
    d["vwap"] = d["vwap"].clip(lower=d["low"], upper=d["high"])

    wide = {}
    for c in ["open", "high", "low", "close", "vwap", "vol_k", "amt_k", "ret_adj", "turnover",
              "shares_k", "mcap_m", "trades", "pe", "pb", "ps", "dy", "flag_attn", "flag_disp", "flag_full"]:
        wide[c] = d.pivot(index="date", columns="code", values=c).sort_index()
    wide["halt"] = d.assign(h=halt.astype(float)).pivot(index="date", columns="code", values="h")
    wide["listed"] = wide["close"].notna()

    # 調整因子: adj_close_t = close_t * F_t, 以最新一日 F=1
    ret = wide["ret_adj"].fillna(0)
    tri = (1 + ret).cumprod()
    tri = tri.where(wide["listed"])
    F = tri / wide["close"]
    F = F / F.ffill().iloc[-1]
    wide["adj_factor"] = F
    for c in ["open", "high", "low", "close", "vwap"]:
        wide["a" + c] = wide[c] * F
    wide["avolume"] = wide["vol_k"] * 1000 / F  # qlib 慣例: 量反向調整
    wide["amount"] = wide["amt_k"] * 1000
    wide.pop("halt_tmp", None)

    # sanity: 調整收盤報酬 == ret_adj
    chk = (wide["aclose"] / wide["aclose"].shift() - 1 - wide["ret_adj"]).abs()
    print("max |aclose ret - ret_adj| on non-halt days:", float(chk[wide["halt"] == 0].max().max()))
    print("panel:", wide["close"].shape, wide["close"].index.min().date(), wide["close"].index.max().date())
    pd.to_pickle(wide, OUT)


if __name__ == "__main__":
    main()
