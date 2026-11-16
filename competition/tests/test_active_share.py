"""Phase 4 AS 手算測試 (prompt Phase 4 第 3 點)"""
import os, sys, numpy as np, pandas as pd, pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.compliance.active_share import active_share, benchmarks_from_snapshot, consecutive_breach, topk
from src.compliance.projection import project


def test_no_overlap_identical_partial():
    p = {"A": 0.6, "B": 0.4}; b = {"C": 0.5, "D": 0.5}
    assert active_share(p, b, "B_renorm_topk", 2) == pytest.approx(1.0)
    assert active_share(p, p, "B_renorm_topk", 2) == pytest.approx(0.0)
    # 部分交集 (手算): p={A:.5,B:.5}, b={A:.25,C:.75} → 1/2(|.25|+|.5|+|.75|)=0.75
    assert active_share({"A": .5, "B": .5}, {"A": .25, "C": .75}, "B_renorm_topk", 2) == pytest.approx(0.75)


def test_raw_vs_renorm_differ():
    p = {"A": 0.10, "B": 0.10}; b = {"A": 0.10, "B": 0.10}
    assert active_share(p, b, "A_raw_topk_union", 15) == pytest.approx(0.0)
    p2 = {"A": 0.20, "B": 0.05}; b2 = {"A": 0.05, "B": 0.05}
    assert active_share(p2, b2, "A_raw_topk_union", 15) == pytest.approx(0.075)        # 1/2(.15+0)
    assert active_share(p2, b2, "B_renorm_topk", 15) == pytest.approx(0.3)             # p=.8/.2, b=.5/.5 → 1/2(.3+.3)


def test_topk_entry_exit_and_ties():
    w = {f"{1000 + i}": 0.05 for i in range(20)}
    t = topk(w, 15)
    assert list(t) == sorted(w)[:15]                                                   # 同權重 → 依代號
    w["1019"] = 0.06; assert "1019" in topk(w, 15) and "1014" not in topk(w, 15)


def _snap(rows):
    return pd.DataFrame(rows, columns=["etf", "code", "weight", "is_stock", "content_as_of"])


def test_snapshot_missing_stale_future_bad_sum():
    s = _snap([("E1", "2330", 0.5, True, "2026-10-16"), ("E1", "2317", 0.4, True, "2026-10-16"),
               ("E2", "2330", 0.9, True, "2026-09-01"), ("E3", "2330", 0.9, True, "2026-10-20"),
               ("E4", "2330", 0.2, True, "2026-10-16"), ("E5", "FITX", 0.9, False, "2026-10-16")])
    b, q = benchmarks_from_snapshot(s, "2026-10-17")
    assert set(b) == {"E1", "E5"} and b["E5"] == {}
    assert dict(zip(q.etf, q.reason))["E2"] == "stale" and dict(zip(q.etf, q.reason))["E3"] == "future" and "weight_sum" in dict(zip(q.etf, q.reason))["E4"]


def test_consecutive_two_day_boundary():
    assert consecutive_breach(pd.Series([0.2, 0.14, 0.2, 0.14]), 0.15, 2) == (1, False)
    assert consecutive_breach(pd.Series([0.2, 0.14, 0.149, 0.3]), 0.15, 2) == (2, True)
    assert consecutive_breach(pd.Series([0.15, 0.15]), 0.15, 2) == (0, False)         # 等於 15% 不違規 (「低於」)


def test_projection_raises_as_and_rechecks_all_etfs():
    names = [f"{1100 + i}" for i in range(25)]
    w = {c: 0.039 for c in names}                                                        # 25 × 3.9% = 97.5%
    b1 = {c: 0.06 for c in names[:15]}; b2 = {c: 0.06 for c in names[5:20]}
    elig = set(names) | {f"{2000 + i}" for i in range(10)}
    sc = {c: -i for i, c in enumerate(sorted(elig))}
    r = project(dict(w), {"E1": b1, "E2": b2}, sc, elig, buffer=0.20, methods=("B_renorm_topk",))
    assert r["feasible"] and r["min_as"] >= 0.20 and r["initial_min_as"] < 0.20
    ww = r["weights"]; assert 20 <= len([c for c, x in ww.items() if x > 0]) <= 30 and abs(sum(ww.values()) - 0.975) < 1e-9
    assert max(ww.values()) <= 0.09 + 1e-12 and min(ww.values()) >= 0.01 - 1e-12


def test_projection_infeasible_reported():
    w = {f"{1100 + i}": 0.0475 for i in range(20)}
    b = {c: 0.05 for c in w}                                                             # ETF 前 20 大 = 全部可選股 → 無可接收股票
    r = project(dict(w), {"E": b}, {}, set(w), k=20, buffer=0.20, methods=("B_renorm_topk",))
    assert not r["feasible"] and r["reason"] in ("no_receiver", "no_reducible_overlap", "step_exhausted")
