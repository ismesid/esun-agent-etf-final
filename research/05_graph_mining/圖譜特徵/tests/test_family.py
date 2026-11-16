import numpy as np
import pandas as pd
import pytest

from graphfeat.family import build_operator, group_permutation, select
from graphfeat.propagate import neighbor_features

from test_propagate import DATES, _toy


def _op(e, v, tradable, **kw):
    return build_operator(e, v.index, tradable, list(v.columns), **kw)


def test_equal_weight_operator_matches_the_original_supply_chain_features():
    """The generalised operator, restricted to supplier_of and equal weights, must reproduce propagate.neighbor_features."""
    e, v = _toy()
    e = e[e["relation"] == "supplier_of"]
    ref = neighbor_features(e, v, ["A", "B", "Z"])
    up = _op(e, v, ["A", "B", "Z"], direction="up").apply(v.to_numpy())
    down = _op(e, v, ["A", "B", "Z"], direction="down").apply(v.to_numpy())
    pd.testing.assert_frame_equal(up, ref["up"], check_freq=False)
    pd.testing.assert_frame_equal(down, ref["down"], check_freq=False)


def test_both_direction_averages_suppliers_and_customers_together():
    e, v = _toy()
    e = e[e["relation"] == "supplier_of"]
    both = _op(e, v, ["A", "B"], direction="both").apply(v.to_numpy())
    # B's neighbours: its supplier A (1.0); B->B self loop ignored. A's: suppliers {C,F,..} plus customer B (2.0)
    assert both["B"].tolist() == [1.0] * 5
    assert both.loc[DATES[1], "A"] == pytest.approx(np.mean([10.0, 30.0, 2.0]))


def test_same_group_pairs_are_dropped_only_while_the_group_edge_is_active():
    e, v = _toy()
    e = e[e["relation"] == "supplier_of"]
    g = pd.DataFrame({"src": ["A"], "dst": ["F"], "valid_from": pd.to_datetime(["2024-01-11"]), "valid_to": pd.to_datetime([None])})
    out = _op(e, v, ["A"], direction="up", exclude=g).apply(v.to_numpy())["A"]
    base = _op(e, v, ["A"], direction="up").apply(v.to_numpy())["A"]
    # group edge uploaded 01-11 is usable from 01-12 on (valid_from < t), so F is still a neighbour on 01-10 and 01-11
    assert out.iloc[0] == base.iloc[0] == 30.0           # 01-10: only F has a value
    assert out.iloc[1] == base.iloc[1] == 20.0           # 01-11: mean of C (10) and F (30), nothing excluded yet
    assert out.iloc[2] == 10.0                           # 03-05: F excluded, C still current
    assert out.iloc[3] == 20.0                           # 03-06: C gone, D (20) left, F still excluded
    assert np.isnan(out.iloc[4])                         # 03-07: D has no value and F excluded -> NaN, not 0


def test_share_weights_use_known_shares_and_fill_the_rest_with_their_mean():
    rows = [("C1", "A", "supplier_of", "2024-01-01", None, 0.6), ("C2", "A", "supplier_of", "2024-01-01", None, 0.2),
            ("C3", "A", "supplier_of", "2024-01-01", None, np.nan),
            ("C1", "B", "supplier_of", "2024-01-01", None, np.nan), ("C2", "B", "supplier_of", "2024-01-01", None, np.nan)]
    e = pd.DataFrame(rows, columns=["src", "dst", "relation", "valid_from", "valid_to", "w_up"])
    e["valid_from"], e["valid_to"] = pd.to_datetime(e["valid_from"]), pd.to_datetime(e["valid_to"])
    v = pd.DataFrame({"C1": [10.0], "C2": [20.0], "C3": [40.0], "A": [0.0], "B": [0.0]}, index=pd.to_datetime(["2024-02-01"]))
    out = _op(e, v, ["A", "B"], direction="up", weights="share").apply(v.to_numpy())
    # A: weights 0.6, 0.2, and C3 gets the mean of the known shares 0.4 -> (6 + 4 + 16) / 1.2
    assert out.loc[v.index[0], "A"] == pytest.approx((0.6 * 10 + 0.2 * 20 + 0.4 * 40) / 1.2)
    # B has no known share at all -> equal weights
    assert out.loc[v.index[0], "B"] == pytest.approx(15.0)


def test_a_neighbour_without_a_value_is_left_out_of_the_weights_too():
    rows = [("C1", "A", "supplier_of", "2024-01-01", None, 0.5), ("C2", "A", "supplier_of", "2024-01-01", None, 0.5)]
    e = pd.DataFrame(rows, columns=["src", "dst", "relation", "valid_from", "valid_to", "w_up"])
    e["valid_from"], e["valid_to"] = pd.to_datetime(e["valid_from"]), pd.to_datetime(e["valid_to"])
    v = pd.DataFrame({"C1": [10.0], "C2": [np.nan], "A": [0.0]}, index=pd.to_datetime(["2024-02-01"]))
    out = _op(e, v, ["A"], direction="up", weights="share").apply(v.to_numpy())
    assert out["A"].iloc[0] == 10.0


def test_select_keeps_only_resolved_non_self_edges_of_the_recommended_subset():
    e = pd.DataFrame({"src": ["a", "", "c", "d"], "dst": ["b", "x", "c", "e"], "relation": ["supplier_of"] * 4,
                      "family": ["supply"] * 4, "source": ["main"] * 4, "in_default": ["Y", "Y", "Y", "N"]})
    assert select(e, relation="supplier_of")["src"].tolist() == ["a"]
    assert select(e, relation="supplier_of", in_default=False)["src"].tolist() == ["a", "d"]


def test_group_permutation_stays_inside_groups_and_matches_permute_nodes_shape():
    cols = list("abcdef")
    groups = {"a": 1, "b": 1, "c": 1, "d": 2, "e": 2, "f": 2}
    perm = group_permutation(cols, groups, np.random.default_rng(3))
    assert sorted(perm[:3]) == [0, 1, 2] and sorted(perm[3:]) == [3, 4, 5]
