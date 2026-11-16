"""
Phase 2 真實資料驗證 (引擎, 不是策略選擇)。分數用舊 S_cv 只當「輸入樣本」(RM-36: 不是乾淨 OOS)。
 R1 30 個真實決策日: 擾動 d+1 之後所有價格/停牌/參考價/公司行動/分數 → 委託 sha256 相同
 R2 開發期 2018-08-01..2024-12-31 情境表: N∈{20,22} × fill∈{full, no_vwap_no_fill} × robust k∈{0,1,-1}
    長期比較用 dividend=research_total_return (官方模式的現金股利期末才加回、不再投入, 多年回放會系統性落後總報酬基準;
    官方模式只用於 24 日賽季)。另列同引擎 λ=0 可交易基準。
    另: N=22 full k=0 的 dividend=research_total_return、ca_unclassified=stock 敏感度
    指標: 年化 (official: nav_plus_pot)、對受限市值加權 (理想化, 不扣成本) 超額、警告、無效日、DQ 日、預算縮放天數、
          fill_assumed、unfilled、stale、最低現金、N 低於 20 的風險日 (若新買全失敗)
 R3 與第二輪 exante_sim 同設定 (N=20, full, k=0, research_total_return) 的差異 (預期不同: 官方公式/參考價界限/事件帳)
輸出: outputs/p2/engine_scenarios.csv, outputs/p2/R1_perturbation.csv, outputs/p2/order_hashes_N22.csv
"""
import os, sys, copy, time, json, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import load_market, capw_benchmark, V3R
from src.engine.snapshot import build_asof_snapshot
from src.engine.decide import decide, LedgerState, EngineConfig
from src.engine.run import simulate
OUT = os.path.join(RV, "outputs", "p2"); os.makedirs(OUT, exist_ok=True)
DEV = ("2018-08-01", "2024-12-31")
md, P = load_market("pit", "cash")
R = pd.read_pickle(os.path.join(V3R, "funnel_result.pkl"))
S = pd.DataFrame(R["S_cv"], index=P["close"].index, columns=P["close"].columns).to_numpy() if not isinstance(R["S_cv"], pd.DataFrame) else R["S_cv"].reindex(index=md.dates, columns=md.codes).to_numpy()
ann = lambda r: (1 + r).prod() ** (252 / len(r)) - 1

# ---------------- R1
rng = np.random.default_rng(11); rows = []
dev_idx = np.where((md.dates >= DEV[0]) & (md.dates <= DEV[1]))[0]
_, _, st0 = simulate(md, S, "2018-08-01", "2019-06-30", EngineConfig(n=22))
for i in sorted(rng.choice(dev_idx[:-30], 30, replace=False)):
    a = decide(build_asof_snapshot(md, i, S, "x"), st0, EngineConfig(n=22))
    m2 = copy.deepcopy(md)
    for f in ("close", "vwap", "mcap", "next_ref", "next_up", "next_dn"):
        x = getattr(m2, f); x[i + 1:] = x[i + 1:] * rng.uniform(0.5, 1.5, x[i + 1:].shape)
    h = rng.random(m2.halt[i + 1:].shape) < 0.3; m2.halt[i + 1:] = h; m2.close[i + 1:][h] = np.nan; m2.vwap[i + 1:][h] = np.nan
    m2.eligible[i + 1:] = rng.random(m2.eligible[i + 1:].shape) < 0.5; m2.ca_cash[i + 1:] = rng.uniform(0, 5, m2.ca_cash[i + 1:].shape)
    m2.__post_init__(); S2 = S.copy(); S2[i + 1:] = rng.normal(size=S2[i + 1:].shape)
    b = decide(build_asof_snapshot(m2, i, S2, "x"), st0, EngineConfig(n=22))
    rows.append(dict(date=str(md.dates[i].date()), n_orders=len(a.orders), sha_a=a.sha256, sha_b=b.sha256, same=a.sha256 == b.sha256))
R1 = pd.DataFrame(rows); R1.to_csv(os.path.join(OUT, "R1_perturbation.csv"), index=False)
print(f"R1: {int(R1.same.sum())}/{len(R1)} identical order hashes (st0 = real state after 2019-06-30, {len(st0.shares)} holdings)", flush=True)

# ---------------- R2
BM = capw_benchmark(md, *DEV)
def summarize(lbl, out, **kw):
    x = out.join(BM, how="inner"); valid_part = x[~x.post_dq.astype(bool)]
    return dict(scenario=lbl, **kw, days=len(out), ann=ann(valid_part.ret), ex_capw=ann(valid_part.ret) - ann(valid_part.capw),
                warns=int(out.warns.max()), invalid_days=int((~out.valid.astype(bool)).sum()), dq_date=out.index[out.disqualified.values.argmax()].date() if out.disqualified.any() else "",
                reasons=";".join(sorted(set(";".join(out.reasons[out.reasons != ""]).split(";")) - {""})),
                budget_scaled_days=int((out.budget_scale < 1).sum()), fill_assumed=int(out.fill_assumed.sum()), unfilled=int(out.unfilled.sum()),
                stale=int(out.stale_valuations.sum()), min_cash=out.cash_ratio.min(), mean_cash=out.cash_ratio.mean(), min_n=int(out.n.min()),
                days_n_risk_if_new_buys_fail=int((out.n_if_new_buys_fail < 20).sum()), turnover=out.turnover.sum() * 252 / len(out),
                cost=out.cost.sum() * 252 / len(out), pot_dividend_final=out.nav_plus_pot.iloc[-1] - out.nav.iloc[-1],
                odd_lot_max=int(out.odd_lot_positions.max()))
res = []; t0 = time.time()
for n in (22, 20):
    for fp in ("official_full_fill", "no_vwap_no_fill"):
        for k in (0, 1, -1):
            out, fos, _ = simulate(md, S, *DEV, EngineConfig(n=n, robust_sell_failures=k), fill_policy=fp, stop_on_dq=False,
                                   dividend_mode="research_total_return", keep_orders=(n == 22 and fp == "official_full_fill" and k == 0))
            res.append(summarize(f"N{n}_{fp}_k{k}", out, N=n, fill=fp, k=k, dividend="research_total_return", ca="cash"))
            print(res[-1]["scenario"], round(res[-1]["ex_capw"], 4), "warns", res[-1]["warns"], "inv", res[-1]["invalid_days"], res[-1]["reasons"], f"{time.time() - t0:.0f}s", flush=True)
            if fos:
                pd.DataFrame([dict(asof=f.asof, trade_date=f.trade_date, n_orders=len(f.orders), sha256=f.sha256) for f in fos]).to_csv(os.path.join(OUT, "order_hashes_N22.csv"), index=False)
                out.to_csv(os.path.join(OUT, "daily_N22_full_k0.csv"))
for lbl, kw, simkw in [("N22_full_k0_official_dividend", dict(dividend="official", ca="cash"), dict(dividend_mode="official")),
                       ("N22_full_k0_ca_stock", dict(dividend="research_total_return", ca="stock"), dict(dividend_mode="research_total_return")),
                       ("N22_lambda0_tradable_base", dict(dividend="research_total_return", ca="cash"), dict(dividend_mode="research_total_return"))]:
    m_ = load_market("pit", "stock")[0] if kw["ca"] == "stock" else md
    out, _, _ = simulate(m_, S, *DEV, EngineConfig(n=22, lam=0.0 if "lambda0" in lbl else 1.0), stop_on_dq=False, **simkw)
    res.append(summarize(lbl, out, N=22, fill="official_full_fill", k=0, **kw)); print(lbl, round(res[-1]["ex_capw"], 4), flush=True)
D = pd.DataFrame(res); D.to_csv(os.path.join(OUT, "engine_scenarios.csv"), index=False, encoding="utf-8-sig")
print(D[["scenario", "ann", "ex_capw", "warns", "invalid_days", "dq_date", "budget_scaled_days", "unfilled", "min_n", "days_n_risk_if_new_buys_fail", "turnover"]].to_string())
