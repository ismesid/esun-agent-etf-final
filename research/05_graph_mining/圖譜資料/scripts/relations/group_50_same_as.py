"""same_as candidates -> relations/group/same_as_candidates.csv (nodes.csv is not modified).

Columns: node_id, same_as, kind, evidence, source, confidence, notes
  kind = rename        same legal entity, new name (node_sources evidence or MOPS companyOldName)
       = listed_alias  a twp_/ext_ node whose name equals a Taiwan-listed company's registered name
       = duplicate     two nodes whose names are identical after normalisation
       = code_change   a Taiwan company that moved to a new stock code (holding-company restructuring)
Rules are mechanical; every row needs a human check before nodes.csv.same_as is filled.
"""
from __future__ import annotations

import re

import pandas as pd

from group_common import OUT, RAW, ROOT, read_csv
from group_30_build import norm, short

KW = re.compile(r"renamed|改名|更名|same_as|同一法人")


def main():
    nodes = read_csv(ROOT / "nodes.csv")
    src = read_csv(ROOT / "ref" / "node_sources.csv")
    nd = read_csv(ROOT / "ref" / "name_dict.csv")
    comp = read_csv(RAW / "companies.csv")
    ids = set(nodes.node_id)
    rows = []

    # (1) statements already recorded in node_sources (proxy_basis / notes)
    for nid, basis, note in zip(src.node_id, src.proxy_basis, src.notes):
        text = f"{basis} {note}"
        if not KW.search(text):
            continue
        for other in re.findall(r"(?:ext|twp)_[A-Za-z0-9_一-鿿]+", text):
            if other in ids and other != nid:
                a, b = sorted((nid, other))
                rows.append(dict(node_id=a, same_as=b, kind="rename", evidence=text.strip()[:400],
                                 source="ref/node_sources.csv", confidence="high",
                                 notes="node_sources 已記錄的改名說明"))

    # (2) MOPS companyOldName of queried companies vs node names
    key2node = {}
    for nid, nm, al in zip(nodes.node_id, nodes.name, nodes.aliases):
        for n in [nm] + al.split(";"):
            if len(short(n)) >= 2:
                key2node.setdefault(short(n), set()).add(nid)
    renames = comp[comp.old_name != ""].drop_duplicates(["code", "old_name", "name"])
    for code, old, new in zip(renames.code, renames.old_name, renames.name):
        for other in key2node.get(short(old), set()) - {code}:
            a, b = sorted((code, other))
            rows.append(dict(node_id=a, same_as=b, kind="rename", evidence=f"MOPS stapap1 {code}：現名 {new}，原名 {old}",
                             source="raw/group/mops (stapap1 companyOldName)", confidence="medium", notes=""))

    # (3) non-code nodes named like a listed company
    listed_key = {}
    for c, f in zip(nd.code, nd.name_full):  # registered full names only: short names collide (三星, 中石化)
        if len(short(f)) >= 4:
            listed_key.setdefault(short(f), set()).add(c)
    for nid, nm, al in zip(nodes.node_id, nodes.name, nodes.aliases):
        if re.fullmatch(r"\d{4}", nid):
            continue
        hits = set()
        for n in [nm] + al.split(";"):
            hits |= listed_key.get(short(n), set())
        for c in sorted(hits):
            rows.append(dict(node_id=nid, same_as=c, kind="listed_alias",
                             evidence=f"{nid} 名稱或別名與上市櫃 {c} 的登記全名相同（去除公司字尾後）",
                             source="ref/name_dict.csv", confidence="medium",
                             notes="可能是同一公司，也可能只是子公司或同名；需核對"))

    # (4) duplicate nodes
    for k, ns in key2node.items():
        ns = sorted(ns)
        if len(ns) > 1 and len(k) >= (6 if k.isascii() else 4):  # EMC, JPC-style abbreviations collide
            for a in ns[1:]:
                rows.append(dict(node_id=ns[0], same_as=a, kind="duplicate",
                                 evidence=f"兩個節點的名稱或別名正規化後同為「{k}」", source="nodes.csv",
                                 confidence="low", notes="需核對是否同一法人"))

    # (5) holding-company restructurings: node X named "<base>投控/控股" first listed at month m, and another
    # code named "<base>" last listed at the snapshot just before or at m (shares.csv short names)
    sh = read_csv(RAW / "shares.csv")
    sh = sh[sh.code.str.fullmatch(r"[1-9]\d{3}")]
    first = sh.groupby("code").ym.min()
    last = sh.groupby("code").ym.max()
    months = sorted(sh.ym.unique())
    names_by_code = sh.groupby("code").name.agg(lambda s: set(s))
    for nid in nodes.node_id:
        if nid not in first.index or first[nid] == months[0]:
            continue
        for nm in names_by_code[nid]:
            base = re.sub(r"(投控|控股|-KY)$", "", nm)
            if base == nm:
                continue
            i = months.index(first[nid])
            for code, ns in names_by_code.items():
                if code != nid and base in ns and last[code] in months[max(0, i - 1): i + 1]:
                    rows.append(dict(node_id=nid, same_as=code, kind="code_change",
                                     evidence=f"{nid}「{nm}」首次出現於 {first[nid]} 月底股數表；{code}「{base}」"
                                              f"最後出現於 {last[code]}（TWSE MI_QFIIS／TPEx 證券名稱）",
                                     source="raw/group/shares.csv", confidence="medium",
                                     notes="疑為改制投資控股公司換代號；舊代號的股價歷史可接在新節點之前"))

    out = pd.DataFrame(rows, columns=["node_id", "same_as", "kind", "evidence", "source", "confidence", "notes"])
    out = out.drop_duplicates(["node_id", "same_as", "kind"]).sort_values(["kind", "node_id"])
    out.to_csv(OUT / "same_as_candidates.csv", index=False, encoding="utf-8")
    print(out.kind.value_counts().to_string())


if __name__ == "__main__":
    main()
