"""Fill the raw archive with what 2013-2024 node values still need beyond prefetch_tw: the official total-return
indices (TWSE MFI94U, TPEx indexInfo/ROE; one request per month each) and the ex-rights tables for the
years not yet archived. Finished requests are cached by the data layer's HttpClient, so it is safe to stop
and restart.

    py -3.14 -m nodedata.prefetch_index 2012-07-01 2024-12-31

Never ask for dates after 2024-12-31: later data belongs to the final-review window (資料時間窗規劃).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from .joyce import HttpClient, ProviderError
from .tw import tw_ex_rights, tw_return_indices

RAW = Path(__file__).resolve().parents[2] / "圖譜資料" / "raw" / "nodedata" / "http"
FREEZE = pd.Timestamp("2024-12-31")


def main(start: str, end: str) -> None:
    if pd.Timestamp(end) > FREEZE:
        raise SystemExit(f"end {end} is after {FREEZE.date()}: final-review window, not fetched")
    client = HttpClient(RAW, interval=2)
    failed = []
    for y in range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1):
        a, b = max(pd.Timestamp(start), pd.Timestamp(y, 1, 1)), min(pd.Timestamp(end), pd.Timestamp(y, 12, 31))
        try:
            idx = tw_return_indices(a, b, client)
            print(f"{y}: index rows {len(idx)} cols {list(idx.columns)}", flush=True)
        except ProviderError as e:
            failed.append((y, "index", str(e)))
            print(f"{y}: index FAILED {e}", flush=True)
        try:
            ex = tw_ex_rights(a, b, client)
            print(f"{y}: ex-rights rows {len(ex)}", flush=True)
        except ProviderError as e:
            failed.append((y, "ex_rights", str(e)))
            print(f"{y}: ex-rights FAILED {e}", flush=True)
    print(f"done; failed={len(failed)}")
    for f in failed:
        print("FAILED", *f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
