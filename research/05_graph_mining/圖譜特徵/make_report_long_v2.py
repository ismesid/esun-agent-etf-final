"""Tables for the v2 results, generated from the result JSON and the daily slopes; checks that the hashes the run recorded
are the ones written in the registration. Tables only: the reading is hand-written in a separate file, so rerunning this
never overwrites it (v1's generator rewrote the reading - that is why the output here is a different file).

    py -3.14 make_report_long_v2.py            -> 多關係圖檢定結果_v2_自動表.md           (T1-T4)
    py -3.14 make_report_long_v2.py supply     -> 多關係圖檢定結果_v2_供應_自動表.md       (T5, T6)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
MODES = {
    "main": dict(tag="v2", reg="預登記_圖特徵檢定_v2.md", title="多關係圖特徵檢定 v2（產業動能的替代解釋）",
                 v1_pairs={"T1_tech_allsector": "tech_peer", "T2_group_allsector": "group_peer"}),
    "supply": dict(tag="v2_供應", reg="預登記_圖特徵檢定_v2_供應.md", title="多關係圖特徵檢定 v2：供應邊擴大與 text_peer",
                   v1_pairs={"T5_supply_down_pooled": "supply_down", "T6_text_peer": "text_peer"}),
}


def fmt(x, nd=3, sign=True):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def mt(m: pd.Series) -> tuple[float, float, int]:
    m = m.dropna()
    if len(m) < 3:
        return float("nan"), float("nan"), len(m)
    return float(m.mean()), float(m.mean() / (m.std() / np.sqrt(len(m)))), len(m)


def main(mode: str) -> None:
    cfg = MODES[mode]
    res = json.loads((HERE / f"多關係圖檢定結果_{cfg['tag']}.json").read_text(encoding="utf-8"))
    S, T = res["summary"], res["tests"]
    slopes = pd.read_csv(HERE / f"多關係圖檢定_每日斜率_{cfg['tag']}.csv", index_col=0, parse_dates=True)
    v1 = json.loads((HERE / "多關係圖檢定結果_v1.json").read_text(encoding="utf-8"))["tests"]
    reg_hashes = set(re.findall(r"`([0-9a-f]{64})`", (HERE / cfg["reg"]).read_text(encoding="utf-8")))
    bad = sorted(k for k, v in S["hashes"].items() if v not in reg_hashes)
    names = list(T)
    L = [f"# {cfg['title']}：結果表（自動產生）", "",
         f"> 依 [{cfg['reg']}]({cfg['reg']}) 執行；本檔由 `make_report_long_v2.py` 從結果檔產生，**會整檔重寫**。手寫解讀在 `多關係圖檢定結果_{cfg['tag']}.md`。", "",
         "## 0. 執行是否照登記", "",
         f"- 結果檔記錄 {len(S['hashes'])} 個雜湊，登記中找得到的有 {len(S['hashes']) - len(bad)} 個"
         + ("；**全部一致**。" if not bad else f"；**不一致：{bad}**。"),
         f"- N_trials 合計 {S['n_trials_total']}；團隊層級單項門檻 p < {S['team_threshold']:.5f}；耗時 {S['seconds']} 秒。", "",
         "## 1. 主結果", "",
         "斜率＝特徵標準化排名對 5 日標籤標準化排名的邊際斜率；t、p 為月平均的 t 檢定。「兩半期」＝2013–2018／2019–2024 的月平均斜率。",
         "MDE＝2.8×月斜率標準誤。「每日檔數」＝有迴歸資格的股票平均數。", "",
         "| 檢定 | 邊數 | 每日檔數 | 月數 | 斜率 | t | p | Holm p | 置換 p | 兩半期 | IC | MDE | 達團隊門檻 | 通過 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in names:
        r = T[n]
        ok = "不可評估" if not r["evaluable"] else ("✅" if r["useful"] else "✗")
        L.append(f"| {n} | {r['edges']:,} | {r['mean_n']:.0f} | {r['months']} | {fmt(r['slope'], 4)} | {fmt(r['t'], 2)} | {fmt(r['p'], 4, False)} | "
                 f"{fmt(r.get('p_holm'), 4, False)} | {fmt(r['p_perm'], 3, False)} | {fmt(r['h1'], 4)}／{fmt(r['h2'], 4)} | "
                 f"{fmt(r['ic'], 4)} | {fmt(r['mde'], 4, False)} | {r['pass_team_wide']} | {ok} |")
    L += ["", "- 單項通過＝可評估 ∧ Holm p<0.05 ∧ 斜率>0 ∧ 置換 p<0.05 ∧ 兩半期斜率皆>0" + ("（T5 另加：T0 子集斜率>0）。" if mode == "supply" else "。"), ""]

    L += ["## 2. 與 v1 同名項目並列（v1 為凍結結果，不因 v2 改判）", "",
          "| v2 | v1 項目 | v1 斜率 | v1 t | v1 MDE | v2 斜率 | v2 t | v2 MDE |", "|---|---|---|---|---|---|---|---|"]
    for n, old in cfg["v1_pairs"].items():
        if n in T and old in v1:
            a, b = v1[old], T[n]
            L.append(f"| {n} | {old} | {fmt(a['slope'], 4)} | {fmt(a['t'], 2)} | {fmt(a['mde'], 4, False)} | {fmt(b['slope'], 4)} | {fmt(b['t'], 2)} | {fmt(b['mde'], 4, False)} |")
    L.append("")
    if mode == "supply" and "t0_only" in T.get("T5_supply_down_pooled", {}):
        z = T["T5_supply_down_pooled"]["t0_only"]
        L += ["## 3. T5 的 T0 子集（登記要求的一致性檢查）", "",
              "| 子集 | 每日檔數 | 斜率 | t | 兩半期 |", "|---|---|---|---|---|",
              f"| pooled | {T['T5_supply_down_pooled']['mean_n']:.0f} | {fmt(T['T5_supply_down_pooled']['slope'], 4)} | {fmt(T['T5_supply_down_pooled']['t'], 2)} | "
              f"{fmt(T['T5_supply_down_pooled']['h1'], 4)}／{fmt(T['T5_supply_down_pooled']['h2'], 4)} |",
              f"| 只有 T0 | {z['mean_n']:.0f} | {fmt(z['slope'], 4)} | {fmt(z['t'], 2)} | {fmt(z['h1'], 4)}／{fmt(z['h2'], 4)} |", ""]

    L += [f"## {4 if mode == 'supply' else 3}. 分期描述（同一次執行的拆分，不構成新檢定）", "",
          "| 檢定 | 2013–2018 | 2019–2022 | 2023–2024 | 2013–2022 |", "|---|---|---|---|---|"]
    for n in names:
        s = slopes[n].dropna()
        m = s.groupby(s.index.to_period("M")).mean()
        cells = []
        for lo, hi in (("2013-01", "2018-12"), ("2019-01", "2022-12"), ("2023-01", "2024-12"), ("2013-01", "2022-12")):
            mm, tt, k = mt(m[(m.index >= pd.Period(lo)) & (m.index <= pd.Period(hi))])
            cells.append(f"{fmt(mm, 4)}（t {fmt(tt, 2)}，{k} 月）" if k else "—")
        L.append(f"| {n} | " + " | ".join(cells) + " |")
    out = HERE / f"多關係圖檢定結果_{cfg['tag']}_自動表.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main("supply" if "supply" in sys.argv[1:] else "main")
