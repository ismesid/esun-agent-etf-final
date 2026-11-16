"""Common-sense check of the groups -> raw/group/checks.md (summarised in the README).

For each expected family of companies, prints per snapshot which members share a group with the first
code, and which pairs are only linked by the weaker rules (d listed cross-seat, e same chairman).
Also lists groups that mix two names from GROUP_NAMES (possible over-merging).
"""
from __future__ import annotations

import pandas as pd

from group_common import OUT, RAW, read_csv
from group_30_build import GROUP_NAMES

CHECKS = {
    "台塑集團": ["1301", "1303", "1326", "6505", "8046", "2408", "3532"],
    "統一／統一超": ["1216", "2912"],
    "長榮／長榮航": ["2603", "2618"],
    "富邦金／台灣大": ["2881", "3045"],
    "遠東新／遠傳": ["1402", "4904"],
    "緯創／緯穎": ["3231", "6669"],
    "中美晶／環球晶": ["5483", "6488"],
    "鴻海體系": ["2317", "2354", "3481", "4958", "6414", "2328", "3413", "6451"],
    "元大金／元大期": ["2885", "6023"],
    "國泰金": ["2882"],
    "聯電體系": ["2303", "3037", "3034", "3035", "2363", "3014", "6147"],
    "台積電／創意": ["2330", "3443", "5347", "3374", "6789"],
}


def main():
    g = read_csv(OUT / "groups.csv")
    comp = read_csv(RAW / "components.csv")
    lines = []
    for title, codes in CHECKS.items():
        lines.append(f"### {title}（{'、'.join(codes)}）")
        head = codes[0]
        for ym in sorted(g.period.unique()):
            x = g[g.period == ym]
            gid = x.loc[x.node_id == head, "group_id"]
            if gid.empty:
                lines.append(f"- {ym}：{head} 不在任何集團")
                continue
            mem = set(x.loc[x.group_id == gid.iloc[0], "node_id"])
            inside = [c for c in codes if c in mem]
            outside = [c for c in codes[1:] if c not in mem]
            name = x.loc[x.node_id == head, "group_name"].iloc[0]
            lines.append(f"- {ym}：{gid.iloc[0]} {name}；同群 {'、'.join(inside)}"
                         + (f"；不同群 {'、'.join(outside)}" if outside else ""))
        lines.append("")
    names = dict(GROUP_NAMES)
    lines.append("### 同一群含兩個以上已知集團名（可能過度合併）")
    for r in comp.itertuples():
        codes = [m[:4] for m in r.listed.split("、")]
        found = sorted({names[c] for c in codes if c in names})
        if len(found) > 1:
            lines.append(f"- {r.period} {r.group_id}：{'、'.join(found)}｜{r.listed}")
    lines.append("")
    lines.append("### 只靠規則 d／e 連起來的群（2024-12）")
    for r in comp[comp.period == "2024-12"].itertuples():
        rules = {b.rsplit("(", 1)[1][0] for b in r.basis.split("；") if "(" in b}
        if rules and rules <= {"d", "e"}:
            lines.append(f"- {r.group_id} {r.group_name}：{r.listed}｜{r.basis}")
    (RAW / "checks.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
