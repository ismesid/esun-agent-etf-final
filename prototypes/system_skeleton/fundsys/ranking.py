"""Ranking plug point. Replace with the factor-funnel / LightGBM score when it exists."""
from __future__ import annotations

from typing import Protocol

import pandas as pd


class Ranker(Protocol):
    is_stub: bool

    def score(self, panel: pd.DataFrame) -> pd.Series:
        """Higher is better; NaN means the ticker cannot be scored today (excluded, not filled)."""


class WeightedZScoreRanker:
    """Hand-weighted cross-sectional z-score. A placeholder, not a validated model."""

    is_stub = True

    def __init__(self, weights: dict[str, float]) -> None:
        if not weights:
            raise ValueError("At least one weighted feature is required")
        self.weights = weights

    def score(self, panel: pd.DataFrame) -> pd.Series:
        absent = [name for name in self.weights if name not in panel.columns]
        if absent:
            raise KeyError(f"Ranker features missing from panel: {absent}")
        total = pd.Series(0.0, index=panel.index)
        for name, weight in self.weights.items():
            column = panel[name]
            std = column.std(ddof=0)
            z = (column - column.mean()) / std if std > 0 else column * 0.0
            total = total + weight * z  # NaN propagates: a missing feature excludes the ticker
        return (total / sum(abs(w) for w in self.weights.values())).rename("score")
