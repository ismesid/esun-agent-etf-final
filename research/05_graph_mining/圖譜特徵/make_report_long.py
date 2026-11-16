"""Turn 多關係圖檢定結果_v1.json and the daily slopes into the tables of 多關係圖檢定結果_v1.md, and check that the
hashes the run recorded are the ones in 預登記_圖特徵檢定_v1.md. Tables only; the reading is written by hand
below the generated part, after the numbers are seen.

    py -3.14 make_report_long.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).parent
SPECIAL = {"supply_down", "supply_up", "group_peer", "io_chain", "tech_peer", "text_peer", "supply_down_w", "supply_up_w"}


def fmt(x, nd=3, sign=True):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def mt(m: pd.Series) -> tuple[float, float, int]:
    m = m.dropna()
    if len(m) < 3:
        return float("nan"), float("nan"), len(m)
    t = m.mean() / (m.std() / np.sqrt(len(m)))
    return float(m.mean()), float(t), len(m)


def main() -> None:
    res = json.loads((HERE / "多關係圖檢定結果_v1.json").read_text(encoding="utf-8"))
    S, T = res["summary"], res["tests"]
    slopes = pd.read_csv(HERE / "多關係圖檢定_每日斜率_v1.csv", index_col=0, parse_dates=True)
    reg = (HERE / "預登記_圖特徵檢定_v1.md").read_text(encoding="utf-8")
    reg_hashes = set(re.findall(r"`([0-9a-f]{64})`", reg))
    run_hashes = S["hashes"]
    mismatch = {k: v for k, v in run_hashes.items() if v not in reg_hashes and k not in ("sector",)}
    sector_ok = run_hashes.get("sector") in reg_hashes
    L = ["# 多關係圖特徵檢定 v1 結果", "",
         "> 依 [預登記_圖特徵檢定_v1.md](預登記_圖特徵檢定_v1.md) 執行；本檔的**表格由 `make_report_long.py` 從結果檔產生**，「解讀」另外手寫。", "",
         "## 0. 執行是否照登記", "",
         f"- 結果檔記錄的 {len(run_hashes)} 個雜湊，與登記相同的有 {len(run_hashes) - len(mismatch) - (0 if sector_ok else 1)} 個"
         + ("；**全部一致**。" if not mismatch and sector_ok else f"；**不一致：{sorted(mismatch)}{'' if sector_ok else ' sector'}**。"),
         f"- N_trials 合計 {S['n_trials_total']}；團隊層級單項門檻 p < {S['team_threshold']:.4f}；耗時 {S['seconds']} 秒。", "",
         "## 1. 主結果（每項的邊際斜率）", "",
         "斜率＝特徵標準化排名對 5 日標籤標準化排名的斜率（控制自己 1／5／20 日殘差與同業 1 日殘差）；t、p 為月平均的 t 檢定。",
         "「兩半期」＝2013–2018／2019–2024 的月平均斜率。IC＝未控制的普通 Rank IC（描述用）。", "",
         "| 檢定 | 角色 | 邊數 | 每日檔數 | 月數 | 斜率 | t | p | Holm p | 置換 p | 兩半期 | IC | MDE | 通過 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    order = ["supply_down", "supply_up", "group_peer", "io_chain", "tech_peer", "text_peer", "supply_down_w", "supply_up_w"]
    for n in order:
        r = T[n]
        ok = "✅" if r.get("useful") else ("—" if r["role"] != "confirm" else "✗")
        if not r["evaluable"]:
            ok = "不可評估"
        L.append(f"| {n} | {r['role']} | {r['edges']:,} | {r['coverage']:.0f} | {r['months']} | {fmt(r['slope'], 4)} | {fmt(r['t'], 2)} | "
                 f"{fmt(r['p'], 4, False)} | {fmt(r.get('p_holm'), 4, False)} | {fmt(r.get('p_perm'), 3, False)} | "
                 f"{fmt(r['h1'], 4)}／{fmt(r['h2'], 4)} | {fmt(r['ic'], 4)} | {fmt(r['mde'], 4, False)} | {ok} |")
    L += ["", f"- 「圖有用」（驗證項至少 1 項單項通過）：**{S['graph_useful']}**；「供應鏈圖有用」：**{S['supply_useful']}**。",
          "- 單項通過＝可評估 ∧ Holm p<0.05 ∧ 斜率>0 ∧ 置換 p<0.05 ∧ 兩半期斜率皆>0。", "",
          "| 檢定 | 達團隊層級（p<門檻） | Holm | 置換 | 兩半期 |", "|---|---|---|---|---|"]
    for n in order[:5]:
        r = T[n]
        L.append(f"| {n} | {r['pass_team_wide']} | {r['pass_holm']} | {r['pass_perm']} | {r['pass_halves']} |")

    L += ["", "## 2. 權重對照（占比加權 − 等權的月差）", "", "| 對照 | 月差平均 | t | p | 月數 |", "|---|---|---|---|---|"]
    for n in ("supply_down_w", "supply_up_w"):
        d = T[n]["paired_vs_equal"]
        L.append(f"| {n} − {T[n].get('vs', n[:-2])} | {fmt(d['mean'], 5)} | {fmt(d['t'], 2)} | {fmt(d['p'], 3, False)} | {d['months']} |")

    L += ["", "## 3. 分期描述（同一次執行的拆分，不構成新檢定）", "",
          "登記 §1 說 2013–2022 要單獨回報（2023–2024 與段 1 重疊）。月平均斜率與 t：", "",
          "| 檢定 | 2013–2018 | 2019–2022 | 2023–2024 | 2013–2022 |", "|---|---|---|---|---|"]
    for n in order:
        s = slopes[n].dropna()
        m = s.groupby(s.index.to_period("M")).mean()
        cells = []
        for lo, hi in (("2013-01", "2018-12"), ("2019-01", "2022-12"), ("2023-01", "2024-12"), ("2013-01", "2022-12")):
            mm, tt, k = mt(m[(m.index >= pd.Period(lo)) & (m.index <= pd.Period(hi))])
            cells.append(f"{fmt(mm, 4)}（t {fmt(tt, 2)}，{k} 月）" if k else "—")
        L.append(f"| {n} | " + " | ".join(cells) + " |")

    (HERE / "多關係圖檢定結果_v1.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
