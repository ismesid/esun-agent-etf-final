"""整合步驟 2：把主表 edges.csv 與六個來源的邊合成一張 integration/edges_all.csv。

- 一列都不刪、不改來源：`rel_id` ＋ `source` 可回到來源檔查 notes／snippet（本檔不帶這兩欄，避免檔案過大）。
- 沒有 node_id 的具名端點，依 name_resolution.csv 補上；解析方式記在 src_res／dst_res。
- 等價代號（改制換代號、改名）記在 src_eq／dst_eq（該等價類的代表，T0 優先）；
  子公司→上市母公司候選記在 src_parent／dst_parent。兩者都只是並列欄位，不覆寫 src／dst。
- in_default 是建議子集（見 integration/README.md §4），exclude_reason 說明被排除的原因；
  全部門檻都是「建議」，要改在本檔最上面。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import NAME_SOURCES, OUT, ROOT, load_main_edges, load_relation_edges, read  # noqa: E402

IO_MIN = 0.01   # io_link weight 下限（多關係圖建置交接 §5-4 的建議）
TECH_MIN = 0.5  # tech_peer weight 下限
MOPS_FLAGS = ["low_relevance", "集團內", "brand_match"]  # 重大訊息這三種旗標預設排除（來源 README 的口徑）
FAMILY = {"supplier_of": "supply", "contract": "supply", "related_party_trade": "related_party", "owns": "owns",
          "same_group": "same_group", "text_peer": "text_peer", "tech_peer": "tech_peer", "io_link": "io_link"}
COLS = ["rel_id", "source", "src", "dst", "src_raw", "dst_raw", "relation", "family", "directed", "weight", "weight_type", "confidence",
        "period", "valid_from", "valid_to", "source_type", "extracted_by", "verified", "src_res", "dst_res", "src_eq", "dst_eq",
        "src_parent", "dst_parent", "flags", "fin_sub", "in_default", "exclude_reason"]


def equivalence(nodes: pd.DataFrame, links: pd.DataFrame) -> dict[str, str]:
    """code_change／rename 連結做並查集，回傳 id → 代表 id（只含不是代表本身的 id）。代表：T0 優先，再 T1、T2、新節點。"""
    rank = {i: {"T0": 0, "T1": 1, "T2": 2}.get(t, 3) for i, t in zip(nodes.node_id, nodes.graph_tier)}
    up: dict[str, str] = {}

    def find(x: str) -> str:
        up.setdefault(x, x)
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x

    for r in links[links.kind.isin(["code_change", "rename"])].itertuples():
        up[find(r.node_id)] = find(r.linked_id)
    groups: dict[str, list[str]] = {}
    for x in list(up):
        groups.setdefault(find(x), []).append(x)
    eq = {}
    for members in groups.values():
        rep = sorted(members, key=lambda i: (rank.get(i, 3), i))[0]
        eq.update({i: rep for i in members if i != rep})
    return eq


def main() -> None:
    nodes = pd.concat([read(ROOT / "nodes.csv"), read(OUT / "nodes_added.csv")], ignore_index=True)
    links = read(OUT / "node_links.csv")
    res = read(OUT / "name_resolution.csv")
    res = res[res.node_id != ""].drop_duplicates("raw").set_index("raw")
    eq = equivalence(nodes, links)
    parent = links[links.kind == "parent_candidate"].drop_duplicates("node_id").set_index("node_id").linked_id.to_dict()

    E = pd.concat([load_main_edges(), load_relation_edges()], ignore_index=True)
    for c in ("weight_type", "confidence", "period", "valid_from", "valid_to", "source_type", "extracted_by", "verified", "directed"):
        if c not in E:
            E[c] = ""
    E["notes"] = E["notes"].fillna("")
    E["family"] = E.relation.map(FAMILY)
    assert E.family.notna().all(), E[E.family.isna()].relation.unique()

    # 補 id
    for side, raw in (("src", "src_raw"), ("dst", "dst_raw")):
        E[f"{side}_res"] = ""
        has = E[side] != ""
        E.loc[has, f"{side}_res"] = "orig"
        todo = (~has) & E.source.isin(NAME_SOURCES) & E[raw].isin(res.index)
        E.loc[todo, side] = E.loc[todo, raw].map(res.node_id)
        E.loc[todo, f"{side}_res"] = E.loc[todo, raw].map(res.method)
        E[f"{side}_eq"] = E[side].map(eq).fillna("")
        E[f"{side}_parent"] = E[side].map(parent).fillna("")

    # 旗標
    flags = []
    for n in E.notes:
        f = [k for k in MOPS_FLAGS + ["terminated"] if k in n]
        if n.startswith("公股"):
            f.append("state_group")
        flags.append(";".join(f))
    E["flags"] = flags
    E["fin_sub"] = E.notes.str.extract(r"細類 (loan|insurance)")[0].fillna("")

    # 建議子集
    w = pd.to_numeric(E.weight, errors="coerce")
    reason = pd.Series("", index=E.index)

    def mark(mask: pd.Series, why: str) -> None:
        reason.loc[mask & (reason == "")] = why

    mark((E.src == "") | (E.dst == ""), "unresolved")
    mark((E.src == E.dst) & (E.src != ""), "self_loop")
    mops = E.source == "mops_material"
    for k in MOPS_FLAGS:
        mark(mops & E["flags"].str.contains(k), f"flag:{k}")
    mark(E["flags"].str.contains("state_group"), "state_group")
    mark((E.relation == "io_link") & ~(w >= IO_MIN), f"io_link<{IO_MIN}")
    mark((E.relation == "tech_peer") & ~(w >= TECH_MIN), f"tech_peer<{TECH_MIN}")
    E["exclude_reason"] = reason
    E["in_default"] = (reason == "").map({True: "Y", False: "N"})

    out = E[COLS].copy()
    assert not out.duplicated(["source", "rel_id"]).any(), "(source, rel_id) 重複"
    out.to_csv(OUT / "edges_all.csv", index=False, encoding="utf-8-sig")

    print(f"edges_all: {len(out)} 列  → {OUT / 'edges_all.csv'}")
    print(out.groupby("source").size().to_string())
    both = (out.src != "") & (out.dst != "")
    filled = int((~out.src_res.isin(["", "orig"])).sum() + (~out.dst_res.isin(["", "orig"])).sum())
    print(f"\n兩端都有 id：{int(both.sum())} ({both.mean():.1%})；本步補上 id 的端點：{filled}")
    print("\nin_default：", out.in_default.value_counts().to_dict())
    print("exclude_reason：", out[out.exclude_reason != ""].exclude_reason.value_counts().to_dict())
    print("\nfamily × in_default：")
    print(pd.crosstab(out.family, out.in_default).to_string())
    print("\n等價代號（eq）：", eq, "| 有 src_eq／dst_eq 的邊", int(((out.src_eq != "") | (out.dst_eq != "")).sum()),
          "| 有 parent 候選的邊", int(((out.src_parent != "") | (out.dst_parent != "")).sum()))
    print("valid_from 空白：", int((out.valid_from == "").sum()))


if __name__ == "__main__":
    main()
