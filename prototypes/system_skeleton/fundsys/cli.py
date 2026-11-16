"""CLI: python -m fundsys.cli run --trade-date YYYY-MM-DD --team-id ID --datapack F --features DIR --closes F"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .allocation import TopNEqualWeightAllocator
from .pipeline import run_daily
from .ranking import WeightedZScoreRanker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fundsys")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the shell pipeline for one trade date")
    run.add_argument("--trade-date", required=True)
    run.add_argument("--team-id", required=True)
    run.add_argument("--datapack", required=True, type=Path)
    run.add_argument("--features", required=True, type=Path, help="directory of feature sets")
    run.add_argument("--closes", required=True, type=Path, help="price book parquet (date x ticker)")
    run.add_argument("--out", default=Path("runs"), type=Path)
    run.add_argument("--rank-feature", action="append", default=[],
                     help="panel column to rank on, as name=weight (e.g. demo.score=1.0); repeatable")
    args = parser.parse_args(argv)
    weights = {}
    for item in args.rank_feature:
        name, _, weight = item.rpartition("=")
        weights[name] = float(weight)
    if not weights:
        parser.error("at least one --rank-feature name=weight is required")
    result = run_daily(
        trade_date=args.trade_date, team_id=args.team_id, datapack_path=args.datapack,
        features_dir=args.features, closes_path=args.closes, out_dir=args.out,
        ranker=WeightedZScoreRanker(weights), allocator=TopNEqualWeightAllocator(),
    )
    print(f"{result.status}: {result.run_dir}")
    for issue in result.report.issues:
        print(f"  {issue.severity} {issue.code}: {issue.message}")
    for reason in result.not_submittable:
        print(f"  not submittable: {reason}")
    return 0 if result.status == "SHELL_OK" else 1


if __name__ == "__main__":
    sys.exit(main())
