r"""
月營收方向題判定（PREREG.md）。10 月營收公布齊之後才跑（11/10 晚上快照 → 可用日 11/11）：
  python -X utf8 revtest\evaluate.py
→ reports\verdict.md、metrics.json、predictions.csv
"""
from __future__ import annotations
import os, subprocess, sys
import numpy as np, pandas as pd
import scipy.stats as SS

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import build as B  # noqa: E402

EVAL_ASOF = "2026-11-16"          # 原訂 11-11；當天官方 OpenAPI 只有 49 檔 10 月營收，改用 11-16 快照（答案同為實際 10 月營收）
MIN_COVER = 137                       # 原訂 145；11 家金控＋6919、3718 的 10 月營收不在官方 OpenAPI 營收資料（9 月以前靠 TEJ），依 PREREG「答案算不出就排除」
OUT = os.path.join(HERE, "reports")
PY = sys.executable


def mcnemar(ai: pd.Series, base: pd.Series, y: pd.Series) -> dict:
    a, b = ai == y, base == y
    n10, n01 = int((a & ~b).sum()), int((~a & b).sum())
    p = float(SS.binomtest(n10, n10 + n01, 0.5, alternative="greater").pvalue) if n10 + n01 else float("nan")
    return dict(ai_only=n10, base_only=n01, p=p)


def table(tag: str, rev: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a in B.ASOFS:
        fx = C.jload(os.path.join(HERE, "runs", tag, a, "fixed.json"))
        if fx is None:
            raise SystemExit(f"{tag} {a} 還沒跑")
        tb = B.truth_and_baselines(rev, a)
        for c, r in tb.iterrows():
            p = fx["pred"].get(c)
            rows.append(dict(tag=tag, asof=a, month=fx["target_month"], code=c, ok=bool(r.ok), z_t=r.z_t, z_1=r.z_1, y=bool(r.y),
                             b1=bool(r.b1), b2=bool(r.b2), ai=(p["dir"] == "up") if p else np.nan, conf=p["conf"] if p else np.nan))
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> dict:
    d = df[df.ok & df.ai.notna()].copy()
    d["ai"] = d.ai.astype(bool)
    hit = lambda s: float((d[s] == d.y).mean())
    R = dict(n=len(d), excluded=int((~df.ok).sum()), hit_ai=hit("ai"), hit_b1=hit("b1"), hit_b2=hit("b2"),
             hit_all_up=float(d.y.mean()), vs_b1=mcnemar(d.ai, d.b1, d.y), vs_b2=mcnemar(d.ai, d.b2, d.y))
    R["by_month"] = {m: dict(n=len(g), ai=float((g.ai == g.y).mean()), b1=float((g.b1 == g.y).mean()), b2=float((g.b2 == g.y).mean()),
                             up_rate=float(g.y.mean())) for m, g in d.groupby("month")}
    R["by_conf"] = {int(k): dict(n=len(g), ai=float((g.ai == g.y).mean()), b1=float((g.b1 == g.y).mean())) for k, g in d.groupby("conf")}
    R["agree_b1"] = float((d.ai == d.b1).mean())
    return R


def run_checks(tag: str) -> dict:
    q = qok = tp = 0
    for a in B.ASOFS:
        fx = C.jload(os.path.join(HERE, "runs", tag, a, "fixed.json"))
        q += fx["stats"]["quotes"]; qok += fx["stats"]["quotes_ok"]; tp += len(fx["tool_problems"])
    return dict(quotes=q, quotes_ok=qok, quote_rate=qok / q if q else 1.0, tool_problems=tp)


def main():
    rev = B.rev_all(EVAL_ASOF)
    cover = rev[rev.ym == pd.Timestamp("2026-10-01")].code.nunique()
    if cover < MIN_COVER:
        raise SystemExit(f"10 月營收只有 {cover} 檔公布（需 ≥ {MIN_COVER}），先不判定；刪掉 cache\\rev_{EVAL_ASOF}.pkl 後再跑")
    p = subprocess.run([PY, "-X", "utf8", "-m", "pytest", "-q", os.path.join(C.AI, "tests", "test_revtest.py")], capture_output=True, text=True, cwd=C.AI)
    leak_ok = p.returncode == 0
    R = dict(oct_cover=cover, leak_tests_pass=leak_ok, leak_tail=p.stdout.strip().splitlines()[-1:] if p.stdout else [])
    dfs = []
    for tag in ("sonnet", "opus"):
        if not os.path.exists(os.path.join(HERE, "runs", tag, B.ASOFS[-1], "fixed.json")):
            continue
        df = table(tag, rev); dfs.append(df)
        R[tag] = summarize(df) | run_checks(tag)
    s = R["sonnet"]
    R["verdict"] = dict(
        vs_b1=s["hit_ai"] > s["hit_b1"] and s["vs_b1"]["p"] < 0.05,
        vs_b2=s["hit_ai"] > s["hit_b2"] and s["vs_b2"]["p"] < 0.05,
        quotes=s["quote_rate"] >= 0.95, tools=s["tool_problems"] == 0, leak=leak_ok)
    R["verdict"]["pass"] = all(R["verdict"].values())
    os.makedirs(OUT, exist_ok=True)
    pd.concat(dfs).to_csv(os.path.join(OUT, "predictions.csv"), index=False, encoding="utf-8-sig")
    C.jdump(R, os.path.join(OUT, "metrics.json"))
    write_md(R)
    print(open(os.path.join(OUT, "verdict.md"), encoding="utf-8").read())


def write_md(R):
    pc = lambda x: f"{x * 100:.1f}%"
    v = R["verdict"]
    L = [f"# 月營收方向題判定：{'通過' if v['pass'] else '未通過'}", "",
         f"> 依 PREREG.md（跑之前寫死）。10 月營收公布 {R['oct_cover']} 檔；防偷看測試 {'全過' if R['leak_tests_pass'] else '失敗'}。", "",
         "| | Sonnet 5.5（判定） | Opus 5.5（參考） |", "|---|---|---|"]
    tags = [t for t in ("sonnet", "opus") if t in R]
    g = lambda k, f=lambda x: x: " | ".join(f(R[t][k]) if t in R else "—" for t in ("sonnet", "opus"))
    L += [f"| 樣本（排除） | " + " | ".join(f"{R[t]['n']}（{R[t]['excluded']}）" if t in R else "—" for t in ("sonnet", "opus")) + " |",
          f"| AI 命中率 | {g('hit_ai', pc)} |",
          f"| B1 延續（四因子營收因子方向） | {g('hit_b1', pc)} |",
          f"| B2 三月平均 | {g('hit_b2', pc)} |",
          f"| 全猜 up | {g('hit_all_up', pc)} |",
          "| AI vs B1：AI 對 B1 錯／B1 對 AI 錯，p | " + " | ".join(f"{R[t]['vs_b1']['ai_only']}／{R[t]['vs_b1']['base_only']}，{R[t]['vs_b1']['p']:.3f}" if t in R else "—" for t in ("sonnet", "opus")) + " |",
          "| AI vs B2 | " + " | ".join(f"{R[t]['vs_b2']['ai_only']}／{R[t]['vs_b2']['base_only']}，{R[t]['vs_b2']['p']:.3f}" if t in R else "—" for t in ("sonnet", "opus")) + " |",
          f"| AI 與 B1 方向相同的比例 | {g('agree_b1', pc)} |",
          "| 引用成立 | " + " | ".join(f"{R[t]['quotes_ok']}/{R[t]['quotes']}" if t in R else "—" for t in ("sonnet", "opus")) + " |",
          f"| 工具違規 | {g('tool_problems', str)} |", "",
          "## 判定條件（Sonnet）", "",
          f"- 贏 B1 且 p < 0.05：{'✓' if v['vs_b1'] else '✗'}",
          f"- 贏 B2 且 p < 0.05：{'✓' if v['vs_b2'] else '✗'}",
          f"- 引用成立率 ≥ 95%：{'✓' if v['quotes'] else '✗'}；工具違規 0：{'✓' if v['tools'] else '✗'}；防偷看：{'✓' if v['leak'] else '✗'}", ""]
    for t in tags:
        L += [f"## {t} 各月", "", "| 月份 | 樣本 | AI | B1 | B2 | 實際 up 比例 |", "|---|---|---|---|---|---|"]
        L += [f"| {m} | {x['n']} | {pc(x['ai'])} | {pc(x['b1'])} | {pc(x['b2'])} | {pc(x['up_rate'])} |" for m, x in R[t]["by_month"].items()]
        L += ["", f"{t} 依信心：" + "；".join(f"conf {k}：{x['n']} 檔，AI {pc(x['ai'])}、B1 {pc(x['b1'])}" for k, x in R[t]["by_conf"].items()), ""]
    open(os.path.join(OUT, "verdict.md"), "w", encoding="utf-8").write("\n".join(L))


if __name__ == "__main__":
    main()
