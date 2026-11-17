r"""
行情與四因子（只讀，離線）：
  day_inputs(asof)   正式系統 daily.build_inputs 的結果（收盤、漲跌停、市值、可選、四因子分數與各因子），快取到 cache\day_inputs\
  price_panel()      官方 150 檔的收盤、成交均價、調整報酬（≤ 2026-10-14 用台灣經濟新報面板；之後用盤後行情快取）
  fwd_ret(asof, h)   評分口徑：asof 的下一個交易日均價 → 再往後 h 個交易日的均價（含除權息調整）
決定時只能用 ≤ asof 的資料：market_table() 只切 ≤ asof 的列（tests 檢查）。
"""
from __future__ import annotations
import os, pickle
import numpy as np, pandas as pd
import common as C
from common import D, FX

DAY_DIR = os.path.join(C.CACHE, "day_inputs")
PANEL_START = "2026-03-01"


def _fhold_from_handoff():
    """daily._tej_fhold() 讀的研究資料夾 (V3R) 不在這台機器上；改用同一研究交付的 predictors parquet 的 F_HOLD（2025–2026）。
    正確性由 tests/test_market.py 對照 outputs/p3/wf_scores.pkl 的 F4 分數檢查。"""
    h = os.path.join(C.RV, "outputs", "p3", "handoff")
    x = pd.concat([pd.read_parquet(os.path.join(h, f"predictors_{y}.parquet"), columns=["date", "code", "F_HOLD"]) for y in (2025, 2026)])
    return x.pivot(index="date", columns="code", values="F_HOLD").sort_index()


def day_inputs(asof: str) -> dict:
    """daily.build_inputs(asof, 下一交易日, offline) 的必要欄位；快取 pickle"""
    p = os.path.join(DAY_DIR, f"{asof}.pkl")
    if os.path.exists(p):
        with open(p, "rb") as f:
            return pickle.load(f)
    if pd.Timestamp(asof) <= FX.TEJ_END and D._FH is None:
        D._FH = _fhold_from_handoff()
    inp = D.build_inputs(asof, C.next_td(asof), offline=True, codes=C.codes150())
    keep = {k: inp[k] for k in ("codes", "close", "halt", "mcap", "elig", "score", "up", "dn", "factors", "missing", "market")}
    os.makedirs(DAY_DIR, exist_ok=True)
    with open(p + ".tmp", "wb") as f:
        pickle.dump(keep, f)
    os.replace(p + ".tmp", p)
    return keep


_PP = None
def price_panel() -> dict:
    """{close, vwap, ret, A, adj_vwap} DataFrame（交易日 × 150 檔），PANEL_START 起到盤後行情快取最後一天。
    全期資料：決定用途一律再切 ≤ asof（market_table）；評分用途才看 asof 之後（fwd_ret）。"""
    global _PP
    if _PP is not None:
        return _PP
    codes = C.codes150()
    P = D._panel()
    TD = C.trading_days()
    raw = os.path.join(C.RV, "data_live", "raw", "twse_quotes")
    end = max(f[:10] for f in os.listdir(raw) if f.endswith(".raw"))
    days = TD[(TD >= pd.Timestamp(PANEL_START)) & (TD <= pd.Timestamp(end))]
    close = pd.DataFrame(np.nan, index=days, columns=codes)
    vwap, ret = close.copy(), close.copy()
    tej = days[days <= FX.TEJ_END]
    close.loc[tej] = P["close"].reindex(index=tej, columns=codes).to_numpy()
    vwap.loc[tej] = P["vwap"].reindex(index=tej, columns=codes).to_numpy()
    ret.loc[tej] = P["ret_adj"].reindex(index=tej, columns=codes).to_numpy()
    live = {}
    for d in days[days > FX.TEJ_END].insert(0, FX.TEJ_END):                 # 10/14 也讀官方檔，供 10/15 的參考價（含除權息）
        try:
            df, ex, _, _ = FX.live_day(d.strftime("%Y-%m-%d"), offline=True)
        except Exception:                                                  # noqa: BLE001
            continue
        if len(df):
            live[d] = (df, ex)
    for d in days[days > FX.TEJ_END]:
        if d not in live:
            continue
        df, _ = live[d]
        close.loc[d] = df.close.reindex(codes).to_numpy(float)
        vwap.loc[d] = df.vwap.reindex(codes).to_numpy(float)
        prev = TD[TD < d][-1]
        if prev in live:
            pdf, pex = live[prev]
            ref_t, _, _ = FX.twse_next_limits(pdf.close.reindex(codes), pex, d)
            ref_o = pdf.next_ref.reindex(codes)
            ref = ref_o.where(ref_o.notna(), ref_t)
        else:
            ref = close.loc[prev]
        r = (df.close.reindex(codes) / ref - 1).where(df.volume.reindex(codes) > 0, 0.0)
        ret.loc[d] = r.to_numpy(float)
    have = close.notna().any(axis=1)                                       # 去掉還沒有行情的日子
    close, vwap, ret = close[have], vwap[have], ret[have]
    A = (1 + ret.fillna(0)).cumprod()                                      # 調整後指數（含除權息）
    adj_vwap = vwap * A / close
    _PP = dict(close=close, vwap=vwap, ret=ret, A=A, adj_vwap=adj_vwap)
    return _PP


def last_price_day() -> str:
    return price_panel()["close"].index[-1].strftime("%Y-%m-%d")


def fwd_ret(asof: str, h: int = 5) -> pd.Series | None:
    """asof 決定 → 下一交易日均價買、再 h 個交易日後均價賣的調整報酬；資料不夠 → None"""
    pp = price_panel()
    av = pp["adj_vwap"]
    d1 = C.next_td(asof)
    try:
        d2 = C.td_shift(d1, h)
    except (IndexError, KeyError):
        return None
    if pd.Timestamp(d2) not in av.index or pd.Timestamp(d1) not in av.index:
        return None
    return av.loc[pd.Timestamp(d2)] / av.loc[pd.Timestamp(d1)] - 1


def market_table(asof: str) -> pd.DataFrame:
    """給 AI 的 150 檔市場表（只用 ≤ asof）。四因子只給排名（台灣經濟新報授權：不給原始數值）"""
    pp = price_panel()
    t = pd.Timestamp(asof)
    A = pp["A"].loc[:t]; R = pp["ret"].loc[:t]
    assert A.index[-1] == t, f"{asof} 沒有行情"
    u = C.universe().set_index("code")
    inp = day_inputs(asof)
    codes = C.codes150()
    out = pd.DataFrame(index=codes)
    out["name"] = u.name; out["industry"] = u.industry
    for k in (5, 20, 60):
        out[f"r{k}"] = (A.iloc[-1] / A.iloc[-1 - k] - 1) * 100
    out["vol20"] = R.iloc[-20:].std() * np.sqrt(252) * 100
    mcap = inp["mcap"].reindex(codes)
    elig = inp["elig"].reindex(codes).fillna(False)
    from src.engine.decide import capped_weights
    w = capped_weights(mcap.where(elig).fillna(0).to_numpy(), np.where(np.array(codes) == "2330", 0.25, 0.10))
    out["mcap_w"] = w * 100
    S = inp["score"].reindex(codes)
    out["f4_rank"] = S.rank(ascending=False, method="min")
    for k, lab in (("DY", "dy_rank"), ("F_HOLD", "fhold_rank"), ("REV_YOY_Z", "rev_rank"), ("CNTD60", "cntd_rank")):
        out[lab] = inp["factors"][k].reindex(codes).where(elig).rank(ascending=False, method="min")
    out["tradable"] = elig
    return out
