"""
從審計重現副本 (唯讀) + p2 產物組出 MarketData。
股票池 (RM-30): 時點正確池 Y-08-01 .. Y+1-07-31 用 Y 年 7 月底名單 (Y ≥ 2018); 2018-08-01 以前 → 無正式可選股 (僅暖機)
             2026-08-01 起 = 官方 150 檔。 universe="official_fixed" 為事後固定池 (診斷, 有倖存者偏誤)
公司行動 (RM-06/07): p2_corpaction_events.csv
   cash_dividend → ca_cash; unclassified/ref_up → ca_unclassified_policy:
     "cash"  : 視為現金分配 (gap 為每股現金)      "stock": 視為股數倍數 close/ref
"""
from __future__ import annotations
import os, numpy as np, pandas as pd
from .market import MarketData

HERE = os.path.dirname(os.path.abspath(__file__)); RV = os.path.abspath(os.path.join(HERE, "..", ".."))
ROOT = os.path.abspath(os.path.join(RV, "..", ".."))
REPRO = os.path.join(ROOT, "examination", "audit_inlcude_bloombreg", "repro", "factor_research")
V3R = os.path.join(REPRO, "inlcude_bloombreg", "v3_比賽回測")
UNIV = os.path.join(ROOT, "factor_research")


def load_panel():
    return pd.read_pickle(os.path.join(REPRO, "panel.pkl"))


def membership(P, universe="pit"):
    dates, cols = P["close"].index, P["close"].columns
    off = set(pd.read_csv(os.path.join(UNIV, "official_universe_2026.csv"), dtype={"ticker": str}, encoding="utf-8-sig").ticker)
    mem = pd.DataFrame(False, index=dates, columns=cols)
    if universe == "official_fixed":
        mem.loc[:, [c for c in cols if c in off]] = True; return mem
    pit = pd.read_csv(os.path.join(UNIV, "pit_universe.csv"), dtype={"code": str})
    lists = {y: set(g.code) for y, g in pit.groupby("year")}; lists[2026] = off
    for y, codes in lists.items():
        s, e = pd.Timestamp(f"{y}-08-01"), pd.Timestamp(f"{y + 1}-07-31")
        mem.loc[(dates >= s) & (dates <= e), [c for c in cols if c in codes]] = True
    return mem


def load_market(universe="pit", ca_unclassified_policy="cash", P=None):
    P = P if P is not None else load_panel()
    W = pd.read_pickle(os.path.join(RV, "outputs", "p2_market_extra.pkl"))
    dates, cols = P["close"].index, list(P["close"].columns)
    al = lambda df: df.reindex(index=dates, columns=cols).to_numpy(float)
    halt = (P["halt"].fillna(1) > 0).to_numpy()
    mem = membership(P, universe).to_numpy()
    listed = (P["listed"].cumsum() >= 120).to_numpy()
    el = mem & listed & ~halt                                   # 只用 d 日資訊
    ev = pd.read_csv(os.path.join(RV, "outputs", "p2_corpaction_events.csv"), dtype={"code": str}, parse_dates=["date"])
    ca_cash = np.zeros((len(dates), len(cols))); ca_ratio = np.ones_like(ca_cash); ca_unc = np.zeros_like(ca_cash, bool)
    di = {d: k for k, d in enumerate(dates)}; ci = {c: k for k, c in enumerate(cols)}
    for r in ev.itertuples():
        if r.date not in di or r.code not in ci: continue
        a, b = di[r.date], ci[r.code]
        if r.type in ("ref_noise", "ref_series_noise"): continue          # 參考價與收盤差 ≤ max(0.5%, 2 tick) 且不符現金股利: 非公司行動
        if r.type == "cash_dividend":
            ca_cash[a, b] = r.gap
        else:
            ca_unc[a, b] = True
            if ca_unclassified_policy == "cash" and r.gap > 0: ca_cash[a, b] = r.gap
            else: ca_ratio[a, b] = r.prev_close / r.ref
    off = set(pd.read_csv(os.path.join(UNIV, "official_universe_2026.csv"), dtype={"ticker": str}, encoding="utf-8-sig").ticker)
    md = MarketData(dates=dates, codes=cols, close=P["close"].to_numpy(float), vwap=P["vwap"].to_numpy(float), halt=halt,
                    mcap=P["mcap_m"].to_numpy(float), eligible=el, next_ref=al(W["next_ref"]), next_up=al(W["next_up"]),
                    next_dn=al(W["next_dn"]), ca_cash=ca_cash, ca_ratio=ca_ratio, ca_unclassified=ca_unc,
                    in_official150=np.array([c in off for c in cols]))
    md.member = mem
    return md, P


def capw_benchmark(md, start, end, cap_2330=0.25, cap_other=0.10):
    """理想化受限市值加權 (不扣成本, 依 d 收盤權重持有到 d+1; 用總報酬含股利) — 只作額外參考"""
    P = load_panel(); ra = P["ret_adj"].fillna(0).to_numpy()
    days = np.where((md.dates >= pd.Timestamp(start)) & (md.dates <= pd.Timestamp(end)))[0]
    from .decide import capped_weights
    caps = np.array([cap_2330 if c == "2330" else cap_other for c in md.codes]); rows = []
    for i in days[:-1]:
        U = np.where(md.eligible[i] & np.isfinite(md.mcap[i]) & (md.mcap[i] > 0))[0]
        w = capped_weights(md.mcap[i, U], caps[U]); rows.append((md.dates[i + 1], float(w @ ra[i + 1, U])))
    return pd.DataFrame(rows, columns=["date", "capw"]).set_index("date")
