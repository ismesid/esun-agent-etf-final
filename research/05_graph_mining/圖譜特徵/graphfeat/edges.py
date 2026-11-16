"""Point-in-time edge snapshots from 圖譜資料/edges.csv (format: 圖譜資料/資料格式.md)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def load_edges(path) -> pd.DataFrame:
    e = pd.read_csv(path, dtype=str, keep_default_na=False)
    e["valid_from"] = pd.to_datetime(e["valid_from"])
    e["valid_to"] = pd.to_datetime(e["valid_to"].replace("", None))  # empty -> NaT (still current)
    return e


def active_mask(edges: pd.DataFrame, dates) -> np.ndarray:
    """Boolean (len(dates), len(edges)): which edge rows a decision made before the open on each date may use.

    An annual report uploaded on day d is usable from d+1 (delay-1, same rule as prices), so a row is active
    iff valid_from < t <= valid_to; valid_to = NaT means not yet replaced.
    """
    d = np.asarray(pd.DatetimeIndex(dates), dtype="datetime64[ns]")[:, None]
    vf = edges["valid_from"].to_numpy("datetime64[ns]")[None, :]
    vt = edges["valid_to"].to_numpy("datetime64[ns]")[None, :]
    return (vf < d) & (np.isnat(vt) | (d <= vt))


def snapshot(edges: pd.DataFrame, t) -> pd.DataFrame:
    return edges.loc[active_mask(edges, [t])[0]]
