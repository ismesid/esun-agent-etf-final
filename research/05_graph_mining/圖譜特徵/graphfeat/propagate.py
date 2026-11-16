"""Neighbour features: carry node values one hop along the supply-chain edges (equal weights, 方案 1)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .edges import active_mask


def neighbor_features(edges: pd.DataFrame, values: pd.DataFrame, tradable, relation: str = "supplier_of") -> dict:
    """For each date t (= values.index) and tradable node i:

    up[t, i]   = mean of values[t, j] over suppliers j  (edge j -> i)
    down[t, i] = mean of values[t, k] over customers k  (edge i -> k)

    using only the edge rows active at t (edges.active_mask). values is wide (index = decision date,
    columns = node_id) and every cell must already be usable at its index date (e.g. the T-1 residual
    return stored under T). Neighbours whose value is NaN or that have no column are left out; a node
    with no usable neighbour gets NaN. The same pair appearing in several active rows counts once.
    """
    tradable = list(tradable)
    edges = edges[edges["relation"] == relation]
    col = {n: k for k, n in enumerate(values.columns)}
    row = {n: k for k, n in enumerate(tradable)}
    src = edges["src"].to_numpy()
    dst = edges["dst"].to_numpy()

    X = values.to_numpy(dtype=float)
    seen = ~np.isnan(X)
    X0 = np.where(seen, X, 0.0)
    up = np.full((len(values), len(tradable)), np.nan)
    down = np.full_like(up, np.nan)

    patterns, which = np.unique(active_mask(edges, values.index), axis=0, return_inverse=True)
    for p, pattern in enumerate(patterns):
        A_up = np.zeros((len(tradable), len(col)))
        A_down = np.zeros_like(A_up)
        for s, d in zip(src[pattern], dst[pattern]):
            if s == d:
                continue
            if d in row and s in col:
                A_up[row[d], col[s]] = 1.0
            if s in row and d in col:
                A_down[row[s], col[d]] = 1.0
        t = which.ravel() == p
        for out, A in ((up, A_up), (down, A_down)):
            n = seen[t].astype(float) @ A.T
            with np.errstate(invalid="ignore", divide="ignore"):
                out[t] = np.where(n > 0, (X0[t] @ A.T) / n, np.nan)

    frame = lambda a: pd.DataFrame(a, index=values.index, columns=tradable)
    return {"up": frame(up), "down": frame(down)}


def permute_nodes(values: pd.DataFrame, rng: np.random.Generator, groups: dict | None = None) -> pd.DataFrame:
    """Edge-shuffle control (方案 5b) done as a relabelling: every node takes the value series of a random
    node from its own group (default: one group), so the graph shape and degrees stay the same but each
    tradable's neighbours carry someone else's values."""
    groups = groups or {}
    cols = list(values.columns)
    new = list(cols)
    by_group: dict = {}
    for k, c in enumerate(cols):
        by_group.setdefault(groups.get(c), []).append(k)
    for idx in by_group.values():
        for k, j in zip(idx, rng.permutation(idx)):
            new[k] = cols[j]
    out = values[new].copy()
    out.columns = cols
    return out
