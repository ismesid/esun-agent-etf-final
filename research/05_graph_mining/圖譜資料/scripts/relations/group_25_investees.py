"""Pick the non-target companies whose full history is worth fetching -> raw/group/investees.txt.

Run after `group_10_fetch.py market 2024-12`, group_20_parse.py and group_30_build.py. A company is
picked when, in any market-wide snapshot (default 2024-12), it
  - is in a group component (rules a-e, JV rule applied) together with one of the 150, or
  - is held by one of the 150, or holds one of the 150 (resolved holder, >= 1% or a board seat), or
  - is the old stock code of a target (code_change rows of relations/group/same_as_candidates.csv).
`group_10_fetch.py investees` then fetches every snapshot month for these codes.
"""
from __future__ import annotations

import sys

from group_common import OUT, RAW, ROOT, read_csv
from group_10_fetch import target_codes
from group_30_build import UF, control_links, load_chairs, load_holders, use_links


def main(months: list[str]):
    targets = set(target_codes())
    t0 = set(read_csv(ROOT / "ref" / "node_sources.csv").query("category == 'T0_150'").node_id)
    hold, shares = load_holders()
    chairs, directors = load_chairs()
    picked = set()
    for ym in months:
        listed = {c for (y, c) in shares if y == ym and len(c) == 4}
        x = hold[(hold.ym == ym) & (hold.src_code != "") & (hold.section == "parent")]
        x = x[(x.pct >= 1) | x.seat]
        picked |= set(x.loc[x.src_code.isin(t0), "code"])      # held by one of the 150
        picked |= set(x.loc[x.code.isin(t0), "src_code"])      # holds one of the 150
        links = control_links(hold, chairs, directors, ym, listed)
        links = links[use_links(links.reset_index(drop=True)).values]
        uf = UF()
        for a, b in zip(links.ks, links.kd):
            uf.union(a, b)
        comps = {}
        for k in list(uf.p):
            comps.setdefault(uf.find(k), set()).add(k)
        for members in comps.values():
            if members & t0:
                picked |= {m for m in members if m in listed}
    sa = OUT / "same_as_candidates.csv"
    if sa.exists():
        s = read_csv(sa)
        picked |= set(s.loc[(s.kind == "code_change") & s.node_id.isin(targets), "same_as"])
    picked = sorted(c for c in picked - targets if c.isdigit() and len(c) == 4)
    (RAW / "investees.txt").write_text("\n".join(picked) + "\n", encoding="utf-8")
    print(len(picked), "codes:", " ".join(picked))


if __name__ == "__main__":
    main(sys.argv[1].split(",") if len(sys.argv) > 1 else ["2024-12"])
