"""D-Plan validation: official v4.3 JSON schema plus the semantic checks the organizer describes.

Differs from the Joyce MVP validator in one deliberate way: there is no "data cutoff" bound on
run completion. Run completion is checked against organizer receipt time (when given); the data
cutoff only bounds the sources' own timestamps (no future-dated evidence).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from .accounting import AccountingError, Policy, PortfolioState, day, decimal
from .inputs import ROOT
from .orders import derive_orders, estimate_after

SCHEMA_PATH = ROOT / "docs/official/D-Plan.schema_v4.3.json"
TAIPEI = timedelta(hours=8)


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # HARD_FAIL | UNVERIFIED
    message: str


@dataclass(frozen=True)
class Report:
    issues: tuple[Issue, ...]
    schema_valid: bool
    estimated_cash: Decimal | None = None
    net_buy: Decimal | None = None

    @property
    def status(self) -> str:
        if any(i.severity == "HARD_FAIL" for i in self.issues):
            return "INVALID"
        if any(i.severity == "UNVERIFIED" for i in self.issues):
            return "UNVERIFIED"
        return "VALID"


def _aware(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("timestamp without timezone")
    return stamp


class DPlanValidator:
    def __init__(self, universe: frozenset[str], policy: Policy | None = None, schema_path: Path = SCHEMA_PATH):
        self.schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(self.schema)
        self.validator = Draft202012Validator(self.schema, format_checker=FormatChecker())
        self.universe, self.policy = universe, policy or Policy()

    def validate(
        self,
        plan: dict,
        *,
        state: PortfolioState | None = None,
        previous_nav: Decimal | None = None,
        previous_closes: dict[str, Decimal] | None = None,
        received_at: str | None = None,
        data_cutoff: str | None = None,
        authenticated_team: str | None = None,
        filename: str | None = None,
        trading_days: set[str] | None = None,
    ) -> Report:
        errors = sorted(self.validator.iter_errors(plan), key=lambda e: str(list(e.path)))
        issues = [Issue("SCHEMA", "HARD_FAIL", f"{'/'.join(map(str, e.path))}: {e.message}") for e in errors]
        if errors:
            return Report(tuple(issues), False)

        def fail(code: str, message: str, severity: str = "HARD_FAIL") -> None:
            issues.append(Issue(code, severity, message))

        for section, key, prefix in (
            ("sources", "source_id", "S"), ("observations", "obs_id", "O"),
            ("inferences", "inf_id", "I"), ("decisions", "decision_id", "D"),
        ):
            actual = [row[key] for row in plan[section]]
            if actual != [f"{prefix}{i}" for i in range(1, len(actual) + 1)]:
                fail("ID", f"{section}: IDs must start at 1, be consecutive and unique, no leading zeros")
        sources = {r["source_id"] for r in plan["sources"]}
        observations = {r["obs_id"] for r in plan["observations"]}
        inferences = {r["inf_id"] for r in plan["inferences"]}
        decisions = {r["decision_id"]: r for r in plan["decisions"]}
        for rows, field, allowed in (
            (plan["observations"], "source_ref", sources),
            (plan["inferences"], "premise_refs", observations),
            (plan["decisions"], "inference_refs", inferences),
            (plan["no_trade_decisions"], "reason_refs", inferences),
            ([plan["market_view"]], "basis_refs", observations),
        ):
            for row in rows:
                if not set(row[field]) <= allowed or len(set(row[field])) != len(row[field]):
                    fail("REF", f"Invalid or duplicate {field}")
        for order in plan["orders"]:
            linked = decisions.get(order["decision_ref"])
            if linked is None or linked["ticker"] != order["ticker"]:
                fail("ORDER_REF", "Order must reference its own ticker decision")
        tickers = [r["ticker"] for r in plan["decisions"] + plan["no_trade_decisions"]]
        if len(tickers) != len(set(tickers)):
            fail("TICKER_DUP", "Ticker appears more than once across decisions and no-trade entries")
        if any(t not in self.universe for t in tickers):
            fail("UNIVERSE", "Decision outside the official 150-stock universe")
        for decision in plan["decisions"]:
            weight = decimal(str(decision["target_weight"]))
            if weight > self.policy.cap(decision["ticker"]):
                fail("WEIGHT_CAP", f"Weight cap exceeded: {decision['ticker']}")
            if decision["action"] == "SELL_ALL" and weight != 0:
                fail("ACTION", "SELL_ALL target weight must be zero")
            funding = decision.get("funding_for", [])
            if funding and (
                decision["action"] not in {"TRIM", "SELL_ALL"}
                or any(ref not in decisions or decisions[ref]["action"] not in {"BUY", "ADD"} for ref in funding)
            ):
                fail("FUNDING_REF", "funding_for only permits sells referencing same-day buy decisions")
        try:
            day(plan["trade_date"])
            meta = plan["agent_metadata"]
            started, completed = _aware(meta["run_started_at"]), _aware(meta["run_completed_at"])
            if started > completed:
                fail("RUN_ORDER", "Run completion precedes start")
            if received_at and completed > _aware(received_at):
                fail("RUN_RECEIVED", "Run completed after receipt")
            bound = _aware(data_cutoff) if data_cutoff else completed
            for source in plan["sources"]:
                for field in ("content_as_of", "published_at"):
                    if field in source and _aware(source[field]) > bound:
                        fail("PIT_SOURCE", f"Future-dated source {source['source_id']} {field}")
                if "fetched_at" in source and _aware(source["fetched_at"]) > (
                    _aware(received_at) if received_at else completed
                ):
                    fail("FETCH_TIME", "Source fetch time after run completion/receipt")
            if trading_days is not None and plan["trade_date"] not in trading_days:
                fail("CALENDAR", "trade_date is not an official trading session")
        except (ValueError, TypeError) as exc:
            fail("TIMESTAMP", str(exc))
        if authenticated_team and plan["team_id"] != authenticated_team:
            fail("TEAM", "Team differs from configured team")
        if filename and Path(filename).name != f"D-Plan_{plan['team_id']}_{plan['trade_date']}.json":
            fail("FILENAME", "Filename differs from plan team/date")
        cash_range = [decimal(str(v)) for v in plan["market_view"]["posture"]["target_cash_pct_range"]]
        if cash_range[0] > cash_range[1]:
            fail("CASH_RANGE", "Cash range lower bound exceeds upper bound")
        if state is None or previous_nav is None or previous_closes is None:
            fail("SETTLED_INPUT", "Settled inventory/NAV/previous closes unavailable", "UNVERIFIED")
            return Report(tuple(issues), True)
        if not set(state.positions) <= set(tickers):
            fail("COVERAGE", "Every current holding needs a decision or a no-trade entry")
        if any(r["ticker"] not in state.positions for r in plan["no_trade_decisions"]):
            fail("NO_TRADE", "No-trade entries must describe existing holdings")
        estimated_cash = net = None
        with localcontext() as context:
            context.prec = 50
            try:
                previous_nav = decimal(previous_nav)
                targets = {r["ticker"]: decimal(str(r["target_weight"])) for r in plan["decisions"]}
                refs = {r["ticker"]: r["decision_id"] for r in plan["decisions"]}
                unchanged = {r["ticker"] for r in plan["no_trade_decisions"]}
                expected = derive_orders(
                    targets, state, previous_nav, previous_closes, self.universe, self.policy, refs, unchanged)
                expected_core = sorted((o.ticker, o.side, o.shares, o.decision_ref) for o in expected)
                declared_core = sorted(
                    (o["ticker"], o["side"], o["shares"], o["decision_ref"]) for o in plan["orders"])
                if expected_core != declared_core:
                    fail("ORDERS", "Orders differ from the official mechanical derivation")
                by_ticker = {o.ticker: o for o in expected}
                for decision in plan["decisions"]:
                    ticker, order = decision["ticker"], by_ticker.get(decision["ticker"])
                    old = state.positions[ticker].shares if ticker in state.positions else 0
                    if order is None:
                        fail("ZERO_DIFF", "Unchanged target must be a no-trade decision")
                        continue
                    action = ("BUY" if old == 0 else "ADD") if order.side == "BUY" else (
                        "SELL_ALL" if order.shares == old else "TRIM")
                    if decision["action"] != action:
                        fail("ACTION", f"Action disagrees with the mechanical share difference: {ticker}")
                estimated_cash, net = estimate_after(state, plan["orders"], previous_closes, self.policy)
                if estimated_cash < 0:
                    fail("CASH_NEGATIVE", "Estimated cash is negative")
                ratio = estimated_cash / previous_nav
                if ratio >= self.policy.cash_cap:
                    fail("CASH_CAP", "Estimated cash / previous NAV must be below 25%")
                if not cash_range[0] <= ratio <= cash_range[1]:
                    fail("CASH_DECLARED", "Estimated cash ratio is outside the declared range")
                intent = plan["market_view"]["posture"]["net_exposure_intent"]
                if (intent == "increase" and net <= 0) or (intent == "reduce" and net >= 0) or (
                    intent == "hold" and abs(net) > previous_nav * Decimal("0.02")
                ):
                    fail("POSTURE", "Net buy/sell exposure contradicts the declared posture")
                funded = {r["decision_id"] for r in plan["decisions"] if r.get("funding_for")}
                if funded:
                    without, _ = estimate_after(
                        state, [o for o in plan["orders"] if o["decision_ref"] not in funded],
                        previous_closes, self.policy)
                    if without / previous_nav >= cash_range[0]:
                        fail("FUNDING_GAP", "Removing all funding sells creates no declared cash shortfall")
                shares = {t: p.shares for t, p in state.positions.items()}
                for order in plan["orders"]:
                    shares[order["ticker"]] = shares.get(order["ticker"], 0) + order["shares"] * (
                        1 if order["side"] == "BUY" else -1)
                if any(v < 0 for v in shares.values()):
                    fail("OVERSELL", "Orders oversell settled inventory")
                nav_after = estimated_cash + sum(
                    (decimal(previous_closes[t]) * n for t, n in shares.items() if n > 0), Decimal(0))
                if nav_after <= 0:
                    fail("NAV", "Estimated post-cost NAV must be positive")
                else:
                    added = {o["ticker"] for o in plan["orders"] if o["side"] == "BUY"}
                    for ticker, count in shares.items():
                        if count > 0 and ticker in added and (
                            decimal(previous_closes[ticker]) * count / nav_after > self.policy.cap(ticker)
                        ):
                            fail("POST_COST_CAP", f"Post-cost weight exceeds cap for an added position: {ticker}")
                if not self.policy.min_holdings <= sum(v > 0 for v in shares.values()) <= self.policy.max_holdings:
                    fail("HOLDINGS_COUNT", "Estimated holding count outside 20-30")
            except (ValueError, KeyError, ArithmeticError) as exc:
                fail("DERIVATION_INPUT", str(exc))
        return Report(tuple(issues), True, estimated_cash, net)
