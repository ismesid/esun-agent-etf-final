"""Decision context: frozen inputs and evidence (sources, observations) an allocator may cite."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from .accounting import AccountingError, Policy, PortfolioState
from .features import FeatureSet

MAX_SOURCE_REFS = 10  # official limit of source_ref per observation


@dataclass(frozen=True)
class DecisionContext:
    trade_date: str
    as_of_date: str
    state: PortfolioState
    previous_nav: Decimal
    previous_closes: dict[str, Decimal]
    scores: pd.Series  # scored tickers only, descending
    sources: list[dict]
    observations: list[dict]
    market_obs: list[str]
    obs_by_ticker: dict[str, str]
    policy: Policy
    universe: frozenset[str]


def _num(value: float) -> Decimal:
    return Decimal(str(round(float(value), 4)))


def build_context(
    *,
    trade_date: str,
    as_of_date: str,
    state: PortfolioState,
    previous_nav: Decimal,
    previous_closes: dict[str, Decimal],
    scores: pd.Series,
    feature_sets: list[FeatureSet],
    universe: frozenset[str],
    policy: Policy,
    candidates: int = 40,
) -> DecisionContext:
    if len(feature_sets) + 1 > MAX_SOURCE_REFS:
        raise AccountingError("Too many sources for one observation (official limit is 10)")
    stamp = f"{as_of_date}T18:30:00+08:00"
    # Placeholder sources: URLs are not real. Replace this builder with real provenance
    # (exchange URLs, raw_ref) before any submission; the manifest reports it as not ready.
    sources = [
        {"source_id": "S1", "authority": "other", "name": "official closes (price book)",
         "url": "https://shell.invalid/price_book", "content_as_of": stamp}
    ] + [
        {"source_id": f"S{i}", "authority": "other", "name": f"{fs.name} v{fs.version} ({fs.status})",
         "url": f"https://shell.invalid/{fs.name}", "content_as_of": stamp}
        for i, fs in enumerate(feature_sets, 2)
    ]
    source_ids = [row["source_id"] for row in sources]
    scored = scores.dropna().sort_values(ascending=False, kind="stable")
    ranks = {ticker: rank for rank, ticker in enumerate(scored.index, 1)}
    observations = [
        {"obs_id": "O1", "source_ref": source_ids, "topic": "universe_breadth",
         "statement": f"{len(scored)} of {len(universe)} universe tickers have a complete score on {as_of_date}.",
         "values": {"universe_size": len(universe), "scored": len(scored)}}
    ]
    wanted = list(scored.index[:candidates]) + sorted(set(state.positions) - set(scored.index[:candidates]))
    obs_by_ticker: dict[str, str] = {}
    for ticker in wanted:
        obs_id = f"O{len(observations) + 1}"
        obs_by_ticker[ticker] = obs_id
        if ticker in ranks:
            observations.append({
                "obs_id": obs_id, "source_ref": source_ids, "topic": "score",
                "statement": f"{ticker} composite score {scored[ticker]:.3f}, rank {ranks[ticker]} of {len(scored)}.",
                "values": {"score": _num(scored[ticker]), "rank": ranks[ticker], "scored": len(scored)},
            })
        else:
            observations.append({
                "obs_id": obs_id, "source_ref": source_ids, "topic": "score",
                "statement": f"{ticker} is held but has no complete score on {as_of_date}.",
                "values": {"scored": 0},
            })
    return DecisionContext(
        trade_date, as_of_date, state, previous_nav, previous_closes, scored, sources,
        observations, ["O1"], obs_by_ticker, policy, universe,
    )
