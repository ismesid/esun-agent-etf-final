"""整合層檢查：內部一致性，加上拿來源自己發表的覆蓋數字做獨立核對。結尾印 PROBLEMS。

核對對象
- relations/open_data/coverage_by_year.csv 的 io_link_covered、tech_peer_covered、any_covered
- relations/overseas/coverage_by_year.csv 的 t0_with_priced_neighbor
- relations/group/README.md §8 的 owns、經企業集團（不含公股群）：2013、2024 年的數字（人工抄下，來源見常數註解）
來源各自的程式沿用各自的邊與門檻，整合層重算時不套 in_default，才能對得上。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, ROOT, Priced, active_priced, neighbor_pairs, read  # noqa: E402

problems: list[str] = []
YEARS = list(range(2013, 2025))
# relations/group/README.md §8 表：(年, owns, 經企業集團不含公股群)
GROUP_README = {2013: (66, 53), 2024: (76, 71)}


def check(cond: bool, msg: str) -> None:
    if not cond:
        problems.append(msg)
        print("  ✗", msg)


def main() -> None:
    nodes = read(ROOT / "nodes.csv")
    added = read(OUT / "nodes_added.csv")
    edges = read(OUT / "edges_all.csv")
    res = read(OUT / "name_resolution.csv")
    links = read(OUT / "node_links.csv")
    t0 = set(nodes[nodes.graph_tier == "T0"].node_id)

    print("== 節點 ==")
    check(list(added.columns) == list(nodes.columns), "nodes_added 欄位與 nodes.csv 不同")
    check(added.node_id.is_unique, "nodes_added node_id 重複")
    check(not added.node_id.isin(nodes.node_id).any(), "nodes_added 與 nodes.csv 的 node_id 重複")
    check(added.graph_tier.isin(["T1", "T2"]).all(), "nodes_added graph_tier 不是 T1／T2")
    check(added.listed.isin(["Y", "N", "unknown"]).all(), "nodes_added listed 不是 Y／N／unknown")
    check((added.name != "").all(), "nodes_added 有空白 name")
    allid = set(nodes.node_id) | set(added.node_id)
    print(f"  nodes.csv {len(nodes)} + 新增 {len(added)} ＝ {len(allid)}")

    print("== 邊 ==")
    ids = pd.concat([edges.src, edges.dst])
    ids = ids[ids != ""]
    miss = set(ids) - allid
    check(not miss, f"edges_all 有 {len(miss)} 個 id 不在 nodes ∪ nodes_added：{sorted(miss)[:5]}")
    check(not edges.duplicated(["source", "rel_id"]).any(), "edges_all (source, rel_id) 重複")
    src_rows = {"main": len(read(ROOT / "edges.csv"))}
    for s in ["annual_report", "group", "mops_material", "open_data", "overseas", "text_peer"]:
        src_rows[s] = len(read(ROOT / "relations" / s / "edges.csv"))
    got = edges.groupby("source").size().to_dict()
    check(got == src_rows, f"edges_all 各來源列數與來源檔不同：{got} vs {src_rows}")
    both = edges[(edges.valid_from != "") & (edges.valid_to != "")]
    bad = both[both.valid_from > both.valid_to]
    check(len(bad) == 0, f"valid_from > valid_to 有 {len(bad)} 列")
    check((edges.valid_from != "").all(), "valid_from 有空白")
    check(edges.family.notna().all() and (edges.family != "").all(), "family 有空白")
    undirected = edges[(edges.directed == "N") & (edges.src != "") & (edges.dst != "")]
    print(f"  無向邊 src<dst 違反 {int((undirected.src >= undirected.dst).sum())} 列（只回報，來源的規則）")
    ex = edges[edges.exclude_reason != ""]
    print("  in_default 排除原因：", ex.exclude_reason.value_counts().to_dict())

    print("== 解析 ==")
    r = res[res.node_id != ""]
    check(r.node_id.isin(allid).all(), "name_resolution 有 node_id 不在 nodes ∪ nodes_added")
    check(links.node_id.isin(allid).all() and links.linked_id.isin(allid).all(), "node_links 有 id 不在 nodes ∪ nodes_added")
    unresolved_named = edges[(edges.source.isin(["annual_report", "mops_material", "overseas"])) & ((edges.src == "") | (edges.dst == ""))]
    print(f"  三個具名來源仍有空端點的邊 {len(unresolved_named)} 列（匿名、集合體、多方原文）")

    print("== 與來源自己發表的覆蓋數字核對（口徑 id、不套 in_default）==")
    pr = Priced()

    def cov(A: pd.DataFrame, years=YEARS) -> dict[int, int]:
        A = A[(A.src != "") & (A.dst != "") & (A.src != A.dst)].copy()
        A["fam_tags"] = "x"
        P = neighbor_pairs(A, "id", t0)
        out = {}
        for y in years:
            act, ok = active_priced(P, y, pr)
            out[y] = act.t0[ok].nunique()
        return out

    def compare(label: str, mine: dict[int, int], theirs: dict[int, int]) -> None:
        diff = {y: (mine[y], theirs[y]) for y in mine if y in theirs and mine[y] != theirs[y]}
        n = sum(1 for y in mine if y in theirs)
        print(f"  {label}: {n - len(diff)}/{n} 年相同" + (f"；不同（年: 整合層, 來源）{diff}" if diff else ""))
        check(not diff, f"{label} 與來源發表的數字不同 {diff}")

    # (a) 忠實複製：沒被補 id 的端點、關係、有效區間、權重，必須和來源檔逐格相同
    print("  -- 忠實複製（與來源檔逐列比對）--")
    for s in ["annual_report", "group", "mops_material", "open_data", "overseas", "text_peer"]:
        o = read(ROOT / "relations" / s / "edges.csv").set_index("rel_id")
        m = edges[edges.source == s].set_index("rel_id")
        same_idx = o.index.equals(m.index)
        cols = ["relation", "valid_from", "valid_to", "weight", "src_raw", "dst_raw"]
        bad = int((o[cols] != m.loc[o.index, cols]).any(axis=1).sum()) if same_idx else -1
        keep_s = (m.src_res == "orig"); keep_d = (m.dst_res == "orig")
        bad_id = int(((o.src != m.src) & keep_s).sum() + ((o.dst != m.dst) & keep_d).sum()) if same_idx else -1
        print(f"    {s}: 列順序相同 {same_idx}，欄位不同 {bad} 列，原有 id 被改 {bad_id} 處")
        check(same_idx and bad == 0 and bad_id == 0, f"{s} 與來源檔不一致")

    # (b) open_data：照它自己的規則（逐月、T0 自己當月要有市值、鄰居當月要有市值、該年任一月算）重現
    print("  -- 重現 open_data 的逐月口徑 --")
    cap = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    od_e = edges[(edges.source == "open_data")]
    od_pub = read(ROOT / "relations" / "open_data" / "coverage_by_year.csv").set_index("year")
    od_pub = od_pub[["io_link_covered", "tech_peer_covered", "any_covered"]].astype(int)
    od_pub.index = od_pub.index.astype(int)
    ab = pd.concat([od_e[["src", "dst", "relation", "valid_from", "valid_to"]].rename(columns={"src": "focal", "dst": "nb"}),
                    od_e[["dst", "src", "relation", "valid_from", "valid_to"]].rename(columns={"dst": "focal", "src": "nb"})])
    ab = ab[ab.focal.isin(t0)]
    vf = pd.to_datetime(ab.valid_from); vt = pd.to_datetime(ab.valid_to.replace("", "2099-12-31"))
    px = lambda c, m: c in cap.columns and pd.notna(cap.at[m, c])  # noqa: E731
    mine = {"io_link": {}, "tech_peer": {}, "any": {}}
    for y in YEARS:
        got = {k: set() for k in mine}
        for m in [m for m in cap.index if m.year == y]:
            live = ab[(vf < m) & (vt >= m)]
            live = live[live.nb.map(lambda c: px(c, m))]
            for rel in ("io_link", "tech_peer"):
                got[rel] |= {c for c in set(live.focal[live.relation == rel]) if px(c, m)}
        got["any"] = got["io_link"] | got["tech_peer"]
        for k in mine:
            mine[k][y] = len(got[k])
    compare("open_data io_link", mine["io_link"], od_pub.io_link_covered.to_dict())
    compare("open_data tech_peer", mine["tech_peer"], od_pub.tech_peer_covered.to_dict())
    compare("open_data io_link+tech_peer", mine["any"], od_pub.any_covered.to_dict())

    # (c) group：README §8 的數字（7/1 口徑，與本層相同）
    print("  -- group README §8 --")
    g = edges[edges.source == "group"]
    compare("group owns", {y: v for y, v in cov(g[g.relation == "owns"], GROUP_README).items()}, {y: v[0] for y, v in GROUP_README.items()})
    compare("group 企業集團（不含公股群）",
            cov(g[(g.relation == "same_group") & ~g["flags"].str.contains("state_group")], GROUP_README), {y: v[1] for y, v in GROUP_README.items()})
    print("  overseas：來源用時間不變的上市判定（has_price）與自己的 active() 規則，口徑不同，未重現；只做 (a) 忠實複製")

    print("== 母公司候選是否改變覆蓋 ==")
    A = edges[(edges.src != "") & (edges.dst != "") & (edges.src != edges.dst) & (edges.in_default == "Y")].copy()
    A["fam_tags"] = "x"
    for y in (2013, 2024):
        Pa = neighbor_pairs(A, "eq", t0)
        Pb = neighbor_pairs(A, "eq+parent", t0)
        act_a, ok_a = active_priced(Pa, y, pr)
        act_b, ok_b = active_priced(Pb, y, pr)
        print(f"  {y}：eq {act_a.t0[ok_a].nunique()} 檔，eq+parent {act_b.t0[ok_b].nunique()} 檔（全部建議子集、不分種類）")

    print("\nPROBLEMS:", "none" if not problems else f"{len(problems)} 項")
    for p in problems:
        print(" -", p)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
