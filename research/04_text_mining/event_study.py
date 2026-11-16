#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字探勘「事件研究」：扣安慰劑 · τ · 階層式收縮 → G[type]。

G[type] 的意思：該類事件分數 e 每 +1，T 日均價買進、持有 τ 個交易日後，
相對等權大盤的超額報酬（log）。之後每日因子 = Σ G[type] × e × 遞減權重。

步驟
1. 超額報酬 AR(T, τ) = 個股 [log 均價(T+τ) − log 均價(T)] − 同期全體股票平均。
   T 是新聞的可交易日（extract_numbers.py 已依 08:30 截止對齊），價格用成交均價，對應競賽成交規則。
2. 原始斜率 g_raw = Σ e·AR / Σ e²（通過原點的迴歸）。
3. 安慰劑：每個事件保留同一檔股票、同一個 e，把日期換成隨機的「非事件日」，重算斜率 B 次。
   g = g_raw − 安慰劑平均；se = 安慰劑標準差（自然包含同日股票相關、產業輪動等雜訊）。
4. 階層式收縮（經驗貝氏）：類型間真實變異 A = max(0, Var(g) − mean(se²))，
   G = μ + A/(A+se²)·(g − μ)。μ 預設 0：雜訊大或樣本少的類型會被壓向「沒效果」。
5. 只在 --train-end 之前估計；之後的事件只報告樣本外斜率，不參與估計。

輸出：data/processed/event_study_table.csv（全部 τ）、data/processed/G_by_type.csv（只有 TAU_MAIN）
執行：python event_study.py --prices data/raw/prices.csv --score-col e_rule --train-end 2025-12-31
"""
import argparse
import hashlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import text_config as C


def load_prices(path):
    p = pd.read_csv(path, dtype={"stock_id": str})
    if "vwap" not in p.columns:
        if {"Trading_money", "Trading_Volume"} <= set(p.columns):
            p["vwap"] = p["Trading_money"] / p["Trading_Volume"].replace(0, np.nan)
        elif "close" in p.columns:
            print("警告：價格檔沒有成交金額/量，改用收盤價近似成交均價")
            p["vwap"] = p["close"]
        else:
            raise SystemExit("價格檔需要 vwap，或 Trading_money+Trading_Volume，或 close 欄位")
    p["date"] = pd.to_datetime(p["date"]).dt.normalize()
    px = p.pivot_table(index="date", columns="stock_id", values="vwap", aggfunc="last").sort_index()
    return np.log(px.where(px > 0))


def abnormal_returns(logp, tau):
    fwd = logp.shift(-tau) - logp
    return fwd.sub(fwd.mean(axis=1), axis=0)          # 減等權大盤


def slope(e, ar):
    m = np.isfinite(ar) & np.isfinite(e)
    if m.sum() == 0:
        return np.nan, 0
    e, ar = e[m], ar[m]
    den = (e * e).sum()
    return (float((e * ar).sum() / den) if den > 0 else np.nan), int(m.sum())


def shrink(tab):
    """在同一個 τ 的各類型之間做經驗貝氏收縮。"""
    ok = tab["n"] >= C.MIN_EVENTS_PER_TYPE
    tab["G"] = 0.0
    tab["shrink_weight"] = 0.0
    if ok.sum() == 0:
        return tab
    g, se2 = tab.loc[ok, "g"], tab.loc[ok, "se"] ** 2
    if C.SHRINK_TO == "pooled" and ok.sum() >= 3:
        A = max(0.0, float(g.var(ddof=1) - se2.mean()))
        w = 1 / (se2 + A)
        mu = float((w * g).sum() / w.sum())
    else:
        # 中心為 0：真實 G ~ N(0, A)，所以 E[g²] = A + se²（類型只有 1 個也能估）
        A = max(0.0, float((g ** 2 - se2).mean()))
        mu = 0.0
    B = A / (A + se2) if A > 0 else se2 * 0
    tab.loc[ok, "shrink_weight"] = B.round(4)
    tab.loc[ok, "G"] = mu + B * (g - mu)
    tab["between_type_var"] = A
    tab["shrink_center"] = mu
    return tab


def main():
    ap = argparse.ArgumentParser(description="事件研究：安慰劑、τ、階層收縮 → G[type]")
    ap.add_argument("--events", default="data/processed/event_scores.csv")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--score-col", default="e_rule", choices=["e_rule", "e_llm", "e_surprise", "e_one"],
                    help="e_surprise 只有月營收事件有（fetch_month_revenue.py）；e_one = 1（MOPS 事件，只看發生與否）")
    ap.add_argument("--source", default="all", choices=["all", "news", "month_revenue"],
                    help="只用 event_source 為此值的事件（舊檔沒有 event_source 欄時視為 news）")
    ap.add_argument("--train-end", default="2025-12-31", help="估計期最後一天；之後只當樣本外")
    ap.add_argument("--out-dir", default="data/processed")
    ap.add_argument("--note", default="", help="寫進 trials_log 的備註")
    ap.add_argument("--placebo-draws", type=int, default=C.PLACEBO_DRAWS,
                    help=f"安慰劑抽樣次數（預設 {C.PLACEBO_DRAWS}）。p 的解析度約 1/次數；提高次數 = 同一檢定更精確，不是新 trial")
    args = ap.parse_args()

    logp = load_prices(args.prices)
    dates, stocks = logp.index, list(logp.columns)
    col_of = {s: i for i, s in enumerate(stocks)}
    ev = pd.read_csv(args.events, dtype={"stock_id": str}, encoding="utf-8-sig")
    if args.score_col not in ev:
        raise SystemExit(f"事件檔沒有 {args.score_col} 欄（e_surprise 要用 fetch_month_revenue.py 的合併檔）")
    if args.source != "all":
        src = ev["event_source"].fillna("news") if "event_source" in ev else pd.Series("news", index=ev.index)
        ev = ev[src == args.source]
    ev = ev[ev[args.score_col].notna() & ev["stock_id"].isin(col_of)].copy()
    ev["t"] = dates.searchsorted(pd.to_datetime(ev["tradable_date"]))
    ev = ev[(ev["t"] < len(dates))]
    ev = ev[dates[ev["t"]] == pd.to_datetime(ev["tradable_date"]).values].copy()
    ev["c"] = ev["stock_id"].map(col_of)
    train_end_t = dates.searchsorted(pd.Timestamp(args.train_end), side="right") - 1
    if ev.empty:
        raise SystemExit("沒有可用事件（檢查 score-col 是否有值、股票代號是否在價格檔）")

    # 安慰劑可抽的日期：同股票、離該股任何事件 > PLACEBO_EXCLUDE_DAYS 個交易日
    rng = np.random.default_rng(C.RANDOM_SEED)
    k = C.PLACEBO_EXCLUDE_DAYS
    allowed = {}
    for c in ev["c"].unique():
        bad = np.zeros(len(dates), bool)
        for t in ev.loc[ev["c"] == c, "t"]:
            bad[max(0, t - k): t + k + 1] = True
        allowed[c] = np.flatnonzero(~bad)

    rows = []
    for tau in C.TAUS:
        ar = abnormal_returns(logp, tau).to_numpy()
        last_ok = len(dates) - 1 - tau
        for etype, g in ev.groupby("event_type"):
            tr = g[g["t"] + tau <= train_end_t]                  # 持有期結束仍在估計期內（embargo）
            te = g[(g["t"] > train_end_t) & (g["t"] <= last_ok)]
            e = tr[args.score_col].to_numpy(float)
            raw, n = slope(e, ar[tr["t"], tr["c"]])
            pl = []
            if n:
                cs = tr["c"].to_numpy()
                pools = [allowed[c][allowed[c] + tau <= train_end_t] for c in cs]
                lens = np.array([len(a) for a in pools])
                good = lens > 0
                flat = np.concatenate([a for a in pools if len(a)]) if good.any() else np.array([], int)
                starts = np.concatenate([[0], np.cumsum(lens[good])[:-1]])
                for _ in range(args.placebo_draws):
                    fake_t = flat[starts + rng.integers(0, lens[good])]
                    pl.append(slope(e[good], ar[fake_t, cs[good]])[0])
            pl = np.array([x for x in pl if np.isfinite(x)])
            pm, ps = (float(pl.mean()), float(pl.std(ddof=1))) if len(pl) > 2 else (0.0, np.nan)
            gval = raw - pm if np.isfinite(raw) else np.nan
            p = float(np.mean(np.abs(pl - pm) >= abs(gval))) if len(pl) > 2 and np.isfinite(gval) else np.nan
            # 保守 p：(超過次數 + 1) / (抽樣次數 + 1)，永遠 > 0；B 次抽樣最小只到 1/(B+1)
            p_cons = float((np.sum(np.abs(pl - pm) >= abs(gval)) + 1) / (len(pl) + 1)) \
                if len(pl) > 2 and np.isfinite(gval) else np.nan
            out_slope, out_n = slope(te[args.score_col].to_numpy(float), ar[te["t"], te["c"]])
            rows.append({"tau": tau, "event_type": etype, "n": n, "g_raw": raw, "placebo_mean": pm,
                         "g": gval, "se": ps, "t_stat": gval / ps if ps and np.isfinite(ps) else np.nan,
                         "placebo_p": p, "placebo_p_conservative": p_cons, "placebo_draws": len(pl),
                         "holdout_n": out_n, "holdout_slope": out_slope})
    tab = pd.DataFrame(rows)
    tab = pd.concat([shrink(t.copy()) for _, t in tab.groupby("tau")], ignore_index=True)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tab.round(6).to_csv(out / "event_study_table.csv", index=False, encoding="utf-8-sig")
    main_tab = tab[tab["tau"] == C.TAU_MAIN][["event_type", "n", "g", "se", "placebo_p", "placebo_p_conservative",
                                              "placebo_draws", "shrink_weight", "G",
                                              "holdout_n", "holdout_slope"]]
    main_tab.assign(tau=C.TAU_MAIN, score_col=args.score_col, train_end=args.train_end, source=args.source).round(6) \
        .to_csv(out / "G_by_type.csv", index=False, encoding="utf-8-sig")

    cfg = open(C.__file__, "rb").read()
    log = out / "trials_log.csv"
    pd.DataFrame([{"run_at": datetime.now().isoformat(timespec="seconds"), "score_col": args.score_col,
                   "train_end": args.train_end, "tau_main": C.TAU_MAIN, "n_events": len(ev),
                   "config_sha1": hashlib.sha1(cfg).hexdigest()[:10], "note": (args.note + (f" [source={args.source}]" if args.source != "all" else "")
                            + (f" [placebo_draws={args.placebo_draws}]" if args.placebo_draws != C.PLACEBO_DRAWS else "")).strip()}]) \
        .to_csv(log, mode="a", header=not log.exists(), index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 160)
    print(f"事件 {len(ev)}（分數欄位 {args.score_col}，來源 {args.source}，估計期至 {args.train_end}）")
    print(f"\n=== 主要結果 τ = {C.TAU_MAIN}（G 為每單位 e 的 {C.TAU_MAIN} 日超額 log 報酬）===")
    show = main_tab.copy()
    for c in ("g", "se", "G", "holdout_slope"):
        show[c] = (show[c] * 100).map(lambda v: f"{v:+.2f}%" if np.isfinite(v) else "—")
    print(show.to_string(index=False))
    print("\n其他 τ 只是診斷，不可回頭改 TAU_MAIN（會增加 N_trials）。完整表：", out / "event_study_table.csv")
    print("嘗試紀錄：", log, "（目前共", len(pd.read_csv(log)), "次）")


if __name__ == "__main__":
    main()
