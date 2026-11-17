"""第二次進度報告的投影片圖（不呼叫 AI、不讀 04/05 測試集）。
  python make_figures.py        → figures/*.png
04、05 結果圖在 11/19 03:00 後另加（make_figures.py results）。
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
PR2 = HERE.parent
plt.rcParams.update({"font.family": "Microsoft JhengHei", "font.size": 13, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#8a8984", "axes.labelcolor": "#52514e", "xtick.color": "#52514e", "ytick.color": "#52514e",
                     "axes.grid": True, "grid.color": "#e6e5e0", "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "savefig.facecolor": "#fcfcfb", "axes.unicode_minus": False})
OURS, TOP, E0, AQUA, RED, INK, MUTED = "#2a78d6", "#eb6834", "#8a8984", "#1baf7a", "#e34948", "#0b0b0b", "#52514e"
W, H = 12, 6.2


def save(fig, name):
    fig.savefig(HERE / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("寫出", name)


def box(ax, x, y, w, h, title, sub, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03", fc="#ffffff", ec=color, lw=2))
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=14, weight="bold", color=INK)
    ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=11, color=MUTED, wrap=True)


def arrow(ax, x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.6))


def f00_flow():
    """思考流程：結果 → 排名 → AI 做了什麼 → 放寬會怎樣 → 下一步"""
    fig, ax = plt.subplots(figsize=(W, 7)); ax.set_xlim(0, 1); ax.set_ylim(0.1, 1.08); ax.axis("off"); ax.grid(False)
    rows = [
        (0.80, [("① 結果", "01 比賽表現\n賠 12.5% 是誰造成的？", OURS), ("② 排名", "06 排名與同儕\n為什麼第 217 名？", OURS)]),
        (0.47, [("③ AI 實際做了什麼", "02 比賽中的 AI\n有沒有改到委託？", TOP), ("④ 全權交給 AI 呢", "03 AI 全權選股實驗\n結論可信嗎？", TOP)]),
        (0.14, [("⑤ 放寬權限：個股", "04 拿掉規則直接問\n「會漲還是跌」", AQUA), ("⑥ 放寬權限：大盤", "05 讀市場新聞\n調現金比例", AQUA)]),
    ]
    xs = [0.06, 0.40]
    for y, items in rows:
        for (t, s, c), x in zip(items, xs):
            box(ax, x, y, 0.28, 0.17, t, s, c)
        arrow(ax, 0.34, y + 0.085, 0.40, y + 0.085)
    box(ax, 0.75, 0.40, 0.22, 0.30, "⑦ 總結與下一步", "依證據強度排序\n要改模型、組合\n還是 AI 權限？", INK)
    for y in (0.885, 0.555, 0.225):
        arrow(ax, 0.68, y, 0.75, 0.55)
    for y in (0.80, 0.47):
        ax.text(0.37, y - 0.07, "▼", ha="center", color=MUTED, fontsize=14)
    ax.text(0.06, 1.06, "問題鏈：先確認「結果從哪裡來」，再問「AI 有沒有幫上忙」，最後問「放寬權限會不會更好」", fontsize=13, color=MUTED, va="top")
    for y, lab in ((0.80, "結果診斷"), (0.47, "AI 實際貢獻"), (0.14, "替代設計驗證")):
        ax.text(0.005, y + 0.085, lab, rotation=90, va="center", ha="center", fontsize=12, color=MUTED)
    save(fig, "f00_flow")


def f01_bridge():
    """01：E0 → 曝險 → 選股 → 實際（近似拆解，見 01 README 第三節）"""
    steps = [("E0（同規則\n照市值）", -11.97, "total"), ("曝險較低\n（少跌）", +1.6, "d"), ("選股落後", -2.2, "d"), ("我們實際", -12.51, "total")]
    fig, ax = plt.subplots(figsize=(W, H)); run = 0
    for i, (lab, v, kind) in enumerate(steps):
        if kind == "total":
            ax.bar(i, v, color=E0 if i == 0 else OURS, width=0.55); run = v
            ax.text(i, v - 0.4, f"{v:+.2f}%", ha="center", va="top", fontsize=13, color=INK)
        else:
            ax.bar(i, v, bottom=run, color=AQUA if v > 0 else RED, width=0.55)
            ax.text(i, min(run, run + v) - 0.4, f"{v:+.1f}", ha="center", va="top", fontsize=13, color=INK); run += v
    ax.set_xticks(range(len(steps))); ax.set_xticklabels([s[0] for s in steps]); ax.set_ylim(-15.5, 0.5); ax.set_ylabel("累積報酬（%，到 11/16）")
    ax.set_title("我們只比 E0 多輸 0.54 點：曝險較低幫了約 1.6，選股落後約 2.2（近似，相加不完全等於差距）", loc="left", fontsize=15)
    save(fig, "f01_bridge")


def f02_quintile():
    """01 第六節（探索性）：分數五分位與等權前 22 名"""
    labs = ["最低分組", "第 2 組", "第 3 組", "第 4 組", "最高分組", "分數前 22 名\n等權", "E0", "我們"]
    vals = [-16.0, -16.7, -15.4, -12.3, -10.7, -10.3, -12.0, -12.5]
    cols = [E0] * 5 + [AQUA, E0, OURS]
    fig, ax = plt.subplots(figsize=(W, H))
    ax.bar(range(len(vals)), vals, color=cols, width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v - 0.3, f"{v:.1f}%", ha="center", va="top", fontsize=12)
    ax.axvline(4.5, color="#cfcec8", lw=1)
    ax.set_xticks(range(len(vals))); ax.set_xticklabels(labs); ax.set_ylim(-19, 0.5); ax.set_ylabel("比賽期報酬（%）")
    ax.set_title("分數越高跌越少；但我們 22 檔只有 10 檔在分數前 22 名（探索性、只有一期）", loc="left", fontsize=15)
    save(fig, "f02_quintile")


def f03_rank():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0)
    D = D[D.index != "2026-10-28"]  # 10/28 總隊數 659 疑似異常，不畫
    d = [x[5:].replace("-", "/") for x in D.index]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(W, 7.2), sharex=True, gridspec_kw=dict(height_ratios=[1, 1.1]))
    a1.plot(d, D.our_pct * 100, color=OURS, lw=2, marker="o", ms=6); a1.invert_yaxis(); a1.set_ylim(70, 20)
    a1.axhline(50, color=E0, lw=1, ls="--"); a1.text(len(d) - 0.6, 50, "中間", color=MUTED, fontsize=11, va="center")
    a1.set_ylabel("我們的百分位\n（越上面越前）"); a1.set_title("名次跟著大盤走：反彈日升到前 1/3，大跌日掉到中間偏後", loc="left", fontsize=15)
    a1.text(len(d) - 1, D.our_pct.iloc[-1] * 100 + 3, "11/16：第 217／393 名", ha="right", va="top", fontsize=11, color=INK)
    for col, c, lab in (("our_cum", OURS, "我們"), ("e0_cum", E0, "E0"), ("top50_cum", TOP, "第 50 名"), ("top1_cum", "#6250d6", "第 1 名")):
        off = {"我們": -0.7, "E0": 0.7}.get(lab, 0)
        a2.plot(d, D[col], color=c, lw=2); a2.text(len(d) - 0.8, D[col].iloc[-1] + off, lab, color=INK, fontsize=11, va="center")
    a2.axhline(0, color="#cfcec8", lw=1); a2.set_ylabel("累積報酬（%）")
    a2.legend(["我們", "E0", "第 50 名", "第 1 名"], loc="lower left", frameon=False, ncol=4, fontsize=11)
    plt.setp(a2.get_xticklabels(), rotation=0, fontsize=10)
    save(fig, "f03_rank")


def f04_bigdays():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0)
    B = D[D.e0_day <= -3]
    d = [x[5:].replace("-", "/") for x in B.index]
    fig, ax = plt.subplots(figsize=(W, H)); w = 0.26
    for k, (col, c, lab) in enumerate((("e0_day", E0, "E0"), ("our_day", OURS, "我們"), ("top50_day_median", TOP, "前 50 名中位數"))):
        xs = [i + (k - 1) * w for i in range(len(B))]
        ax.bar(xs, B[col], width=w - 0.03, color=c, label=lab)
    ax.set_xticks(range(len(B))); ax.set_xticklabels(d); ax.set_ylabel("單日報酬（%）"); ax.legend(frameon=False, loc="lower left")
    ax.set_title("5 個大跌日合計：我們 -21.2%，前 50 名中位數 -8.4%——落後幾乎都在這幾天", loc="left", fontsize=15)
    save(fig, "f04_bigdays")


def f05_capture():
    s = json.load(open(PR2 / "06_ranking/outputs/summary.json", encoding="utf-8"))
    c = s["capture"]
    fig, ax = plt.subplots(figsize=(W, H)); w = 0.32
    for k, (key, col, lab) in enumerate((("ours_ratio", OURS, "我們"), ("top50_ratio", TOP, "前 50 名中位數"))):
        vals = [c["up_days"][key], c["down_days"][key]]
        xs = [i + (k - 0.5) * w for i in range(2)]
        ax.bar(xs, vals, width=w - 0.03, color=col, label=lab)
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.02, f"{v:.2f}", ha="center", fontsize=13)
    ax.axhline(1, color=E0, ls="--", lw=1); ax.text(1.45, 1.02, "跟大盤一樣＝1", color=MUTED, fontsize=11, ha="right")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["大盤上漲的 5 天：跟漲比例", "大盤下跌的 10 天：跟跌比例"]); ax.set_ylim(0, 1.15)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title(f"前 50 名下跌時只跟跌四成；若沒有選股能力，β 要低於 {s['beta_needed_alpha0']['top50']:.2f} 才進得了前 50（我們 0.86）", loc="left", fontsize=14)
    save(fig, "f05_capture")


def f06_funnel():
    labs = ["候選股票日", "有新證據", "其中有一手公告", "屬於規則列的重大事件", "AI 寫了評估卡", "AI 判斷是利空", "提出動作"]
    vals = [480, 407, 107, 0, 40, 5, 0]
    fig, ax = plt.subplots(figsize=(W, H))
    y = list(range(len(vals)))[::-1]
    ax.barh(y, vals, color=[OURS, OURS, OURS, RED, TOP, TOP, RED], height=0.6)
    for yi, v, l in zip(y, vals, labs):
        ax.text(v + 6, yi, f"{v}" + ("（另 2 張未決）" if l == "AI 判斷是利空" else ""), va="center", fontsize=13)
    ax.set_yticks(y); ax.set_yticklabels(labs); ax.set_xlim(0, 540); ax.grid(axis="y", visible=False); ax.set_xlabel("股票 × 交易日（12 個正常日 × 40 檔候選）")
    ax.set_title("AI 每天都在讀，但證據在規則這一關全部歸零：0 件提案、0 筆委託被改動", loc="left", fontsize=15)
    save(fig, "f06_funnel")


def f07_branch():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, H), gridspec_kw=dict(width_ratios=[1, 1.2]))
    a1.bar([0, 1], [6.0, 3.6], color=[E0, TOP], width=0.55)
    for i, v in enumerate([6.0, 3.6]):
        a1.text(i, v + 0.15, f"+{v:.1f}%", ha="center", fontsize=13)
    a1.set_xticks([0, 1]); a1.set_xticklabels(["四因子規則", "AI 全權選股"]); a1.set_ylabel("回測報酬（7/31～10/21）"); a1.set_ylim(0, 7.2)
    a1.set_title("回測：AI 落後 2.4 點", loc="left")
    a2.barh([1, 0], [2.10, 0.32], color=[RED, E0], height=0.5)
    for yv, v in zip([1, 0], [2.10, 0.32]):
        a2.text(v + 0.04, yv, f"{v:.2f} 點", va="center", fontsize=13)
    a2.set_yticks([1, 0]); a2.set_yticklabels(["交易成本\n（換手 4.7 倍）", "選股本身"]); a2.set_xlim(0, 2.6); a2.grid(axis="y", visible=False)
    a2.set_title("落後的組成：主要是換手成本", loc="left")
    fig.suptitle("全權交給 AI 沒有贏規則；在 IC 0.05 的量級大概沒有額外能力", x=0.02, ha="left", fontsize=15)
    save(fig, "f07_branch")


def f08_cash():
    fig, ax = plt.subplots(figsize=(W, H))
    O = PR2 / "05_market_events/outputs"
    for name, c, lab in (("actual", OURS, "實際"), ("always24", E0, "永遠持有 24% 現金"), ("perfect", AQUA, "每個下跌日都事先知道（天花板）")):
        D = pd.read_csv(O / f"dev_nav_{name}.csv", index_col=0)
        y = [0] + list((D.nav_sim - 1) * 100); x = ["10/27"] + [s[5:].replace("-", "/") for s in D.index]
        ax.plot(x, y, color=c, lw=2, label=lab); ax.text(len(x) - 0.8, y[-1], f"{y[-1]:.1f}%", fontsize=12, va="center")
    ax.axhline(0, color="#cfcec8", lw=1); ax.set_ylabel("累積報酬（%，05 近似算法）"); ax.legend(frameon=False, loc="lower left")
    plt.setp(ax.get_xticklabels(), fontsize=10)
    ax.set_title("就算每個下跌日都事先知道、把現金拉到上限 24%，也只少跌約 5 點（AI 版 11/19 補上）", loc="left", fontsize=14)
    save(fig, "f08_cash")


def f09_where():
    D = pd.read_csv(PR2 / "06_ranking/outputs/daily.csv", index_col=0).iloc[-1]
    items = [("我們實際", D.our_cum, OURS), ("E0", D.e0_cum, E0), ("永遠 24% 現金", -9.39, E0), ("完美預知現金（天花板）", -7.14, AQUA)]
    fig, ax = plt.subplots(figsize=(W, 5.4))
    y = list(range(len(items)))[::-1]
    ax.barh(y, [v for _, v, _ in items], color=[c for *_, c in items], height=0.55)
    for yi, (l, v, _) in zip(y, items):
        ax.text(v - 0.12, yi, f"{v:.2f}%", va="center", ha="right", fontsize=12, color=INK)
    for v, l in ((D.top50_cum, "第 50 名"), (D.top10_cum, "第 10 名"), (D.top1_cum, "第 1 名")):
        ax.axvline(v, color=TOP, ls="--", lw=1.3); ax.text(v + 0.08, -0.55, l, color=INK, ha="left", fontsize=11)
    ax.set_yticks(y); ax.set_yticklabels([l for l, *_ in items]); ax.set_xlim(-14.5, 0); ax.set_ylim(-0.75, len(items) - 0.5); ax.grid(axis="y", visible=False); ax.set_xlabel("到 11/16 累積報酬（%）")
    ax.set_title("調現金的天花板：大約到前 50 名門檻，離前 10 名還很遠", loc="left", fontsize=15)
    save(fig, "f09_where")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "results":
        raise SystemExit("04/05 結果圖：11/19 03:00 後實作")
    for f in (f00_flow, f01_bridge, f02_quintile, f03_rank, f04_bigdays, f05_capture, f06_funnel, f07_branch, f08_cash, f09_where):
        f()
