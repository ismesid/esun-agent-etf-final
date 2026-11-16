"""Fetch MOPS 董監事持股餘額 (new API `stapap1`, one company-month per request) into raw/group/mops/.

    python group_10_fetch.py targets            # 150 + T1 Taiwan nodes, every snapshot month
    python group_10_fetch.py market 2024-12     # every stock listed that month-end (raw/group/shares.csv)
    python group_10_fetch.py codes 2330,2303 2012-12,2024-12
    python group_10_fetch.py investees odd      # codes picked by group_25_investees.py; odd | even | all years

Snapshots: December of 2011..2025 plus the latest month (SNAPSHOTS). Interval 3.5 s; cached requests are
never repeated, so every mode can be re-run safely and resumes where it stopped.
"""
from __future__ import annotations

import sys

from group_common import OUT, RAW, ROOT, MopsClient, TransientError, read_csv

SNAPSHOTS = [f"{y}-12" for y in range(2011, 2026)] + ["2026-09"]


def body(code: str, ym: str) -> dict:
    y, m = ym.split("-")
    return {"companyId": code, "dataType": "2", "year": str(int(y) - 1911), "month": str(int(m))}


def target_codes() -> list[str]:
    src = read_csv(ROOT / "ref" / "node_sources.csv")
    t0 = sorted(src.loc[src.category == "T0_150", "node_id"])
    t1 = src[src.category.isin(["tw_listed", "tw_emerging", "tw_public"])]
    codes = [c for c in t1.price_symbol.tolist() + t1.revenue_id.tolist() if c.isdigit()]
    return t0 + sorted(set(codes) - set(t0))


def run(codes: list[str], months: list[str]) -> None:
    cli = MopsClient()
    todo = [(c, m) for m in months for c in codes]
    n_err = 0
    for i, (c, m) in enumerate(todo, 1):
        try:
            p = cli.post("stapap1", body(c, m))
        except TransientError as e:
            n_err += 1
            print("TRANSIENT", e, flush=True)
            continue
        except Exception as e:  # network failure after retries: keep going, re-run picks it up
            n_err += 1
            print("FAILED", c, m, type(e).__name__, flush=True)
            continue
        if i % 50 == 0 or cli.misses <= 3:
            print(f"{i}/{len(todo)} {c} {m} code={p.get('code')} {p.get('message')} "
                  f"(hits {cli.hits}, fetched {cli.misses})", flush=True)
    print(f"done: {len(todo)} requests, cache hits {cli.hits}, fetched {cli.misses}, errors {n_err}")


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "targets":  # most recent first, so a partial run still covers the test years
        run(target_codes(), ["2024-12"] + sorted(set(SNAPSHOTS) - {"2024-12"}, reverse=True))
    elif mode == "market":  # every stock listed at that month-end (shares.csv, so delisted ones are included)
        sh = read_csv(RAW / "shares.csv")
        for ym in sys.argv[2].split(","):
            # TDRs (名稱以 -DR 結尾，9103 等) are exempt: MOPS answers 第二上市（櫃）公司免申報本項資訊
            codes = set(sh[(sh.ym == ym) & sh.code.str.fullmatch(r"[1-9]\d{3}") & ~sh.name.str.endswith("-DR")].code)
            run(sorted(codes - set(target_codes())), [ym])
    elif mode == "codes":
        run(sys.argv[2].split(","), sys.argv[3].split(","))
    elif mode == "investees":  # odd years first; group_30_build carries a company's data one snapshot forward
        codes = (RAW / "investees.txt").read_text(encoding="utf-8").split()
        which = sys.argv[2] if len(sys.argv) > 2 else "all"
        odd = [m for m in SNAPSHOTS if int(m[:4]) % 2 == 1 or m >= "2025"]
        even = [m for m in SNAPSHOTS if m not in odd]
        run(codes, sorted(odd, reverse=True) if which == "odd" else sorted(even, reverse=True) if which == "even"
            else sorted(SNAPSHOTS, reverse=True))
    else:
        raise SystemExit(__doc__)
