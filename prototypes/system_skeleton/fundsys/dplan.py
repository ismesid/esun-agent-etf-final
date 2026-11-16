"""D-Plan v4.3 assembly. IDs, actions, decisions and orders are mechanical; text comes from the allocator."""
from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

from .accounting import AccountingError
from .allocation import AllocationDecision
from .context import DecisionContext
from .orders import derive_orders

SCHEMA_VERSION = "4.3"
SAFE_TEAM = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")


def exact_json(value) -> str:
    """Emit Decimal as JSON numbers; never route weights through binary float."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise AccountingError("Non-finite JSON number")
        return str(value)
    if isinstance(value, dict):
        return "{" + ",".join(
            json.dumps(key, ensure_ascii=False) + ":" + exact_json(item) for key, item in value.items()
        ) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(exact_json(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def write_dplan(directory: Path, plan: dict) -> Path:
    if not plan["team_id"] or not set(plan["team_id"]) <= SAFE_TEAM:
        raise AccountingError("Unsafe team identifier")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"D-Plan_{plan['team_id']}_{plan['trade_date']}.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(exact_json(plan) + "\n", encoding="utf-8", newline="\n")
    os.replace(temporary, path)
    return path


def assemble_dplan(
    *, team_id: str, ctx: DecisionContext, decision: AllocationDecision, metadata: dict
) -> dict:
    if not team_id:
        raise AccountingError("Organizer-assigned team ID required")
    targets = decision.targets
    if not set(ctx.state.positions) <= set(targets):
        raise AccountingError("Allocator must address every settled holding")
    if set(targets) != set(decision.rationale):
        raise AccountingError("Every target, including unchanged holdings, needs rationale")
    raw_orders = derive_orders(
        targets, ctx.state, ctx.previous_nav, ctx.previous_closes, ctx.universe, ctx.policy
    )
    by_ticker = {o.ticker: o for o in raw_orders}
    inferences, decisions, holds, orders = [], [], [], []
    for ticker in sorted(targets):
        text = decision.rationale[ticker]
        inf_id = f"I{len(inferences) + 1}"
        inferences.append({
            "inf_id": inf_id, "premise_refs": text["premise_refs"], "logic": text["logic"],
            "counter_evidence": text["counter_evidence"],
        })
        order = by_ticker.get(ticker)
        if order is None:
            if ticker not in ctx.state.positions:
                raise AccountingError("A zero-difference non-holding cannot be a no-trade decision")
            holds.append({"ticker": ticker, "reason_refs": [inf_id], "reason": text["summary"]})
            continue
        old = ctx.state.positions[ticker].shares if ticker in ctx.state.positions else 0
        action = ("BUY" if old == 0 else "ADD") if order.side == "BUY" else (
            "SELL_ALL" if order.shares == old else "TRIM")
        decision_id = f"D{len(decisions) + 1}"
        decisions.append({
            "decision_id": decision_id, "ticker": ticker, "action": action,
            "target_weight": targets[ticker], "inference_refs": [inf_id],
        })
        orders.append({"ticker": ticker, "side": order.side, "shares": order.shares, "decision_ref": decision_id})
    return {
        "schema_version": SCHEMA_VERSION,
        "doc_type": "D-Plan",
        "team_id": team_id,
        "trade_date": ctx.trade_date,
        "sources": ctx.sources,
        "observations": ctx.observations,
        "market_view": {
            "basis_refs": decision.basis_refs,
            "logic": decision.market_logic,
            "regime": decision.regime,
            "stance": decision.stance,
            "posture": {
                "net_exposure_intent": decision.net_exposure_intent,
                "target_cash_pct_range": list(decision.cash_range),
            },
            "counter_evidence": decision.counter_evidence,
        },
        "inferences": inferences,
        "decisions": decisions,
        "no_trade_decisions": holds,
        "orders": orders,
        "agent_metadata": metadata,
    }
