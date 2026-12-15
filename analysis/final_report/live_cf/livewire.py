"""實盤反事實的接線（PLAN_live_cf 修訂一 #1、#6）：
- 比賽版 live 程式（本機 competition/src，與第一次交付核心檔一致）改讀第一次交付的官方存檔（offline），沿用 01/step3.py 的接線。
- live_md()：官方日資料 → engine MarketData（同 01/e0_rebuild.build_market 的算法），可選擇第一列接 TEJ（10/14）。
- run_from()：與 bridge.simulate 相同的逐日 decide→settle，但可從任意 LedgerState 續跑、可逐日自訂決策函式。
不啟動 LLM、事件研究或新聞搜尋。
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import paths as PT                                                    # noqa: E402
import bridge as B                                                    # noqa: E402  （同時把 competition 放進 sys.path）
import src.live.feeds as F                                            # noqa: E402
import src.live.factors as FX                                         # noqa: E402
import src.live.daily as D                                            # noqa: E402
from src.engine.decide import decide, LedgerState, EngineConfig, Overlay, FrozenOrders   # noqa: E402,F401
from src.engine.market import MarketData, limit_prices_from_ref       # noqa: E402
from src.engine.settle import settle                                  # noqa: E402
from src.engine.snapshot import build_asof_snapshot                   # noqa: E402

CFG = EngineConfig(lam=1.0, n=22, robust_sell_failures=1)            # 比賽 CFG（daily.CFG）
assert str(CFG) == str(D.CFG)
CODES = sorted(open(PT.CODES_FILE, encoding="utf-8").read().split())
assert len(CODES) == 150 and set(CODES) == set(D.official150())


def set_raw(root):
    """官方存檔根目錄（第一次交付 raw，或 raw＋補抓的合併目錄）；一律 offline。"""
    F.RAW = str(root)


def raw_days(root=None):
    root = root or F.RAW
    return sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(root, "twse_quotes", "*.raw")))


_P = None
def panel():
    global _P
    if _P is None:
        _P = pd.read_pickle(B.PANEL)                                  # TEJ 到 10/14
    return _P


def load_tej_revenue_yoy_pack():
    """同 01/step3.load_tej_revenue_yoy_pack：來源改成第一次交付裡的 tej_export。"""
    import openpyxl
    dfs = []
    for f in sorted(glob.glob(os.path.join(PT.TEJ_EXPORT, "revenue_*.xlsx")) + glob.glob(os.path.join(PT.TEJ_EXPORT, "x_revenue_*.xlsx"))):
        it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
        hdr = next(it); dfs.append(pd.DataFrame(list(it), columns=hdr))
    d = pd.concat(dfs, ignore_index=True)
    out = pd.DataFrame({"code": d["代號"].astype(str).str.strip(), "ym": pd.to_datetime(d["年月"].astype(str) + "/01"),
                        "rel": pd.to_datetime(d["營收發布日"].replace("", np.nan), errors="coerce"),
                        "yoy": pd.to_numeric(d["單月營收成長率％"].replace("", np.nan), errors="coerce")})
    return out.drop_duplicates(["code", "ym"]).dropna(subset=["rel"])


def wire(raw_root=PT.RAW, extra_days=()):
    """接線：panel、交易日（TEJ 日＋官方存檔日）、TEJ 營收來源。extra_days 只在延伸時用。"""
    set_raw(raw_root)
    P = panel(); D._P = P
    days = sorted(set(raw_days(raw_root)) | set(extra_days))
    td = pd.DatetimeIndex(list(P["close"].index) + [pd.Timestamp(x) for x in days if pd.Timestamp(x) > FX.TEJ_END])
    D.trading_days = lambda: td
    FX.load_tej_revenue_yoy = load_tej_revenue_yoy_pack
    D._REV = None
    return td


def live_md(start, end, tej_first=None):
    """官方存檔 → MarketData（150 檔，start..end；算法同 01/e0_rebuild.build_market）。
    tej_first＝(md_tej, 日期)：第一列改用 TEJ md 的該日（連續 E0 的 10/14 接點）。"""
    codes = CODES
    alld = raw_days()
    live_days = [d for d in alld if d > str(FX.TEJ_END.date()) and d <= end]
    days = [d for d in live_days if d >= start]
    if tej_first is not None:
        days = [str(pd.Timestamp(tej_first[1]).date())] + days
    data, exs = {}, []
    for d in live_days:
        df, ex, _, miss = FX.live_day(d, offline=True)
        assert not miss, (d, miss)
        data[d] = df.reindex(codes); exs.append(ex)
    ex = pd.concat(exs).drop_duplicates(["code", "ex_date"])
    P = panel()
    tej_listed = P["listed"].reindex(columns=codes).fillna(False).sum()
    tej_shares = P["shares_k"].reindex(columns=codes).ffill().iloc[-1] * 1000
    n, m = len(days), len(codes)
    A = lambda: np.full((n, m), np.nan)
    close, vwap, mcap, nref, nup, ndn = A(), A(), A(), A(), A(), A()
    halt = np.zeros((n, m), bool); elig = np.zeros((n, m), bool)
    ca_cash = np.zeros((n, m)); ca_ratio = np.ones((n, m))
    issued_prev = pd.Series(np.nan, index=codes)
    for i, d in enumerate(days):
        if tej_first is not None and i == 0:
            mt, dt_ = tej_first; k = mt.idx(dt_); assert mt.dates[k] == pd.Timestamp(dt_)
            cj = [mt.codes.index(c) for c in codes]
            close[i], vwap[i], halt[i], mcap[i] = mt.close[k, cj], mt.vwap[k, cj], mt.halt[k, cj], mt.mcap[k, cj]
            elig[i] = mt.eligible[k, cj]
            nref[i], nup[i], ndn[i] = mt.next_ref[k, cj], mt.next_up[k, cj], mt.next_dn[k, cj]
            continue
        df = data[d]; c = df.close; vol = df.volume
        issued = df.issued.fillna(issued_prev).fillna(tej_shares)
        issued_prev = issued
        close[i] = c; vwap[i] = df.vwap.where(vol > 0); halt[i] = ~(vol > 0)
        mcap[i] = c * issued / 1e6
        listed = tej_listed + sum(1 for x in live_days if x <= d)
        elig[i] = ((vol > 0) & (listed >= 120) & c.notna() & (pd.Series(mcap[i], index=codes) > 0)).to_numpy()
        nxt = days[i + 1] if i + 1 < n else None
        if nxt:
            ref_t, up_t, dn_t = FX.twse_next_limits(c, ex, nxt)
            nref[i] = df.next_ref.where(df.next_ref.notna(), ref_t)
            nup[i] = df.next_up.where(df.next_up.notna(), up_t)
            ndn[i] = df.next_dn.where(df.next_dn.notna(), dn_t)
        else:
            u, dn_ = limit_prices_from_ref(c.to_numpy())
            nref[i], nup[i], ndn[i] = c, u, dn_
        e = ex[ex.ex_date == pd.Timestamp(d)]
        for r in e.itertuples():
            if r.code in codes:
                j = codes.index(r.code)
                ca_cash[i, j] = r.cash or 0.0
                if r.stock_ratio and r.stock_ratio > 0:
                    ca_ratio[i, j] = 1 + r.stock_ratio
    md = MarketData(dates=pd.DatetimeIndex(pd.to_datetime(days)), codes=list(codes), close=close, vwap=vwap, halt=halt,
                    mcap=mcap, eligible=elig, next_ref=nref, next_up=nup, next_dn=ndn, ca_cash=ca_cash,
                    ca_ratio=ca_ratio, ca_unclassified=np.zeros((n, m), bool), in_official150=np.ones(m, bool))
    md.member = np.ones((n, m), bool)
    return md, ex


def run_from(md, st, i_from, i_to, decide_fn, cfg=CFG, dividend_mode="official", stop_on_dq=True, nav0=None):
    """i_from 為第一個決策日索引、i_to 為最後結算日索引。decide_fn(i, st) -> FrozenOrders。
    回傳 (逐日紀錄 DataFrame, 最終 state, 每日委託 list)。報酬：official→nav_plus_pot，research→nav；
    第一日報酬分母＝nav0（未給則用起始 state 的現金＋持股以 md 收盤估）。"""
    rows, fos = [], []
    for i in range(i_from, i_to):
        i1 = i + 1
        fo = decide_fn(i, st)
        was_dq = st.disqualified
        st, rec = settle(st, fo, md, i1, fill_policy="no_vwap_no_fill", dividend_mode=dividend_mode,
                         universe_mask=md.member[i1], cap_2330=cfg.cap_2330, cap_other=cfg.cap_other,
                         buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost, n_min=cfg.n_min, n_max=cfg.n_max,
                         diagnostic_after_dq=not stop_on_dq)
        rec.update(post_dq=was_dq, budget_scale=fo.evidence.get("budget_scale"), fallback=fo.evidence.get("fallback", ""),
                   n_orders=len(fo.orders), held=";".join(sorted(c for c, q in st.shares.items() if q > 0)),
                   shares=json.dumps({c: int(q) for c, q in sorted(st.shares.items()) if q > 0}))
        rows.append(rec); fos.append(fo)
        if st.disqualified and stop_on_dq and not was_dq:
            break
    out = pd.DataFrame(rows).set_index("date"); out.index = pd.to_datetime(out.index)
    base = out.nav_plus_pot if dividend_mode == "official" else out.nav
    out["ret"] = base.pct_change().fillna(base.iloc[0] / nav0 - 1)
    return out, st, fos


def orders_ms(orders):
    from collections import Counter
    return Counter((o["ticker"], o["side"], int(o["shares"])) for o in orders)
