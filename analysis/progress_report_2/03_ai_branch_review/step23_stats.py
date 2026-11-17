"""03 步驟 1-c（Holm，標準 3-4）、步驟 2（跟正式系統對照）、步驟 3（MDE 與檢定力，標準 3-6）。

數字來源一律是隊友的 research/09_ai_branch/reports/（不重現），實際淨值用 01 的官方序列。
輸出：outputs/step23_summary.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REP = ROOT / "research/09_ai_branch/reports"
OUT = HERE / "outputs"
ALPHA = 0.05
NW_LAG = 19  # 20 日報酬、每天一個決定日 → 序列重疊 19 天（修訂方案 A）
NW_LAG_OLD = 4
MDE_BAR = 0.05


def holm(ps, alpha=ALPHA):
    order = np.argsort(ps)
    reject = np.zeros(len(ps), bool)
    for k, i in enumerate(order):
        if ps[i] <= alpha / (len(ps) - k):
            reject[i] = True
        else:
            break
    adj = np.minimum(1, np.maximum.accumulate([ps[i] * (len(ps) - k) for k, i in enumerate(order)]))
    out = np.empty(len(ps)); out[order] = adj
    return reject, out


def nw_se(x, lag=NW_LAG):
    x = np.asarray(x, float); x = x[~np.isnan(x)]; n = len(x); e = x - x.mean()
    s = e @ e / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(np.sqrt(s / n)), n


def mcnemar_power(n_disc, n_total, alpha=ALPHA):
    """精確單尾：需要 AI 贏 ≥ k 個；可偵測的 p1（50%、80% 檢定力）換算成命中率差。"""
    k = int(next(k for k in range(n_disc + 1) if stats.binom.sf(k - 1, n_disc, 0.5) < alpha))
    out = dict(n_disc=n_disc, k_needed=k, alpha_exact=float(stats.binom.sf(k - 1, n_disc, 0.5)))
    grid = np.linspace(0.5, 1, 5001)
    for pw in (0.5, 0.8):
        p1 = float(grid[np.argmax(stats.binom.sf(k - 1, n_disc, grid) >= pw)])
        out[f"p1_power{int(pw * 100)}"] = round(p1, 4)
        out[f"mde_hit_diff_power{int(pw * 100)}"] = round((2 * p1 - 1) * n_disc / n_total, 4)
    return out


def main():
    M = json.load(open(REP / "metrics.json", encoding="utf-8"))
    S = {}
    # ---- 3-4 Holm ----
    p = np.array([M["M2_backtest"]["placebo_p"], M["M3_backtest"]["mcnemar_p"]])
    rej, adj = holm(p)
    S["holm"] = dict(p_raw={"M2": p[0], "M3": round(p[1], 4)}, p_holm={"M2": round(adj[0], 4), "M3": round(adj[1], 4)},
                     c2_raw=bool((p < ALPHA).any()), c2_holm=bool(rej.any()),
                     m3_ai_hit_rate=M["M3_backtest"]["ai_hit_rate"], m3_mom_hit_rate=M["M3_backtest"]["mom_hit_rate"],
                     m3_binom_p_vs_half=M["M3_backtest"]["binom_p_vs_half"])
    # ---- 3-6 MDE ----
    D = pd.read_csv(REP / "m1_daily_backtest.csv")
    S["mde"] = {}
    for col in ("inc_ic", "ic"):
        x = D[col].dropna().to_numpy()
        se_nw, n = nw_se(x)
        se_nw4, _ = nw_se(x, NW_LAG_OLD)
        se_iid = float(x.std(ddof=1) / np.sqrt(n))
        S["mde"][col] = dict(days=n, mean=round(float(x.mean()), 4), sd_daily=round(float(x.std(ddof=1)), 4),
                             se_nw=round(se_nw, 4), se_iid=round(se_iid, 4),
                             t_nw_check=round(float(x.mean()) / se_nw, 3),
                             metrics_json_t=round(M["M1_backtest"][col]["nw_t"], 3),
                             nw_lag=NW_LAG, se_nw_lag4=round(se_nw4, 4), mde_t2_nw_lag4=round(2 * se_nw4, 4),
                             mde_t2_nw=round(2 * se_nw, 4), mde_t2_iid_not_valid_overlap=round(2 * se_iid, 4),
                             mde_power80_nw=round((stats.norm.ppf(1 - ALPHA) + stats.norm.ppf(0.8)) * se_nw, 4),
                             days_needed_for_mde_0_05=int(np.ceil((2 * se_nw * np.sqrt(n) / MDE_BAR) ** 2)))
    lo, hi = M["M1_backtest"]["ic_ci95"]
    S["mde"]["teammate_block_bootstrap"] = dict(key="M1_backtest.ic_ci95", ci95=[lo, hi], width=round(hi - lo, 4),
                                                implied_se=round((hi - lo) / 3.92, 4), implied_mde_t2=round(2 * (hi - lo) / 3.92, 4))
    S["mde"]["bar"] = MDE_BAR
    S["mde"]["insufficient"] = bool(S["mde"]["inc_ic"]["mde_t2_nw"] > MDE_BAR)
    # 月營收題（隊友 verdict：Sonnet 39／28，582 個；Opus 36／30）
    S["revtest_power"] = {}
    for tag, b, c in (("sonnet", 39, 28), ("opus", 36, 30)):
        r = mcnemar_power(b + c, 582)
        r.update(ai_wins=b, b1_wins=c, observed_hit_diff=round((b - c) / 582, 4),
                 p_one_sided=round(float(stats.binom.sf(b - 1, b + c, 0.5)), 4))
        S["revtest_power"][tag] = r
    # 月營收題：配對命中率差的 90% 雙尾區間（＝單尾 5%，對應隊友單尾 p）；修訂方案 A／B 補充的公式
    S["revtest_ci90"] = {}
    for tag, b, c in (("sonnet", 39, 28), ("opus", 36, 30)):
        n = 582
        d = (b - c) / n
        se = np.sqrt(b + c - (b - c) ** 2 / n) / n
        z = stats.norm.ppf(0.95)
        S["revtest_ci90"][tag] = dict(b=b, c=c, n=n, diff=round(d, 4), se=round(float(se), 4),
                                      ci90=[round(float(d - z * se), 4), round(float(d + z * se), 4)])
    # ---- 步驟 2：跟正式系統對照 ----
    nav = pd.read_csv(HERE.parent / "01_performance/outputs/daily_nav_check.csv", parse_dates=["date"]).set_index("date")
    act = nav["nav_official_series"]
    cmp = {"actual_1027_1106": round(float(act.loc["2026-11-06"] / 1e9 - 1), 4),
           "actual_1027_1116": round(float(act.loc["2026-11-16"] / 1e9 - 1), 4)}
    for key, lab in (("perf_backtest", "backtest"), ("perf_contest", "contest_sonnet"), ("perf_contest_compare", "contest_opus")):
        P = M[key]
        b, f = P["B"], P["F4"]
        tot = b["ret"] - f["ret"]
        cost = -(b["cost"] - f["cost"])
        cmp[lab] = dict(period=f"{b['first']}–{b['last']}", B=round(b["ret"], 4), F4=round(f["ret"], 4),
                        CAPW=round(P["CAPW"]["ret"], 4), B_turnover=round(b["turnover"], 2), F4_turnover=round(f["turnover"], 2),
                        B_cost=round(b["cost"], 4), F4_cost=round(f["cost"], 4),
                        diff_total=round(tot, 4), diff_cost=round(cost, 4), diff_selection=round(tot - cost, 4))
    nc = pd.read_csv(REP / "nav_contest.csv", parse_dates=["date"]).set_index("date")
    j = nc.join(act.rename("ACTUAL"), how="inner")
    cmp["nav_F4_vs_actual_max_abs_diff_pct"] = round(float((j.F4 / j.ACTUAL - 1).abs().max() * 100), 3)
    S["compare"] = cmp
    OUT.mkdir(exist_ok=True)
    json.dump(S, open(OUT / "step23_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(S, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
