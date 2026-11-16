"""整合步驟 3：逐年覆蓋。2013–2024 每年 7/1，T0 150 檔各有沒有「有股價的鄰居」，按關係種類分開算。

鄰居＝當日有效（valid_from < t ≤ valid_to，valid_to 空白＝仍有效）、且兩端都有 id 的邊的另一端。
「有股價」＝Priced 類別（台股當年 6 月底有市值，或 ref/node_sources.csv 的 price_source 不是 none）。

三種口徑（由嚴到寬）：id（原 id）、eq（併入改制換代號／改名的等價代號）、eq+parent（再把子公司→上市母公司候選當替身，上界不是估計）。

關係種類（只算 in_default=Y 的邊，除了 supply_unfiltered）：
supply；supply_nonfin（再排除年報借款／保險）；supply_unfiltered（含重大訊息 low_relevance／集團內／brand_match，仍排除 unresolved 與自環）；
owns；same_group；related_party；text_peer；tech_peer；io_link；
business＝supply、owns、same_group、related_party 的聯集（真實的業務或持股關係，不含相似度與產業層推估）；
union＝所有種類聯集（含 text_peer、tech_peer、io_link 的相似度與產業層推估，會被 io_link 撐高，僅供參考）。

輸出：integration/coverage_by_year.csv（年 × 口徑 × 種類）、integration/coverage_t0.csv（逐檔：各種類有幾年有股價鄰居、最早年）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import MODES, OUT, ROOT, Priced, active_priced, neighbor_pairs, read  # noqa: E402

YEARS = range(2013, 2025)
FAMS = ["supply", "supply_nonfin", "supply_unfiltered", "owns", "same_group", "related_party", "text_peer", "tech_peer", "io_link",
        "business", "union"]
BUSINESS = {"supply", "owns", "same_group", "related_party"}


def add_tags(E: pd.DataFrame) -> pd.DataFrame:
    """edges_all → 兩端有 id、非自環的邊，加 fam_tags（這條邊算進哪些種類，; 分隔）。"""
    A = E[(E.src != "") & (E.dst != "") & (E.src != E.dst)].copy()
    tags = []
    for r in A.itertuples():
        t = []
        if r.family == "supply" and (r.exclude_reason == "" or r.exclude_reason.startswith("flag:")):
            t.append("supply_unfiltered")
        if r.in_default == "Y":
            t.append(r.family)
            if r.family == "supply" and r.fin_sub == "":
                t.append("supply_nonfin")
            if r.family in BUSINESS:
                t.append("business")
        tags.append(";".join(t))
    A["fam_tags"] = tags
    return A[A.fam_tags != ""]


def main() -> None:
    nodes = read(ROOT / "nodes.csv")
    t0 = sorted(nodes[nodes.graph_tier == "T0"].node_id)
    name = dict(zip(nodes.node_id, nodes.name))
    A = add_tags(read(OUT / "edges_all.csv"))
    pr = Priced()

    rows, hit = [], {}
    for mode in MODES:
        P = neighbor_pairs(A, mode, set(t0))
        tagset = P.fam.str.split(";")
        for fam in FAMS[:-1]:
            P[fam] = tagset.map(lambda s, f=fam: f in s)
        P["union"] = tagset.map(lambda s: any(x != "supply_unfiltered" for x in s))
        for y in YEARS:
            act, ok = active_priced(P, y, pr)
            for fam in FAMS:
                m = act[fam]
                has_p = set(act.t0[m & ok])
                rows.append(dict(year=y, mode=mode, family=fam, n_t0=len(t0), n_with_nbr=act.t0[m].nunique(), n_with_priced_nbr=len(has_p)))
                hit[(mode, fam, y)] = has_p
    cov = pd.DataFrame(rows)
    cov.to_csv(OUT / "coverage_by_year.csv", index=False, encoding="utf-8-sig")

    recs = []
    for node in t0:
        rec = dict(node_id=node, name=name[node])
        for mode in MODES:
            for fam in FAMS:
                yrs = [y for y in YEARS if node in hit[(mode, fam, y)]]
                rec[f"{mode}|{fam}|years"] = len(yrs)
                rec[f"{mode}|{fam}|first"] = min(yrs) if yrs else ""
        recs.append(rec)
    pd.DataFrame(recs).to_csv(OUT / "coverage_t0.csv", index=False, encoding="utf-8-sig")

    show = [2013, 2016, 2019, 2022, 2024]
    for mode in MODES:
        print(f"\n== 口徑 {mode}：有股價鄰居的 T0 檔數（共 {len(t0)}）==")
        print(cov[cov["mode"] == mode].pivot(index="family", columns="year", values="n_with_priced_nbr").loc[FAMS, show].to_string())
    for mode in MODES:
        for fam in ("supply", "business"):
            zero = [n for n in t0 if not any(n in hit[(mode, fam, y)] for y in YEARS)]
            print(f"\n口徑 {mode}、{fam}：2013–2024 任一年都沒有有股價鄰居：{len(zero)} 檔")
            if mode == "eq":
                print("  ", " ".join(f"{n}{name[n]}" for n in zero))


if __name__ == "__main__":
    main()
