"""第二次進度報告的投影片圖（英文、莫蘭迪配色；不呼叫 AI、不讀 04/05 測試集）。
  python make_figures.py        → figures/*.png
配色已用 dataviz validate_palette.js 驗證（--pairs all）：OURS/TOP/E0 三色、瀑布圖四色皆通過色盲與一般視力分離；
莫蘭迪色彩度低，「chroma floor」不過是預期內；對比不足的顏色一律加直接標籤，折線上的 E0 用虛線。
04、05 結果圖在 11/19 03:00 後另加。
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
PR2 = HERE.parent
SURF = "#FAF8F4"
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 13, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#9C9588", "axes.labelcolor": "#5A5650", "xtick.color": "#5A5650", "ytick.color": "#5A5650",
                     "axes.grid": True, "grid.color": "#E9E5DD", "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "axes.unicode_minus": False,
                     "axes.titlesize": 15, "axes.titleweight": "bold", "axes.titlecolor": "#2F2C28"})
OURS, TOP, E0, E0LINE, UP, INK, MUTED = "#3F6585", "#C9825F", "#CFC8BA", "#A8A296", "#7BA0C2", "#2F2C28", "#5A5650"
EDGE = "#9C9588"
W, H = 12, 6.2


def save(fig, name):
    fig.savefig(HERE / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


def md(s):
    """'2026-11-03' -> 'Nov 3'"""
    t = pd.Timestamp(s)
    return f"{t:%b} {t.day}"


def f01_bridge():
    steps = [("E0 benchmark\n(same rules,\ncap-weighted)", -11.97, "total"), ("Lower market\nexposure", +1.6, "d"),
             ("Stock picking", -2.2, "d"), ("Our fund", -12.51, "total")]
    fig, ax = plt.subplots(figsize=(W, H)); run = 0
    for i, (lab, v, kind) in enumerate(steps):
        if kind == "total":
            ax.bar(i, v, color=E0 if i == 0 else OURS, edgecolor=EDGE if i == 0 else OURS, width=0.55); run = v
            ax.text(i, v - 0.4, f"{v:+.2f}%", ha="center", va="top", fontsize=13, color=INK)
        else:
            ax.bar(i, v, bottom=run, color=UP if v > 0 else TOP, width=0.55)
            ax.text(i, min(run, run + v) - 0.4, f"{v:+.1f} pts", ha="center", va="top", fontsize=13, color=INK); run += v
    ax.set_xticks(range(len(steps))); ax.set_xticklabels([s[0] for s in steps]); ax.set_ylim(-15.5, 0.5)
    ax.set_ylabel("Cumulative return to Nov 16 (%)")
    ax.set_title("We trail the benchmark by only 0.54 pts: lower exposure +1.6, stock picking -2.2 (approx.)", loc="left")
    save(fig, "f01_bridge")


def f02_quintile():
    labs = ["Lowest\nscore", "Q2", "Q3", "Q4", "Highest\nscore", "Top-22 by\nscore (EW)", "E0", "Our fund"]
    vals = [-16.0, -16.7, -15.4, -12.3, -10.7, -10.3, -12.0, -12.5]
    cols = [E0] * 5 + [UP, E0, OURS]
    fig, ax = plt.subplots(figsize=(W, H))
    ax.bar(range(len(vals)), vals, color=cols, edgecolor=[EDGE] * 5 + [UP, EDGE, OURS], width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v - 0.3, f"{v:.1f}%", ha="center", va="top", fontsize=12, color=INK)
    ax.axvline(4.5, color="#D9D3C7", lw=1)
    ax.set_xticks(range(len(vals))); ax.set_xticklabels(labs); ax.set_ylim(-19, 0.5); ax.set_ylabel("Return during the contest (%)")
    ax.set_title("Higher scores fell less, but only 10 of our 22 holdings are in the top 22 (exploratory, one period)", loc="left")
    save(fig, "f02_quintile")


def f03_rank():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0)
    D = D[D.index != "2026-10-28"]  # 10/28 總隊數 659 疑似異常
    d = [md(x) for x in D.index]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(W, 7.2), sharex=True, gridspec_kw=dict(height_ratios=[1, 1.1]))
    a1.plot(d, D.our_pct * 100, color=OURS, lw=2, marker="o", ms=6); a1.set_ylim(70, 20)
    a1.axhline(50, color=E0LINE, lw=1, ls="--"); a1.text(len(d) - 0.6, 50, "median", color=MUTED, fontsize=11, va="center")
    a1.set_ylabel("Rank as % of teams\n(up = better)")
    a1.set_title("Our rank follows the market: top third on rebounds, below median on crashes", loc="left")
    a1.text(len(d) - 1, D.our_pct.iloc[-1] * 100 + 3, "Nov 16: 217th of 393", ha="right", va="top", fontsize=11, color=INK)
    for col, c, ls, lab in (("our_cum", OURS, "-", "Our fund"), ("e0_cum", E0LINE, "--", "E0"), ("top50_cum", TOP, "-", "50th place"), ("top1_cum", TOP, ":", "1st place")):
        off = {"Our fund": -0.7, "E0": 0.7}.get(lab, 0)
        a2.plot(d, D[col], color=c, lw=2, ls=ls, label=lab); a2.text(len(d) - 0.8, D[col].iloc[-1] + off, lab, color=INK, fontsize=11, va="center")
    a2.axhline(0, color="#D9D3C7", lw=1); a2.set_ylabel("Cumulative return (%)")
    a2.legend(loc="lower left", frameon=False, ncol=4, fontsize=11)
    plt.setp(a2.get_xticklabels(), fontsize=10)
    save(fig, "f03_rank")


def f04_bigdays():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0)
    B = D[D.e0_day <= -3]
    fig, ax = plt.subplots(figsize=(W, H)); w = 0.26
    for k, (col, c, lab) in enumerate((("e0_day", E0, "E0"), ("our_day", OURS, "Our fund"), ("top50_day_median", TOP, "Top-50 median"))):
        xs = [i + (k - 1) * w for i in range(len(B))]
        ax.bar(xs, B[col], width=w - 0.03, color=c, edgecolor=EDGE if c == E0 else c, label=lab)
    ax.set_xticks(range(len(B))); ax.set_xticklabels([md(x) for x in B.index]); ax.set_ylabel("Daily return (%)"); ax.legend(frameon=False, loc="lower left")
    ax.set_title("On the 5 crash days we lost 21.2% in total; the top-50 median lost 8.4%", loc="left")
    save(fig, "f04_bigdays")


def f05_capture():
    s = json.load(open(PR2 / "06_ranking/outputs/summary.json", encoding="utf-8"))
    c = s["capture"]
    fig, ax = plt.subplots(figsize=(W, H)); w = 0.32
    for k, (key, col, lab) in enumerate((("ours_ratio", OURS, "Our fund"), ("top50_ratio", TOP, "Top-50 median"))):
        vals = [c["up_days"][key], c["down_days"][key]]
        xs = [i + (k - 0.5) * w for i in range(2)]
        ax.bar(xs, vals, width=w - 0.03, color=col, label=lab)
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.02, f"{v:.2f}", ha="center", fontsize=13, color=INK)
    ax.axhline(1, color=E0LINE, ls="--", lw=1); ax.text(1.45, 1.02, "same as market = 1", color=MUTED, fontsize=11, ha="right")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Up-capture (5 up days)", "Down-capture (10 down days)"]); ax.set_ylim(0, 1.15)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title(f"The top 50 caught only 40% of the falls; with no skill, a beta below {s['beta_needed_alpha0']['top50']:.2f} was needed (ours 0.86)", loc="left", fontsize=14)
    save(fig, "f05_capture")


def f06_funnel():
    labs = ["Candidate stock-days", "With new evidence", "  of which official filings", "  in the rule's list of severe events",
            "AI wrote an assessment card", "AI judged it negative", "Action proposed"]
    vals = [480, 407, 107, 0, 40, 5, 0]
    fig, ax = plt.subplots(figsize=(W, H))
    y = list(range(len(vals)))[::-1]
    ax.barh(y, vals, color=[OURS, OURS, OURS, TOP, UP, UP, TOP], height=0.6)
    for yi, v, l in zip(y, vals, labs):
        ax.text(v + 6, yi, f"{v}" + (" (+2 undecided)" if l.startswith("AI judged") else ""), va="center", fontsize=13, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(labs); ax.set_xlim(0, 540); ax.grid(axis="y", visible=False)
    ax.set_xlabel("Stock-days (12 normal days x 40 candidates)")
    ax.set_title("The AI read every day, but the rules filtered everything out: 0 proposals, 0 orders changed", loc="left")
    save(fig, "f06_funnel")


def f07_branch():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, H), gridspec_kw=dict(width_ratios=[1, 1.2]))
    a1.bar([0, 1], [6.0, 3.6], color=[E0, TOP], edgecolor=[EDGE, TOP], width=0.55)
    for i, v in enumerate([6.0, 3.6]):
        a1.text(i, v + 0.15, f"+{v:.1f}%", ha="center", fontsize=13, color=INK)
    a1.set_xticks([0, 1]); a1.set_xticklabels(["Four-factor rules", "AI picks everything"]); a1.set_ylabel("Backtest return, Jul 31-Oct 21 (%)"); a1.set_ylim(0, 7.2)
    a1.set_title("Backtest: AI trails by 2.4 pts", loc="left", fontsize=13)
    a2.barh([1, 0], [2.10, 0.32], color=[TOP, E0], edgecolor=[TOP, EDGE], height=0.5)
    for yv, v in zip([1, 0], [2.10, 0.32]):
        a2.text(v + 0.04, yv, f"{v:.2f} pts", va="center", fontsize=13, color=INK)
    a2.set_yticks([1, 0]); a2.set_yticklabels(["Trading costs\n(4.7x turnover)", "Stock picking"]); a2.set_xlim(0, 2.6); a2.grid(axis="y", visible=False)
    a2.set_title("Where the gap comes from: mostly turnover", loc="left", fontsize=13)
    fig.suptitle("Letting the AI pick every stock did not beat the rules", x=0.02, ha="left", fontsize=15, weight="bold", color=INK)
    save(fig, "f07_branch")


def f08_cash():
    fig, ax = plt.subplots(figsize=(W, H))
    O = PR2 / "05_market_events/outputs"
    for name, c, ls, lab in (("actual", OURS, "-", "Actual"), ("always24", E0LINE, "--", "Always 24% cash"), ("perfect", TOP, "-", "Knew every down day in advance (ceiling)")):
        D = pd.read_csv(O / f"dev_nav_{name}.csv", index_col=0)
        y = [0] + list((D.nav_sim - 1) * 100); x = ["Oct 27"] + [md(s) for s in D.index]
        ax.plot(x, y, color=c, lw=2, ls=ls, label=lab); ax.text(len(x) - 0.8, y[-1], f"{y[-1]:.1f}%", fontsize=12, va="center", color=INK)
    ax.axhline(0, color="#D9D3C7", lw=1); ax.set_ylabel("Cumulative return (%, approximation)"); ax.legend(frameon=False, loc="lower left")
    plt.setp(ax.get_xticklabels(), fontsize=10)
    ax.set_title("Even perfect timing with 24% cash saves only about 5 pts (AI line added Nov 19)", loc="left")
    save(fig, "f08_cash")


def f09_where():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0).iloc[-1]
    items = [("Our fund", D.our_cum, OURS), ("E0 benchmark", D.e0_cum, E0), ("Always 24% cash", -9.39, E0), ("Perfect cash timing (ceiling)", -7.14, UP)]
    fig, ax = plt.subplots(figsize=(W, 5.4))
    y = list(range(len(items)))[::-1]
    ax.barh(y, [v for _, v, _ in items], color=[c for *_, c in items], edgecolor=[OURS, EDGE, EDGE, UP], height=0.55)
    for yi, (l, v, _) in zip(y, items):
        ax.text(v - 0.12, yi, f"{v:.2f}%", va="center", ha="right", fontsize=12, color=INK)
    for v, l in ((D.top50_cum, "50th"), (D.top10_cum, "10th"), (D.top1_cum, "1st")):
        ax.axvline(v, color=TOP, ls="--", lw=1.3); ax.text(v + 0.08, -0.55, l, color=INK, ha="left", fontsize=11)
    ax.set_yticks(y); ax.set_yticklabels([l for l, *_ in items]); ax.set_xlim(-14.5, 0); ax.set_ylim(-0.75, len(items) - 0.5)
    ax.grid(axis="y", visible=False); ax.set_xlabel("Cumulative return to Nov 16 (%)")
    ax.set_title("The ceiling of cash timing: about the top-50 cut-off, far from the top 10", loc="left")
    save(fig, "f09_where")


def f10_level2():
    """04 第 2 級結果（11/18 停跑後）：多空價差與 90% 雙向群集 CI，對照同日打亂 p。
    放在簡報第 16 頁，配色改用簡報的白底＋青綠／深藍／銀灰（不用本檔的莫蘭迪米色），才跟其他頁的原生圖表一致。"""
    TEAL, NAVY, SILVER, BODY, MUTEDC, WHITE = "#2A8C82", "#1D3A4B", "#9AA5AC", "#2F3B44", "#6E7A82", "#FFFFFF"
    S = json.load(open(PR2 / "04_event_expectation/outputs/step5_test_summary.json", encoding="utf-8"))
    sn = S["sensitivity_4_1_named"]
    items = [("AI: up minus down\n(main test)", S["main_4_1_named"], TEAL),
             ("AI, industry-adjusted", sn["4b_industry_adj"], NAVY),
             ("AI, tradable from the open\n(3-day calls)", sn["4g_tradable_open_h3"]["crit"], NAVY),
             ("Benchmark: past-5-day\nmomentum rule", sn["4c_momentum"]["rule"], SILVER)]
    rc = {"font.family": "Calibri", "font.size": 15, "figure.facecolor": WHITE, "axes.facecolor": WHITE, "savefig.facecolor": WHITE,
          "axes.edgecolor": SILVER, "axes.labelcolor": BODY, "xtick.color": BODY, "ytick.color": BODY, "grid.color": "#E6EAEC",
          "axes.titlecolor": NAVY}
    with plt.rc_context(rc):
        fig, ax = plt.subplots(figsize=(W, 5.4))
        y = list(range(len(items)))[::-1]
        for yi, (lab, c, col) in zip(y, items):
            lo, hi = (v * 100 for v in c["ci90_twoway"]); m = c["spread"] * 100
            ax.plot([lo, hi], [yi, yi], color=col, lw=5, solid_capstyle="round")
            ax.plot(m, yi, "o", color=col, ms=13, mec=WHITE, mew=2)
            p = c["perm_p"]; ptxt = f"p = {p:.2f}" if p >= 0.01 else "p < 0.01"
            ax.text(1.02, yi, f"{m:+.2f}  [{lo:+.2f}, {hi:+.2f}]   shuffle {ptxt}", va="center", ha="left", fontsize=15, color=BODY)
        ax.axvline(0, color=MUTEDC, ls="--", lw=1.5)
        ax.set_yticks(y); ax.set_yticklabels([l for l, *_ in items], fontsize=15); ax.set_xlim(-0.8, 2.75); ax.set_xticks([-0.6, -0.3, 0, 0.3, 0.6, 0.9])
        ax.set_ylim(-0.6, len(items) - 0.4); ax.grid(axis="y", visible=False)
        ax.set_xlabel("Spread in abnormal return (% per day); dot = estimate, bar = 90% CI", fontsize=14, color=MUTEDC)
        n = S["main_4_1_named"]
        ax.set_title(f"Every AI interval crosses 0  ({n['n']} scored stock-days: {n['n_up']} up, {n['n_down']} down)", loc="left", fontsize=17)
        save(fig, "f10_level2")


if __name__ == "__main__":
    for f in (f01_bridge, f02_quintile, f03_rank, f04_bigdays, f05_capture, f06_funnel, f07_branch, f08_cash, f09_where, f10_level2):
        f()
