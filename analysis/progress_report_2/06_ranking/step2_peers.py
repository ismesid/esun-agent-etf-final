"""06 第五節：前 50 名同儕描述（只做不受截斷影響的部分；定義見 README 第五節，計畫 commit 39839a0）。
  python step2_peers.py
輸出：outputs/peers_pairs.csv、peers_daily.csv、peers_summary.json
"""
import glob
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OFF = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/esun-agent-fund/official"
OUT = HERE / "outputs"
MAIN_START = "2026-10-29"          # 主分析：10/29 起（10/28 名次在 659 隊裡排、前一天名次被重排）
LAST7 = "2026-11-06"


def load():
    days = {}
    for f in sorted(glob.glob(str(OFF / "2026-*.json"))):
        j = json.load(open(f, encoding="utf-8"))
        r = j.get("ranking") or {}
        if not r.get("results"):
            continue
        d = r["meta"]["date"]
        days[d] = dict(total=r["count"], groups=r["meta"].get("groups", {}), res=r["results"], kpi=j["dashboard"]["kpi"])
    return days


def main():
    days = load()
    dates = sorted(days)
    S, P, D = {}, [], []
    for i in range(1, len(dates)):
        d0, d1 = dates[i - 1], dates[i]
        A, B = days[d0]["res"], days[d1]["res"]
        t50a, t50b = {x["team"] for x in A}, {x["team"] for x in B}
        t10a = {x["team"] for x in A if x["rank"] <= 10}
        t10b = {x["team"] for x in B if x["rank"] <= 10}
        new = [x for x in B if x["team"] not in t50a]
        pct = [x["prev_rank"] / days[d0]["total"] for x in new if x.get("prev_rank")]
        check = sum(1 for x in B if x.get("prev_rank") is not None and x["prev_rank"] <= 50)
        P.append(dict(d0=d0, d1=d1, main=d0 >= MAIN_START, stay50=len(t50a & t50b) / 50, stay10=len(t10a & t10b) / 10,
                      n_new=len(new), check_prev_le50=check, new_prev_pct_median=pd.Series(pct).median() if pct else None))
    for d in dates:
        x = days[d]
        g = x["groups"]
        res = pd.DataFrame(x["res"])
        soc50 = (res.group == "society").mean()
        soc10 = (res[res["rank"] <= 10].group == "society").mean()
        soc_all = g.get("society", 0) / x["total"] if g else None
        stu1 = res[res.group == "student"]["rank"].min() if (res.group == "student").any() else None
        k = x["kpi"]
        D.append(dict(date=d, total=x["total"], student=g.get("student"), society=g.get("society"),
                      soc_share_top50=soc50, soc_share_top10=soc10, soc_share_all=soc_all,
                      ratio_top50=soc50 / soc_all if soc_all else None, ratio_top10=soc10 / soc_all if soc_all else None,
                      student_no1_overall_rank=stu1, our_group_rank=k.get("group_rank"), our_group_total=k.get("group_total"),
                      our_group_pct=k.get("group_rank") / k.get("group_total") if k.get("group_total") else None))
    P, D = pd.DataFrame(P), pd.DataFrame(D)
    P.to_csv(OUT / "peers_pairs.csv", index=False, encoding="utf-8-sig")
    D.to_csv(OUT / "peers_daily.csv", index=False, encoding="utf-8-sig")

    M = P[P.main]
    S["n_pairs_main"] = int(len(M))
    S["stay50"] = dict(mean=round(M.stay50.mean(), 3), min=round(M.stay50.min(), 3), max=round(M.stay50.max(), 3))
    S["stay10"] = dict(mean=round(M.stay10.mean(), 3), min=round(M.stay10.min(), 3), max=round(M.stay10.max(), 3))
    S["sensitivity_pairs_with_1028"] = P[~P.main][["d0", "d1", "stay50", "stay10", "n_new"]].round(3).to_dict("records")
    S["new_prev_pct_median_of_daily_medians"] = round(float(M.new_prev_pct_median.median()), 3)
    S["new_prev_pct_daily"] = M.set_index("d1").new_prev_pct_median.round(3).to_dict()
    S["entry_rule"] = ("常有隊伍一天之內從前四分之一以外衝進前 50" if S["new_prev_pct_median_of_daily_medians"] > 0.25
                       else "新進前 50 的隊大多原本就在前四分之一附近")
    S["n_new_per_day"] = dict(mean=round(M.n_new.mean(), 1), min=int(M.n_new.min()), max=int(M.n_new.max()))
    # 全程在榜
    main_dates = [d for d in dates if d >= MAIN_START]
    last7 = [d for d in dates if d >= LAST7]

    def always(ds, top):
        sets = [{x["team"] for x in days[d]["res"] if x["rank"] <= top} for d in ds]
        keep = set.intersection(*sets)
        grp = {x["team"]: x["group"] for x in days[ds[-1]]["res"]}
        return sorted(((t, grp[t]) for t in keep), key=lambda z: z[0])
    for name, ds in (("1029_1116", main_dates), ("last7_1106_1116", last7)):
        for top in (50, 10):
            a = always(ds, top)
            S[f"always_top{top}_{name}"] = dict(n=len(a), teams=a)
    # 不重複隊伍的組別比例
    seen = {}
    for d in main_dates:
        for x in days[d]["res"]:
            seen[x["team"]] = x["group"]
    u = pd.Series(seen)
    last = days[dates[-1]]
    S["unique_top50_1029_1116"] = dict(n=int(len(u)), society_share=round(float((u == "society").mean()), 3),
                                       society_share_all_1116=round(last["groups"]["society"] / last["total"], 3))
    Dm = D[D.date >= MAIN_START]
    S["soc_ratio_top50"] = dict(mean=round(Dm.ratio_top50.mean(), 2), min=round(Dm.ratio_top50.min(), 2), max=round(Dm.ratio_top50.max(), 2))
    S["soc_ratio_top10"] = dict(mean=round(Dm.ratio_top10.mean(), 2), min=round(Dm.ratio_top10.min(), 2), max=round(Dm.ratio_top10.max(), 2))
    D2 = D[D.date != "2026-10-28"].set_index("date")
    S["team_count"] = D2[["total", "student", "society"]].to_dict("index")
    S["team_drop_total_1027_1116"] = {k: int(D2.iloc[0][k] - D2.iloc[-1][k]) if pd.notna(D2.iloc[0][k]) else None for k in ("total", "student", "society")}
    S["student_no1_overall_rank"] = D.set_index("date").student_no1_overall_rank.to_dict()
    S["our_group_pct"] = D.set_index("date").our_group_pct.round(3).to_dict()
    json.dump(S, open(OUT / "peers_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(S, ensure_ascii=False, indent=1, default=str))
    print(P.round(3).to_string())


if __name__ == "__main__":
    main()
