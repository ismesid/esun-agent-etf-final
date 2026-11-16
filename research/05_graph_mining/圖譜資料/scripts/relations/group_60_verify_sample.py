"""Draw the spot-check samples for the second, independent reading (README §驗證).

    python group_60_verify_sample.py          -> raw/group/verify/owns_sample.csv, links_sample.csv
    python group_60_verify_sample.py score    -> reads raw/group/verify/*_verdict.csv, prints precision + Wilson CI

owns: 30 random owns rows whose src is resolved (the claims that create priced neighbours): is the holder in
that row of the cached MOPS file, is 目前持股 right, is the src code the same legal entity as the holder.
links: 30 group links from raw/group/links.csv (10 a, 10 b, 5 d, 5 e; rule f comes from the annual-report
agent's file and is checked there): does the cached file support the rule claimed.
"""
from __future__ import annotations

import math
import sys

import pandas as pd

from group_common import OUT, RAW, ROOT, read_csv

V = RAW / "verify"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def sample():
    V.mkdir(exist_ok=True)
    e = read_csv(OUT / "edges.csv")
    nd = read_csv(ROOT / "ref" / "name_dict.csv")
    full = dict(zip(nd.code, nd.name_full))
    o = e[(e.relation == "owns") & (e.src != "")].sample(30, random_state=20261016)
    o = o.assign(src_registered_name=o.src.map(lambda c: full.get(c, "")),
                 file=o.source_ref.map(lambda p: str(ROOT / p)))
    o[["rel_id", "src", "src_registered_name", "src_raw", "dst", "dst_raw", "weight", "period", "file",
       "source_page", "snippet", "notes"]].to_csv(V / "owns_sample.csv", index=False, encoding="utf-8")
    links = read_csv(RAW / "links.csv")
    quota = {"a": 10, "b": 10, "d": 5, "e": 5}   # stratified by rule
    links = pd.concat([links[links.rule == r].sample(n, random_state=20261016) for r, n in quota.items()])
    links = links.assign(file=links.file.map(lambda f: ";".join(str(RAW / "mops" / x) for x in f.split(";"))))
    links.to_csv(V / "links_sample.csv", index=False, encoding="utf-8")
    print("wrote", V)


def score():
    for name in ("owns", "links"):
        p = V / f"{name}_verdict.csv"
        if not p.exists():
            print(name, "no verdict file")
            continue
        v = read_csv(p)
        k, n = int((v.verdict == "correct").sum()), len(v)
        lo, hi = wilson(k, n)
        print(f"{name}: {k}/{n} = {k / n:.3f}, Wilson 95% [{lo:.3f}, {hi:.3f}]")


if __name__ == "__main__":
    score() if sys.argv[1:] == ["score"] else sample()
