import numpy as np
import pandas as pd
import pytest

from graphfeat.edges import snapshot
from graphfeat.propagate import neighbor_features, permute_nodes

NaT = pd.NaT
DATES = pd.to_datetime(["2024-01-10", "2024-01-11", "2024-03-05", "2024-03-06", "2024-03-07"])


def _toy():
    """A and B are tradable. A's report uploaded 2024-01-10 lists C; its next report (2024-03-05) lists D
    instead. F supplies A throughout; A supplies B. E has no value column; Z is tradable without values."""
    rows = [
        ("C", "A", "supplier_of", "2024-01-10", "2024-03-05"),
        ("C", "A", "supplier_of", "2024-01-10", "2024-03-05"),  # same pair from a second row: counted once
        ("D", "A", "supplier_of", "2024-03-05", None),
        ("F", "A", "supplier_of", "2024-01-01", None),
        ("A", "B", "supplier_of", "2023-05-01", None),
        ("B", "B", "supplier_of", "2023-05-01", None),  # self loop: ignored
        ("E", "A", "supplier_of", "2023-05-01", None),  # no value column: ignored
        ("C", "B", "owns", "2023-05-01", None),         # other relation: ignored
    ]
    e = pd.DataFrame(rows, columns=["src", "dst", "relation", "valid_from", "valid_to"])
    e["valid_from"] = pd.to_datetime(e["valid_from"])
    e["valid_to"] = pd.to_datetime(e["valid_to"])
    v = pd.DataFrame({"A": 1.0, "B": 2.0, "C": 10.0, "D": [20, 20, 20, 20, np.nan], "F": 30.0}, index=DATES)
    return e, v


def test_hand_computed_one_hop_features():
    e, v = _toy()
    out = neighbor_features(e, v, ["A", "B", "Z"])
    # A upstream: 01-10 C not yet usable (uploaded that day) -> F only; 01-11 C and F; 03-05 D uploaded that
    # day, C still current; 03-06 D replaces C; 03-07 D has no value -> F only.
    assert out["up"]["A"].tolist() == [30, 20, 20, 25, 30]
    assert out["up"]["B"].tolist() == [1] * 5
    assert out["down"]["A"].tolist() == [2] * 5
    assert out["down"]["B"].isna().all()
    assert out["up"]["Z"].isna().all() and out["down"]["Z"].isna().all()


def test_snapshot_never_uses_an_edge_on_or_before_its_upload_day():
    e, _ = _toy()
    for t in pd.date_range("2023-04-01", "2024-12-31"):
        s = snapshot(e, t)
        assert (s["valid_from"] < t).all()
        assert (s["valid_to"].isna() | (t <= s["valid_to"])).all()


def test_permute_nodes_keeps_series_inside_groups():
    v = pd.DataFrame(np.arange(12.0).reshape(2, 6), columns=list("abcdef"))
    groups = {"a": 1, "b": 1, "c": 1, "d": 2, "e": 2, "f": 2}
    p = permute_nodes(v, np.random.default_rng(3), groups)
    assert list(p.columns) == list("abcdef")
    assert sorted(p.iloc[0, :3]) == [0, 1, 2] and sorted(p.iloc[0, 3:]) == [3, 4, 5]
    for c in p.columns:  # each column is one whole original series
        assert any((p[c] == v[o]).all() for o in v.columns)
