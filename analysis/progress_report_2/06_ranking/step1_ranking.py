"""06 排名與同儕：只用平台每日快照（前 50 名＋我們自己的名次），不呼叫 AI。
  python step1_ranking.py
輸出：06_ranking/outputs/daily.csv、top50_long.csv、team_beta.csv、summary.json
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
OFF = PACK / "esun-agent-fund/official"
P01 = HERE.parent / "01_performance/outputs"
OUT = HERE / "outputs"


def load():
    daily, long = [], []
    for f in sorted(glob.glob(str(OFF / "2026-*.json"))):
        j = json.load(open(f, encoding="utf-8"))
        rk, k = j.get("ranking") or {}, j["dashboard"]["kpi"]
        d = (rk.get("meta") or {}).get("date") or j["dashboard"]["as_of"]["date"]
        res = rk.get("results") or []
        if not res:
            continue
        cum = [r["cum_return"] for r in res]
        daily.append(dict(date=d, total=rk["count"], our_rank=k["rank"], our_group_rank=k["group_rank"], group_total=k["group_total"],
                          our_cum=k["cum_return"], our_day=k["day_return"], top1_cum=cum[0], top10_cum=cum[9], top50_cum=cum[49],
                          top50_day_median=float(np.median([r["day_return"] for r in res])), n_listed=len(res)))
        for r in res:
            long.append(dict(date=d, team=r["team"], group=r["group"], rank=r["rank"], cum=r["cum_return"], day=r["day_return"]))
    D = pd.DataFrame(daily).drop_duplicates("date").set_index("date")
    L = pd.DataFrame(long).drop_duplicates(["date", "team"])
    return D, L


def interp_rank(x, top_cums, our_rank, our_cum):
    """估計某累積報酬 x（%）在當天的名次：在前 50 名內 → 精確；介於第 50 名與我們之間 → 線性內插（假設）；比我們差 → 不估"""
    if x >= top_cums[-1]:
        return int((np.array(top_cums) > x).sum() + 1), "精確（前 50 名內）"
    if x >= our_cum:
        r50 = len(top_cums)
        return int(round(r50 + (top_cums[-1] - x) / (top_cums[-1] - our_cum) * (our_rank - r50))), "內插（第 50 名與我們之間）"
    return None, "比我們差，無法估"


def main():
    OUT.mkdir(exist_ok=True)
    D, L = load()
    bm = pd.read_csv(P01 / "benchmarks_daily.csv", index_col=0)
    D["e0_cum"] = (bm.nav_e0.reindex(D.index) / 1e9 - 1) * 100
    D["e0_day"] = bm.ret_e0.reindex(D.index) * 100
    D["capw150_day"] = bm.ret_capw150.reindex(D.index) * 100
    D["our_pct"] = D.our_rank / D.total
    D.to_csv(OUT / "daily.csv", encoding="utf-8-sig")
    L.to_csv(OUT / "top50_long.csv", index=False, encoding="utf-8-sig")
    last = D.index[-1]
    top = L[L.date == last].sort_values("rank").cum.tolist()
    s = dict(last_date=last, total=int(D.total.iloc[-1]))
    # 反事實名次（最後一天）：數字來源見 README
    cf = {"實際": D.our_cum.iloc[-1], "E0（同規則、照模型權重）": D.e0_cum.iloc[-1]}
    cf_src = json.load(open(HERE.parent / "05_market_events/outputs/dev_summary.json", encoding="utf-8"))["5-3"]
    cf["永遠 24% 現金（05 近似）"] = cf_src["always24"]["cum"] * 100
    cf["完美預知現金（05 近似）"] = cf_src["perfect"]["cum"] * 100
    s["counterfactual_rank"] = {k: dict(cum=round(v, 2), **dict(zip(("rank", "how"), interp_rank(v, top, D.our_rank.iloc[-1], D.our_cum.iloc[-1]))))
                                for k, v in cf.items()}
    # 進前 50／前 10／第 1 名要多幾個百分點
    s["gap_pp"] = dict(to_top50=round(D.top50_cum.iloc[-1] - D.our_cum.iloc[-1], 2), to_top10=round(D.top10_cum.iloc[-1] - D.our_cum.iloc[-1], 2),
                       to_top1=round(D.top1_cum.iloc[-1] - D.our_cum.iloc[-1], 2))
    # 前 50 名的單日報酬對 E0：每天中位數、全部筆的池化迴歸（有選擇偏誤：只看到當天在前 50 的隊）
    x = L.merge(D[["e0_day"]], left_on="date", right_index=True).dropna(subset=["e0_day"])
    b, a = np.polyfit(x.e0_day, x.day, 1)
    s["top50_pooled_beta_vs_e0"] = dict(beta=round(b, 3), alpha_pp_per_day=round(a, 3), n=len(x))
    our = D.dropna(subset=["e0_day"])
    bo, ao = np.polyfit(our.e0_day, our.our_day, 1)
    s["our_beta_vs_e0_platform"] = dict(beta=round(bo, 3), alpha_pp_per_day=round(ao, 3), n=len(our))
    # 每隊（出現 ≥ 8 天）的 β
    rows = []
    for t, g in x.groupby("team"):
        if len(g) >= 8:
            bt, at = np.polyfit(g.e0_day, g.day, 1)
            rows.append(dict(team=t, group=g.group.iloc[0], n_days=len(g), beta=bt, alpha=at, last_rank=g.sort_values("date")["rank"].iloc[-1]))
    TB = pd.DataFrame(rows).sort_values("last_rank")
    TB.to_csv(OUT / "team_beta.csv", index=False, encoding="utf-8-sig")
    s["team_beta"] = dict(n_teams=len(TB), beta_median=round(float(TB.beta.median()), 3) if len(TB) else None,
                          beta_q25_q75=[round(float(TB.beta.quantile(q)), 3) for q in (.25, .75)] if len(TB) else None)
    # 前 50 名的穩定度：最後一天的前 50 名，第 1、5、10 天時有幾隊已在前 50
    fin = set(L[L.date == last].team)
    s["top50_persistence"] = {d: len(fin & set(L[L.date == d].team)) for d in D.index[[0, 4, 9, len(D) - 2]]}
    # 大跌日：E0 單日 ≤ −3% 的日子，前 50 名中位數 vs 我們 vs E0
    big = D[D.e0_day <= -3][["e0_day", "our_day", "top50_day_median", "our_rank"]]
    s["big_down_days"] = big.round(2).to_dict("index")
    # 第二輪審查（REVIEW_2026-11-18b）：百分位、隊數變動、α＝0 所需 β、漲跌日分開
    s["team_count"] = D.total.to_dict()
    s["our_percentile"] = D.our_pct.round(3).to_dict()
    e_last = D.e0_cum.iloc[-1]
    s["beta_needed_alpha0"] = dict(top50=round(D.top50_cum.iloc[-1] / e_last, 3), top10=round(D.top10_cum.iloc[-1] / e_last, 3),
                                   note="α＝0、報酬≈β×E0 累積（近似，忽略複利與每日再平衡）時，進前 50／前 10 所需的 β 上限")
    up, dn = D[D.e0_day > 0], D[D.e0_day < 0]
    s["capture"] = {k: dict(n_days=len(x), e0=round(x.e0_day.sum(), 2), ours=round(x.our_day.sum(), 2), top50_median=round(x.top50_day_median.sum(), 2),
                            ours_ratio=round(x.our_day.sum() / x.e0_day.sum(), 3), top50_ratio=round(x.top50_day_median.sum() / x.e0_day.sum(), 3))
                    for k, x in (("up_days", up), ("down_days", dn))}
    s["daily_table"] = D[["our_rank", "our_cum", "e0_cum", "top1_cum", "top50_cum", "top50_day_median", "our_day", "e0_day"]].round(2).to_dict("index")
    json.dump(s, open(OUT / "summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in s.items() if k != "daily_table"}, ensure_ascii=False, indent=1, default=str))
    print(D[["our_rank", "our_cum", "e0_cum", "top1_cum", "top10_cum", "top50_cum", "top50_day_median", "our_day", "e0_day"]].round(2).to_string())


if __name__ == "__main__":
    main()
