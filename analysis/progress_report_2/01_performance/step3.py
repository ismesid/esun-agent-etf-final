"""01 比賽表現 — 步驟 3：用比賽期當測試集（標準 1-3、1-4）。

1-3 實際 β：比賽期 15 個日報酬，我們對 E0 做 OLS（含截距），報 β 與 90% 信賴區間（t 分配，自由度 n−2）。
    1.14 落在區間外 → 「曝險假設不成立」，以實際 β 重做步驟 2 的拆解當敏感度分析（主結果仍用 1.14）。
1-4 四因子比賽期 Rank IC：因子值 ＝ 比賽前最後一次決策（交易日 10/27、資料截至 10/22）用的值，
    以比賽程式 competition/src/live/daily.build_inputs 離線重算（讀 PACK 存的官方原始檔與 TEJ 匯出檔）；
    閘門：重算值須與該次送件 D-Plan（run 2d03d204e5c4）記錄的 22 檔因子值與分數相符，不符就停。
    報酬 ＝ 10/22 收盤到 11/16 收盤的含息報酬（同 e0_rebuild 的 passive 算法）；樣本 ＝ 10/22 可選池。
    回測沒有存每期 IC，只有各年度平均 IC5（competition/outputs/p5/factor_report.csv）→ 只報方向，年度 IC5 附作參考。
    補充（只描述）：前 5 個報酬日的 IC，與回測 IC5 的期間長度相同。
需先跑 e0_rebuild.py、step2_vs_e0.py。
"""
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "outputs"
PACK = ROOT / "data/competition_live/esun-agent-fund_since20261015_20261117"
TEJ_EXPORT = PACK / "repo_資料探勘/TZZ/隊友給的資料/tej_export"
DPLAN = ROOT / "competition/runs/2026-10-27/2d03d204e5c4/D-Plan_TEAM_11586_2026-10-27.json"
FACTOR_REPORT = ROOT / "competition/outputs/p5/factor_report.csv"
BETA_FIXED = 1.14
ASOF, TRADE_DATE = "2026-10-22", "2026-10-27"

sys.path.insert(0, str(HERE))
import e0_rebuild as E  # noqa: E402  (同時設定 F.RAW 指向 PACK 存檔)
import src.live.factors as FX  # noqa: E402
import src.live.daily as D  # noqa: E402


# ---------------------------------------------------------------- 1-3
def beta_ci(y, x, level=0.90):
    X = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    n = len(y); s2 = resid @ resid / (n - 2)
    se = np.sqrt(s2 * np.linalg.inv(X.T @ X)[1, 1])
    t = stats.t.ppf(0.5 + level / 2, n - 2)
    r2 = 1 - resid @ resid / ((y - y.mean()) @ (y - y.mean()))
    return dict(n=n, alpha_daily=float(coef[0]), beta=float(coef[1]), se=float(se),
                ci90=[float(coef[1] - t * se), float(coef[1] + t * se)], r2=float(r2))


def criterion_1_3():
    b = pd.read_csv(OUT / "benchmarks_daily.csv", parse_dates=["date"], index_col="date")
    s2 = json.loads((OUT / "step2_summary.json").read_text(encoding="utf-8"))
    r = beta_ci(b.ret_ours.to_numpy(), b.ret_e0.to_numpy())
    lo, hi = r["ci90"]
    holds = lo <= BETA_FIXED <= hi
    out = dict(regression=r, beta_fixed=BETA_FIXED, fixed_in_ci=holds,
               verdict="1.14 在 90% 區間內：曝險假設未被否定" if holds
               else "1.14 在 90% 區間外：曝險假設不成立（主結果仍用 1.14，下列為敏感度分析）")
    if not holds:
        d = s2["decomposition"]; R = s2["cum_return"]; ex = s2["excess_vs_e0"]
        expo = (r["beta"] - 1) * R["e0"]
        out["sensitivity_actual_beta"] = dict(beta=r["beta"], cost=d["cost"], exposure=expo,
                                              selection_residual=ex - d["cost"] - expo, excess=ex)
    return out


# ---------------------------------------------------------------- 1-4
def load_tej_revenue_yoy_pack():
    """同 FX.load_tej_revenue_yoy，只把來源資料夾改成 PACK 裡的 tej_export。"""
    import openpyxl
    dfs = []
    for f in sorted(glob.glob(str(TEJ_EXPORT / "revenue_*.xlsx")) + glob.glob(str(TEJ_EXPORT / "x_revenue_*.xlsx"))):
        it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
        hdr = next(it); dfs.append(pd.DataFrame(list(it), columns=hdr))
    d = pd.concat(dfs, ignore_index=True)
    out = pd.DataFrame({"code": d["代號"].astype(str).str.strip(), "ym": pd.to_datetime(d["年月"].astype(str) + "/01"),
                        "rel": pd.to_datetime(d["營收發布日"].replace("", np.nan), errors="coerce"),
                        "yoy": pd.to_numeric(d["單月營收成長率％"].replace("", np.nan), errors="coerce")})
    return out.drop_duplicates(["code", "ym"]).dropna(subset=["rel"])


def rebuild_factors(codes):
    P = pd.read_pickle(ROOT / "data/tej/panel.pkl")
    D._P = P
    raw_days = sorted(os.path.basename(f)[:10] for f in glob.glob(str(E.RAW / "twse_quotes" / "*.raw")))
    td = pd.DatetimeIndex(list(P["close"].index) + [pd.Timestamp(x) for x in raw_days if pd.Timestamp(x) > FX.TEJ_END])
    D.trading_days = lambda: td
    FX.load_tej_revenue_yoy = load_tej_revenue_yoy_pack
    inp = D.build_inputs(ASOF, TRADE_DATE, offline=True, codes=list(codes))
    fac = pd.DataFrame({k: v.reindex(codes) for k, v in inp["factors"].items()})
    fac["score"] = inp["score"].reindex(codes); fac["eligible"] = inp["elig"].reindex(codes).astype(bool)
    return fac, inp["missing"]


def gate(fac):
    dp = json.loads(DPLAN.read_text(encoding="utf-8"))
    obs = [o for o in dp["observations"] if o["topic"] == "stock_factors"]
    rows = []
    for o in obs:
        code = o["statement"].split()[0]; v = o["values"]
        for k in FX.FACTORS + ["score"]:
            rows.append(dict(code=code, field=k, dplan=v[k], rebuilt=float(fac.loc[code, k])))
    g = pd.DataFrame(rows)
    g["absdiff"] = (g.dplan - g.rebuilt).abs()
    g["ok"] = g.absdiff <= 1e-5 * np.maximum(1, g.dplan.abs())   # D-Plan 存到小數 6 位
    return g


def period_returns(md, i0, i1):
    """md 第 i0 天收盤到第 i1 天收盤的含息報酬（同 e0_rebuild.passive 的逐日算法）。"""
    g = np.ones(md.close.shape[1])
    for i in range(i0 + 1, i1 + 1):
        g = g * (md.close[i] * md.ca_ratio[i] + md.ca_cash[i]) / md.close[i - 1]
    return g - 1


def criterion_1_4(codes):
    fac, missing = rebuild_factors(codes)
    g = gate(fac)
    g.to_csv(OUT / "step3_factor_gate.csv", index=False, encoding="utf-8-sig")
    if not g.ok.all():
        print(g[~g.ok].to_string()); sys.exit("閘門不過：重算因子值與 D-Plan 不符")

    md, _ = E.build_market()
    days = list(md.dates)
    assert list(md.codes) == list(fac.index)
    assert str(pd.Timestamp(days[0]).date()) == ASOF, days[0]
    n = len(days) - 1
    fac["ret_period"] = period_returns(md, 0, n)
    fac["ret_first5"] = period_returns(md, 0, 5)
    fac.to_csv(OUT / "step3_factors_returns.csv", encoding="utf-8-sig", index_label="code")

    rep = pd.read_csv(FACTOR_REPORT).set_index("factor")
    pool = fac[fac.eligible]
    res = {}
    for k in FX.FACTORS:
        x = pool[[k, "ret_period", "ret_first5"]].dropna()
        ic = stats.spearmanr(x[k], x.ret_period).statistic
        ic5 = stats.spearmanr(x[k], x.ret_first5).statistic
        sign = int(rep.loc[k, "wf_sign"])
        res[k] = dict(n=len(x), ic_period=float(ic), backtest_sign=sign,
                      same_direction=bool(np.sign(ic) == sign),
                      supplementary_ic_first5=float(ic5),
                      backtest_IC5_dev=float(rep.loc[k, "IC5_dev"]),
                      backtest_IC5_2025_26_viewed=float(rep.loc[k, "IC5_2025_26_viewed"]),
                      backtest_IC5_by_year={y: float(rep.loc[k, f"IC5_{y}"]) for y in range(2018, 2027)})
    x = pool[["score", "ret_period", "ret_first5"]].dropna()
    res["score_composite"] = dict(n=len(x), ic_period=float(stats.spearmanr(x.score, x.ret_period).statistic),
                                  supplementary_ic_first5=float(stats.spearmanr(x.score, x.ret_first5).statistic))
    return dict(asof=ASOF, trade_date=TRADE_DATE, return_days=n, period=[ASOF, str(pd.Timestamp(days[-1]).date())],
                pool_size=int(fac.eligible.sum()), rebuild_missing=missing,
                gate=dict(n_checked=len(g), all_ok=bool(g.ok.all()), max_absdiff=float(g.absdiff.max())),
                backtest_per_period_ic_available=False, ic=res)


def main():
    codes = sorted(open(E.CODES_FILE, encoding="utf-8").read().split())
    out = {"criterion_1_3": criterion_1_3(), "criterion_1_4": criterion_1_4(codes)}
    (OUT / "step3_summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
