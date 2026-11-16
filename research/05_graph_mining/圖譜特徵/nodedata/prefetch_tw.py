"""Fill the raw archive with full-market TWSE/TPEx daily snapshots and ex-rights tables, so later runs read
from cache. Safe to stop and restart: finished requests are cached by the data layer's HttpClient.

    py -3.14 -m nodedata.prefetch_tw 2022-01-01 2024-12-31
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from .joyce import HttpClient, ProviderError, TPExProvider, TWSEProvider
from .tw import tw_ex_rights

RAW = Path(__file__).resolve().parents[2] / "圖譜資料" / "raw" / "nodedata" / "http"


def main(start: str, end: str) -> None:
    client = HttpClient(RAW, interval=2)
    failed = []
    days = pd.bdate_range(start, end).strftime("%Y-%m-%d")
    for k, d in enumerate(days):
        for p in (TWSEProvider(client), TPExProvider(client)):
            try:
                p.snapshot(d)
            except ProviderError as e:
                failed.append((d, p.name, str(e)))
        if k % 50 == 0:
            print(f"{d} {k + 1}/{len(days)} failed={len(failed)}", flush=True)
    tw_ex_rights(start, end, client)
    print(f"done: {len(days)} weekdays, failed={len(failed)}")
    for f in failed:
        print("FAILED", *f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
