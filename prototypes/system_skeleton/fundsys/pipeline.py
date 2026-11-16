"""Daily pipeline: DataPack -> feature panel -> score -> allocate -> orders -> D-Plan v4.3 -> validate.

Every run directory holds the frozen context, the validation report, the D-Plan (only when valid) and a
manifest with sha256 of every input and output. The manifest always lists why a run is not submittable
(stubs, placeholder sources); this shell never reports a run as submit-ready.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .accounting import AccountingError, Policy
from .allocation import Allocator
from .context import build_context
from .dplan import assemble_dplan, exact_json, write_dplan
from .features import build_panel, load_feature_sets, load_rules
from .inputs import PriceBook, load_datapack, load_universe, sha256_file
from .ranking import Ranker
from .validate import DPlanValidator, Report

TAIPEI = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class RunResult:
    status: str  # SHELL_OK | INVALID
    run_dir: Path
    plan_path: Path | None
    report: Report
    not_submittable: list[str]


def _now() -> str:
    return datetime.now(TAIPEI).isoformat(timespec="seconds")


def run_daily(
    *,
    trade_date: str,
    team_id: str,
    datapack_path: Path,
    features_dir: Path,
    closes_path: Path,
    out_dir: Path,
    ranker: Ranker,
    allocator: Allocator,
    code_version: str = "shell:uncommitted",
    policy: Policy | None = None,
    clock: Callable[[], str] = _now,
) -> RunResult:
    policy = policy or Policy()
    started = clock()
    universe = load_universe()
    datapack = load_datapack(datapack_path)
    if datapack.trade_date != trade_date:
        raise AccountingError("DataPack trade_date differs from the requested trade date")
    if datapack.team_id != team_id:
        raise AccountingError("DataPack team_id differs from the configured team")
    as_of_date, closes = PriceBook.from_parquet(closes_path).previous(trade_date)
    if datapack.as_of_date is not None and datapack.as_of_date != as_of_date:
        raise AccountingError(
            f"DataPack as_of_date {datapack.as_of_date} differs from price book session {as_of_date}")
    stale = {t: (p, closes.get(t)) for t, p in datapack.holding_closes.items() if closes.get(t) != p}
    if stale:
        raise AccountingError(f"Price book closes differ from DataPack close_price: {sorted(stale)[:5]}")
    rules = load_rules()
    sets = load_feature_sets(features_dir, universe, rules)
    panel = build_panel(sets, trade_date, universe)
    scores = ranker.score(panel)
    ctx = build_context(
        trade_date=trade_date, as_of_date=as_of_date, state=datapack.state,
        previous_nav=datapack.nav_tradable, previous_closes=closes, scores=scores,
        feature_sets=sets, universe=universe, policy=policy,
    )
    run_dir = Path(out_dir) / trade_date
    (run_dir / "frozen").mkdir(parents=True, exist_ok=True)
    context_path = run_dir / "frozen" / "context.json"
    context_path.write_text(
        exact_json({
            "trade_date": ctx.trade_date, "as_of_date": ctx.as_of_date,
            "previous_nav": datapack.nav_tradable,
            "positions": {t: p.shares for t, p in ctx.state.positions.items()},
            "scores": {t: round(float(v), 6) for t, v in ctx.scores.items()},
            "sources": ctx.sources, "observations": ctx.observations,
        }) + "\n", encoding="utf-8", newline="\n")
    decision = allocator.decide(ctx)
    plan = assemble_dplan(
        team_id=team_id, ctx=ctx, decision=decision,
        metadata={
            "model_provider": decision.model_provider, "model_version": decision.model_version,
            "run_started_at": started, "run_completed_at": clock(), "code_version": code_version,
        },
    )
    report = DPlanValidator(universe, policy).validate(
        plan, state=ctx.state, previous_nav=ctx.previous_nav, previous_closes=ctx.previous_closes,
        authenticated_team=team_id,
        filename=f"D-Plan_{team_id}_{trade_date}.json",
    )
    plan_path = write_dplan(run_dir, plan) if report.status != "INVALID" else None
    not_submittable = [
        "sources are placeholders (https://shell.invalid/...); context builder has no real provenance",
    ]
    if getattr(ranker, "is_stub", True):
        not_submittable.append("ranker is a stub")
    if getattr(allocator, "is_stub", True):
        not_submittable.append("allocator is a stub")
    not_submittable += [f"feature set {fs.name} status={fs.status}" for fs in sets if fs.status != "production"]
    inputs = {
        "datapack": {"path": str(datapack_path), "sha256": datapack.sha256},
        "price_book": {"path": str(closes_path), "sha256": sha256_file(closes_path)},
        **{f"features:{fs.name}": {"version": fs.version, "rule": fs.rule, "status": fs.status,
                                    "parquet_sha256": fs.parquet_sha256, "meta_sha256": fs.meta_sha256}
           for fs in sets},
    }
    manifest = {
        "trade_date": trade_date, "team_id": team_id, "code_version": code_version,
        "created_at": clock(), "inputs": inputs,
        "frozen_context_sha256": sha256_file(context_path),
        "plan": {"path": plan_path.name, "sha256": sha256_file(plan_path)} if plan_path else None,
        "validation": {
            "status": report.status, "schema_valid": report.schema_valid,
            "issues": [{"code": i.code, "severity": i.severity, "message": i.message} for i in report.issues],
        },
        "submit_ready": False,
        "not_submittable_reasons": not_submittable,
    }
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return RunResult("INVALID" if report.status == "INVALID" else "SHELL_OK", run_dir, plan_path, report, not_submittable)
