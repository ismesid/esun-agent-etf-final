r"""
模擬器：三條線用同一套正式引擎（remediation_v1/src/engine，只 import 不改）：
  B     AI 目標權重（runs\<tag>\<asof>\fixed.json）→ decide()（換手門檻、官方股數公式、事前預算）→ settle()
  F4    四因子：daily.make_snapshot + decide(daily.CFG)，與正式送件同一口徑
  CAPW  市值基準：decide(λ=0)（可選池受限市值加權前 22 檔）
成交：執行日成交均價；手續費買賣 0.1425%、賣出加證交稅 0.3%；沒有均價（停牌）不成交；整張；漲跌停價做事前預算。
行情：執行日 ≤ 2026-10-14 用台灣經濟新報面板（engine.data.load_market），之後用盤後行情快取（reconcile.market_two_days）。
"""
from __future__ import annotations
import contextlib, os
import numpy as np, pandas as pd
import common as C
from common import D, FX
import market as M
from src.engine import decide as DE
from src.engine.decide import LedgerState, EngineConfig
from src.engine.market import MarketData
from src.engine.settle import settle
from src.live.reconcile import market_two_days

CFG_F4 = D.CFG
CFG_CAPW = EngineConfig(lam=0.0, n=22, robust_sell_failures=1)
START_CASH = 1_000_000_000.0
_MD = None


@contextlib.contextmanager
def ai_targets(weights: dict):
    """decide() 的目標權重改用 AI（已修正）的權重；其餘步驟（交易判定、官方公式、預算、凍結）照正式引擎。
    debt: 以替換模組函式的方式注入，不改 src — 上線（交接文件 §8）時改成 decide() 的正式參數"""
    orig = DE.target_weights

    def tw(snap, held_codes, cfg, lam=None, n=None, overlay=None):
        ix = {c: k for k, c in enumerate(snap.codes)}
        return {ix[c]: float(w) for c, w in weights.items() if c in ix}, {"pool": int(snap.eligible.sum()), "score_missing_in_pool": 0, "source": "ai"}
    DE.target_weights = tw
    try:
        yield
    finally:
        DE.target_weights = orig


def _tej_md():
    global _MD
    if _MD is None:
        from src.engine.data import load_market
        _MD, _ = load_market(universe="official_fixed", P=D._panel())
    return _MD


def market_pair(asof: str, d1: str, codes: list[str]) -> MarketData:
    """(asof, 執行日) 兩列行情，給 settle(…, i1=1)"""
    if pd.Timestamp(d1) > FX.TEJ_END:
        return market_two_days(asof, d1, codes, offline=True)
    md = _tej_md()
    i0, i1 = md.idx(asof), md.idx(d1)
    assert md.dates[i0] == pd.Timestamp(asof) and md.dates[i1] == pd.Timestamp(d1)
    cj = [md.codes.index(c) for c in codes]
    rows = [i0, i1]
    g = lambda a: a[np.ix_(rows, cj)]
    out = MarketData(dates=md.dates[rows], codes=list(codes), close=g(md.close), vwap=g(md.vwap), halt=g(md.halt), mcap=g(md.mcap),
                     eligible=g(md.eligible), next_ref=g(md.next_ref), next_up=g(md.next_up), next_dn=g(md.next_dn),
                     ca_cash=g(md.ca_cash), ca_ratio=g(md.ca_ratio), ca_unclassified=g(md.ca_unclassified))
    out.member = np.ones((2, len(codes)), bool)
    return out


def ai_weights(tag: str, asof: str) -> dict:
    fx = C.jload(os.path.join(C.RUNS, tag, asof, "fixed.json"))
    if fx is None:
        raise FileNotFoundError(f"{tag} {asof} 還沒有 AI 結果")
    return fx["weights"]


def run_line(line: str, asofs: list[str], *, tag: str | None = None, start_cash=START_CASH) -> pd.DataFrame:
    """line ∈ {B, F4, CAPW}；asofs 連續的決定日。回傳每個執行日一列"""
    st = LedgerState(cash=float(start_cash))
    off = set(C.codes150())
    rows = []
    for asof in asofs:
        d1 = C.next_td(asof)
        inp = M.day_inputs(asof)
        snap = D.make_snapshot(inp, asof, d1, state_codes=tuple(st.shares))
        if line == "B":
            with ai_targets(ai_weights(tag, asof)):
                fo = DE.decide(snap, st, CFG_F4)
            cfg = CFG_F4
        else:
            cfg = CFG_F4 if line == "F4" else CFG_CAPW
            fo = DE.decide(snap, st, cfg)
        md2 = market_pair(asof, d1, list(snap.codes))
        mask = np.array([c in off for c in snap.codes])
        st, rec = settle(st, fo, md2, 1, fill_policy="no_vwap_no_fill", dividend_mode="official", universe_mask=mask,
                         cap_2330=cfg.cap_2330, cap_other=cfg.cap_other, buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost,
                         n_min=cfg.n_min, n_max=cfg.n_max, diagnostic_after_dq=True)
        rec.update(asof=asof, n_orders=len(fo.orders), budget_scale=fo.evidence.get("budget_scale"))
        rows.append(rec)
    df = pd.DataFrame(rows).set_index("date"); df.index = pd.to_datetime(df.index)
    nav = df.nav_plus_pot
    df["ret"] = nav.pct_change().fillna(nav.iloc[0] / start_cash - 1)
    return df


def segments(asofs: list[str], size: int = 24) -> list[list[str]]:
    return [asofs[k:k + size] for k in range(0, len(asofs), size)]


def summary(df: pd.DataFrame) -> dict:
    nav = (1 + df.ret).cumprod()
    dd = (nav / nav.cummax() - 1).min()
    return dict(days=len(df), first=str(df.index[0].date()), last=str(df.index[-1].date()), ret=float(nav.iloc[-1] - 1), mdd=float(dd),
                turnover=float(df.turnover.sum()), cost=float(df.cost.sum()), invalid_days=int((~df.valid.astype(bool)).sum()),
                warns=int(df.warns.max()), n_min=int(df.n.min()), n_max=int(df.n.max()), cash_max=float(df.cash_ratio.max()),
                w2330_max=float(df.w2330.max()), max_w_other=float(df.max_w_other.max()))


def block_bootstrap_mean(x: np.ndarray, block=5, n=10_000, seed=0) -> tuple[float, float]:
    """移動區塊 bootstrap：平均數的 95% 信賴區間"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]; T = len(x)
    if T < block * 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T - block + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n, -1)[:, :T]
    m = x[idx].mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))
