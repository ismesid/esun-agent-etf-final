"""Neighbour features over the multi-relation graph (圖譜資料/integration/edges_all.csv).

Same timing rule as graphfeat.edges: on decision date t an edge row is usable iff valid_from < t <= valid_to
(valid_to empty = still current). Same aggregation as graphfeat.propagate, generalised:

- direction: "down" = the tradable is the edge's src (a supplier) and its neighbours are the dsts (customers);
  "up" = the tradable is the dst, neighbours are the srcs; "both" = undirected families (same_group, peers).
- weights: "equal" (every neighbour one vote; a pair listed in several active rows counts once) or "share"
  (the disclosed share of the pair, 0-1; neighbours without one get the mean of the known shares of the same
  tradable on that date, or 1 if none is known; weights are then normalised over neighbours with a value).
- exclude: edges (a, b, valid_from, valid_to), undirected - a neighbour that is in the same business group as
  the tradable on that date is dropped, so a family test is not a group-momentum test in disguise.

A tradable with no usable neighbour gets NaN (never 0).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import sparse


def load_edges_all(path) -> pd.DataFrame:
    e = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    e["valid_from"] = pd.to_datetime(e["valid_from"])
    e["valid_to"] = pd.to_datetime(e["valid_to"].replace("", None))
    return e


def select(e: pd.DataFrame, *, relation=None, family=None, sources=None, in_default: bool = True) -> pd.DataFrame:
    """Rows of edges_all with an id on both ends, no self loop, optionally only the recommended subset."""
    m = (e["src"] != "") & (e["dst"] != "") & (e["src"] != e["dst"])
    if in_default:
        m &= e["in_default"] == "Y"
    if relation is not None:
        m &= e["relation"].isin([relation] if isinstance(relation, str) else relation)
    if family is not None:
        m &= e["family"].isin([family] if isinstance(family, str) else family)
    if sources is not None:
        m &= e["source"].isin(sources)
    return e.loc[m].reset_index(drop=True)


def attach_weights(e: pd.DataFrame, weights: pd.DataFrame) -> pd.DataFrame:
    """Add w_down (dst's share of the src's sales) and w_up (src's share of the dst's purchases) from edge_weights.csv."""
    w = weights[["source", "rel_id", "cust_share_of_supplier_sales", "supp_share_of_buyer_purchases"]].rename(
        columns={"cust_share_of_supplier_sales": "w_down", "supp_share_of_buyer_purchases": "w_up"})
    for c in ("w_down", "w_up"):
        w[c] = pd.to_numeric(w[c], errors="coerce")
    return e.merge(w, on=["source", "rel_id"], how="left")


def _active(vf: np.ndarray, vt: np.ndarray, t: np.datetime64) -> np.ndarray:
    return (vf < t) & (np.isnat(vt) | (t <= vt))


class Operator:
    """One sparse (tradable x columns) matrix per decision date; apply() turns a values panel into a feature panel."""

    def __init__(self, dates, tradable, mats):
        self.dates, self.tradable, self.mats = pd.DatetimeIndex(dates), list(tradable), mats

    def apply(self, X: np.ndarray) -> pd.DataFrame:
        seen = ~np.isnan(X)
        X0 = np.where(seen, X, 0.0)
        out = np.full((len(X), len(self.tradable)), np.nan)
        for k, A in enumerate(self.mats):
            if A is None:
                continue
            num, den = A @ X0[k], A @ seen[k].astype(float)
            with np.errstate(invalid="ignore", divide="ignore"):
                out[k] = np.where(den > 0, num / den, np.nan)
        return pd.DataFrame(out, index=self.dates, columns=self.tradable)

    def n_neighbours(self) -> pd.DataFrame:
        """Active neighbours per tradable and date, whether or not they have a value that day."""
        out = np.zeros((len(self.dates), len(self.tradable)))
        for k, A in enumerate(self.mats):
            if A is not None:
                out[k] = np.asarray((A != 0).sum(axis=1)).ravel()
        return pd.DataFrame(out, index=self.dates, columns=self.tradable)


def build_operator(edges: pd.DataFrame, dates, tradable, columns, *, direction: str, weights: str = "equal",
                   exclude: pd.DataFrame | None = None) -> Operator:
    if direction not in {"down", "up", "both"}:
        raise ValueError(direction)
    if weights not in {"equal", "share"}:
        raise ValueError(weights)
    dates = pd.DatetimeIndex(dates)
    row = {n: k for k, n in enumerate(tradable)}
    col = {n: k for k, n in enumerate(columns)}
    nr, nc = len(row), len(col)

    def arrays(e, a, b, w=None):
        ri = e[a].map(lambda x: row.get(x, -1)).to_numpy()
        ci = e[b].map(lambda x: col.get(x, -1)).to_numpy()
        keep = (ri >= 0) & (ci >= 0) & (e[a].to_numpy() != e[b].to_numpy())
        wv = np.full(len(e), np.nan) if w is None else pd.to_numeric(e[w], errors="coerce").to_numpy(dtype=float)
        return (ri[keep], ci[keep], e["valid_from"].to_numpy("datetime64[ns]")[keep], e["valid_to"].to_numpy("datetime64[ns]")[keep], wv[keep])

    parts = []
    if direction in ("down", "both"):
        parts.append(arrays(edges, "src", "dst", "w_down" if weights == "share" else None))
    if direction in ("up", "both"):
        parts.append(arrays(edges, "dst", "src", "w_up" if weights == "share" else None))
    ri, ci, vf, vt, wv = (np.concatenate([p[i] for p in parts]) for i in range(5))

    gparts = []
    if exclude is not None and len(exclude):
        for a, b in (("src", "dst"), ("dst", "src")):
            gparts.append(arrays(exclude, a, b))
        gri, gci, gvf, gvt, _ = (np.concatenate([p[i] for p in gparts]) for i in range(5))

    mats = []
    for t in dates.to_numpy("datetime64[ns]"):
        m = _active(vf, vt, t)
        if not m.any():
            mats.append(None)
            continue
        r, c, w = ri[m], ci[m], wv[m]
        pair = pd.DataFrame({"r": r, "c": c, "w": w}).groupby(["r", "c"], sort=False)["w"].mean().reset_index()  # one row per pair
        if weights == "equal":
            pair["w"] = 1.0
        else:
            known = pair.groupby("r")["w"].transform("mean")  # mean of known shares of this tradable (NaN-skipping)
            pair["w"] = pair["w"].fillna(known).fillna(1.0)
        A = sparse.csr_matrix((pair["w"].to_numpy(), (pair["r"].to_numpy(), pair["c"].to_numpy())), shape=(nr, nc))
        if gparts:
            g = _active(gvf, gvt, t)
            if g.any():
                G = sparse.csr_matrix((np.ones(g.sum()), (gri[g], gci[g])), shape=(nr, nc))
                G.data[:] = 1.0
                A = A - A.multiply(G)
                A.eliminate_zeros()
        mats.append(A if A.nnz else None)
    return Operator(dates, tradable, mats)


def group_permutation(columns, groups: dict, rng: np.random.Generator) -> np.ndarray:
    """Column order for the placebo: every node takes the value series of a random node of its own group
    (graphfeat.propagate.permute_nodes, as an index so the sparse operators can be reused)."""
    cols = list(columns)
    perm = np.arange(len(cols))
    by: dict = {}
    for k, c in enumerate(cols):
        by.setdefault(groups.get(c), []).append(k)
    for idx in by.values():
        perm[idx] = np.array(idx)[rng.permutation(len(idx))]
    return perm
