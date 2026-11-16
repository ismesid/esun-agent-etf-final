"""Rebuild edges.csv from disclosures.csv (derived layer, never edited by hand).

Rules (建邊計畫.md E1-E8, 資料格式.md):
  * Sources used: S1 (source_type = annual_report_raw_material; the reporter's annual report lists the
    counterparty as a raw-material supplier) and S2 (source_type = 10-K / 20-F narrative statements).
  * direction = purchase_supplier -> src = counterparty, dst = reporter;
    direction = sales_customer   -> src = reporter,     dst = counterparty.
  * evidence_level: S1 rows are B; S2 rows carry `evidence=B|C` in notes. An edge backed by several
    disclosures takes the strongest level (A > B > C). kind = fact for A/B, inferred for C.
  * Anonymous counterparties (is_anonymous = Y) never become nodes or edges; they are only counted.
  * Named counterparties are resolved through ref/alias.csv (raw_name -> node_id).
    A named raw name without an alias row, a conflict with counterparty_id, or an endpoint that is
    missing from nodes.csv stops the script with a non-zero exit code.
  * Edge: relation = supplier_of, src = supplier node, dst = customer node,
    status = observed, valid_from = earliest announce_date among the supporting
    disclosures, last_seen = report_year, share columns empty.
    One row per (src, dst, relation, report_year); disclosure_ids are ';'-joined.
  * valid_to (資料格式.md: the snapshot is superseded by the reporter's next document): for each supporting
    disclosure, the announce_date of the same reporter's next document of the same kind:
      S1 -> raw/annual_reports/FY<report_year+1>/manifest.csv (status ok), so a next report that names no
            supplier (codes only, no section, garbled) still ends the snapshot;
      S2 -> the earliest announce_date of a later-report_year S2 disclosure by the same reporter (we hold no
            filing index, so a filer with no later disclosure stays open).
    The edge row's valid_to is the latest of these dates; it stays empty while any supporting document has no
    successor yet.
  * Self-loops (src == dst after resolution) are dropped and counted.
  * A disclosure that another row points to through correction_of is ignored (the correcting row wins).
  * edge_id is stable (資料格式.md: old rows are never renumbered): when edges.csv already exists, an edge whose key
    (src, dst, relation, report_year) is in it keeps its edge_id; keys that are new get the next numbers after the
    largest existing id, in sorted key order. Ids of keys that are no longer produced are not reused. Rows are written
    in edge_id order, so a rerun on unchanged inputs gives a byte-identical file and new edges only append. Without an
    existing edges.csv the ids are assigned 1..n in sorted key order (the first build).

Usage:  py -3.14 -I -X utf8 scripts/build_edges.py
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # TZZ/圖譜資料
DISC = ROOT / "disclosures.csv"
ALIAS = ROOT / "ref" / "alias.csv"
NODES = ROOT / "nodes.csv"
EDGES = ROOT / "edges.csv"

HEADER = ["edge_id", "src", "dst", "relation", "evidence_level", "report_year",
          "share_of_supplier_sales", "share_of_buyer_purchases", "kind", "status",
          "valid_from", "valid_to", "last_seen", "disclosure_ids"]
S1 = "annual_report_raw_material"
S2 = {"10-K", "20-F"}
RELATION, STATUS = "supplier_of", "observed"
EVIDENCE_RANK = {"A": 0, "B": 1, "C": 2}  # lower = stronger


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    # keep the existing header: refuse to overwrite a file whose header differs; remember the existing edge_ids
    existing_ids = {}  # (src, dst, relation, report_year) -> edge_id in the edges.csv being replaced
    if EDGES.exists():
        with open(EDGES, encoding="utf-8", newline="") as f:
            rd = csv.reader(f)
            existing_header = next(rd, [])
            if existing_header != HEADER:
                die(f"edges.csv header differs from expected: {existing_header}")
            for row in rd:
                rec = dict(zip(HEADER, row))
                key = (rec["src"], rec["dst"], rec["relation"], rec["report_year"])
                if key in existing_ids:
                    die(f"duplicate edge key in existing edges.csv: {key}")
                existing_ids[key] = rec["edge_id"]
        if len(set(existing_ids.values())) != len(existing_ids):
            die("duplicate edge_id in existing edges.csv")

    disclosures = read_csv(DISC)
    nodes = read_csv(NODES)
    node_ids = [r["node_id"] for r in nodes]
    if len(node_ids) != len(set(node_ids)):
        die("duplicate node_id in nodes.csv")
    node_set = set(node_ids)

    alias = {}
    for r in read_csv(ALIAS):
        if r["raw_name"] in alias:
            die(f"duplicate raw_name in alias.csv: {r['raw_name']!r}")
        alias[r["raw_name"]] = r["node_id"]

    corrected = {r["correction_of"] for r in disclosures if r["correction_of"]}

    next_s1 = {}  # (reporter, report_year) -> announce_date of the reporter's FY report_year+1 annual report
    for man in sorted((ROOT / "raw" / "annual_reports").glob("FY*/manifest.csv")):
        prev_year = str(int(man.parent.name[2:]) - 1)
        with open(man, encoding="utf-8-sig", newline="") as f:
            for m in csv.DictReader(f):
                if m["status"].startswith("ok"):
                    next_s1[(m["code"], prev_year)] = m["announce_date"]

    rows = [r for r in disclosures
            if (r["source_type"] == S1 or r["source_type"] in S2) and r["disclosure_id"] not in corrected]
    for r in rows:
        if r["direction"] not in ("purchase_supplier", "sales_customer"):
            die(f"{r['disclosure_id']}: direction {r['direction']!r} not handled")
        if r["source_type"] == S1 and r["direction"] != "purchase_supplier":
            die(f"{r['disclosure_id']}: S1 row with direction {r['direction']!r}, not handled")

    s2_docs = defaultdict(set)  # reporter -> {(report_year, announce_date)} of its S2 disclosures
    for r in rows:
        if r["source_type"] in S2:
            s2_docs[r["reporter_id"]].add((r["report_year"], r["announce_date"]))

    def next_date(r):
        if r["source_type"] == S1:
            return next_s1.get((r["reporter_id"], r["report_year"]))
        later = [d for y, d in s2_docs[r["reporter_id"]] if y > r["report_year"]]
        return min(later) if later else None

    stats = Counter()
    stats["disclosure rows total"] = len(disclosures)
    stats["rows used (S1 + S2)"] = len(rows)
    groups = defaultdict(list)  # (src, dst, report_year) -> [(disclosure row, evidence)]
    self_loops = []
    for r in rows:
        src_type = "S1" if r["source_type"] == S1 else "S2"
        if r["is_anonymous"] == "Y":
            stats[f"{src_type} anonymous rows skipped"] += 1
            continue
        if r["is_anonymous"] != "N":
            die(f"{r['disclosure_id']}: is_anonymous = {r['is_anonymous']!r}")
        stats[f"{src_type} named rows"] += 1
        if src_type == "S1":
            evidence = "B"
        else:
            tags = dict(t.split("=", 1) for t in r["notes"].split(";") if "=" in t)
            evidence = tags.get("evidence", "")
            if evidence not in EVIDENCE_RANK:
                die(f"{r['disclosure_id']}: S2 row without evidence=A|B|C in notes")
        raw = r["counterparty_raw"]
        if raw not in alias:
            die(f"{r['disclosure_id']}: named counterparty {raw!r} has no row in ref/alias.csv")
        cp = alias[raw]
        if r["counterparty_id"] and r["counterparty_id"] != cp:
            die(f"{r['disclosure_id']}: counterparty_id {r['counterparty_id']} != alias {cp} for {raw!r}")
        src, dst = (cp, r["reporter_id"]) if r["direction"] == "purchase_supplier" else (r["reporter_id"], cp)
        for end in (src, dst):
            if end not in node_set:
                die(f"{r['disclosure_id']}: endpoint {end!r} (raw {raw!r}) is missing from nodes.csv")
        if src == dst:
            self_loops.append(r["disclosure_id"])
            continue
        groups[(src, dst, r["report_year"])].append((r, evidence))

    out = []
    next_no = max((int(v[1:]) for v in existing_ids.values()), default=0) + 1
    for (src, dst, year), pairs in sorted(groups.items()):
        key = (src, dst, RELATION, year)
        if key in existing_ids:
            edge_id = existing_ids[key]
        else:
            edge_id = f"E{next_no:06d}"
            next_no += 1
        rs = [r for r, _ in pairs]
        evidence = min((e for _, e in pairs), key=EVIDENCE_RANK.get)
        ends = [next_date(r) for r in rs]
        valid_to = "" if None in ends else max(ends)
        out.append({
            "edge_id": edge_id, "src": src, "dst": dst, "relation": RELATION,
            "evidence_level": evidence, "report_year": year,
            "share_of_supplier_sales": "", "share_of_buyer_purchases": "",
            "kind": "inferred" if evidence == "C" else "fact", "status": STATUS,
            "valid_from": min(r["announce_date"] for r in rs), "valid_to": valid_to, "last_seen": year,
            "disclosure_ids": ";".join(sorted(r["disclosure_id"] for r in rs)),
        })

    out.sort(key=lambda e: e["edge_id"])
    with open(EDGES, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    produced = {(e["src"], e["dst"], e["relation"], e["report_year"]) for e in out}
    stats["edge_ids kept from the existing edges.csv"] = len(produced & set(existing_ids))
    stats["edge_ids newly assigned"] = len(produced - set(existing_ids))
    stats["existing edge keys no longer produced (ids not reused)"] = len(set(existing_ids) - produced)

    stats["self-loops dropped (disclosure rows)"] = len(self_loops)
    stats["edges written"] = len(out)
    stats["distinct suppliers (src)"] = len({e["src"] for e in out})
    stats["distinct reporters (dst)"] = len({e["dst"] for e in out})
    stats["edges backed by >1 disclosure"] = sum(1 for e in out if ";" in e["disclosure_ids"])
    for lv in EVIDENCE_RANK:
        stats[f"edges evidence {lv}"] = sum(1 for e in out if e["evidence_level"] == lv)
    for k, v in stats.items():
        print(f"{k}: {v}")
    if self_loops:
        print("self-loop disclosure ids:", ";".join(self_loops))


if __name__ == "__main__":
    main()
