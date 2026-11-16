"""Coverage of the 150 (graph_tier T0) by relations/group/edges.csv -> raw/group/coverage.md (pasted into
the README) and raw/group/coverage_by_node.csv.

For each year Y the check date is Y-07-01 (mid-year); an edge is active when valid_from < date <= valid_to
(or valid_to empty), the same rule as graphfeat.edges.active_mask. A neighbour is "resolved" when the
other end has a node id, and "priced" when it is a Taiwan stock with a month-end market cap in June of Y
(raw/nodedata/market/market_cap_monthly.parquet; after 2024, listed in raw/group/shares.csv at the
latest snapshot) or a node whose ref/node_sources.csv price_source is not none.

Columns of the year table: any resolved neighbour; any priced neighbour; priced neighbour through owns /
through same_group; through a business-group same_group (state groups, notes starting with 公股, left out);
through a business group other than the 台塑 group (grp_1301); how many of the zero-edge nodes (those of the
150 that are on neither end of 圖譜資料/edges.csv) got a priced neighbour.
"""
from __future__ import annotations

import pandas as pd

from group_common import OUT, RAW, ROOT, read_csv

YEARS = list(range(2013, 2027))
FORMOSA = "grp_1301"


def main():
    nodes = read_csv(ROOT / "nodes.csv")
    t0 = sorted(nodes.loc[nodes.graph_tier == "T0", "node_id"])
    nd = read_csv(ROOT / "ref" / "name_dict.csv")
    name = dict(zip(nd.code, nd.name_short))          # listed companies that are not nodes of the graph
    name.update(zip(nodes.node_id, nodes.name))
    base = read_csv(ROOT / "edges.csv")
    zero = sorted(set(t0) - set(base.src) - set(base.dst))
    e = read_csv(OUT / "edges.csv")
    e = e[(e.src != "") & (e.dst != "") & (e.src != e.dst)]
    e["vf"] = pd.to_datetime(e.valid_from)
    e["vt"] = pd.to_datetime(e.valid_to.replace("", None))
    e["state"] = e.notes.str.contains("公股")
    e["gid"] = e.source_page.str.split(" ").str[0].where(e.relation == "same_group", "")
    cap = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    sh = read_csv(RAW / "shares.csv")
    src = read_csv(ROOT / "ref" / "node_sources.csv")
    priced_other = set(src.loc[(src.price_source != "none") & ~src.node_id.str.fullmatch(r"\d{4}"), "node_id"])

    def priced(node: str, year: int) -> bool:
        if node in priced_other:
            return True
        if year <= 2024:
            row = cap[(cap.index.year == year) & (cap.index.month == 6)]
            return node in row.columns and row[node].notna().any()
        ym = "2025-12" if year == 2025 else "2026-09"
        return ((sh.ym == ym) & (sh.code == node)).any()

    rows, per_node = [], []
    for y in YEARS:
        d = pd.Timestamp(f"{y}-07-01")
        a = e[(e.vf < d) & (e.vt.isna() | (d <= e.vt))]
        nb = {}
        for s, t, rel, st, gid in zip(a.src, a.dst, a.relation, a.state, a.gid):
            kind = "owns" if rel == "owns" else ("state" if st else "biz")
            nb.setdefault(s, set()).add((t, kind, gid))
            nb.setdefault(t, set()).add((s, kind, gid))
        cnt = dict(any=0, priced=0, owns=0, same_group=0, biz=0, biz_not_formosa=0, zero_priced=0)
        for i in t0:
            ns = nb.get(i, set())
            p = {x for x in ns if priced(x[0], y)}
            kinds = {k for _, k, _ in p}
            cnt["any"] += bool(ns)
            cnt["priced"] += bool(p)
            cnt["owns"] += "owns" in kinds
            cnt["same_group"] += bool(kinds & {"biz", "state"})
            cnt["biz"] += "biz" in kinds
            cnt["biz_not_formosa"] += any(k == "biz" and g != FORMOSA for _, k, g in p)
            cnt["zero_priced"] += bool(p) and i in zero
            kinds_of = {}
            for n, k, _ in p:
                kinds_of.setdefault(n, set()).add({"owns": "持股", "state": "公股群", "biz": "集團"}[k])
            via = [f"{n}{name.get(n, '')}({'＋'.join(sorted(ks))})" for n, ks in sorted(kinds_of.items())]
            per_node.append(dict(year=y, node_id=i, name=name.get(i, ""), zero_edge_base=i in zero,
                                 n_neighbors=len({n for n, _, _ in ns}), n_priced=len({n for n, _, _ in p}),
                                 n_priced_nonstate=len({n for n, k, _ in p if k != "state"}),
                                 priced_neighbors="、".join(via)))
        rows.append(dict(year=y, **cnt))
    pn = pd.DataFrame(per_node)
    pn.to_csv(RAW / "coverage_by_node.csv", index=False, encoding="utf-8")
    cov = pd.DataFrame(rows)
    ever = set(pn[(pn.n_priced > 0) & (pn.year <= 2024)].node_id)
    lines = ["| 年（7/1 當日） | 有已解析鄰居 | 有有股價的鄰居 | 經 owns | 經 same_group（含公股群） | 經企業集團（不含公股群） | 經企業集團且不是台塑群 | 原零邊 83 檔中補到 |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r.year} | {r.any} | {r.priced} | {r.owns} | {r.same_group} | {r.biz} | {r.biz_not_formosa} | {r.zero_priced} |"
              for r in cov.itertuples()]
    got = [z for z in zero if z in ever]
    still = [z for z in zero if z not in ever]
    ever_ns = set(pn[(pn.n_priced_nonstate > 0) & (pn.year <= 2024)].node_id)
    only_state = [z for z in got if z not in ever_ns]
    lines += ["", f"原零邊 {len(zero)} 檔中，2013–2024 任一年補到有股價鄰居的：{len(got)} 檔"
              f"（其中只靠公股群、沒有持股或企業集團鄰居的 {len(only_state)} 檔：" + "、".join(f"{z}{name.get(z, '')}" for z in only_state) + "）", "",
              "、".join(f"{z}{name.get(z, '')}" for z in got), "",
              f"2013–2024 都沒有有股價鄰居的（仍為零）：{len(still)} 檔", "",
              "、".join(f"{z}{name.get(z, '')}" for z in still), ""]
    # per zero-edge node: years with a priced neighbour (2013-2026), first such year, neighbours at 2024-07-01
    lines += ["### 原零邊 83 檔逐檔", "",
              "| 節點 | 名稱 | 有股價鄰居的年數（共 14 年） | 最早年 | 2024-07-01 的鄰居（括號：經什麼） |", "|---|---|---|---|---|"]
    for z in zero:
        p = pn[(pn.node_id == z) & (pn.n_priced > 0)]
        nb24 = pn[(pn.node_id == z) & (pn.year == 2024)].priced_neighbors.iloc[0]
        parts = nb24.split("、") if nb24 else []
        nb24 = "、".join(parts[:5]) + (f" 等共 {len(parts)} 檔" if len(parts) > 5 else "")
        lines.append(f"| {z} | {name.get(z, '')} | {len(p)} | {int(p.year.min()) if len(p) else '—'} | {nb24 or '—'} |")
    # holding-company restructurings: edges that sit on the old stock code (same_as_candidates.csv, code_change)
    sa = read_csv(OUT / "same_as_candidates.csv")
    alias = dict(zip(sa.loc[sa.kind == "code_change", "same_as"], sa.loc[sa.kind == "code_change", "node_id"]))
    lines += ["", "### 舊代號併入新節點後（same_as_candidates.csv 的 code_change）", "",
              "| 新節點 | 舊代號 | 7/1 有股價鄰居的年（2013–2026） | 不併入時 |", "|---|---|---|---|"]
    for old_code, new_code in sorted(alias.items(), key=lambda kv: kv[1]):
        if new_code not in t0:
            continue
        years = []
        for y in YEARS:
            d = pd.Timestamp(f"{y}-07-01")
            a = e[(e.vf < d) & (e.vt.isna() | (d <= e.vt))]
            a = a[a.src.isin([old_code, new_code]) | a.dst.isin([old_code, new_code])]
            others = {x for s_, t_ in zip(a.src, a.dst) for x in (s_, t_)} - {old_code, new_code}
            if any(priced(x, y) for x in others):
                years.append(y)
        own = pn[(pn.node_id == new_code) & (pn.n_priced > 0)]
        lines.append(f"| {new_code}{name.get(new_code, '')} | {old_code} | {len(years)} 年（{years[0] if years else '—'}–"
                     f"{years[-1] if years else '—'}） | {len(own)} 年 |")
    (RAW / "coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:22]))


if __name__ == "__main__":
    main()
