import numpy as np
import pandas as pd

from export_wf_factors import factors, to_long

from test_propagate import DATES, _toy


def _edges():
    e, v = _toy()
    e["in_default"] = "Y"
    return e, v


def test_supply_down_r5_sums_the_customers_last_five_dates_with_at_least_four():
    e, v = _edges()
    f, n = factors(e, v, ["A", "B"])["supply_down_r5"]
    # A supplies B (value 2.0 every date): rolling sum needs 4 dates, so NaN until the 4th
    assert f["A"].isna().tolist() == [True, True, True, False, False]
    assert f["A"].iloc[3:].tolist() == [8.0, 10.0]
    assert n["A"].iloc[3:].tolist() == [1.0, 1.0]
    # B's only supply edge is a self loop: no neighbour, NaN (never 0)
    assert f["B"].isna().all() and (n["B"] == 0).all()


def test_relations_absent_from_the_edges_give_no_value():
    e, v = _edges()
    out = factors(e, v, ["A", "B"])
    assert out["tech_peer"][0].isna().all().all()
    assert out["group_peer"][0].isna().all().all()


def test_rows_move_to_the_previous_trading_day_and_empty_rows_are_dropped():
    e, v = _edges()
    long = to_long(factors(e, v, ["A", "B"]), official={"A"})
    assert set(long["code"]) == {"A"}                       # B never has a value
    assert long["trade_date"].tolist() == [DATES[3], DATES[4]]
    assert long["asof_date"].tolist() == [DATES[2], DATES[3]]
    assert long["in_official150"].all()
    assert long["n_supply_down_r5"].dtype == np.int32
    assert np.isnan(long["tech_peer"]).all()


def test_the_first_panel_date_has_no_previous_day_and_never_appears():
    e, v = _edges()
    long = to_long(factors(e, v, ["A", "B"]), official=set())
    assert DATES[0] not in set(long["trade_date"])
    assert (long["asof_date"] < long["trade_date"]).all()
