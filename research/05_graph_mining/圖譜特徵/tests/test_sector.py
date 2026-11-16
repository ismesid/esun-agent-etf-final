import json

import numpy as np
import pandas as pd
import pytest

from graphfeat.sector import cross_sector, load_industry, sector_peer_mean_all

DATES = pd.to_datetime(["2024-01-02", "2024-01-03"])


def test_mean_of_the_other_stocks_of_the_industry_excludes_the_stock_itself():
    r1 = pd.DataFrame({"A": [1.0, 1.0], "B": [3.0, np.nan], "C": [8.0, 5.0], "Z": [100.0, 100.0]}, index=DATES)
    out = sector_peer_mean_all(r1, {"A": "24", "B": "24", "C": "24", "Z": "01"})
    assert out.loc[DATES[0], "A"] == pytest.approx((3.0 + 8.0) / 2)
    assert out.loc[DATES[0], "B"] == pytest.approx((1.0 + 8.0) / 2)
    # day 2: B has no value, so A sees only C; B itself still gets a control (mean of A and C)
    assert out.loc[DATES[1], "A"] == pytest.approx(5.0)
    assert out.loc[DATES[1], "B"] == pytest.approx(3.0)


def test_a_lone_stock_takes_the_days_median_of_the_computed_controls():
    r1 = pd.DataFrame({"A": [1.0], "B": [3.0], "C": [10.0], "D": [20.0], "Z": [100.0]}, index=DATES[:1])
    out = sector_peer_mean_all(r1, {"A": "24", "B": "24", "C": "05", "D": "05", "Z": "01"})
    # controls: A=3, B=1, C=20, D=10; Z is alone in its industry -> median of {3, 1, 20, 10} = 6.5
    assert out.loc[DATES[0], "Z"] == pytest.approx(6.5)


def test_a_stock_without_an_industry_code_stays_nan_and_is_not_in_any_mean():
    r1 = pd.DataFrame({"A": [1.0], "B": [3.0], "X": [1000.0]}, index=DATES[:1])
    out = sector_peer_mean_all(r1, {"A": "24", "B": "24"})
    assert np.isnan(out.loc[DATES[0], "X"])
    assert out.loc[DATES[0], "A"] == pytest.approx(3.0)


def test_load_industry_reads_both_boards_and_rejects_a_code_on_both(tmp_path):
    twse, tpex = tmp_path / "l.json", tmp_path / "o.json"
    twse.write_text(json.dumps([{"公司代號": "2330", "產業別": "24"}, {"公司代號": "1101", "產業別": "01"}]), encoding="utf-8")
    tpex.write_text(json.dumps([{"SecuritiesCompanyCode": "6488", "SecuritiesIndustryCode": "24"}]), encoding="utf-8")
    assert load_industry(twse, tpex) == {"2330": "24", "1101": "01", "6488": "24"}
    tpex.write_text(json.dumps([{"SecuritiesCompanyCode": "2330", "SecuritiesIndustryCode": "24"}]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_industry(twse, tpex)


def test_cross_sector_keeps_only_edges_between_two_coded_stocks_of_different_industries():
    e = pd.DataFrame({"src": ["A", "A", "A", "A"], "dst": ["B", "C", "X", "A2"]})
    out = cross_sector(e, {"A": "24", "A2": "24", "B": "05", "C": "24"})
    assert out["dst"].tolist() == ["B"]
