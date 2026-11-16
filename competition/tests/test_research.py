"""
Phase 3 測試: 特徵契約、標籤成熟、walk-forward 時序、股票池 2018/7。
需要先跑 scripts/p3_walkforward.py 與 scripts/p3_build_features.py 的測試會在輸出缺失時 skip (並在報告標明)。
"""
import os, sys, json, numpy as np, pandas as pd, pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.research.feature_contract import check_predictor_columns, training_rows, assert_training_frame, ContractViolation
P3 = os.path.join(RV, "outputs", "p3")


@pytest.mark.parametrize("col", ["SCORE_MAIN", "SCORE_PRIOR", "in_official150", "label_fwd5", "ret_fwd5", "official_flag"])
def test_allowlist_rejects_forbidden(col):
    with pytest.raises(ContractViolation):
        check_predictor_columns(["date", "code", "DY", col], ["DY", col])


def test_allowlist_rejects_unknown_column():
    with pytest.raises(ContractViolation):
        check_predictor_columns(["date", "code", "DY", "NEW_X"], ["DY"])


def test_immature_label_excluded():
    lab = pd.DataFrame({"date": pd.to_datetime(["2024-12-02", "2024-12-20", "2018-07-15"]), "code": "2330", "horizon": 20,
                        "label": [0.1, 0.2, 0.3],
                        "label_available_at": pd.to_datetime(["2024-12-31 14:30", "2025-01-21 14:30", "2018-08-14 14:30"]).tz_localize("Asia/Taipei")})
    tr = training_rows(lab, "2024-12-31", 20)
    assert list(tr.date.dt.strftime("%Y-%m-%d")) == ["2024-12-02"]           # 2025 才成熟 → 排除; 2018/7 → 排除
    df = lab.assign(DY=1.0).drop(columns=["horizon"])
    with pytest.raises(ContractViolation):
        assert_training_frame(df.iloc[[1]], "2024-12-31", ["DY"])


def test_universe_2018_jul_excluded():
    from src.engine.data import load_panel, membership
    P = load_panel(); m = membership(P, "pit")
    assert not m.loc[:"2018-07-31"].any().any() and m.loc["2018-08-01":"2018-08-31"].any().any()


def _need(path):
    if not os.path.exists(path): pytest.skip(f"missing {path}")


def test_walkforward_train_before_test_and_label_mature():
    p = os.path.join(P3, "fold_manifest.csv"); _need(p)
    M = pd.read_csv(p)
    for r in M.itertuples():
        assert pd.Timestamp(r.train_last_label_end) <= pd.Timestamp(r.cutoff) < pd.Timestamp(r.test_start)
        assert pd.Timestamp(r.train_start) >= pd.Timestamp("2018-08-01")


def test_wf_scores_only_in_test_windows_and_no_old_scv():
    p = os.path.join(P3, "wf_scores.pkl"); _need(p)
    W = pd.read_pickle(p); d = pd.DatetimeIndex(W["dates"]); S = W["scores"]["V3_WF"]
    assert not np.isfinite(S[d < pd.Timestamp("2020-01-01")]).any()            # 2020 以前沒有 OOS 分數 (暖機)
    from src.engine.data import V3R
    _need(os.path.join(V3R, "funnel_result.pkl"))                                  # 研究檔不在每台機器上: 缺 → skip (不算失敗)
    old = np.asarray(pd.read_pickle(os.path.join(V3R, "funnel_result.pkl"))["S_cv"])
    both = np.isfinite(S) & np.isfinite(old)
    assert both.sum() == 0 or not np.allclose(S[both], old[both])                # 不是舊 S_cv 的拷貝


def test_truncation_invariance_scores():
    """以截斷到 2022-12-31 的 IC/標籤重跑同一折 (2022) 應得到相同主要因子 — 由 p3_truncation_check.py 產出"""
    p = os.path.join(P3, "truncation_check.json"); _need(p)
    r = json.load(open(p, encoding="utf-8"))
    assert r["same_final_factors"] and r["max_abs_score_diff"] < 1e-9


def test_handoff_predictors_pass_contract():
    p = os.path.join(P3, "handoff", "diagnostics.json"); _need(p)
    import glob
    f = sorted(glob.glob(os.path.join(P3, "handoff", "predictors_*.parquet")))[0]
    cols = pd.read_parquet(f).columns
    diag = json.load(open(p, encoding="utf-8"))
    assert not any(c.startswith("SCORE") or "official" in c or c.startswith("label") for c in cols)
    assert len(cols) - 2 == diag["n_predictors"]
