"""Flatten every cached stapap1 response into raw/group/holdings.csv (one row per table row).

Columns: code (queried company), ym (snapshot), section (parent / sub), company (section's company name),
company_old, sub_code, title (職稱), holder (姓名, raw), shares_now (目前持股), shares_elected (選任時持股),
row (row number in the section), file (cache file under raw/group/mops/), carried_from (snapshot the row
was copied from when this company was not queried in this snapshot; empty for fetched rows).
Also writes raw/group/companies.csv: code, ym, name, old_name, market for every answered request, and
raw/group/no_data.csv for requests MOPS answered with "查無相符資料".
"""
from __future__ import annotations

import json

import pandas as pd

from group_10_fetch import SNAPSHOTS
from group_common import RAW


def num(s: str) -> float:
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return float("nan")


def main():
    rows, comps, empty = [], [], []
    for f in sorted((RAW / "mops").glob("stapap1_*.json")):
        env = json.loads(f.read_text(encoding="utf-8"))
        b, p = env["body"], env["payload"]
        ym = f"{int(b['year']) + 1911}-{int(b['month']):02d}"
        code = b["companyId"]
        if p.get("code") != 200 or not p.get("result"):
            empty.append((code, ym, p.get("code"), p.get("message")))
            continue
        res = p["result"]
        pc = res["parentCompany"]
        if pc["yymm"] != f"{b['year']}{int(b['month']):02d}":
            empty.append((code, ym, "yymm", pc["yymm"]))
            continue
        comps.append((code, ym, pc["companyName"].strip(), (pc.get("companyOldName") or "").strip(),
                      pc.get("marketName", ""), pc.get("companyAbbreviation", "")))
        sections = [("parent", "", pc)] + [("sub", s.get("companyId", ""), s) for s in res.get("subsidiary") or []]
        for sec, sub_code, s in sections:
            for i, r in enumerate(s.get("data") or []):
                # parent rows: 職稱,姓名,選任時持股,目前持股,...; sub rows have the same first four columns
                rows.append((code, ym, sec, s.get("companyName", "").strip(),
                             (s.get("companyOldName") or "").strip(), sub_code, r[0].strip(), r[1].strip(),
                             num(r[3]), num(r[2]), i, f.name))
    cols = ["code", "ym", "section", "company", "company_old", "sub_code", "title", "holder", "shares_now",
            "shares_elected", "row", "file"]
    df = pd.DataFrame(rows, columns=cols).assign(carried_from="")
    # carry a company's table one snapshot forward when that snapshot was not queried at all (companies
    # fetched only in some years); the copy is used no earlier than the later snapshot's valid_from
    queried = {(c, m) for c, m, *_ in comps} | {(c, m) for c, m, *_ in empty}
    order = sorted(SNAPSHOTS)
    nxt = {a: b for a, b in zip(order, order[1:])}
    carry = []
    for (code, ym), part in df.groupby(["code", "ym"]):
        to = nxt.get(ym)
        if to and (code, to) not in queried:
            carry.append(part.assign(ym=to, carried_from=ym))
    if carry:
        df = pd.concat([df] + carry, ignore_index=True)
    df.to_csv(RAW / "holdings.csv", index=False, encoding="utf-8")
    print(f"carried forward: {sum(len(c) for c in carry)} rows in {len(carry)} company-months")
    pd.DataFrame(comps, columns=["code", "ym", "name", "old_name", "market", "abbr"]).to_csv(
        RAW / "companies.csv", index=False, encoding="utf-8")
    pd.DataFrame(empty, columns=["code", "ym", "status", "message"]).to_csv(
        RAW / "no_data.csv", index=False, encoding="utf-8")
    print(f"{len(rows)} rows, {len(comps)} company-months, {len(empty)} without data")


if __name__ == "__main__":
    main()
