"""05 步驟 3：分析（標準 5-1、5-2、5-3，個案）。
  python step3_analyze.py dev    # 開發集：5-1、5-2 描述（大盤用 150 檔市值加權代理）；5-3 只跑「全部維持＝實際」的自我檢查與兩條參考線
  python step3_analyze.py test   # 測試集：11/19 03:00 停跑後才執行
輸出：05_market_events/outputs/<set>_*.csv、<set>_summary.json
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DER = ROOT / "data/derived/progress_report_2/05"
P01 = HERE.parent / "01_performance/outputs"
OUT = HERE / "outputs"
FLAT = 0.005
FEE, TAX = 0.001425, 0.003
CASH = {"維持": None, "12%": 0.12, "24%": 0.24}
BIG = 0.03
CASES = {"選舉": ("2026-11-02", "2026-11-06"), "黃仁勳": ("2026-11-09", "2026-11-16")}


def load_s5():
    spec = importlib.util.spec_from_file_location("s5", HERE.parent / "04_event_expectation/step5_analyze.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def market(st):
    """大盤日報酬序列。dev：150 檔市值加權代理；test：01 的 E0（缺的日子用代理補，只會用在前一日基準）"""
    _, M, e0, _, _ = load_s5().panel()
    M.index = M.index.strftime("%Y-%m-%d")
    if st == "dev":
        return M, M
    e0.index = e0.index.strftime("%Y-%m-%d")
    return e0.dropna(), M


def fwd(S, T, h):
    """T−1 收盤到 T+h−1 收盤的報酬；資料不足回 NaN"""
    idx = list(S.index)
    if T not in idx:
        return np.nan
    i = idx.index(T)
    if i + h > len(idx):
        return np.nan
    return float(np.prod(1 + S.iloc[i:i + h].to_numpy()) - 1)


def lab(x):
    if pd.isna(x):
        return None
    return "up" if x > FLAT else "down" if x < -FLAT else "flat"


def calls(st):
    rows = []
    X = pd.read_parquet(DER / "inputs.parquet").set_index("T")
    for f in sorted((DER / "calls" / f"{st}_v1").glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        T = j["T"]
        if j.get("invalid"):
            rows.append(dict(T=T, invalid=True)); continue
        o = j["output"]
        titles = {}
        for ln in X.loc[T, "input"].split("\n"):
            m = re.match(r"\[(\d+)\] (D[+-]\d+ \d\d:\d\d) ([^｜]*)", ln)
            if m:
                titles[int(m.group(1))] = f"{m.group(2)} {m.group(3)}"
        rows.append(dict(T=T, invalid=False, d1=o["direction_1d"], c1=o["confidence_1d"], d3=o["direction_3d"], c3=o["confidence_3d"],
                         cash=o["cash"], cat=o["driver_category"], drivers="；".join(titles.get(k, f"#{k}?") for k in o["drivers"]),
                         reason=o["reason"], n_news=int(X.loc[T, "n_news"])))
    return pd.DataFrame(rows).set_index("T")


def hitrate(pred, act):
    """AI 說漲／說跌才計入；命中＝方向相同（實際持平算沒中）"""
    m = pred.isin(["up", "down"]) & act.notna()
    n = int(m.sum())
    return dict(n=n, hit=int((pred[m] == act[m]).sum()), rate=round(float((pred[m] == act[m]).mean()), 3) if n else None,
                n_flat_pred=int((pred == "flat").sum()))


def s51(C, S, Sfill):
    v = C[~C.invalid].copy()
    out = {}
    for h, col in [(1, "d1"), (3, "d3")]:
        v[f"r{h}"] = [fwd(S, T, h) for T in v.index]
        v[f"a{h}"] = v[f"r{h}"].map(lab)
        act = v[f"a{h}"]
        prev = pd.Series([lab(Sfill.get(Sfill.index[Sfill.index.get_loc(T) - 1])) if T in Sfill.index else None for T in v.index], index=v.index)
        out[f"{h}d"] = dict(ai=hitrate(v[col], act), always_up=hitrate(pd.Series("up", index=v.index), act),
                            always_down=hitrate(pd.Series("down", index=v.index), act),
                            prev_day=hitrate(prev.fillna("flat"), act),
                            confusion=pd.crosstab(v[col], act.fillna("NA")).to_dict())
    out["cash_counts"] = v.cash.value_counts().to_dict()
    out["category_counts"] = v.cat.value_counts().to_dict()
    out["n_invalid"] = int(C.invalid.sum())
    return v, out


def s52(v):
    return v[v.r1.abs() >= BIG][["r1", "d1", "c1", "d3", "c3", "cash", "cat", "drivers", "reason"]]


def simulate(advice):
    """5-3 近似淨值。advice：Series(T → 現金比例或 None＝維持)，T 的建議套用在 T 收盤→T+1 收盤。
    回傳每日 DataFrame（日期＝報酬那天）。"""
    nav = pd.read_csv(P01 / "daily_nav_check.csv", index_col=0)
    bm = pd.read_csv(P01 / "benchmarks_daily.csv", index_col=0)
    c_act = (nav.cash_rebuilt / nav.nav_rebuilt)
    days = list(nav.index)
    r_ours = bm["ret_ours"].reindex(days)
    rows, prev_c = [], None
    for i in range(1, len(days)):
        T, t1 = days[i - 1], days[i]
        rs = r_ours[t1] / (1 - c_act[T])  # 股票部位報酬（含當日實際交易的影響，近似）
        a = advice.get(T)
        c = c_act[T] if a is None or pd.isna(a) else a
        base = c_act[T] if prev_c is None else prev_c  # 前一天模擬的現金（第一天從實際出發）
        d = c - base
        cost = abs(d) * FEE + max(d, 0) * TAX
        r = (1 - c) * rs - cost
        rows.append(dict(date=t1, advice_from=T, cash_sim=c, cash_act=c_act[T], r_stock=rs, cost=cost, ret_sim=r, ret_ours=r_ours[t1]))
        prev_c = c if not (a is None or pd.isna(a)) else None  # 回到維持＝跟實際組合一樣
    D = pd.DataFrame(rows).set_index("date")
    D["nav_sim"] = (1 + D.ret_sim).cumprod()
    return D


def s53(C, S):
    nav = pd.read_csv(P01 / "daily_nav_check.csv", index_col=0)
    days = list(nav.index)
    keep = pd.Series({T: None for T in days})
    D0 = simulate(keep)
    assert np.allclose(D0.ret_sim, D0.ret_ours), "全部維持應等於實際組合"
    always = simulate(pd.Series({T: 0.24 for T in days}))
    nxt = {days[i]: S.get(days[i + 1]) for i in range(len(days) - 1)}
    perfect = simulate(pd.Series({T: (0.24 if (nxt.get(T) is not None and nxt[T] < 0) else None) for T in days}))
    res = {"actual": D0, "always24": always, "perfect": perfect}
    if C is not None:
        adv = {T: (None if C.loc[T, "invalid"] else CASH[C.loc[T, "cash"]]) for T in C.index}
        res["ai"] = simulate(pd.Series({T: adv.get(T) for T in days}))
        # 第二輪審查（GPT）：同平均現金基準——每天都持有「AI 版平均現金比例」，分出「少曝險」與「擇時」
        avg_c = float(res["ai"].cash_sim.mean())
        res["same_avg_cash"] = simulate(pd.Series({T: avg_c for T in days}))
    summ = {k: dict(cum=round(float(v.nav_sim.iloc[-1] - 1), 5), cost=round(float(v.cost.sum()), 5),
                    days_raised=int((v.cash_sim > v.cash_act + 1e-9).sum())) for k, v in res.items()}
    if "ai" in res:  # 5-f：每天「AI 版 − 實際」的報酬差，正負各列前 3 天
        dd = (res["ai"].ret_sim - res["ai"].ret_ours).round(5)
        summ["5f_daily_contrib"] = dict(top_pos=dd.nlargest(3).to_dict(), top_neg=dd.nsmallest(3).to_dict(), total=round(float(dd.sum()), 5))
    return res, summ


def cases(C, S):
    out = []
    for name, (a, b) in CASES.items():
        sub = C[(C.index >= a) & (C.index <= b)].copy()
        sub["r1"] = [S.get(T) for T in sub.index]
        sub.insert(0, "case", name)
        out.append(sub)
    return pd.concat(out)


# ---------------- 第三次修訂（README 第 10 點）
US = re.compile(r"美股|美國股市|華爾街|道瓊|那指|那斯達克|費半|標普|ADR")
# 字表 11/18 在開發集輸入標題上檢查覆蓋率後凍結（補「摔、跌至、暴跌、漲至、暴漲、連 N 跌／黑／漲／紅」；不看答案）
UPW = ["收紅", "收漲", "上漲", "大漲", "暴漲", "漲逾", "漲至", "收高", "走高", "走揚", "創高", "勁揚", "飆"]
DNW = ["收黑", "收跌", "下跌", "大跌", "暴跌", "跌逾", "跌至", "重挫", "收低", "走低", "崩", "摔"]
UPR, DNR = re.compile(r"連\d+[漲紅]"), re.compile(r"連\d+[跌黑]")
SEED, B = 20261117, 2000


def load_s1():
    spec = importlib.util.spec_from_file_location("s1", HERE / "step1_inputs.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def day_lists(Ts):
    """依 step1_inputs 同一套規則重建每天的新聞清單（含 newsId），並用 sha 核對與 inputs.parquet 一致"""
    import hashlib
    from datetime import datetime, timedelta
    S1 = load_s1(); N = S1.news()
    X = pd.read_parquet(DER / "inputs.parquet").set_index("T")
    out = {}
    for T in Ts:
        cut = datetime.fromisoformat(T + "T08:30:00+08:00")
        x = N[(N.t > cut - timedelta(days=3)) & (N.t <= cut)].reset_index(drop=True)
        lines = [f"[{i}] D{(r.t.date() - cut.date()).days:+d} {r.t:%H:%M} {r.title}｜{r.summary}" for i, r in enumerate(x.itertuples(), 1)]
        assert hashlib.sha256("\n".join(lines).encode()).hexdigest() == X.loc[T, "sha"], f"{T} 重建輸入與 inputs.parquet 不一致"
        x.index = range(1, len(x) + 1)
        out[T] = x
    return out


def us_score(title):
    if not US.search(title):
        return None
    u = any(w in title for w in UPW) or bool(UPR.search(title))
    d = any(w in title for w in DNW) or bool(DNR.search(title))
    return 0 if u == d else (1 if u else -1)


def us_rule(x, T):
    """T 日 04:00（T ≥ 11/02 起 05:00）～08:30 的美股標題加總；回傳 up/down/None 與明細"""
    from datetime import datetime
    start = datetime.fromisoformat(T + ("T05:00:00+08:00" if T >= "2026-11-02" else "T04:00:00+08:00"))
    w = x[x.t >= start]
    sc = [(r.title, us_score(r.title)) for r in w.itertuples() if us_score(r.title) is not None]
    tot = sum(v for _, v in sc)
    return ("up" if tot > 0 else "down" if tot < 0 else None), sc


def flat_oc():
    """持平門檻（開盤到收盤）＝0.5% × sd(開盤到收盤)/sd(收盤到收盤)，9/1 前最後 120 個交易日、150 檔代理"""
    s5 = load_s5()
    R, M, _, codes, (o_tej, _) = s5.panel()
    _, _, MOC, _ = s5.market_oc(R, codes, o_tej)
    idx = M.index[M.index < pd.Timestamp("2026-09-01")][-120:]
    thr = FLAT * float(MOC.loc[idx].std() / M.loc[idx].std())
    M.index = M.index.strftime("%Y-%m-%d"); MOC.index = MOC.index.strftime("%Y-%m-%d")
    return M, MOC, thr


def lab_t(x, thr):
    if pd.isna(x):
        return None
    return "up" if x > thr else "down" if x < -thr else "flat"


def s5a(C, Ts, lists):
    """5-a：收盤到收盤（150 檔代理）vs 開盤到收盤；AI、美股標題規則、永遠猜漲／跌；共同判斷日比較＋措辭"""
    M, MOC, thr = flat_oc()
    v = C[~C.invalid].copy()
    rule, detail = {}, {}
    for T in Ts:
        rule[T], detail[T] = us_rule(lists[T], T)
    v["rule"] = pd.Series(rule).reindex(v.index)
    v["a_cc"] = [lab(M.get(T)) for T in v.index]
    v["a_oc"] = [lab_t(MOC.get(T), thr) for T in v.index]
    out = dict(flat_threshold_oc=thr, n_rule_days=int(v.rule.notna().sum()))
    for k in ("a_cc", "a_oc"):
        act = v[k]
        out[k] = dict(ai=hitrate(v.d1, act), rule=hitrate(v.rule.fillna("flat"), act),
                      always_up=hitrate(pd.Series("up", index=v.index), act), always_down=hitrate(pd.Series("down", index=v.index), act))
    both = v[v.d1.isin(["up", "down"]) & v.rule.isin(["up", "down"])]
    out["both_days"] = len(both)
    out["agree_ai_rule"] = float((both.d1 == both.rule).mean()) if len(both) else None
    cmp = {k: dict(ai=hitrate(both.d1, both[k]), rule=hitrate(both.rule, both[k])) for k in ("a_cc", "a_oc")}
    out["both_compare"] = cmp
    w = "樣本太少，無法比較"
    if len(both) >= 5:
        ai_cc, ru_cc = cmp["a_cc"]["ai"]["rate"], cmp["a_cc"]["rule"]["rate"]
        ai_oc, ru_oc = cmp["a_oc"]["ai"]["rate"], cmp["a_oc"]["rule"]["rate"]
        if (ai_cc is not None and ru_cc is not None and ai_cc <= ru_cc) or (ai_oc is not None and ai_oc <= 0.5):
            w = "沒有證據顯示 AI 在 08:30 之後有可交易的預測力，1 日判斷可能主要反映已公開的隔夜行情"
        elif None not in (ai_cc, ru_cc, ai_oc, ru_oc) and ai_cc > ru_cc and ai_oc > ru_oc and ai_cc > 0.5 and ai_oc > 0.5:
            w = "樣本太少，無法區分 AI 是否有超出隔夜行情的判斷"
    out["wording"] = w
    return v, out, detail


def edited_titles():
    """5-c：比賽存檔（鉅亨）newsId → 存檔標題"""
    import glob as G
    D = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117/repo_資料探勘/remediation_v1/data_live/events/docs"
    arch = {}
    for f in G.glob(str(D / "*.json")):
        j = json.load(open(f, encoding="utf-8"))
        if j.get("publisher") == "鉅亨網":
            m = re.search(r"/id/(\d+)", j.get("canonical_url", ""))
            if m:
                arch[m.group(1)] = j["title"].strip()
    return arch


def s5c(C, lists, v):
    """5-c：每天輸入中改過標題（存檔 vs 列表）的則數；剔除 AI 主導事件含改過標題的日子、剔除任何改過標題的日子"""
    arch = edited_titles()
    rows = {}
    for T, x in lists.items():
        ed = {i for i, r in x.iterrows() if r.newsId in arch and arch[r.newsId] != r.title}
        drv = set()
        f = DER / "calls" / f"{CUR}_v1" / f"{T}.json"
        if f.exists():
            drv = set((json.loads(f.read_text(encoding="utf-8")).get("output") or {}).get("drivers") or [])
        rows[T] = dict(n_matched=int(x.newsId.isin(list(arch)).sum()), n_edited=len(ed), driver_edited=bool(ed & drv))
    E = pd.DataFrame(rows).T
    out = dict(per_day=E.to_dict("index"))
    for name, keep in (("excl_driver_edited", ~E.driver_edited.astype(bool)), ("excl_any_edited", E.n_edited.astype(int) == 0)):
        days = [T for T in v.index if bool(keep.get(T, True))]
        out[name] = dict(n_days=len(days), **{f"{h}d": hitrate(v.loc[days, c], v.loc[days, f"a{h}"]) for h, c in ((1, "d1"), (3, "d3"))})
    return out


def s5d(dev_only=False):
    """5-d：開發＋測試合併（大盤全部用 150 檔代理）；1 日、開盤到收盤做跨日打亂 p 與 Fisher；3 日只描述"""
    from scipy.stats import fisher_exact
    M, MOC, thr = flat_oc()
    C = calls("dev") if dev_only else pd.concat([calls("dev"), calls("test")])  # dev_only：03:00 前除錯用
    v = C[~C.invalid].copy()
    rng = np.random.default_rng(SEED)
    out = dict(n_days=len(C), n_valid=len(v), days=sorted(v.index.tolist()), flat_threshold_oc=thr)
    for k, act in (("1d_cc", pd.Series({T: lab(M.get(T)) for T in v.index})),
                   ("1d_oc", pd.Series({T: lab_t(MOC.get(T), thr) for T in v.index})),
                   ("3d_cc", pd.Series({T: lab(fwd(M, T, 3)) for T in v.index}))):
        pred = v.d1 if k.startswith("1d") else v.d3
        r = dict(ai=hitrate(pred, act))
        m = pred.isin(["up", "down"]) & act.notna()
        maj = act[act.isin(["up", "down"])].value_counts()  # 全部日子的多數方向
        r["always_majority"] = hitrate(pd.Series(maj.idxmax() if len(maj) else "up", index=v.index), act)
        if k.startswith("1d") and m.sum():
            pr, ac = pred[m].to_numpy(), act[m].to_numpy()
            obs = (pr == ac).mean()
            kk = sum((rng.permutation(pr) == ac).mean() >= obs for _ in range(B))
            r["perm_p"] = (kk + 1) / (B + 1)
            nf = ac != "flat"
            tab = pd.crosstab(pd.Categorical(pr[nf], ["up", "down"]), pd.Categorical(ac[nf], ["up", "down"]), dropna=False)
            r["fisher_table_rows_pred_cols_actual"] = tab.values.tolist()
            r["fisher_p_onesided"] = float(fisher_exact(tab.values, alternative="greater").pvalue) if tab.values.sum() else None
            r["verdict"] = "只描述（說漲＋說跌 < 30）" if m.sum() < 30 else ("跨日打亂 p < 0.05" if r["perm_p"] < 0.05 else "沒有證據顯示有預測力")
        if k.startswith("3d"):
            r["note"] = "3 日視窗重疊，只描述"
        out[k] = r
    return out


CUR = None


def main():
    global CUR
    st = sys.argv[1]
    assert st in ("dev", "test", "merged", "merged_devonly", "keywords")
    OUT.mkdir(exist_ok=True)
    if st.startswith("merged"):  # 5-d（merged 讀測試集，只在 03:00 後跑）
        r = s5d(dev_only=(st == "merged_devonly"))
        (OUT / f"{st}_summary.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str)); return
    if st == "keywords":  # 只看開發集輸入標題、不看答案：列出窗口內含美股字的標題與判定，檢查字表覆蓋率
        X = pd.read_parquet(DER / "inputs.parquet"); Ts = X[X.set == "dev"]["T"].tolist()
        L = day_lists(Ts)
        for T in Ts:
            for t, sc in us_rule(L[T], T)[1]:
                print(T, sc, t)
        return
    CUR = st
    S, Sfill = market(st)
    C = calls(st)
    v, summ = s51(C, S, Sfill)
    v.to_csv(OUT / f"{st}_daily.csv", encoding="utf-8-sig")
    s52(v).to_csv(OUT / f"{st}_bigdays.csv", encoding="utf-8-sig")
    summ["n_days"] = len(C)
    summ["n_bigdays"] = int((v.r1.abs() >= BIG).sum())
    lists = day_lists(list(C.index))
    va, summ["5a_overnight"], det = s5a(C, list(C.index), lists)
    va[["d1", "rule", "a_cc", "a_oc"]].to_csv(OUT / f"{st}_5a_daily.csv", encoding="utf-8-sig")
    summ["5c_edited_titles"] = s5c(C, lists, v)
    res, summ["5-3"] = s53(C if st == "test" else None, S if st == "test" else market("test")[0])
    for k, D in res.items():
        D.to_csv(OUT / f"{st}_nav_{k}.csv", encoding="utf-8-sig")
    if st == "test":
        cases(C, S).to_csv(OUT / f"{st}_cases.csv", encoding="utf-8-sig")
    (OUT / f"{st}_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
