"""Point-in-time properties of the real edge table (圖譜資料/edges.csv)."""
from pathlib import Path

import pandas as pd
import pytest

from graphfeat.edges import active_mask, load_edges

DATA = Path(__file__).resolve().parents[2] / "圖譜資料"


@pytest.fixture(scope="module")
def s1():
    if not (DATA / "edges.csv").exists():
        pytest.skip("edges.csv not found")
    e = load_edges(DATA / "edges.csv")
    d = pd.read_csv(DATA / "disclosures.csv", dtype=str, keep_default_na=False)
    reporter = dict(zip(d["disclosure_id"], d["reporter_id"]))
    source = dict(zip(d["disclosure_id"], d["source_type"]))
    ids = e["disclosure_ids"].str.split(";")
    e["reporter"] = ids.str[0].map(reporter)
    # Rows that also carry a 10-K/20-F disclosure start at the earliest filing (e.g. 2303->2454 FY2025 from
    # UMC's 20-F, a week before MediaTek's report); they overlap the previous year by design, so only rows
    # backed by annual-report disclosures alone are checked here.
    only_s1 = ids.apply(lambda xs: all(source[x] == "annual_report_raw_material" for x in xs))
    return e[only_s1]


def test_each_reporter_uses_one_annual_report_per_day(s1):
    dates = pd.bdate_range("2023-06-01", "2026-10-31")
    m = active_mask(s1, dates)
    for k in range(len(dates)):
        years = s1.loc[m[k], ["reporter", "report_year"]].drop_duplicates()
        assert not years["reporter"].duplicated().any(), dates[k]
