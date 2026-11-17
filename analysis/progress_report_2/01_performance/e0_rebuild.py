"""01 比賽表現 — 步驟 2 前置：依比賽規定重建基準 E0（與副基準）。

做法（盡量與比賽一致）：
- 行情：比賽系統存的官方原始檔 PACK/.../data_live/raw，用比賽程式自己的解析函式 competition/src/live/factors.live_day。
- 決策：比賽引擎 competition/src/engine/decide.decide，設定與比賽相同（n=22、robust_sell_failures=1），只把 λ 設 0、分數全設 0（＝回測 E0）。
- 成交與結算：比賽引擎 settle（VWAP 成交、手續費 0.1425%、證交稅 0.3%、整張、平台驗證規則）。
- 起點：10/22 收盤（第一個比賽日 10/27 的決策日），10 億現金。

檢查閘門（不過就停）：用同一份行情與 settle 重播我們實際的 44 筆成交，每日淨值與官方淨值差 ≤ 起始資金 0.1%。

副基準（只描述）：150 檔市值加權（不設上限）、150 檔等權（每日收盤再平衡），都以收盤計、含現金股利、不扣成本。
"""
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
RAW = PACK / "repo_資料探勘/remediation_v1/data_live/raw"
SNAP = PACK / "extra/platform_fetch_20261117/platform_snapshot.json"
CODES_FILE = PACK / "repo_資料探勘/TZZ/隊友給的資料/tej_export/stock_codes_150.txt"
OUT = HERE / "outputs"
START, END = "2026-10-22", "2026-11-16"

sys.path.insert(0, str(ROOT / "competition"))
import src.live.feeds as F  # noqa: E402

F.RAW = str(RAW)  # 只讀存檔（offline=True）
import src.live.factors as FX  # noqa: E402
from src.engine.decide import EngineConfig, LedgerState, FrozenOrders  # noqa: E402
from src.engine.market import MarketData, limit_prices_from_ref  # noqa: E402
from src.engine.run import simulate  # noqa: E402
from src.engine.settle import settle  # noqa: E402


def build_market():
    codes = sorted(open(CODES_FILE, encoding="utf-8").read().split())
    assert len(codes) == 150
    all_days = sorted(os.path.basename(f)[:10] for f in glob.glob(str(RAW / "twse_quotes" / "*.raw")))
    live_days = [d for d in all_days if d > str(FX.TEJ_END.date()) and d <= END]
    days = [d for d in live_days if d >= START]
    data, exs = {}, []
    for d in live_days:
        df, ex, _, miss = FX.live_day(d, offline=True)
        assert not miss, (d, miss)
        data[d] = df.reindex(codes); exs.append(ex)
    ex = pd.concat(exs).drop_duplicates(["code", "ex_date"])
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    tej_listed = P["listed"].reindex(columns=codes).fillna(False).sum()
    tej_shares = P["shares_k"].reindex(columns=codes).ffill().iloc[-1] * 1000

    n, m = len(days), len(codes)
    A = lambda: np.full((n, m), np.nan)
    close, vwap, mcap, nref, nup, ndn = A(), A(), A(), A(), A(), A()
    halt = np.zeros((n, m), bool); elig = np.zeros((n, m), bool)
    ca_cash = np.zeros((n, m)); ca_ratio = np.ones((n, m))
    issued_prev = pd.Series(np.nan, index=codes)
    for i, d in enumerate(days):
        df = data[d]
        c = df.close; vol = df.volume
        issued = df.issued.fillna(issued_prev).fillna(tej_shares)   # 同比賽程式的補值順序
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
    md = MarketData(dates=pd.DatetimeIndex(pd.to_datetime(days)), codes=codes, close=close, vwap=vwap, halt=halt,
                    mcap=mcap, eligible=elig, next_ref=nref, next_up=nup, next_dn=ndn, ca_cash=ca_cash,
                    ca_ratio=ca_ratio, ca_unclassified=np.zeros((n, m), bool), in_official150=np.ones(m, bool))
    md.member = np.ones((n, m), bool)
    return md, ex


def replay_actual(md, snap, cfg):
    """閘門：用 settle 重播實際成交，對官方每日淨值"""
    trades = snap["trades"]["results"]
    series = {x["date"]: x["aum"] for x in snap["dashboard"]["aum_series"]}
    st = LedgerState(cash=snap["dashboard"]["baseline_capital"])
    rows = []
    for i1 in range(1, md.T):
        d = str(md.dates[i1].date())
        orders = [dict(ticker=t["code"], side=t["side"].upper(), shares=t["shares"]) for t in trades if t["trade_date"] == d]
        fo = FrozenOrders(str(md.dates[i1 - 1].date()), d, orders, {}, {})
        st, rec = settle(st, fo, md, i1, fill_policy="no_vwap_no_fill", dividend_mode="official",
                         universe_mask=md.member[i1], cap_2330=cfg.cap_2330, cap_other=cfg.cap_other,
                         buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost, n_min=cfg.n_min, n_max=cfg.n_max)
        rows.append(dict(date=d, nav_replay=rec["nav_plus_pot"], nav_official=series[d], valid=rec["valid"],
                         reasons=rec["reasons"], diff=rec["nav_plus_pot"] - series[d]))
    return pd.DataFrame(rows)


def passive(md, weight):
    """副基準：以前一日收盤權重持有一日，總報酬（含現金股利、配股）"""
    out = []
    for i in range(1, md.T):
        prev = md.close[i - 1]
        r = (md.close[i] * md.ca_ratio[i] + md.ca_cash[i]) / prev - 1
        w = weight(i - 1); ok = np.isfinite(r) & np.isfinite(w)
        w = np.where(ok, w, 0); w = w / w.sum()
        out.append(float(np.nansum(w * np.where(ok, r, 0))))
    return np.array(out)


def main():
    OUT.mkdir(exist_ok=True)
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    cap = snap["dashboard"]["baseline_capital"]; tol = cap * 0.001
    cfg_live = EngineConfig(lam=1.0, n=22, robust_sell_failures=1)   # 比賽 CFG（competition/src/live/daily.py）
    md, ex = build_market()

    gate = replay_actual(md, snap, cfg_live)
    gate.to_csv(OUT / "e0_gate_replay.csv", index=False, encoding="utf-8-sig")
    gmax = float(gate["diff"].abs().max())
    gate_ok = gmax <= tol and bool(gate["valid"].all())
    print(gate.to_string(index=False))
    print(f"閘門：最大差 {gmax:,.2f} 元（容許 {tol:,.0f}）、全部有效 {bool(gate['valid'].all())} → {'通過' if gate_ok else '不通過'}")
    if not gate_ok:
        (OUT / "e0_summary.json").write_text(json.dumps(dict(gate_pass=False, gate_max_abs_diff=gmax), indent=2), encoding="utf-8")
        sys.exit(1)

    cfg_e0 = EngineConfig(lam=0.0, n=22, robust_sell_failures=1)
    scores = np.where(md.eligible, 0.0, np.nan)
    res, fos, st = simulate(md, scores, START, END, cfg_e0, fill_policy="no_vwap_no_fill", dividend_mode="official",
                            start_cash=cap, keep_orders=True, keep_weights=True)

    official = pd.Series({pd.Timestamp(x["date"]): x["aum"] for x in snap["dashboard"]["aum_series"]})
    out = pd.DataFrame(index=res.index)
    out["nav_ours"] = official.reindex(res.index)
    out["ret_ours"] = out.nav_ours.pct_change().fillna(out.nav_ours.iloc[0] / cap - 1)
    out["nav_e0"] = res.nav_plus_pot; out["ret_e0"] = res.ret
    out["e0_valid"] = res.valid; out["e0_n"] = res.n; out["e0_turnover"] = res.turnover; out["e0_cost"] = res.cost
    out["e0_cash_ratio"] = res.cash_ratio; out["e0_w2330"] = res.w2330
    out["ret_capw150"] = passive(md, lambda i: np.where(md.eligible[i], md.mcap[i], np.nan))
    out["ret_ew150"] = passive(md, lambda i: np.where(md.eligible[i], 1.0, np.nan))
    out.index.name = "date"
    out.to_csv(OUT / "benchmarks_daily.csv", encoding="utf-8-sig")

    orders = [dict(trade_date=fo.trade_date, **o) for fo in fos for o in fo.orders]
    pd.DataFrame(orders).to_csv(OUT / "e0_orders.csv", index=False, encoding="utf-8-sig")
    w = pd.DataFrame(res["weights"].tolist(), index=res.index).fillna(0.0)
    w.to_csv(OUT / "e0_weights_daily.csv", encoding="utf-8-sig")

    cum = lambda r: float((1 + r).prod() - 1)
    summ = dict(gate_pass=True, gate_max_abs_diff=gmax, days=len(out),
                cum_ours=cum(out.ret_ours), cum_e0=cum(out.ret_e0), cum_capw150=cum(out.ret_capw150),
                cum_ew150=cum(out.ret_ew150), e0_all_valid=bool(out.e0_valid.all()),
                e0_trade_days=sorted({o["trade_date"] for o in orders}), e0_n_orders=len(orders),
                ex_events_150_in_period=ex[(ex.ex_date >= pd.Timestamp("2026-10-23")) & (ex.ex_date <= pd.Timestamp(END))
                                           & ex.code.isin(md.codes)][["code", "cash", "stock_ratio"]].assign(
                    ex_date=lambda x: x.index.astype(str)).to_dict("records"))
    (OUT / "e0_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in summ.items() if k != "ex_events_150_in_period"}, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
