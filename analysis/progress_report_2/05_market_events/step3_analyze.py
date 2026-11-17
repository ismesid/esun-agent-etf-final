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
    summ = {k: dict(cum=round(float(v.nav_sim.iloc[-1] - 1), 5), cost=round(float(v.cost.sum()), 5),
                    days_raised=int((v.cash_sim > v.cash_act + 1e-9).sum())) for k, v in res.items()}
    return res, summ


def cases(C, S):
    out = []
    for name, (a, b) in CASES.items():
        sub = C[(C.index >= a) & (C.index <= b)].copy()
        sub["r1"] = [S.get(T) for T in sub.index]
        sub.insert(0, "case", name)
        out.append(sub)
    return pd.concat(out)


def main():
    st = sys.argv[1]
    assert st in ("dev", "test")
    OUT.mkdir(exist_ok=True)
    S, Sfill = market(st)
    C = calls(st)
    v, summ = s51(C, S, Sfill)
    v.to_csv(OUT / f"{st}_daily.csv", encoding="utf-8-sig")
    s52(v).to_csv(OUT / f"{st}_bigdays.csv", encoding="utf-8-sig")
    summ["n_days"] = len(C)
    summ["n_bigdays"] = int((v.r1.abs() >= BIG).sum())
    res, summ["5-3"] = s53(C if st == "test" else None, S if st == "test" else market("test")[0])
    for k, D in res.items():
        D.to_csv(OUT / f"{st}_nav_{k}.csv", encoding="utf-8-sig")
    if st == "test":
        cases(C, S).to_csv(OUT / f"{st}_cases.csv", encoding="utf-8-sig")
    (OUT / f"{st}_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
