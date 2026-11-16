"""Allocation plug point: turn a DecisionContext into target weights plus the declared market view.

Two real implementations are expected to replace the stub (team decision, research/30 section 5):
an LLM allocator (the model proposes weights and writes rationale) and a programmatic one
(optimizer from alpha scores, LLM only writes rationale). Both return the same AllocationDecision;
orders are always derived mechanically from `targets`, never written by the model.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Protocol

from .accounting import AccountingError
from .context import DecisionContext
from .orders import derive_orders, estimate_after, target_lots


class AllocationError(AccountingError):
    pass


@dataclass(frozen=True)
class AllocationDecision:
    targets: dict[str, Decimal]  # every existing holding must appear (0 = exit)
    regime: str  # risk_on | neutral | risk_off
    stance: str  # aggressive | neutral | defensive
    net_exposure_intent: str  # increase | hold | reduce
    cash_range: tuple[Decimal, Decimal]
    market_logic: str  # official minLength 20
    counter_evidence: str | None
    basis_refs: list[str]  # market-level observation ids
    rationale: dict[str, dict]  # ticker -> {premise_refs, logic, counter_evidence, summary}
    model_provider: str
    model_version: str


class Allocator(Protocol):
    is_stub: bool

    def decide(self, ctx: DecisionContext) -> AllocationDecision: ...


class TopNEqualWeightAllocator:
    """Equal-weight the top N scored names with a cash buffer. Deterministic placeholder."""

    is_stub = True

    def __init__(self, n: int = 20, cash_target: Decimal = Decimal("0.05")) -> None:
        self.n, self.cash_target = n, cash_target

    def decide(self, ctx: DecisionContext) -> AllocationDecision:
        policy = ctx.policy
        if not policy.min_holdings <= self.n <= policy.max_holdings:
            raise AllocationError("N must be within the official holdings range")
        weight = ((1 - self.cash_target) / self.n).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
        chosen = []
        for ticker in ctx.scores.index:
            if ticker not in ctx.obs_by_ticker or ticker not in ctx.previous_closes:
                continue
            # Skip names whose target rounds to zero lots; they could not be bought.
            if target_lots(weight, ctx.previous_nav, ctx.previous_closes[ticker], policy) < 1:
                continue
            chosen.append(ticker)
            if len(chosen) == self.n:
                break
        if len(chosen) < self.n:
            raise AllocationError(f"Only {len(chosen)} tradable candidates for N={self.n}")
        targets = {t: weight for t in chosen}
        for ticker in ctx.state.positions:
            targets.setdefault(ticker, Decimal(0))
        orders = derive_orders(targets, ctx.state, ctx.previous_nav, ctx.previous_closes, ctx.universe, policy)
        cash, net = estimate_after(ctx.state, orders, ctx.previous_closes, policy)
        ratio = cash / ctx.previous_nav
        band = Decimal("0.02")
        intent = "increase" if net > band * ctx.previous_nav else (
            "reduce" if net < -band * ctx.previous_nav else "hold")
        cash_range = (max(Decimal(0), ratio - band), min(Decimal("0.24"), ratio + band))
        rank = {t: i for i, t in enumerate(ctx.scores.index, 1)}
        rationale = {
            t: {
                "premise_refs": [ctx.obs_by_ticker[t]],
                "logic": (
                    f"Shell stub rule: {t} "
                    + (f"ranks {rank[t]} of {len(rank)} by composite score and is held at equal weight."
                       if t in chosen else "is outside the top names and is not held.")
                    + " Replace this allocator before any real submission."
                ),
                "counter_evidence": None,
                "summary": "Shell stub allocation.",
            }
            for t in targets
        }
        return AllocationDecision(
            targets=targets, regime="neutral", stance="neutral", net_exposure_intent=intent,
            cash_range=cash_range,
            market_logic="Shell stub: neutral posture with equal-weight top-N holdings and a cash buffer.",
            counter_evidence=None, basis_refs=list(ctx.market_obs), rationale=rationale,
            model_provider="other", model_version="shell-stub-1",
        )
