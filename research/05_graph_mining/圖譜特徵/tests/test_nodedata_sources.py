"""Parsers of the node data sources, run on trimmed copies of real responses (tests/fixtures)."""
import json
from pathlib import Path

import pandas as pd
import pytest

from nodedata.foreign import finmind_daily, sec_quarterly_revenue, yahoo_daily
from nodedata.joyce import TickerBook
from nodedata.tw import parse_mops_revenue, tw_closes, tw_ex_rights, tw_return_indices, tw_shares, tw_trading_days

FIX = Path(__file__).with_name("fixtures")


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class FakeClient:
    """Same get() signature as the data layer's HttpClient; answers by URL substring."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def get(self, url, params, headers=None):
        self.calls.append((url, params))
        for key, payload in self.answers.items():
            if key in url:
                return (payload(params) if callable(payload) else payload), "fetched", "raw"
        raise AssertionError(url)


def test_closes_come_from_both_exchanges_and_skip_empty_days():
    client = FakeClient({
        "MI_INDEX": lambda p: load("twse_mi_index_20240304.json") if p["date"] == "20240304"
        else {"stat": "很抱歉，沒有符合條件的資料!"},
        "dailyQuotes": lambda p: load("tpex_daily_20240304.json") if p["date"] == "2024/03/04"
        else {"tables": [{"data": []}]},
    })
    close = tw_closes(["2024-03-03", "2024-03-04"], ["1101", "2330", "3373", "9999"], client)
    assert list(close.index) == [pd.Timestamp("2024-03-04")]
    assert close.loc["2024-03-04", "3373"] == 26.65
    assert close["9999"].isna().all()
    assert close.loc["2024-03-04", ["1101", "2330"]].notna().all()


def test_untraded_zero_price_is_missing_not_zero():
    tp = load("tpex_daily_20240304.json")
    t = tp["tables"][0]
    t["data"][1][t["fields"].index("收盤")] = "0.00"  # 3373, as TPEx wrote untraded rows in 2008-2010
    client = FakeClient({"MI_INDEX": {"stat": "很抱歉，沒有符合條件的資料!"}, "dailyQuotes": tp})
    close = tw_closes(["2024-03-04"], ["3373", "4188"], client)
    assert close["3373"].isna().all() and close.loc["2024-03-04", "4188"] == 29.65


def test_ex_rights_tables_of_both_exchanges():
    client = FakeClient({"TWT49U": load("twse_twt49u_202407.json"), "exDailyQ": load("tpex_exdailyq_202407.json")})
    ex = tw_ex_rights("2024-07-01", "2024-07-31", client).set_index("ticker")
    assert ex.loc["1101", "date"] == pd.Timestamp("2024-07-01") and ex.loc["1101", "ref"] == 33.20
    assert ex.loc["3373", "ref"] == 26.00
    assert {p.get("startDate") for _, p in client.calls} == {"20240701", "2024/07/01"}


def test_official_total_return_indices():
    client = FakeClient({"MFI94U": load("twse_mfi94u_200801.json"), "indexInfo/ROE": load("tpex_roe_200801.json")})
    idx = tw_return_indices("2008-01-01", "2008-01-31", client)
    assert idx.loc["2008-01-02", "TWSE"] == 9845.42
    assert idx.loc["2008-01-02", "TPEx"] == 161.68
    assert idx.index.is_monotonic_increasing and idx.index.max() <= pd.Timestamp("2008-01-31")


def test_shares_outstanding_from_both_exchanges():
    client = FakeClient({"MI_QFIIS": load("twse_mi_qfiis_20080102.json"), "dailyQuotes": load("tpex_daily_20080102.json")})
    sh = tw_shares(["2008-01-02"], client)
    assert sh.loc["2008-01-02", "0050"] == 500_500_000
    assert sh.loc["2008-01-02", "1333"] == 83_025_000
    tp = [p for u, p in client.calls if "dailyQuotes" in u][0]
    assert tp == {"date": "2008/01/02", "response": "json", "id": ""}  # same request as the data layer's snapshot


def test_mops_public_company_revenue_page():
    df = parse_mops_revenue((FIX / "mops_pub_113_7.html").read_bytes(), pd.Period("2024-07", "M"))
    assert len(df) > 200 and df["code"].is_unique
    row = df.set_index("code").loc["1111"]
    assert row["name"] == "欣欣水泥" and row["revenue"] == 33863 * 1000
    assert not df["code"].str.contains("合計").any()


def test_mops_page_without_table_and_duplicate_rows():
    assert parse_mops_revenue("<html>查無資料</html>".encode("cp950"), pd.Period("2008-06", "M")).empty
    html = (FIX / "mops_pub_113_7.html").read_bytes()
    dup = html.replace(b"</body>", html[html.find(b"<table"):html.rfind(b"</table>") + 8] + b"</body>")
    once = parse_mops_revenue(html, pd.Period("2024-07", "M"))
    assert len(parse_mops_revenue(dup, pd.Period("2024-07", "M"))) == len(once)


def test_yahoo_daily_uses_the_exchange_local_date():
    df = yahoo_daily("NVDA", "2024-01-01", "2024-01-08", FakeClient({"chart": load("yahoo_nvda_202401.json")}))
    assert df.index[0] == pd.Timestamp("2024-01-02")
    assert df.attrs["timezone"] == "America/New_York"
    assert df["adjclose"].iloc[0] < df["close"].iloc[0]


def test_sec_quarters_keep_first_filing_and_derive_q4():
    def fact(start, end, val, filed, fp):
        return {"start": start, "end": end, "val": val, "filed": filed, "fp": fp}
    usd = [fact("2023-01-30", "2023-04-30", 100, "2023-05-24", "Q1"),
           fact("2023-01-30", "2023-04-30", 999, "2024-05-22", "Q1"),  # re-reported a year later: ignored
           fact("2023-05-01", "2023-07-30", 120, "2023-08-23", "Q2"),
           fact("2023-07-31", "2023-10-29", 150, "2023-11-21", "Q3"),
           fact("2023-01-30", "2024-01-28", 600, "2024-02-21", "FY")]
    payload = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": usd}}}}}
    q = sec_quarterly_revenue("1045810", FakeClient({"companyfacts": payload}), "ua").set_index("period_end")
    assert q.loc["2023-04-30", "revenue"] == 100 and q.loc["2023-04-30", "filed"] == pd.Timestamp("2023-05-24")
    assert q.loc["2024-01-28", "revenue"] == 600 - 100 - 120 - 150
    assert q.loc["2024-01-28", "filed"] == pd.Timestamp("2024-02-21")


def test_sec_ifrs_filer_in_its_own_currency():
    eur = [{"start": "2024-01-01", "end": "2024-03-31", "val": 50, "filed": "2024-04-25"},
           {"start": "2024-04-01", "end": "2024-06-30", "val": 60, "filed": "2024-07-25"}]
    payload = {"facts": {"ifrs-full": {"Revenue": {"units": {"EUR": eur, "USD": eur[:1]}}}}}
    q = sec_quarterly_revenue("1", FakeClient({"companyfacts": payload}), "ua")
    assert q["revenue"].tolist() == [50, 60]  # the unit with most facts wins


def test_finmind_backup_for_foreign_prices(monkeypatch):
    monkeypatch.setenv("FINMIND_ENABLED", "1")
    rows = [{"date": "2023-06-01", "stock_id": "QRVO", "Adj_Close": 98.43, "Close": 98.43},
            {"date": "2023-06-02", "stock_id": "QRVO", "Adj_Close": 99.0, "Close": 99.0}]
    client = FakeClient({"finmindtrade": {"status": 200, "data": rows}})
    df = finmind_daily("QRVO", "2023-06-01", "2023-06-02", client)
    assert df["adjclose"].tolist() == [98.43, 99.0]
    assert client.calls[0][1]["dataset"] == "USStockPrice"
    finmind_daily("4185.T", "2023-06-01", "2023-06-02", client)
    assert client.calls[1][1] == {"dataset": "JapanStockPrice", "data_id": "4185.T",
                                  "start_date": "2023-06-01", "end_date": "2023-06-02"}


def test_ticker_book_answers_like_the_universe_loader():
    assert TickerBook({"3105": "TPEx"}).get_stock_info("3105")["market"] == "TPEx"
    with pytest.raises(KeyError):
        TickerBook({}).get_stock_info("2330")


def test_trading_days_from_the_market_summary():
    days = tw_trading_days("2008-01-01", "2008-01-31", FakeClient({"FMTQIK": load("twse_fmtqik_200801.json")}))
    assert days[0] == pd.Timestamp("2008-01-02") and pd.Timestamp("2008-01-01") not in days
    assert days.is_monotonic_increasing and days.dayofweek.max() <= 4
