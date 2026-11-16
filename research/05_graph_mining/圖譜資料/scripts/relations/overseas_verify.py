"""relations/overseas: precision check by an independent second reading.

  python -I -X utf8 scripts/relations/overseas_verify.py sample [--n 40] [--seed 20261016]
      stratified random sample of relations/overseas/edges.csv -> raw/overseas/verify/sample.jsonl
      (each item carries the claim and the source text the verifier needs; no classifier rationale)
  python -I -X utf8 scripts/relations/overseas_verify.py score
      reads raw/overseas/verify/judgments*.jsonl (verifier output: rel_id, verdict, error_type, reason)
      -> precision with Wilson 95% CI per source and overall; marks verified=spot on rows judged correct
"""
import argparse
import csv
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REL = ROOT / "relations" / "overseas"
RAW = ROOT / "raw" / "overseas"
VER = RAW / "verify"
EDGES = REL / "edges.csv"


def read_csv(p):
    return list(csv.DictReader(open(p, encoding="utf-8", newline="")))


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def cmd_sample(args):
    rows = read_csv(EDGES)
    nd = {r["code"]: r for r in read_csv(ROOT / "ref" / "name_dict.csv")}
    nodes = {r["node_id"]: r for r in read_csv(ROOT / "nodes.csv")}
    units = {}
    for line in open(RAW / "edgar" / "units.jsonl", encoding="utf-8"):
        u = json.loads(line)
        units[u["unit_id"]] = u
    rng = random.Random(args.seed)
    strata = defaultdict(list)
    for r in rows:
        strata["list" if r["source_type"] == "supplier_list" else "sec"].append(r)
    total = len(rows)
    picks = []
    for s, rs in sorted(strata.items()):
        k = max(15, round(args.n * len(rs) / total))
        if args.exclude_judged:
            judged = set()
            for jp in VER.glob("judgments*.jsonl"):
                judged |= {json.loads(x)["rel_id"] for x in open(jp, encoding="utf-8") if x.strip()}
            rs = [r for r in rs if r["rel_id"] not in judged]
        picks += rng.sample(rs, min(k, len(rs)))
    VER.mkdir(parents=True, exist_ok=True)

    def label(code):
        if not code:
            return "(unresolved)"
        if code in nd:
            return f"{code} {nd[code]['name_short']} ({nd[code]['name_full']}; {nd[code]['name_en_short']})"
        if code in nodes:
            return f"{code} {nodes[code]['name']}"
        return code

    out = VER / f"sample{args.tag}.jsonl"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for r in picks:
            item = {"rel_id": r["rel_id"], "source_type": r["source_type"], "period": r["period"],
                    "valid_from": r["valid_from"], "source_ref": r["source_ref"],
                    "claim": f"SUPPLIER = {r['src_raw']} -> resolved as {label(r['src'])};  "
                             f"CUSTOMER = {r['dst_raw']} -> resolved as {label(r['dst'])}",
                    "confidence_claimed": r["confidence"], "weight": r["weight"], "weight_type": r["weight_type"]}
            if r["source_type"] == "supplier_list":
                m = re.search(r"edition=([^;]+)", r["notes"])
                owner = re.search(r"owner=([^;]+)", r["notes"]).group(1)
                ed = m.group(1).strip()
                own_dir = next((p for p in (RAW / "lists").iterdir() if (p / f"{ed}.txt").exists()), None)
                text = (own_dir / f"{ed}.txt").read_text(encoding="utf-8") if own_dir else ""
                printed = re.search(r"printed=([^;]+)", r["notes"]).group(1).split(" | ")[0].strip()
                flat = re.sub(r"\s+", " ", text)
                i = flat.lower().find(printed.lower()[:25])
                item["evidence"] = {"list_owner": owner, "list_header": flat[:400],
                                    "excerpt": flat[max(0, i - 300): i + 500] if i >= 0 else "(name not found in text dump)"}
            else:
                uid = re.search(r"unit=(U[0-9a-f]+)", r["notes"]).group(1)
                u = units[uid]
                item["evidence"] = {"filer": u["filer_name"], "sentence": u["sentence"], "context": u["context"],
                                    "snippet_in_row": r["snippet"]}
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"sampled {len(picks)} rows -> {out}", {s: len(v) for s, v in strata.items()})


def cmd_score(args):
    rows = {r["rel_id"]: r for r in read_csv(EDGES)}
    judg = {}
    for p in sorted(VER.glob("judgments*.jsonl")):
        for line in open(p, encoding="utf-8"):
            if line.strip():
                j = json.loads(line)
                judg[j["rel_id"]] = j
    by = defaultdict(lambda: [0, 0])
    errs = []
    for rid, j in judg.items():
        r = rows.get(rid)
        if not r:
            continue
        s = "supplier_list" if r["source_type"] == "supplier_list" else "sec_10k_20f"
        ok = j["verdict"].strip().lower() == "correct"
        for key in (s, "all"):
            by[key][0] += ok
            by[key][1] += 1
        if not ok:
            errs.append((rid, s, j.get("error_type", ""), j.get("reason", "")))
    out = []
    for key in ("sec_10k_20f", "supplier_list", "all"):
        k, n = by[key]
        p, lo, hi = wilson(k, n)
        out.append((key, k, n, p, lo, hi))
        print(f"{key}: {k}/{n} correct, precision {p:.3f}, Wilson 95% CI [{lo:.3f}, {hi:.3f}]")
    for e in errs:
        print("ERROR", *e)
    with open(VER / "score.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["stratum", "correct", "n", "precision", "wilson_lo", "wilson_hi"])
        w.writerows(out)
    if args.mark:
        allrows = read_csv(EDGES)
        for r in allrows:
            j = judg.get(r["rel_id"])
            if j and j["verdict"].strip().lower() == "correct":
                r["verified"] = "spot"
        with open(EDGES, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(allrows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(allrows)
        print("marked verified=spot on correct sampled rows")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--n", type=int, default=40)
    s.add_argument("--seed", type=int, default=20261016)
    s.add_argument("--tag", default="", help="output raw/overseas/verify/sample<tag>.jsonl")
    s.add_argument("--exclude-judged", action="store_true", help="skip rows already in judgments*.jsonl")
    s.set_defaults(fn=cmd_sample)
    c = sub.add_parser("score")
    c.add_argument("--mark", action="store_true")
    c.set_defaults(fn=cmd_score)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
