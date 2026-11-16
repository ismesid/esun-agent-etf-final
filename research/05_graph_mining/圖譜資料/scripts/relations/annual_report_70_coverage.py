"""Coverage of the 150 competition stocks (nodes.csv graph_tier = T0) by this layer's edges.

For each report year (= the year of the annual report that produced the edge; the edge becomes usable from its
valid_from, the upload date in the following spring):
  has_nb        T0 stocks with >= 1 resolved neighbour (the other end of an edge has a node id)
  has_priced_nb T0 stocks with >= 1 neighbour that is a TW listed company (ref/name_dict.csv) or a nodes.csv node with
                listed = Y and a ticker (i.e. something with a price series)
Columns are given for this layer alone, for the existing edges.csv alone, and for the union.
"supply" = the supply-type subset of this layer: supplier_of, related_party_trade and the contract categories that
move goods or work (purchase, sales, outsourcing, construction, service, license); the contract categories loan, lease,
insurance, investment and other (banks, landlords, insurers, JV partners) are in "all" but not in "supply".
"aff" = neighbours from this layer's affiliates.csv (a resolved shareholder / investee / group member, either direction);
they are not edges of edges.csv (the group source builds same_group / owns from them) and are reported separately.
"zero-edge" = T0 stocks that appear in no row of the existing edges.csv (computed, not hard-coded).
Output: relations/annual_report/coverage.csv (per stock x year) and a printed summary (copied into README).
Run: python annual_report_70_coverage.py [relation ...]   (default: all relations of this layer)
"""
import re
import sys
from collections import defaultdict

from annual_report_common import OUTDIR, ROOT, listed_tw_codes, read_csv, t0_codes, write_csv


def priced(nid, nodes, tw):
    n = nodes.get(nid)
    return nid in tw or bool(n and n["listed"] == "Y" and n["ticker"])


def neighbours(rows, year_of, t0):
    nb = defaultdict(lambda: defaultdict(set))   # year -> stock -> neighbours
    for r in rows:
        s, d = r["src"], r["dst"]
        if not s or not d or s == d:
            continue
        y = year_of(r)
        if s in t0:
            nb[y][s].add(d)
        if d in t0:
            nb[y][d].add(s)
    return nb


SUPPLY_CT = {"purchase", "sales", "outsourcing", "construction", "service", "license"}


def is_supply(r):
    if r["relation"] != "contract":
        return True
    m = re.search(r"細類 (\w+)", r["notes"])
    return bool(m) and m.group(1) in SUPPLY_CT


def main():
    rels = set(sys.argv[1:])
    t0 = set(t0_codes())
    nodes = {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}
    tw = listed_tw_codes()
    old = read_csv(ROOT / "edges.csv")
    new = [r for r in read_csv(OUTDIR / "edges.csv") if not rels or r["relation"] in rels]
    zero = sorted(t0 - {x for r in old for x in (r["src"], r["dst"])})
    # report year of a new edge = year before its upload year (annual reports are uploaded Mar-Aug of year+1)
    ry = lambda r: str(int(r["valid_from"][:4]) - 1)
    nb_old = neighbours(old, lambda r: r["report_year"], t0)
    nb_new = neighbours(new, ry, t0)
    nb_sup = neighbours([r for r in new if is_supply(r)], ry, t0)
    aff = [dict(src=r["reporter"], dst=r["affiliate_id"], report_year=r["report_year"])
           for r in read_csv(OUTDIR / "affiliates.csv") if r["affiliate_id"]]
    nb_aff = neighbours(aff, lambda r: r["report_year"], t0)
    years = [str(y) for y in range(2012, 2026)]   # FY2012-FY2021 added in the v2 supplement

    def count(nb_a, nb_b=None):
        out = {}
        for y in years:
            has, has_p = set(), set()
            for c in t0:
                ns = nb_a[y].get(c, set()) | (nb_b[y].get(c, set()) if nb_b else set())
                if ns:
                    has.add(c)
                if any(priced(n, nodes, tw) for n in ns):
                    has_p.add(c)
            out[y] = (has, has_p)
        return out

    zs = set(zero)
    cols = [("old edges.csv", count(nb_old)), ("new (all relations)", count(nb_new)), ("new (supply-type)", count(nb_sup)),
            ("union (all)", count(nb_old, nb_new)), ("union (supply)", count(nb_old, nb_sup))]
    print(f"T0 = {len(t0)}; zero-edge in edges.csv = {len(zero)}")
    print("year | " + " | ".join(f"{n}: has_nb / has_priced_nb (zero-edge with priced nb)" for n, _ in cols))
    for y in years:
        print(y + " | " + " | ".join(f"{len(c[y][0])} / {len(c[y][1])} ({len(c[y][1] & zs)})" for _, c in cols))
    # per stock rows
    out = []
    for c in sorted(t0):
        row = dict(node_id=c, name=nodes.get(c, {}).get("name", ""), zero_edge_in_edges_csv="Y" if c in zs else "N")
        for y in years:
            ns = nb_new[y].get(c, set())
            row[f"new_nb_{y}"] = ";".join(sorted(ns))
            row[f"new_priced_{y}"] = sum(priced(n, nodes, tw) for n in ns)
            row[f"supply_priced_{y}"] = sum(priced(n, nodes, tw) for n in nb_sup[y].get(c, set()))
            row[f"aff_priced_{y}"] = sum(priced(n, nodes, tw) for n in nb_aff[y].get(c, set()))
        out.append(row)
    write_csv(OUTDIR / "coverage.csv", out, list(out[0]))
    for label, key in (("resolved neighbour", "new_nb_"), ("priced neighbour", "new_priced_"),
                       ("priced neighbour via supply-type relations", "supply_priced_")):
        got = sorted({r["node_id"] for r in out if r["zero_edge_in_edges_csv"] == "Y" and any(r[f"{key}{y}"] for y in years)})
        print(f"zero-edge stocks with >= 1 {label} in this layer (any year): {len(got)} of {len(zero)}")
        if key == "supply_priced_":
            print("  " + " ".join(f"{c}{nodes[c]['name']}" for c in got))
    has_aff = {r["node_id"] for r in out if any(r[f"aff_priced_{y}"] for y in years)}
    print(f"T0 stocks with >= 1 priced neighbour in affiliates.csv (any year): {len(has_aff)} of {len(t0)}; zero-edge: {len(has_aff & zs)}")
    miss = sorted(zs - {r["node_id"] for r in out if any(r[f"new_priced_{y}"] for y in years)})
    print(f"zero-edge stocks with no priced neighbour in edges.csv ({len(miss)}): " + " ".join(f"{c}{nodes[c]['name']}" for c in miss))
    miss2 = [c for c in miss if c not in has_aff]
    print(f"... of which also none in affiliates.csv ({len(miss2)}): " + " ".join(f"{c}{nodes[c]['name']}" for c in miss2))


if __name__ == "__main__":
    main()
