"""02 步驟 3：事後對不對（標準 2-2）＋探索性的論點卡事後檢查＋01 推論 2 的四檔查核。

A／B 提案數為 0 → 標準 2-2 無樣本。這裡補充（不下結論）：送件研究裡的論點卡（NO_CHANGE／HOLD），
之後 1、5 個交易日的市場模型異常報酬。定義見 README「步驟 3」。
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P01 = HERE.parent / "01_performance"
sys.path.insert(0, str(P01))
import e0_rebuild as E  # noqa: E402

_spec = importlib.util.spec_from_file_location("step3_01", P01 / "step3.py")
S01 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(S01)

OUT = HERE / "outputs"
RV = E.PACK / "repo_資料探勘/remediation_v1"
HORIZONS = (1, 5)
EST_N = 120
WATCH = ["2360", "3037", "2383", "2303"]  # 01 推論 2


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def market_model(codes):
    """TEJ 到 10/14 的最後 120 個交易日：個股 ret_adj 對 150 檔市值加權（前一日市值）做 OLS。"""
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    r = P["ret_adj"][codes]
    w = P["mcap_m"][codes].shift(1)
    mkt = (r * w).sum(axis=1) / w.where(r.notna()).sum(axis=1)
    r, mkt = r.iloc[-EST_N:], mkt.iloc[-EST_N:]
    ab = {}
    for c in codes:
        y = r[c]; ok = y.notna() & mkt.notna()
        if ok.sum() < 60:
            continue
        b, a = np.polyfit(mkt[ok], y[ok], 1)
        ab[c] = (a, b)
    return ab, (str(r.index[0].date()), str(r.index[-1].date()))


def main():
    daily = pd.read_csv(OUT / "step12_daily.csv")
    eff = daily[daily.effective & ~daily.gap_day]
    md, _ = E.build_market()
    days = [str(d.date()) for d in md.dates]
    codes = list(md.codes)
    ab, est_win = market_model(codes)
    bm = pd.read_csv(P01 / "outputs/benchmarks_daily.csv", index_col=0)
    bm.index = bm.index.astype(str)

    def cum(series, i0, i1):
        return float(np.prod([1 + series[days[i]] for i in range(i0 + 1, i1 + 1)]) - 1)

    cards, watch = [], []
    for row in eff.itertuples():
        rdir = RV / "data_live/events/research" / row.trade_date / row.research_dir
        prop, pack = jload(rdir / "proposal.json"), jload(rdir / "pack.json")
        comp = {c["code"]: c for c in pack["companies"]}
        seen = set()
        for c in prop["cards"]:
            t = c["ticker"]
            if t in seen:
                continue
            seen.add(t)
            info = comp.get(t, {})
            rec = dict(trade_date=row.trade_date, ticker=t, action=c["proposed_action"], event_type=c.get("event_type"),
                       evidence_strength=c.get("evidence_strength"), in_candidates=t in comp,
                       held=bool(info.get("held_shares")), f4_pending_buy=info.get("f4_pending_buy"),
                       in_150=t in codes)
            i0 = days.index(row.trade_date) - 1
            for h in HORIZONS:
                i1 = i0 + h
                if i1 >= len(days) or t not in codes or t not in ab:
                    rec[f"ar_{h}d"] = rec[f"ar_{h}d_capw"] = rec[f"ret_{h}d"] = np.nan
                    continue
                j = codes.index(t)
                R = float(S01.period_returns(md, i0, i1)[j])
                a, b = ab[t]
                rec[f"ret_{h}d"] = R
                rec[f"ar_{h}d"] = R - (h * a + b * cum(bm.ret_e0, i0, i1))
                rec[f"ar_{h}d_capw"] = R - (h * a + b * cum(bm.ret_capw150, i0, i1))
            cards.append(rec)
        for t in WATCH:
            info = comp.get(t)
            card = next((c for c in prop["cards"] if c["ticker"] == t), None)
            watch.append(dict(trade_date=row.trade_date, ticker=t, in_candidates=info is not None,
                              held=bool(info and info.get("held_shares")),
                              coverage=info and info.get("coverage"),
                              n_docs=len(info["documents"]) if info else 0,
                              n_docs_in_window=sum(1 for d in info["documents"] if d.get("in_window")) if info else 0,
                              card_action=card and card["proposed_action"],
                              card_event=card and card.get("event_type")))
    cd = pd.DataFrame(cards)
    cd.to_csv(OUT / "step3_cards_ar.csv", index=False, encoding="utf-8-sig")
    wd = pd.DataFrame(watch)
    wd.to_csv(OUT / "step3_watch_stocks.csv", index=False, encoding="utf-8-sig")

    def desc(x):
        x = x.dropna()
        return dict(n=int(len(x)), mean=float(x.mean()) if len(x) else None, median=float(x.median()) if len(x) else None,
                    share_negative=float((x < 0).mean()) if len(x) else None)

    summ = dict(
        criterion_2_2="無樣本：A／B 提案 0 個（少於 30，只描述）",
        counterfactual_all_ai_accepted_nav_diff=0.0,
        estimation_window=est_win, n_card_stock_days=int(len(cd)),
        actions=cd.action.value_counts().to_dict(),
        by_action={a: {f"ar_{h}d": desc(g[f"ar_{h}d"]) for h in HORIZONS} for a, g in cd.groupby("action")},
        all_cards={f"ar_{h}d": desc(cd[f"ar_{h}d"]) for h in HORIZONS},
        all_cards_capw_sensitivity={f"ar_{h}d": desc(cd[f"ar_{h}d_capw"]) for h in HORIZONS},
        worst5_ar_5d=cd.nsmallest(5, "ar_5d")[["trade_date", "ticker", "action", "event_type", "ar_5d"]].to_dict("records"),
        watch=dict(
            days_in_candidates=wd.groupby("ticker").in_candidates.sum().astype(int).to_dict(),
            days_with_window_docs=wd.groupby("ticker").apply(lambda g: int((g.n_docs_in_window > 0).sum())).to_dict(),
            cards=wd.dropna(subset=["card_action"])[["trade_date", "ticker", "card_action", "card_event"]].to_dict("records")),
    )
    json.dump(summ, open(OUT / "step3_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(cd.to_string())
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
