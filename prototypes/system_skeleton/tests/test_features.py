import json

import numpy as np
import pandas as pd
import pytest

from conftest import write_feature_set
from fundsys.features import FeatureContractError, build_panel, load_feature_set, load_feature_sets, load_rules
from fundsys.ranking import WeightedZScoreRanker


@pytest.fixture
def rules():
    return load_rules()


def test_load_and_panel(tmp_path, universe, rules):
    write_feature_set(tmp_path, universe, dates=["2026-10-27", "2026-10-28"])
    sets = load_feature_sets(tmp_path, universe, rules)
    panel = build_panel(sets, "2026-10-28", universe)
    assert panel.shape == (150, 1) and list(panel.columns) == ["demo.score"]
    assert panel["demo.score"].notna().all()


def test_missing_date_gives_nan_not_zero(tmp_path, universe, rules):
    write_feature_set(tmp_path, universe, dates=["2026-10-27"])
    panel = build_panel(load_feature_sets(tmp_path, universe, rules), "2026-10-28", universe)
    assert panel["demo.score"].isna().all()


def test_unknown_rule_rejected(tmp_path, universe, rules):
    directory = write_feature_set(tmp_path, universe, dates=["2026-10-27"], rule="no_such_rule")
    with pytest.raises(FeatureContractError, match="rule"):
        load_feature_set(directory, universe, rules)


def test_ticker_outside_universe_rejected(tmp_path, universe, rules):
    directory = write_feature_set(tmp_path, universe, dates=["2026-10-27"])
    frame = pd.read_parquet(directory / "features.parquet")
    extra = pd.DataFrame({"score": [1.0]}, index=pd.MultiIndex.from_tuples(
        [(pd.Timestamp("2026-10-27"), "9999")], names=["date", "ticker"]))
    pd.concat([frame, extra]).to_parquet(directory / "features.parquet")
    with pytest.raises(FeatureContractError, match="outside universe"):
        load_feature_set(directory, universe, rules)


def test_non_float_rejected(tmp_path, universe, rules):
    directory = write_feature_set(tmp_path, universe, dates=["2026-10-27"])
    frame = pd.read_parquet(directory / "features.parquet")
    frame["score"] = np.arange(len(frame))
    frame.to_parquet(directory / "features.parquet")
    with pytest.raises(FeatureContractError, match="float64"):
        load_feature_set(directory, universe, rules)


def test_column_mismatch_rejected(tmp_path, universe, rules):
    directory = write_feature_set(tmp_path, universe, dates=["2026-10-27"])
    meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    meta["features"] = ["other"]
    (directory / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(FeatureContractError, match="columns"):
        load_feature_set(directory, universe, rules)


def test_ranker_excludes_missing_instead_of_filling(universe):
    panel = pd.DataFrame({"a": [1.0, 2.0, np.nan], "b": [3.0, 1.0, 2.0]}, index=["1101", "1102", "1103"])
    score = WeightedZScoreRanker({"a": 1.0, "b": 1.0}).score(panel)
    assert score.isna().tolist() == [False, False, True]
