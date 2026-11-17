"""月營收方向題的防偷看測試：輸入只能由決定日以前公開的資料決定"""
import os, sys
import numpy as np, pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "revtest"))
import build as B  # noqa: E402
import common as C  # noqa: E402
import news as N  # noqa: E402

ASOF = "2026-08-31"


@pytest.fixture(scope="module")
def data():
    rev = B.rev_all("2026-11-06")
    s, e = B.news_window(ASOF)
    items = N.items_between(s - 5 * 86400, e + 5 * 86400)        # 故意多給窗口外的新聞
    return rev, items, B.uni150()


def test_truncation_invariance(data):
    rev, items, uni = data
    t_full, m_full = B.assemble(ASOF, rev=rev, news_items=items, uni=uni)
    past = rev[rev.rel <= pd.Timestamp(ASOF)]
    s, e = B.news_window(ASOF)
    t_cut, m_cut = B.assemble(ASOF, rev=past, news_items=[x for x in items if s < x["ts"] <= e], uni=uni)
    assert m_full["input_sha256"] == m_cut["input_sha256"]
    # 竄改未來：決定日之後公布的營收全部改號、塞一則截止後的假新聞
    fut = rev[rev.rel > pd.Timestamp(ASOF)].copy()
    assert len(fut) > 0
    fut["yoy"] = -fut["yoy"] + 123.4
    fake = dict(items[-1]); fake.update(id="FAKE", ts=e + 1, title="未來新聞 t 月營收創新高")
    t_bad, m_bad = B.assemble(ASOF, rev=pd.concat([past, fut]), news_items=items + [fake], uni=uni)
    assert m_bad["input_sha256"] == m_full["input_sha256"]


def test_no_target_month_in_input(data):
    rev, items, uni = data
    text, meta = B.assemble(ASOF, rev=rev, news_items=items, uni=uni)
    hdr = text.split("<revenue>\n", 1)[1].splitlines()[0]
    assert meta["target_month"] == "2026-08"
    assert "2026-08" not in hdr.split("月份依序為", 1)[1]
    assert hdr.split()[-1] == "2026-07"


def test_news_inside_window(data):
    rev, items, uni = data
    text, meta = B.assemble(ASOF, rev=rev, news_items=items, uni=uni)
    s, e = meta["news_window"]
    ts = {x["id"]: x["ts"] for x in items}
    assert meta["n_news"] > 0 and all(s < ts[i] <= e for i in meta["news_ids"])


def test_fix_downgrades_bad_quote():
    lookup = {"n1": "台積電八月營收年增三成創同期新高\n內文開頭"}
    codes = ["2330", "2317"]
    out = {"predictions": {"2330": "U3", "2317": "D3"},
           "evidence": [{"code": "2330", "reason": "x", "quotes": [{"id": "n1", "quote": "台積電八月營收年增三成創同期新高"}]},
                        {"code": "2317", "reason": "x", "quotes": [{"id": "n1", "quote": "鴻海營收大減這句不存在於新聞中"}]}],
           "notes": ""}
    f = B.fix(out, lookup, codes)
    assert f["pred"]["2330"] == {"dir": "up", "conf": 3}
    assert f["pred"]["2317"] == {"dir": "down", "conf": 2}
    assert f["stats"]["downgraded"] == 1 and f["stats"]["quotes_ok"] == 1
