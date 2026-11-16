"""F4 加上「注意／處置股不新建倉、不加碼」（F4_flag）vs F4，在 remediation_v1 的引擎裡 walk-forward（預登記_F4_風險旗標.md）。

    py -3.14 -X utf8 wf_flags.py --check-only      # 重現閘門：過濾關閉時 F4、E0 必須與 p5/seasons.csv 相同
    py -3.14 -X utf8 wf_flags.py                   # 預登記凍結後的完整執行

從 PowerShell 執行（remediation_v1 要經由下面的目錄連結路徑載入）。重用 archive/TZZ/圖譜特徵/wf_graph.py 的 F4、MAIN、
load_rv、pair、score、seasons、wide。模擬迴圈逐行照 remediation_v1/src/engine/run.py 的 simulate，只在 decide 之後
多一層 filter_orders；引擎本身不改。只寫 outputs/。
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "archive" / "TZZ" / "圖譜特徵"))
from wf_graph import F4, MAIN, load_rv, pair, score, seasons, wide  # noqa: E402

RV = Path(r"D:\esun-agent-fund\examination\remediation_v1")
EVENTS = Path(r"D:\esun-agent-fund\flags_history\events.csv")
PREREG = HERE / "預登記_F4_風險旗標.md"
OUT = HERE / "outputs"
VIEW = ("2024-12-31", "2026-10-14")
TOL = 1e-9
NOTICE_DAYS = 5                     # 注意公告: 決策日 d 的前 5 個交易日內 (d-4 ~ d)
LOT = 1000


def sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------ 純函式 (tests/test_wf_flags.py)
def build_block(events: pd.DataFrame, dates: pd.DatetimeIndex, codes: list) -> np.ndarray:
    """block[i, j] = True: 用第 i 個交易日 (決策日 d) 收盤後資料、為 d+1 下單時, 第 j 檔被標記。
    注意: 公告日 a (交易日索引) → i ∈ [a, a+4]。處置: 處置期間涵蓋 T=d+1 (i ∈ [s-1, e-1]) 或公告日 = d (i = a)。"""
    B = np.zeros((len(dates), len(codes)), bool)
    col = {c: k for k, c in enumerate(codes)}
    e = events[events["code"].astype(str).str.fullmatch(r"\d{4}") & events["code"].astype(str).isin(col)]
    pos = lambda d, side: int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(d)), side=side))
    for r in e.itertuples():
        j = col[str(r.code)]
        if not isinstance(r.announce_date, str) or not r.announce_date:
            continue
        a = pos(r.announce_date, "left")
        if a >= len(dates) or dates[a] != pd.Timestamp(r.announce_date):
            continue                                     # 公告日不是交易日 (理論上不會) → 不用
        if r.kind == "notice":
            B[a:a + NOTICE_DAYS, j] = True
        else:
            lo = a
            if isinstance(r.disp_start, str) and r.disp_start and isinstance(r.disp_end, str) and r.disp_end:
                s, t = pos(r.disp_start, "left"), pos(r.disp_end, "right") - 1     # 期間內第一個、最後一個交易日
                lo = min(a, s - 1)
                B[max(lo, 0):max(t, a + 1), j] = True     # i = s-1 … e-1 (T = s … e), 以及公告當天
            else:
                B[a, j] = True
    return B


def filter_orders(orders: list, held: dict, close: dict, cash: float, nav: float, flagged: set, cfg) -> tuple[list, list]:
    """刪掉被標記股票的買進 (BUY、ADD); 刪掉後預估持股 < n_min 或預估現金 ≥ 25% 時, 依目標權重由大到小補回。
    回傳 (保留的委託, 被刪掉的委託); 委託順序不變。"""
    cand = [o for o in orders if o["side"] == "BUY" and o["ticker"] in flagged]
    if not cand:
        return orders, []

    def ok(keep):
        after = dict(held)
        buy = sell = 0.0
        for o in keep:
            q = o["shares"] if o["side"] == "BUY" else -o["shares"]
            after[o["ticker"]] = after.get(o["ticker"], 0) + q
            if o["side"] == "BUY": buy += o["shares"] * close[o["ticker"]]
            else: sell += o["shares"] * close[o["ticker"]]
        n = sum(1 for q in after.values() if q > 0)
        est = cash + sell * (1 - cfg.sell_cost) - buy * (1 + cfg.buy_cost)
        return n >= cfg.n_min and est / nav < 0.25

    drop = {id(o) for o in cand}
    for o in sorted(cand, key=lambda o: -o["target_weight"]):
        if ok([x for x in orders if id(x) not in drop]):
            break
        drop.discard(id(o))                               # 補回目標權重最大的
    return [o for o in orders if id(o) not in drop], [o for o in orders if id(o) in drop]


# ------------------------------------------------------------------ 模擬 (engine/run.py simulate 的逐行副本 + 過濾)
def make_sim(rv):
    D = rv("engine.decide"); S = rv("engine.snapshot"); T = rv("engine.settle")
    decide, LedgerState, FrozenOrders, _freeze = D.decide, D.LedgerState, D.FrozenOrders, D._freeze
    build_asof_snapshot, settle = S.build_asof_snapshot, T.settle

    def simulate(md, scores, start, end, cfg, *, block=None, fill_policy="no_vwap_no_fill", dividend_mode="official",
                 start_cash=1_000_000_000.0, stop_on_dq=True, log=None):
        days = np.where((md.dates >= pd.Timestamp(start)) & (md.dates <= pd.Timestamp(end)))[0]
        st = LedgerState(cash=float(start_cash))
        rows = []
        for i in days[:-1]:
            i1 = i + 1
            snap = build_asof_snapshot(md, i, scores, trade_date=str(md.dates[i1].date()))
            fo = decide(snap, st, cfg)
            if block is not None and block[i].any():
                flagged = {md.codes[j] for j in np.where(block[i])[0]}
                close = {c: float(snap.close[k]) for k, c in enumerate(snap.codes) if np.isfinite(snap.close[k])}
                held = {c: q for c, q in st.shares.items() if q > 0}
                nav = st.nav_tradable or (st.cash + sum(q * close.get(c, 0.0) for c, q in held.items()))
                keep, dropped = filter_orders(fo.orders, held, close, st.cash, nav, flagged, cfg)
                if dropped:
                    if log is not None:
                        log += [dict(decision=str(md.dates[i].date()), ticker=o["ticker"], action=o["action"], shares=o["shares"],
                                     target_weight=o["target_weight"]) for o in dropped]
                    fo = _freeze(FrozenOrders(fo.asof, fo.trade_date, keep, {o["ticker"]: o["target_weight"] for o in keep}, fo.evidence))
            was_dq = st.disqualified
            st, rec = settle(st, fo, md, i1, fill_policy=fill_policy, dividend_mode=dividend_mode,
                             universe_mask=md.member[i1] if getattr(md, "member", None) is not None else None,
                             cap_2330=cfg.cap_2330, cap_other=cfg.cap_other, buy_cost=cfg.buy_cost, sell_cost=cfg.sell_cost,
                             n_min=cfg.n_min, n_max=cfg.n_max, diagnostic_after_dq=not stop_on_dq)
            rec.update(post_dq=was_dq)
            rows.append(rec)
            if st.disqualified and stop_on_dq and not was_dq:
                break
        out = pd.DataFrame(rows).set_index("date"); out.index = pd.to_datetime(out.index)
        return out, st
    return simulate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if not a.check_only:
        reg = OUT / "PREREG_SHA256.txt"
        assert reg.exists() and sha(PREREG) == reg.read_text().split()[0], "registration missing or changed"
    rv = load_rv(RV)
    md, _ = rv("engine.data").load_market("pit", "cash")
    EngineConfig = rv("engine.decide").EngineConfig
    simulate = make_sim(rv)
    dates, codes = md.dates, list(md.codes)
    elig = pd.DataFrame(md.eligible, index=dates, columns=codes)
    X = pd.concat(pd.read_parquet(f, columns=["date", "code"] + F4) for f in sorted(glob.glob(str(RV / "outputs/p3/handoff/predictors_*.parquet"))))
    fac = {n: wide(X, n, dates, codes) for n in F4}
    folds = pd.read_csv(RV / "outputs/p3/fold_manifest.csv", encoding="utf-8-sig", dtype={"fold": str})
    ftab = pd.read_csv(RV / "outputs/p3/fold_factor_table.csv", encoding="utf-8-sig", dtype={"fold": str}).set_index(["fold", "factor"])["IC5_train"]
    S = pd.DataFrame(np.nan, index=dates, columns=codes)
    for f in folds.itertuples():
        test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
        S.loc[test] = score(fac, elig, {n: abs(float(ftab.loc[(f.fold, n)])) for n in F4}).loc[test]
    S = S.to_numpy()
    zero = np.where(md.eligible, 0.0, np.nan)

    def run(win, scores, lam, block=None, extra=0.0, log=None):
        c = EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425 + extra, sell_cost=0.004425 + extra)
        rows = []
        for s0, s1 in win:
            n0 = len(log) if log is not None else 0
            o, st = simulate(md, scores, s0, s1, c, block=block, log=log)
            rows.append(dict(decision=str(s0.date()), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()), dq=bool(st.disqualified),
                             turnover=o.turnover.sum(), cost=o.cost.sum(), mean_n=o.n.mean(), blocked=(len(log) - n0) if log is not None else 0))
        return pd.DataFrame(rows)

    ref = pd.read_csv(RV / "outputs/p5/seasons.csv", encoding="utf-8-sig")
    wins = {"main_2020_2024": seasons(dates, *MAIN), "viewed_2025_2026": seasons(dates, *VIEW)}
    res, gate = {}, []
    for wn, win in wins.items():
        res[(wn, "F4")] = run(win, S, 1.0)
        res[(wn, "E0")] = run(win, zero, 0.0)
        for k in ("F4", "E0"):
            r = ref[(ref["window"] == wn) & (ref["strategy"] == k)][["decision", "ret"]].astype({"decision": str})
            m = res[(wn, k)].merge(r, on="decision", suffixes=("", "_ref"))
            gate.append(dict(window=wn, strategy=k, seasons=len(res[(wn, k)]), matched=len(m), max_abs_diff=float((m["ret"] - m["ret_ref"]).abs().max())))
    gate = pd.DataFrame(gate)
    gate.to_csv(OUT / "gate_replication.csv", index=False, encoding="utf-8-sig")
    print(gate.to_string(index=False))
    ok = ((gate["seasons"] == gate["matched"]) & (gate["max_abs_diff"] < TOL)).all()
    print("gate", "PASS" if ok else "FAIL")
    if a.check_only or not ok:
        return

    ev = pd.read_csv(EVENTS, encoding="utf-8-sig", dtype=str)
    B = build_block(ev, dates, codes)
    log = []
    for wn, win in wins.items():
        res[(wn, "F4_flag")] = run(win, S, 1.0, block=B, log=log if wn == "main_2020_2024" else None)
    res[("main_cost+0.3%", "F4")] = run(wins["main_2020_2024"], S, 1.0, extra=0.003)
    res[("main_cost+0.3%", "F4_flag")] = run(wins["main_2020_2024"], S, 1.0, block=B, extra=0.003)
    rows = pd.concat([v.assign(window=w, strategy=s) for (w, s), v in res.items()], ignore_index=True)
    rows.to_csv(OUT / "seasons.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(log).to_csv(OUT / "blocked_orders_main.csv", index=False, encoding="utf-8-sig")

    stats = {}
    for wn in ("main_2020_2024", "viewed_2025_2026"):
        piv = rows[rows["window"] == wn].pivot(index="decision", columns="strategy", values="ret")
        stats[wn] = dict(pair=pair(piv, "F4_flag", "F4"), F4_vs_E0=pair(piv, "F4", "E0"), flag_vs_E0=pair(piv, "F4_flag", "E0"))
    pc = rows[rows["window"] == "main_cost+0.3%"].pivot(index="decision", columns="strategy", values="ret")
    cost_mean = float((pc["F4_flag"] - pc["F4"]).mean())
    g = rows[(rows["window"] == "main_2020_2024") & (rows["strategy"] == "F4_flag")]
    m = stats["main_2020_2024"]["pair"]
    cond = {"1_mean_diff>=0": m["mean"] >= 0, "2_no_warnings_no_dq": int(g["warns"].max()) == 0 and int(g["dq"].sum()) == 0,
            "3_worst_diff>=-1pp": m["worst"] >= -0.01, "4_cost+0.3%_mean_diff>=0": cost_mean >= 0}
    summary = dict(conditions=cond, adopt=all(cond.values()), stats=stats, cost_plus_0p3_mean_diff=cost_mean,
                   blocked_main=dict(orders=len(log), seasons_affected=int((g["blocked"] > 0).sum()),
                                     flagged_cells_share=float(B.mean())),
                   turnover_cost=rows.groupby(["window", "strategy"])[["ret", "turnover", "cost", "warns", "mean_n", "blocked"]].mean().round(6).reset_index().to_dict("records"),
                   inputs={"registration": sha(PREREG), "wf_flags.py": sha(__file__), "events.csv": sha(EVENTS)})
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
