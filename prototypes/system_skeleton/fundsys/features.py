"""Feature-set contract: every source (graph, text, Bloomberg, price/revenue) hands over one set.

Layout:  <root>/<set_name>/features.parquet   index (date, ticker) x feature columns, float64
         <root>/<set_name>/metadata.json      name, version, rule, status, features, [units, inputs_sha256]
`date` is the decision day T: the row may only use data usable before T's cutoff under the named rule.
NaN means "no value" and is never filled with 0.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from .accounting import AccountingError, day
from .inputs import ROOT, sha256_file

REQUIRED_META = ("name", "version", "rule", "status", "features")
STATUSES = ("production", "draft", "fixture")


class FeatureContractError(AccountingError):
    pass


def load_rules(path: Path | None = None) -> dict[str, dict]:
    path = path or ROOT / "config/availability_rules.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]


@dataclass(frozen=True)
class FeatureSet:
    name: str
    version: str
    rule: str
    status: str
    frame: pd.DataFrame
    parquet_sha256: str
    meta_sha256: str


def load_feature_set(directory: Path, universe: frozenset[str], rules: dict[str, dict]) -> FeatureSet:
    meta_path, data_path = directory / "metadata.json", directory / "features.parquet"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    missing = [key for key in REQUIRED_META if key not in meta]
    if missing:
        raise FeatureContractError(f"{directory.name}: metadata missing {missing}")
    if meta["name"] != directory.name:
        raise FeatureContractError(f"{directory.name}: metadata name differs from directory")
    if meta["rule"] not in rules:
        raise FeatureContractError(f"{directory.name}: unknown availability rule {meta['rule']!r}")
    if meta["status"] not in STATUSES:
        raise FeatureContractError(f"{directory.name}: status must be one of {STATUSES}")
    frame = pd.read_parquet(data_path)
    if list(frame.index.names) != ["date", "ticker"]:
        raise FeatureContractError(f"{directory.name}: index must be (date, ticker)")
    if not pd.api.types.is_datetime64_any_dtype(frame.index.get_level_values("date")):
        raise FeatureContractError(f"{directory.name}: date level must be datetime64")
    if list(frame.columns) != list(meta["features"]):
        raise FeatureContractError(f"{directory.name}: columns differ from metadata.features")
    if not all(pd.api.types.is_float_dtype(dtype) for dtype in frame.dtypes):
        raise FeatureContractError(f"{directory.name}: every feature must be float64")
    outside = set(frame.index.get_level_values("ticker")) - universe
    if outside:
        raise FeatureContractError(f"{directory.name}: tickers outside universe: {sorted(outside)[:5]}")
    if frame.index.duplicated().any():
        raise FeatureContractError(f"{directory.name}: duplicate (date, ticker) rows")
    return FeatureSet(
        meta["name"], str(meta["version"]), meta["rule"], meta["status"], frame,
        sha256_file(data_path), sha256_file(meta_path),
    )


def load_feature_sets(root: Path, universe: frozenset[str], rules: dict[str, dict]) -> list[FeatureSet]:
    return [
        load_feature_set(path.parent, universe, rules)
        for path in sorted(Path(root).glob("*/metadata.json"))
    ]


def build_panel(sets: list[FeatureSet], trade_date: str, universe: frozenset[str]) -> pd.DataFrame:
    """Decision-day panel: one row per universe ticker, columns '<set>.<feature>'."""
    stamp = pd.Timestamp(day(trade_date))
    tickers = sorted(universe)
    columns: dict[str, pd.Series] = {}
    for fs in sets:
        dates = fs.frame.index.get_level_values("date")
        rows = fs.frame[dates == stamp].droplevel("date") if (dates == stamp).any() else None
        for column in fs.frame.columns:
            columns[f"{fs.name}.{column}"] = (
                rows[column].reindex(tickers) if rows is not None
                else pd.Series(float("nan"), index=tickers)
            )
    return pd.DataFrame(columns, index=tickers, dtype="float64")
