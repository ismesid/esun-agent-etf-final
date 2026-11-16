"""Fetch MOPS 重大訊息 lists and details (new site, cached, >= 3.2 s apart across processes).

  python mops_material_fetch.py lists --tier T0 [--codes 2412,2344] [--years 2013,2023]
  python mops_material_fetch.py details [--limit N]       # reads raw/mops_material/candidates.csv

lists   : POST api/t05st01 {companyId, year(ROC), month:all} -> subject, date, time, detail key.
details : POST api/t05st01_detail {companyId, marketKind, enterDate, serialNumber}
          -> 符合條款, 事實發生日, 說明 (full text). One request per announcement (no batch form exists).
Detail order follows candidates.csv `priority` (lower first), so the most useful rows land first.
"""
from __future__ import annotations

import argparse
import sys
import time

import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from mops_material_common import (LOG, RAW, YEARS, cached, list_body, post,  # noqa: E402
                                  setup_logging, target_companies)


def fetch_lists(tier: str, codes: list[str] | None, years: list[int]) -> None:
    pairs = target_companies(tier)
    if codes:
        pairs = [p for p in pairs if p[0] in codes or p[1] in codes]
    todo = [(c, y) for c, _ in pairs for y in years if cached("t05st01", list_body(c, y)) is None]
    LOG.info("lists tier=%s companies=%d years=%d to_fetch=%d", tier, len(pairs), len(years), len(todo))
    t0 = time.time()
    for i, (code, y) in enumerate(todo, 1):
        payload = post("t05st01", list_body(code, y))
        n = len(payload["result"]["data"]) if payload and payload.get("result") else 0
        if i % 25 == 0 or i == len(todo):
            LOG.info("lists %d/%d %s %d rows=%d elapsed=%.0fs", i, len(todo), code, y, n, time.time() - t0)


def detail_body(r) -> dict:
    return {"companyId": r.company_id, "marketKind": r.market_kind,
            "enterDate": r.enter_date, "serialNumber": str(r.serial)}


def fetch_details(limit: int | None, max_priority: int | None, codes: list[str] | None,
                  years: list[int] | None) -> None:
    cand = pd.read_csv(RAW / "candidates.csv", dtype=str, keep_default_na=False)
    cand["priority"] = cand["priority"].astype(int)
    cand = cand[cand.fetch == "Y"].copy()
    # Round-robin inside a priority: the n-th notice of each (company, year, subject) group comes before
    # the (n+1)-th of any group, so repeated forms (e.g. 2330's daily equipment orders) are spread over
    # years and form types, and stopping early still leaves balanced coverage.
    subj = cand.subject.str.replace(r"[0-9０-９]+", "#", regex=True).str.replace(r"\s", "", regex=True)
    cand["rr"] = cand.groupby([cand.company_id, cand.date.str[:4], subj]).cumcount()
    cand = cand.sort_values(["priority", "rr", "date", "company_id"])
    # Inside one (priority, rr) tier interleave the years (one notice per year, then the next, ...) so that
    # stopping early leaves every year 2013-2024 represented instead of only the oldest ones.
    cand["yr_pos"] = cand.groupby(["priority", "rr", cand.date.str[:4]]).cumcount()
    cand = cand.sort_values(["priority", "rr", "yr_pos", "date", "company_id"])
    if max_priority is not None:
        cand = cand[cand.priority <= max_priority]
    if codes:
        cand = cand[cand.company_id.isin(codes) | cand.node_id.isin(codes)]
    if years:
        cand = cand[cand.date.str[:4].astype(int).isin(years)]
    todo = [r for r in cand.itertuples() if cached("t05st01_detail", detail_body(r)) is None]
    if limit:
        todo = todo[:limit]
    LOG.info("details candidates=%d to_fetch=%d", len(cand), len(todo))
    t0 = time.time()
    refused: set[str] = set()                     # companies whose details MOPS no longer serves
    for i, r in enumerate(todo, 1):
        if r.company_id in refused:
            continue
        pl = post("t05st01_detail", detail_body(r))
        if pl and pl.get("code") == 500:
            refused.add(r.company_id)
            LOG.info("details refused for %s: %s (skipping its other notices)", r.company_id, pl.get("message"))
        if i % 50 == 0 or i == len(todo):
            LOG.info("details %d/%d p%d %s %s elapsed=%.0fs", i, len(todo), r.priority, r.company_id,
                     r.date, time.time() - t0)


def main() -> None:
    setup_logging()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("lists")
    a.add_argument("--tier", default="T0", choices=["T0", "T1"])
    a.add_argument("--codes", default="")
    a.add_argument("--years", default="")
    d = sub.add_parser("details")
    d.add_argument("--limit", type=int, default=None)
    d.add_argument("--max-priority", type=int, default=None)
    d.add_argument("--codes", default="")
    d.add_argument("--years", default="")
    args = ap.parse_args()
    if args.cmd == "lists":
        years = [int(y) for y in args.years.split(",")] if args.years else list(YEARS)
        fetch_lists(args.tier, [c for c in args.codes.split(",") if c] or None, years)
    else:
        fetch_details(args.limit, args.max_priority, [c for c in args.codes.split(",") if c] or None,
                      [int(y) for y in args.years.split(",")] if args.years else None)


if __name__ == "__main__":
    main()
