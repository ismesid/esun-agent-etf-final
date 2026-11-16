"""Merge the open_data parts into relations/open_data/edges.csv, assign rel_id (OD_000001...) and check
the relations/README.md format rules.

Inputs: raw/open_data/parts/io_link.csv, raw/open_data/parts/tech_peer.csv
Usage:  python -I scripts/relations/open_data_merge.py
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import EDGE_FIELDS, OUT, RAW, log  # noqa: E402

PARTS = ["io_link.csv", "tech_peer.csv"]
REQUIRED = ["rel_id", "src_raw", "dst_raw", "relation", "directed", "confidence", "period", "valid_from",
            "source_type", "source_ref", "extracted_by", "verified"]
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# allowed values (relations/README.md)
ENUMS = {"relation": {"io_link", "tech_peer"}, "directed": {"Y", "N"}, "confidence": {"A", "B", "C", "D"},
         "weight_type": {"io_coef", "cosine"}, "verified": {"none", "spot", "full"},
         "source_type": {"io_table", "patent"}}


def check(df):
    errs = []
    for c in REQUIRED:
        n = (df[c].astype(str).str.strip() == "").sum()
        if n:
            errs.append(f"{c}: {n} empty")
    for c, ok in ENUMS.items():
        bad = set(df[c]) - ok
        if bad:
            errs.append(f"{c}: unexpected values {sorted(bad)}")
    if not df["extracted_by"].str.match(r"^(rule|human|llm:.+)$").all():
        errs.append("bad extracted_by")
    if not pd.to_numeric(df["weight"], errors="coerce").between(0, 1).all():
        errs.append("weight not numeric in [0, 1]")
    und = df[df["directed"] == "N"]
    if (und["src"] >= und["dst"]).any():
        errs.append("undirected rows with src >= dst")
    if not df["valid_from"].str.match(DATE).all():
        errs.append("bad valid_from")
    vt = df[df["valid_to"] != ""]
    if not vt["valid_to"].str.match(DATE).all() or (vt["valid_to"] <= vt["valid_from"]).any():
        errs.append("bad valid_to")
    if df["rel_id"].duplicated().any():
        errs.append("duplicate rel_id")
    if df.duplicated(["src", "dst", "relation", "period", "valid_from"]).any():
        errs.append("duplicate edge rows")
    return errs


def main():
    frames = [pd.read_csv(RAW / "parts" / p, dtype=str, keep_default_na=False) for p in PARTS
              if (RAW / "parts" / p).exists()]
    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["relation", "period", "valid_from", "src", "dst"]).reset_index(drop=True)
    df.insert(0, "rel_id", [f"OD_{i + 1:06d}" for i in range(len(df))])
    df = df[EDGE_FIELDS]
    errs = check(df)
    if errs:
        raise SystemExit("format check failed: " + "; ".join(errs))
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "edges.csv", index=False, encoding="utf-8")
    log(f"edges.csv: {len(df)} rows " + str(df.groupby("relation").size().to_dict()))


if __name__ == "__main__":
    main()
