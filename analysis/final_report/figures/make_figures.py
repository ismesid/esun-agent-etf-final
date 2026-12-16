"""期末報告與簡報的圖（英文、論文風格：白底襯線、黑灰＋Okabe-Ito 朱紅／藍）。只讀既有輸出，不重跑任何實驗、不碰 test。
  python analysis/final_report/figures/make_figures.py paper   → figures/paper/*.png（PDF，論文風格）
  python analysis/final_report/figures/make_figures.py slide   → figures/slide/*.png（簡報，莫蘭迪，沿用 P2 驗證過的三色）
配色：黑（F4／我們）、朱紅 #D55E00（P1／強調）、藍 #0072B2（輔助）、淺灰 #BDBDBD（E0 與其他，一律加黑邊與直接標籤）。
dataviz validate_palette.js --pairs all（白底）：CVD 最差 ΔE 20.9、一般視力 24.6，皆通過；黑與灰的明度帶／彩度不過是刻意的中性色。
E0 一律虛線。圖內不放標題：說明寫在 PDF 圖說，簡報標題放在投影片上。
"""
import json
from pathlib import Path

import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
D = ROOT / "data/derived/final_report"
LC = D / "live_cf/p1_2026-11-27"
import sys
STYLE = sys.argv[1] if len(sys.argv) > 1 else "paper"   # paper（PDF）或 slide（簡報，莫蘭迪）
OUT = HERE / STYLE
OUT.mkdir(exist_ok=True)
if STYLE == "paper":
    SURF = "white"
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman"], "mathtext.fontset": "stix", "font.size": 12.5,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "black", "axes.linewidth": 0.8,
                         "axes.labelcolor": "black", "xtick.color": "black", "ytick.color": "black", "xtick.direction": "in",
                         "ytick.direction": "in", "axes.grid": False, "figure.facecolor": SURF, "axes.facecolor": SURF,
                         "savefig.facecolor": SURF, "axes.unicode_minus": True, "legend.frameon": False})
    OURS, TOP, E0, E0LINE, UP, INK, MUTED, EDGE = "black", "#D55E00", "#BDBDBD", "#7F7F7F", "#0072B2", "black", "#555555", "#555555"
else:
    SURF = "white"   # 簡報用：配合 deck 的 Calibri、白底、NAVY／TEAL（12/17 由莫蘭迪改，因與簡報風格不搭）
    plt.rcParams.update({"font.family": "Calibri", "font.size": 14, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#9AA5AC", "axes.labelcolor": "#2F3B44", "xtick.color": "#2F3B44", "ytick.color": "#2F3B44",
                         "axes.grid": True, "grid.color": "#E6EAEC", "grid.linewidth": 0.8, "axes.axisbelow": True,
                         "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "axes.unicode_minus": True,
                         "legend.frameon": False})
    # NAVY（F4／我們）、TEAL（P1／強調）、淺綠 #9CCBC3（輔助）、淺灰（E0 與其他），全綠色系配合簡報；dataviz validator：CVD 最差 ΔE 21.2、一般視力 22.8 通過
    OURS, TOP, E0, E0LINE, UP, INK, MUTED, EDGE = "#1D3A4B", "#2A8C82", "#D3D9DD", "#8A959C", "#9CCBC3", "#2F3B44", "#6E7A82", "#9AA5AC"
W, H = 10, 5.2
PW = 6.4   # 論文單欄圖統一寬度（字級才一致）


def psize(w, h, ph):
    """paper 用單欄尺寸 (PW, ph)；slide 用原尺寸。"""
    return (PW, ph) if STYLE == "paper" else (w, h)
PERIODS = [("dev", "Development\n2020–2024 (50 seasons)"), ("val", "Validation (seen)\n2025 (10 seasons)"),
           ("test", "Locked evaluation\n2026 (7 seasons)")]


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


def md(s):
    t = pd.Timestamp(s)
    return f"{t:%b} {t.day}"


# ---------- 0 project pipeline ----------
def f00_pipeline():
    fig, ax = plt.subplots(figsize=(W, 3.0)); ax.axis("off"); ax.set_xlim(0, 10); ax.set_ylim(0, 3)
    boxes = [("Pre-contest research\n(Progress 1)", "Factor funnel 271→4\nML, graph & text mining\n→ choose F4", OURS),
             ("Live system\nOct 27 – Nov 27", "F4 + Claude event layer\nautomated daily D-Plan\n24 trading days", OURS),
             ("Mid-contest diagnosis\n(Progress 2)", "Why we lost: exposure\nDid AI help? 6 analyses", OURS),
             ("Final study", "Understand → predict →\nmanage risk; live\ncounterfactual", TOP)]
    for i, (t, b, c) in enumerate(boxes):
        x = 0.1 + i * 2.5
        ax.add_patch(plt.Rectangle((x, 0.25), 2.15, 2.5, facecolor=SURF, edgecolor=c, lw=2))
        ax.add_patch(plt.Rectangle((x, 2.0), 2.15, 0.75, facecolor=c, edgecolor=c, lw=2))
        ax.text(x + 1.075, 2.375, t, ha="center", va="center", color="white", fontsize=11.5, fontweight="bold")
        ax.text(x + 1.075, 1.1, b, ha="center", va="center", color=INK, fontsize=11)
        if i < 3:
            ax.annotate("", xy=(x + 2.45, 1.5), xytext=(x + 2.2, 1.5), arrowprops=dict(arrowstyle="-|>", color=EDGE, lw=1.6))
    save(fig, "f00_pipeline")


# ---------- 1 live curve ----------
def f01_live(ax=None, fs=12):
    own = ax is None
    r = pd.read_csv(LC / "daily_returns.csv", index_col=0)
    cum = (1 + r).cumprod() - 1
    x = range(len(cum)); lab = [md(d) for d in cum.index]
    if own:
        fig, ax = plt.subplots(figsize=(W, H))
    ax.plot(x, cum.E0 * 100, color=E0LINE, lw=2, ls="--")
    ax.plot(x, cum.F4 * 100, color=OURS, lw=2.4, marker="o", ms=4)
    ax.plot(x, cum.P1 * 100, color=TOP, lw=2.4, marker="s", ms=4)
    end = len(cum) - 1
    ax.text(end + 0.3, cum.P1.iloc[-1] * 100 + 0.4, f"With safety gate P1 {cum.P1.iloc[-1]*100:.2f}%", color=INK, va="center", fontsize=fs)
    ax.text(end + 0.3, cum.F4.iloc[-1] * 100 - 0.9, f"Our fund F4 {cum.F4.iloc[-1]*100:.2f}%\n(live leaderboard −15.52%)", color=INK, va="center", fontsize=fs)
    ax.text(end + 0.3, cum.E0.iloc[-1] * 100 - 2.6, f"Benchmark E0 {cum.E0.iloc[-1]*100:.2f}%", color=MUTED, va="center", fontsize=fs)
    i16 = list(cum.index).index("2026-11-16")
    ax.axvline(i16, color=EDGE, lw=1, ls=":"); ax.text(i16 + 0.2, 1.5, "Nov 16: end of\nProgress 2 window", color=MUTED, fontsize=10.5, va="top")
    ax.set_xticks(list(x)[::3]); ax.set_xticklabels(lab[::3]); ax.set_xlim(-0.5, end + 8.5)
    ax.set_ylabel("Cumulative return (%)"); ax.axhline(0, color=EDGE, lw=0.8)
    if own:
        save(fig, "f01_live")


# ---------- 2 progress-1 funnel & ML ----------
def f02_p1():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, 4.4), gridspec_kw=dict(width_ratios=[1, 1.25]))
    st = [("Candidates", 271), ("Significant\n(multiple-test adj.)", 55), ("De-duplicated", 14), ("Stable across\nyears, 1 per group", 4)]
    for i, (t, n) in enumerate(st):
        w = 0.25 + 0.75 * np.sqrt(n / 271)
        a1.barh(-i, w, left=-w / 2, color=OURS if i == 3 else UP, height=0.7)
        a1.text(0, -i, f"{n}", ha="center", va="center", color="white", fontsize=13, fontweight="bold")
        a1.text(0.55, -i, t, ha="left", va="center", fontsize=11, color=INK)
    a1.set_xlim(-0.55, 1.6); a1.axis("off")
    a1.text(-0.5, -3.75, "F4 = dividend yield, foreign holding,\n60-day trend, revenue surprise", fontsize=10.5, color=MUTED, va="top")
    met = ["Rank IC", "Turnover\nper season", "Net return\nper season (%)"]
    f4 = [0.051, 1.35, 1.99]; lg = [0.055, 5.89, 0.38]
    xs = np.arange(3); w = 0.36
    norm = [max(a, b) for a, b in zip(f4, lg)]
    a2.bar(xs - w / 2 - 0.01, [a / n for a, n in zip(f4, norm)], w, color=OURS)
    a2.bar(xs + w / 2 + 0.01, [b / n for b, n in zip(lg, norm)], w, color=E0, edgecolor=EDGE)
    for i in range(3):
        a2.text(i - w / 2, f4[i] / norm[i] + 0.03, f"{f4[i]:g}", ha="center", fontsize=11.5, color=INK)
        a2.text(i + w / 2, lg[i] / norm[i] + 0.03, f"{lg[i]:g}", ha="center", fontsize=11.5, color=INK)
    a2.set_xticks(xs); a2.set_xticklabels(met, fontsize=11); a2.set_yticks([]); a2.set_ylim(0, 1.2); a2.grid(False)
    a2.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=OURS), plt.Rectangle((0, 0), 1, 1, fc=E0, ec=EDGE)],
              labels=["F4 (4 factors)", "LightGBM"], loc="upper left", ncol=2, fontsize=11)
    save(fig, "f02_p1")


# ---------- 3 E1 factor roles ----------
def f03_e1():
    t = pd.read_csv(D / "e1/ic_table.csv")
    names = {"DY": "Dividend yield", "F_HOLD": "Foreign holding", "CNTD60": "60-day trend", "REV_YOY_Z": "Revenue surprise"}
    fig, ax = plt.subplots(figsize=psize(W, H, 4.3))
    for f, nm in names.items():
        g = {v: t[(t.version == v) & (t.factor == f)].set_index("label").ic for v in ["raw", "resid_size_beta"]}
        x0, y0, x1, y1 = g["raw"]["YR"], g["raw"]["YS"], g["resid_size_beta"]["YR"], g["resid_size_beta"]["YS"]
        hl = f == "F_HOLD"
        ax.scatter(x0, y0, s=90, facecolor=E0, edgecolor=EDGE, zorder=3)
        ax.scatter(x1, y1, s=110, color=TOP if hl else OURS, zorder=4)
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=TOP if hl else EDGE, lw=1.6))
        dx, dy = {"F_HOLD": (-0.0125, -0.022), "CNTD60": (0.001, 0.012), "DY": (0.002, 0.008), "REV_YOY_Z": (-0.014, 0.012)}[f]
        ax.text(x1 + dx, y1 + dy, nm, fontsize=11, color=INK)
    ax.axhline(0, color=EDGE, lw=0.8); ax.axvline(0, color=EDGE, lw=0.8)
    ax.set_xlabel("Return IC  (does it pick winners?)"); ax.set_ylabel("Safety IC  (holds up on market-down days?)")
    ax.scatter([], [], s=90, facecolor=E0, edgecolor=EDGE, label="raw"); ax.scatter([], [], s=110, color=OURS, label="controlling size & beta")
    ax.legend(loc="upper left", fontsize=10.5)
    if STYLE == "paper":
        ax.set_xlabel("Return IC (picks winners?)", fontsize=11.5); ax.set_ylabel("Safety IC (holds up when market falls?)", fontsize=11.5)
    save(fig, "f03_e1")


# ---------- 4 E2 forecast ----------
def f04_e2():
    rows = []
    for p, _ in PERIODS:
        s = pd.read_csv(D / f"e2/oos_summary_{p}.csv")
        m = s[(s.family == "main") & (s.target == "L")].iloc[0]; g = s[(s.family == "margin") & (s.target == "L")].iloc[0]
        rows.append((m.R2inc, g.R2inc_M2_M1, int(m.n)))
    fig, ax = plt.subplots(figsize=psize(W, 4.6, 3.9)); xs = np.arange(3); w = 0.34
    a = [r[0] * 100 for r in rows]; b = [r[1] * 100 for r in rows]
    ax.bar(xs - w / 2 - 0.01, a, w, color=OURS); ax.bar(xs + w / 2 + 0.01, b, w, color=E0, edgecolor=EDGE)
    for i in range(3):
        for v, dx in [(a[i], -w / 2), (b[i], w / 2)]:
            ax.text(i + dx, v + (0.6 if v >= 0 else -0.6), f"{v:+.1f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=10.5, color=INK)
    ax.axhline(0, color=EDGE, lw=1)
    ax.set_xticks(xs); ax.set_xticklabels([f"{lab}\n{r[2]} days" for (_, lab), r in zip(PERIODS, rows)], fontsize=10 if STYLE == "paper" else 11)
    ax.set_ylabel("Out-of-sample R² gain (pts)")
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=OURS), plt.Rectangle((0, 0), 1, 1, fc=E0, ec=EDGE)],
              labels=["Stress score (breadth + foreign selling)", "Adding margin debt"], loc="upper left", fontsize=10.5)
    ax.set_ylim(-11, 26)
    save(fig, "f04_e2")


# ---------- 5 E5 diversification (Chang's results, RESULTS_E5.md) ----------
def f05_e5():
    cats = ["Big down days", "Big up days", "Normal days"]
    dev = [1.7, 2.0, 12.3]; val = [1.5, 1.8, 12.5]
    fig, ax = plt.subplots(figsize=psize(W, 4.4, 3.4)); xs = np.arange(3); w = 0.34
    ax.bar(xs - w / 2 - 0.01, dev, w, color=OURS); ax.bar(xs + w / 2 + 0.01, val, w, color=E0, edgecolor=EDGE)
    for i in range(3):
        ax.text(i - w / 2, dev[i] + 0.2, f"{dev[i]}", ha="center", fontsize=12, color=INK)
        ax.text(i + w / 2, val[i] + 0.2, f"{val[i]}", ha="center", fontsize=12, color=INK)
    ax.axhline(22, color=EDGE, lw=1, ls=":"); ax.text(2.55, 21.3, "22 stocks held", ha="right", va="top", fontsize=11, color=MUTED)
    ax.set_xticks(xs); ax.set_xticklabels(cats); ax.set_ylabel("Effective independent stocks"); ax.set_ylim(0, 23.5)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=OURS), plt.Rectangle((0, 0), 1, 1, fc=E0, ec=EDGE)],
              labels=["2020–2024", "2025"], loc="upper left", bbox_to_anchor=(0, 0.88), fontsize=11)
    save(fig, "f05_e5")


# ---------- 6 E3 capture ----------
def f06_e3():
    fig, axs = plt.subplots(1, 3, figsize=(W + 2, 4.8), sharex=True, sharey=True)
    lab = {"P1": "P1 safety gate", "P2": "P2 drop foreign", "C1": "C1 15% cash", "C2": "C2 low beta"}
    off = {"P1": (-22, -16), "P2": (6, 4), "C1": (6, 4), "C2": (6, 4)}
    p1off = {"dev": (-26, 2), "val": (8, -2), "test": (-26, -14)}
    for k, (ax, (p, title)) in enumerate(zip(axs, PERIODS)):
        off["P1"] = p1off[p]
        ax.text(0.02, 0.98, f"({'abc'[k]}) " + title.replace("\n", "\n      "), transform=ax.transAxes, va="top", fontsize=11.5, color=INK)
        t = pd.read_csv(D / f"e3e4/{p}_e3_table.csv").set_index("strategy")
        f4 = t.iloc[0][["Cplus_F4", "Cminus_F4"]].astype(float)
        ax.plot([0, f4.Cminus_F4], [0, f4.Cplus_F4], color=EDGE, lw=1, ls=":")
        ax.plot([0.55, 1.15], [0.55, 1.15], color="#E6EAEC" if STYLE == "slide" else "#E0DACF", lw=1)
        ax.scatter(f4.Cminus_F4, f4.Cplus_F4, s=120, color=OURS, zorder=4, marker="D")
        ax.annotate("F4", (f4.Cminus_F4, f4.Cplus_F4), xytext=(6, 4), textcoords="offset points", fontsize=11, color=INK)
        for s in ["P2", "C1", "C2", "P1"]:
            r = t.loc[s]; hl = s == "P1"
            ax.scatter(r.Cminus, r.Cplus, s=120 if hl else 80, color=TOP if hl else E0, edgecolor=TOP if hl else EDGE, zorder=5 if hl else 3)
            ax.annotate(s, (r.Cminus, r.Cplus), xytext=off[s], textcoords="offset points", fontsize=11, color=INK,
                        fontweight="bold" if hl else "normal"); ax.set_xlim(0.55, 1.15); ax.set_ylim(0.6, 1.15)
        ax.set_xlabel("Down-capture C⁻ (lower = better)")
        ax.set_ylim(0.6, 1.2)
    axs[0].set_ylabel("Up-capture C⁺ (higher = better)")
    axs[2].text(1.14, 0.62, "dotted: scaling F4\ntoward cash", ha="right", fontsize=9.5, color=MUTED)
    fig.text(0.01, -0.04, "P1 = do not add to the 20% least-safe stocks; P2 = remove foreign-holding factor; "
             "C1 = 15% cash target; C2 = low-beta tilt. Capture = strategy move / E0 move on up (C⁺) or down (C⁻) days.",
             fontsize=9.5, color=MUTED)
    save(fig, "f06_e3")


# ---------- 7 E4 hold vs daily ----------
def f07_e4():
    fig, ax = plt.subplots(figsize=(W, 3.6))
    for i, (p, title) in enumerate(PERIODS):
        r = pd.read_csv(D / f"e3e4/{p}_e4_table.csv").set_index("diff").loc["Hold−Daily"]
        ax.errorbar(r["mean"] * 100, i, xerr=[[(r["mean"] - r.ci90_lo) * 100], [(r.ci90_hi - r["mean"]) * 100]],
                    fmt="o", color=OURS, ms=9, capsize=5, lw=2)
        ax.text(r.ci90_hi * 100 + 0.08, i, f"{r['mean']*100:+.2f} pts/season, wins {r.win:.0%}", va="center", fontsize=11, color=INK)
    ax.axvline(0, color=EDGE, lw=1); ax.set_yticks(range(3)); ax.set_yticklabels([t.replace("\n", " ") for _, t in PERIODS], fontsize=10.5)
    ax.invert_yaxis(); ax.set_xlabel("Hold-from-day-1 minus daily rebalance (pts per season, 90% CI)"); ax.set_xlim(-1.3, 1.6)
    save(fig, "f07_e4")


# ---------- 8 counterfactual waterfall ----------
def f08_waterfall(ax=None, fs=12):
    own = ax is None
    w = pd.read_csv(LC / "extras/waterfall_P1_minus_F4.csv", index_col=0, dtype={0: str})
    w.index = w.index.astype(str)
    res = json.load(open(LC / "summary.json", encoding="utf-8"))["results"]
    tot = (res["P1"]["cum"] - res["F4"]["cum"]) * 100
    items = [("3037 Unimicron\n(blocked, −40%)", w.loc["3037"].P1_minus_F4 * 100),
             ("1303 Nan Ya\n(blocked)", w.loc["1303"].P1_minus_F4 * 100)]
    rest = w.drop(["3037", "1303"]).P1_minus_F4 * 100
    items += [("5274 ASPEED\n(new buy)", w.loc["5274"].P1_minus_F4 * 100),
              ("2301 Lite-On\n(new buy)", w.loc["2301"].P1_minus_F4 * 100),
              ("Other re-\nallocation", rest.drop(["5274", "2301"]).sum())]
    items += [("Compounding\nresidual", tot - sum(v for _, v in items))]
    if own:
        fig, ax = plt.subplots(figsize=(W, H))
    run = 0
    for i, (lab, v) in enumerate(items):
        ax.bar(i, v, bottom=run, color=UP if v > 0 else TOP, width=0.6)
        ax.text(i, run + v + (0.06 if v > 0 else -0.06), f"{v:+.2f}", ha="center", va="bottom" if v > 0 else "top", fontsize=fs, color=INK)
        run += v
    ax.bar(len(items), tot, color=OURS, width=0.6)
    ax.text(len(items), tot + 0.06, f"{tot:+.2f}", ha="center", va="bottom", fontsize=fs, color=INK, fontweight="bold")
    ax.set_xticks(range(len(items) + 1)); ax.set_xticklabels([l for l, _ in items] + ["P1 − F4\n(24 days)"], fontsize=fs - 1.5)
    ax.axhline(0, color=EDGE, lw=0.8); ax.set_ylabel("Contribution to P1 − F4 (pts)"); ax.set_ylim(0, 3.2)
    if own:
        save(fig, "f08_waterfall")


# ---------- 16 live replay + waterfall, one figure (paper) ----------
def f16_live_combo():
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(PW, 6.5), gridspec_kw=dict(hspace=0.36))
    f01_live(a1, fs=12)
    f08_waterfall(a2, fs=12)
    r = pd.read_csv(LC / "daily_returns.csv", index_col=0)
    a1.set_xticks(range(0, len(r), 4), [md(d) for d in r.index[::4]], fontsize=11)
    a1.set_xlim(-0.5, len(r) + 10)
    for t in a1.texts:
        x, y = t.get_position()
        label = t.get_text()
        if label.startswith("Nov 16"):
            t.set_text("Nov 16")
            t.set_position((x, -23))
            t.set_va("bottom")
        else:
            series, offset = ("P1", 1.5) if label.startswith("With") else (
                ("E0", -1.5) if label.startswith("Benchmark") else ("F4", 0))
            value = label.splitlines()[0].split()[-1]
            t.set_text(f"{series}  {value}")
            t.set_position((x+0.4, y+offset))
    a2.set_xticklabels(["3037\nblocked", "1303\nblocked", "5274\nadded", "2301\nadded",
                        "Other\nchanges", "Residual", "P1 − F4"], fontsize=10.5)
    for t in a1.texts + a2.texts:
        t.set_text(t.get_text().replace("-", "−"))
    save(fig, "f16_live_combo")


# ---------- 9 was it luck ----------
def f09_luck():
    # 12/17 依第三輪審查改 24 日版：開發 50 季整季 P1−F4 vs 比賽重播 +1.35
    d = pd.read_csv(D / "e3e4/dev_seasons.csv", encoding="utf-8-sig").pivot(index="season", columns="strategy", values="ret")
    v = (d.P1 - d.F4) * 100; case = 1.35
    fig, ax = plt.subplots(figsize=(W, 4.2))
    ax.hist(v, bins=np.arange(-4.5, 4.75, 0.5), color=E0, edgecolor=EDGE)
    ax.axvline(case, color=TOP, lw=2.5); ax.axvline(0, color=EDGE, lw=1)
    k = int((v >= case).sum())
    ax.text(case + 0.12, ax.get_ylim()[1] * 0.9, f"Contest replay (24 days)\n+1.35 pts: only {k} of {len(v)} seasons\nreached this", color=INK, fontsize=11.5, va="top")
    ax.set_xlim(-2.5, 4.75); ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax.set_xlabel("P1 − F4 over each 24-day development season, 2020–24 (pts)"); ax.set_ylabel("Seasons")
    save(fig, "f09_luck")


# ---------- 10 rank ----------
def f10_rank():
    lb = pd.read_csv(D / "live_cf/leaderboard_1127.csv")
    re = pd.read_csv(LC / "rank_estimate.csv").set_index("case")
    fig, ax = plt.subplots(figsize=(W, 4.4))
    ax.scatter(lb["rank"], lb.ret_pct, s=12, color=E0, edgecolor=EDGE, lw=0.5)
    ax.scatter(re.loc["real_leaderboard", "rank"], re.loc["real_leaderboard", "ret"], s=130, color=OURS, zorder=4, marker="D")
    ax.scatter(re.loc["P1_sim", "rank"], re.loc["P1_sim", "ret"], s=130, color=TOP, zorder=4)
    ax.annotate("Our fund: 117th of 346\n(−15.52%)", (117, -15.52), xytext=(68, -15.9), fontsize=11.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=EDGE))
    ax.annotate("With P1 gate: ≈89th\n(−14.25%, estimate)", (89, -14.25), xytext=(30, -14.4), fontsize=11.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=EDGE))
    ax.set_xlabel("Final rank (top 129 of 346 shown)"); ax.set_ylabel("24-day return (%)")
    save(fig, "f10_rank")


# ---------- 11 walk-forward factor re-selection (P1 funnel, past data only) ----------
def f11_wf():
    m = pd.read_csv(ROOT / "competition/outputs/p3/fold_manifest.csv")
    rows = [("DY", "Dividend yield"), ("F_HOLD", "Foreign holding"), ("CNTD60", "60-day trend"), ("REV_YOY_Z", "Revenue surprise"),
            ("RSQR60", "Trend fit (R², 60d)"), ("MOM_12_1", "12-month momentum")]
    cols = list(m.fold)
    sel = {f: set(str(x).split(";")) if isinstance(x, str) else set() for f, x in zip(m.fold, m.final_factors)}
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for j, c in enumerate(cols):
        for i, (k, _) in enumerate(rows):
            on = k in sel[c]
            fc = (OURS if j == len(cols) - 1 else UP) if on else "white"
            ax.add_patch(plt.Rectangle((j, -i - 1), 0.92, 0.84, fc=fc, ec=EDGE, lw=0.6))
        if not sel[c]:
            ax.text(j + 0.46, -3.6, "none\n(fallback)", ha="center", va="center", fontsize=9.5, color=MUTED)
    ax.set_xlim(-0.05, len(cols)); ax.set_ylim(-len(rows) - 0.1, 0.1)
    ax.set_xticks([j + 0.46 for j in range(len(cols))])
    ax.set_xticklabels([c if c[0] == "2" and len(c) == 4 else "F4\n(data to 2024)" for c in cols], fontsize=10.5)
    ax.set_yticks([-i - 0.58 for i in range(len(rows))]); ax.set_yticklabels([n for _, n in rows], fontsize=10.5)
    ax.tick_params(length=0); [sp.set_visible(False) for sp in ax.spines.values()]
    ax.set_xlabel("Test year (funnel re-run on data before it)", fontsize=10.5)
    save(fig, "f11_wf")


# ---------- 12 factor funnel, five steps (counts: progress_report_1/簡報內容_詳細版.md) ----------
def f12_funnel():
    # Show the decisions, not intermediate counts from different screening runs.
    stages = [
        ("271", "Register candidates", "Record the expected sign and rationale."),
        ("", "Screen for signal and turnover", "Drop weak or unstable rankings."),
        ("", "Correct for multiple tests", "Use Holm or Benjamini–Hochberg."),
        ("", "Remove overlap", "Keep factors that add information."),
        ("F4", "Check stability and trading costs", "Keep one tradable factor per family."),
    ]
    fig, ax = plt.subplots(figsize=(PW, 3.05))
    ax.axis("off")
    for i, (label, action, detail) in enumerate(stages):
        # The taper illustrates filtering. Its width does not encode counts.
        half = 0.14 - 0.018 * i
        ax.fill([0.15-half, 0.15+half, 0.15+half-0.015, 0.15-half+0.015],
                [-i+0.43, -i+0.43, -i-0.43, -i-0.43], color=UP if i < 4 else OURS, lw=0)
        ax.text(0.15, -i, label, ha="center", va="center", color="white", fontsize=15, weight="bold")
        ax.text(0.33, -i+0.18, action, va="center", fontsize=13, weight="bold", color=INK)
        ax.text(0.33, -i-0.21, detail, va="center", fontsize=12, color=MUTED)
    ax.set(xlim=(0, 1), ylim=(-4.5, 0.5))
    save(fig, "f12_funnel")


# ---------- 13 ranking accuracy vs portfolio outcome (paper Table 6, 2020–24, 48 seasons) ----------
def f13_models():
    pts = [("F4", .051, 1.99, 1.35, OURS), ("LightGBM", .055, 0.38, 5.89, E0),
           ("Ensemble", .064, 1.38, 3.35, E0), ("Funnel re-run\nyearly", .037, 1.53, 1.30, UP)]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.axhline(1.28, color=E0LINE, ls="--", lw=1.2)
    ax.text(0.0335, 1.21, "E0 benchmark 1.28%", fontsize=11, color=MUTED, va="top")
    off = {"F4": (0.0012, 0.06), "LightGBM": (0.0012, 0.0), "Ensemble": (-0.0012, 0.12), "Funnel re-run\nyearly": (0.0012, 0.05)}
    for name, ic, ret, to, c in pts:
        ax.scatter(ic, ret, s=60 + 70 * to, color=c, edgecolor=EDGE, lw=0.8, zorder=3)
        dx, dy = off[name]
        ax.text(ic + dx, ret + dy, f"{name}\nturnover {to:.2f}", fontsize=11, color=INK,
                ha="right" if dx < 0 else "left", va="bottom" if dy > 0 else "center")
    ax.set_xlim(0.032, 0.070); ax.set_ylim(0, 2.45)
    ax.set_xlabel("Rank IC with 5-day return (higher = more accurate)")
    ax.set_ylabel("Net return per season (%)")
    save(fig, "f13_models")


# ---------- 14 graph and text mining results (research/05 圖譜有效性報告; research/04 README trial 6) ----------
def f14_graph_text():
    fig = plt.figure(figsize=(PW, 6.6), layout="constrained")
    sf1, sf2 = fig.subfigures(2, 1, height_ratios=[1, 1.15], hspace=0.06)   # 兩格各自排版，(a) 不會被 (b) 的長標籤推向右
    a1 = sf1.subplots(); a2 = sf2.subplots()
    g = [("1-day", 0.0061, 1.95, False), ("5-day", 0.0163, 3.52, True), ("20-day", 0.0037, 0.30, False),
         ("5-day, reports\nfrom 2012", 0.0117, 2.71, False)]
    for i, (lab, b, t, ok) in enumerate(g):
        se = b / t
        c = OURS if ok else E0
        a1.bar(i, b * 100, color=c, edgecolor=EDGE, width=0.6)
        a1.errorbar(i, b * 100, yerr=1.96 * se * 100, color=INK, capsize=4, lw=1)
        a1.text(i, (b + 1.96 * se) * 100 + 0.12, f"t = {t:.2f}", ha="center", fontsize=11, color=INK)
    a1.axhline(0, color=EDGE, lw=0.8)
    a1.set_xticks(range(len(g))); a1.set_xticklabels([x[0] for x in g], fontsize=11)
    a1.set_ylabel("Slope ×100 (95% CI)"); sf1.suptitle("(a) Graph: customer return → supplier", fontsize=12.5, x=0.01, ha="left")
    ev = [("Disposition / attention", 489, -0.83, 0.28, True), ("Share buyback", 179, 0.78, 0.37, False),
          ("Media clarification", 534, -0.38, 0.22, False), ("Asset transaction", 1127, -0.19, 0.12, False),
          ("Board resolution", 1986, 0.17, 0.11, False), ("Guarantee / loan", 566, -0.25, 0.22, False),
          ("Litigation / penalty", 44, 0.66, 0.77, False)]
    y = np.arange(len(ev))[::-1]
    for yi, (lab, n, m, se, ok) in zip(y, ev):
        a2.errorbar(m, yi, xerr=1.96 * se, fmt="o", color=TOP if ok else E0LINE, ms=6, capsize=3, lw=1.2)
    a2.axvline(0, color=EDGE, lw=0.8)
    a2.set_yticks(y); a2.set_yticklabels([f"{e[0]} (n={e[1]})" for e in ev], fontsize=11)
    a2.set_xlabel("5-day excess return after filing (%, 95% CI)", fontsize=11.5)
    sf2.suptitle("(b) Text: exchange filings", fontsize=12.5, x=0.01, ha="left")
    save(fig, "f14_graph_text")


# ---------- 15 AI event-layer audit (progress_report_2/figures f06_funnel) ----------
def f15_ai_audit():
    labs = ["Candidate stock-days", "With new evidence", "  of which official filings", "  in the rule's list of severe events",
            "AI wrote an assessment", "AI judged it negative", "Action proposed", "Orders changed"]
    vals = [480, 407, 107, 0, 40, 5, 0, 0]
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    y = list(range(len(vals)))[::-1]
    ax.barh(y, vals, color=[OURS, OURS, OURS, TOP, UP, UP, TOP, TOP], height=0.62)
    for yi, v, l in zip(y, vals, labs):
        ax.text(v + 6, yi, f"{v}" + (" (+2 undecided)" if l.startswith("AI judged") else ""), va="center", fontsize=11.5, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(labs, fontsize=11.5); ax.set_xlim(0, 560); ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Stock-days (12 working days × 40 candidates)", fontsize=11.5)
    save(fig, "f15_ai_audit")


if __name__ == "__main__":
    if len(sys.argv) > 2:   # 只畫指定的圖：make_figures.py paper f12_funnel f13_models
        for n in sys.argv[2:]:
            globals()[n]()
        sys.exit()
    for f in [f00_pipeline, f01_live, f02_p1, f03_e1, f04_e2, f05_e5, f06_e3, f07_e4, f08_waterfall, f09_luck, f10_rank, f11_wf,
              f12_funnel, f13_models, f14_graph_text, f15_ai_audit, f16_live_combo]:
        f()
