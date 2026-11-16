"""Validate relations/annual_report/edges.csv: required fields, unique rel_id, valid_from == report upload date, valid_from < valid_to, enums; prints counts. Run: python -X utf8 annual_report_check.py"""
import sys, collections
from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent))
from annual_report_common import OUTDIR, read_csv, reports
E = read_csv(OUTDIR / "edges.csv")
REQ = "rel_id src_raw dst_raw relation directed confidence period valid_from source_type source_ref extracted_by verified".split()
REL = {"supplier_of","related_party_trade","contract","owns","same_group"}
WT = {"","share_of_supplier_sales","share_of_buyer_purchases","amount_twd","ownership_pct","cosine","io_coef","prob"}
rep = reports()
bad = collections.Counter(); ex = {}
def flag(k, e):
    bad[k] += 1; ex.setdefault(k, e["rel_id"])
ids = collections.Counter(e["rel_id"] for e in E)
for e in E:
    for f in REQ:
        if not e.get(f): flag("missing_"+f, e)
    if ids[e["rel_id"]] > 1: flag("dup_rel_id", e)
    if e["relation"] not in REL: flag("bad_relation", e)
    if e["directed"] not in ("Y","N"): flag("bad_directed", e)
    if e["directed"] == "N" and e["src"] and e["dst"] and not e["src"] < e["dst"]: flag("undirected_order", e)
    if e["confidence"] not in "ABCD": flag("bad_conf", e)
    if e["weight_type"] not in WT: flag("bad_weight_type", e)
    if e["weight"]:
        try: float(e["weight"])
        except ValueError: flag("weight_not_num", e)
        if not e["weight_type"]: flag("weight_no_type", e)
    if e["weight_type"] and not e["weight"]: flag("type_no_weight", e)
    try:
        fn = e["source_ref"].rsplit("filename=", 1)[1]; ry, code = fn.split("_")[0], fn.split("_")[1]
        meta = rep[(code, ry)]
        if e["valid_from"] != meta["announce_date"]: flag("valid_from_ne_upload", e)
    except Exception: flag("source_ref_unparsable", e)
    if e["valid_to"] and not e["valid_from"] < e["valid_to"]: flag("valid_from_ge_valid_to", e)
    if not e["snippet"]: flag("no_snippet", e)
print("rows", len(E))
print("by relation/conf:", dict(collections.Counter((e["relation"], e["confidence"]) for e in E)))
print("by source_type:", dict(collections.Counter(e["source_type"] for e in E)))
print("by period:", dict(sorted(collections.Counter(e["period"] for e in E).items())))
print("src/dst resolved:", sum(1 for e in E if e["src"] and e["dst"]), "both;", sum(1 for e in E if not e["src"] or not e["dst"]), "with a blank end")
print("weight blank:", sum(1 for e in E if not e["weight"]))
print("verified:", dict(collections.Counter(e["verified"] for e in E)))
print("PROBLEMS:", dict(bad) or "none", {k: ex[k] for k in ex})
