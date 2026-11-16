"""Seed nodes.csv with the candidate-pool companies (T0 nodes).

Appends only pool companies that are not yet in nodes.csv; existing rows and the header are never
touched. aliases = "<name_full>;<name_en_short>" taken from ref/name_dict.csv (run build_name_dict.py
first). Prints any pool code missing from the dictionary and any name that differs from name_short.

Usage:  py -3.14 -I -u seed_nodes.py
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # TZZ/圖譜資料
POOL = ROOT.parent / "候選池資料" / "主題候選池_AI硬體104家.csv"
NODES = ROOT / "nodes.csv"
DICT = ROOT / "ref" / "name_dict.csv"


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


def main():
    header, existing = read(NODES)
    have = {r["node_id"] for r in existing}
    _, names = read(DICT)
    names = {r["code"]: r for r in names}
    _, pool = read(POOL)

    new, missing, differ = [], [], []
    for p in pool:
        code = p["code"].strip()
        if code in have:
            continue
        d = names.get(code)
        if d is None:
            missing.append(code)
            aliases, market = "", ""
        else:
            aliases = ";".join(x for x in (d["name_full"], d["name_en_short"]) if x)
            market = d["market"]
            if d["name_short"] != p["name"].strip():
                differ.append((code, p["name"], d["name_short"]))
        new.append(dict(node_id=code, name=p["name"].strip(), aliases=aliases, ticker=code, market=market,
                        country="TW", listed="Y", in_pool="Y", pool_tier=p["tier"].strip(), graph_tier="T0",
                        layer=p["layer"].strip(), same_as=""))
    with open(NODES, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writerows(new)
    print(f"existing rows: {len(existing)}, appended: {len(new)}")
    print(f"not in name_dict: {missing}")
    print(f"pool name != dict name_short: {differ}")


if __name__ == "__main__":
    sys.exit(main())
