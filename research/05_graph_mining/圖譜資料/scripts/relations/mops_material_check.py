"""Validate relations/mops_material/edges.csv: required fields, unique rel_id, valid_from not earlier than the enterDate in source_ref, valid_from < valid_to, every row has a T0 end; prints counts and flags. Run: python -X utf8 mops_material_check.py"""
import sys, csv, collections, re
from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import OUT, load_nodes
E = list(csv.DictReader(open(OUT / "edges.csv", encoding="utf-8-sig", newline="")))
nodes = load_nodes()
t0 = set(nodes[nodes.graph_tier == "T0"].node_id) if "graph_tier" in nodes else set()
REQ = "rel_id src_raw dst_raw relation directed confidence period valid_from source_type source_ref extracted_by verified source_page snippet".split()
bad = collections.Counter(); ex = {}
def flag(k, e): bad[k] += 1; ex.setdefault(k, e["rel_id"])
ids = collections.Counter(e["rel_id"] for e in E)
for e in E:
    for f in REQ:
        if not e.get(f): flag("missing_"+f, e)
    if ids[e["rel_id"]] > 1: flag("dup_rel_id", e)
    if e["relation"] not in ("contract","supplier_of"): flag("bad_relation", e)
    if e["directed"] not in "YN" : flag("bad_directed", e)
    if e["directed"]=="N" and e["src"] and e["dst"] and not e["src"]<e["dst"]: flag("undirected_order", e)
    if e["confidence"] not in "ABCD": flag("bad_conf", e)
    m = re.search(r"enterDate=(\d{3})(\d{2})(\d{2})", e["source_ref"])
    if m and f"{int(m[1])+1911}-{m[2]}-{m[3]}" > e["valid_from"]: flag("valid_from_before_enterDate", e)
    if not m: flag("source_ref_no_enterDate", e)
    if e["valid_to"] and not e["valid_from"] < e["valid_to"]: flag("valid_from_ge_valid_to", e)
    if t0 and not ((e["src"] in t0) or (e["dst"] in t0)) and "src_filer" not in e["notes"]: flag("no_T0_end", e)
    if e["weight"]:
        try: float(e["weight"])
        except ValueError: flag("weight_not_num", e)
print("rows", len(E), "T0 nodes", len(t0))
print("relation:", dict(collections.Counter(e["relation"] for e in E)))
print("confidence:", dict(collections.Counter(e["confidence"] for e in E)))
print("extracted_by:", dict(collections.Counter(e["extracted_by"] for e in E)))
fl = collections.Counter()
for e in E:
    for k in ("low_relevance","集團內","brand_match","from_subject_only","terminated"):
        if k in e["notes"]: fl[k]+=1
print("flags:", dict(fl), " both ends resolved:", sum(1 for e in E if e["src"] and e["dst"]))
print("PROBLEMS:", dict(bad) or "none", {k: ex[k] for k in ex})
