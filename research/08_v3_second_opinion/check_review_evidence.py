"""Read-only diagnostics for the second opinion; never changes original artifacts.

Uses stdlib + numpy. For the causal probe, executes the existing audit run() loop
with a deterministic target and synthetic market; only replaces the pandas output
assembly with a return of its raw rows and trades. This is not a full backtest.
"""
from __future__ import annotations

import ast
import csv
import gzip
import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "examination/audit_inlcude_bloombreg"
V3 = AUDIT / "repro/factor_research/inlcude_bloombreg/v3_比賽回測"
OUT = Path(__file__).resolve().parent


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class ArrayFrame:
    def __init__(self, values):
        self.values = np.asarray(values)

    def ffill(self):
        return self  # Synthetic inputs have no missing values.

    def fillna(self, value):
        return ArrayFrame(np.where(np.isnan(self.values), value, self.values))

    def to_numpy(self):
        return self.values

    def __eq__(self, other):
        return ArrayFrame(self.values == other)


def causal_probe():
    source_path = AUDIT / "scripts/compbt_audit.py"
    source = source_path.read_text(encoding="utf-8-sig")
    module = ast.parse(source)
    func = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == "run")
    # Preserve every statement through the daily loop; remove output formatting.
    cut = next(i for i, n in enumerate(func.body)
               if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "out" for t in n.targets))
    func.body = func.body[:cut] + [ast.Return(ast.Tuple(
        elts=[ast.Name(id="rows", ctx=ast.Load()), ast.Name(id="trades", ctx=ast.Load())],
        ctx=ast.Load()))]
    harness = ast.fix_missing_locations(ast.Module(body=[func], type_ignores=[]))
    cfg = SimpleNamespace(CAPITAL=1e9, LOT=1000, BUY_COST=0.001425,
                          SELL_COST=0.004425, REBAL_THRESHOLD=0.02,
                          CASH_TOPUP=0.05, CAP_2330=0.25, CAP_OTHER=0.10,
                          N_RANGE=(20, 30))
    # Fixed targets isolate order sizing; they are intentionally not legal 20-stock
    # portfolios. No claim about overall competition compliance follows.
    cb = SimpleNamespace(target=lambda m, i, s, held, lam, n: {0: 0.98} if i == 0 else {1: 0.98})
    ns = {"np": np, "C": cfg, "CB": cb}
    exec(compile(harness, str(source_path), "exec"), ns)
    observations = []
    for sell_price in (90.0, 100.0, 110.0):
        vwap = np.full((3, 2), 100.0)
        vwap[2, 0] = sell_price
        m = SimpleNamespace(dates=np.arange(3), T=3, i2330=0, vwap=vwap,
                            trig=np.full(2, 0.98))
        p = {"close": ArrayFrame(np.full((3, 2), 100.0)),
             "ret_adj": ArrayFrame(np.zeros((3, 2))),
             "halt": ArrayFrame(np.zeros((3, 2)))}
        _, trades = ns["run"](m, p, np.zeros((3, 2)), 0, 2, 1, 20,
                               sizing="close_d", log_trades=True)
        qty = sum(float(q) for d, j, q, px in trades if d == 2 and j == 1 and q > 0)
        observations.append({"future_sale_vwap": sell_price,
                             "future_purchase_vwap": 100.0,
                             "purchase_shares": qty})
    quantities = {o["purchase_shares"] for o in observations}
    assert len(quantities) > 1, "Expected existing close_d causal defect was not reproduced"
    return {"source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "same_information_through_decision_time": True,
            "observations": observations,
            "order_invariance_to_future_prices": len(quantities) == 1,
            "scope": "Original daily loop; deterministic synthetic target; no pandas output wrapper; not a full backtest."}


def features_inventory():
    reports = []
    for path in sorted(V3.glob("features_*.csv.gz")):
        counts = Counter()
        first = last = None
        missing = Counter()
        last_2024_labels = Counter()
        historical_membership_flag = Counter()
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            cols = reader.fieldnames
            for row in reader:
                d = row["date"][:10]
                first = d if first is None else min(first, d)
                last = d if last is None else max(last, d)
                counts[d] += 1
                if d < "2026-08-01":
                    historical_membership_flag[row.get("in_official150", "MISSING")] += 1
                if d == "2024-12-31":
                    for label in ("label_fwd5", "label_fwd10", "label_fwd20"):
                        if row.get(label, "").strip():
                            last_2024_labels[label] += 1
                for factor in ("DY", "F_HOLD", "REV_YOY_Z", "CNTD60"):
                    if not row.get(factor, "").strip():
                        missing[factor] += 1
        reports.append({"file": path.name, "rows": sum(counts.values()),
                        "dates": len(counts), "first_date": first, "last_date": last,
                        "rows_in_2018_July": sum(n for d, n in counts.items() if d.startswith("2018-07")),
                        "columns": cols, "main_factor_missing_rows": dict(missing),
                        "historical_in_official150_counts": dict(historical_membership_flag),
                        "nonmissing_labels_on_2024_12_31": dict(last_2024_labels)})
    return reports


def main():
    placebo = csv_rows(AUDIT / "outputs/s14_placebo_null.csv")
    random = [r for r in placebo if r["kind"] == "random"]
    actual = next(r for r in placebo if r["kind"] == "v3")
    target = csv_rows(V3 / "latest_target_portfolio.csv")
    weights = [float(r["目標權重"]) for r in target]
    sector = Counter()
    for row, weight in zip(target, weights):
        sector[row["產業群組"]] += weight
    weekdays = []
    d = date(2026, 10, 26)
    while d <= date(2026, 11, 27):
        if d.weekday() < 5:
            weekdays.append(d.isoformat())
        d += timedelta(days=1)
    result = {
        "causal_probe": causal_probe(),
        "placebo": {"replicates": len(random),
                    "random_mean_annual_turnover": float(np.mean([float(r["turnover"]) for r in random])),
                    "v3_annual_turnover": float(actual["turnover"]),
                    "hypothetical_exchangeable_monte_carlo_min_p": 1 / (len(random) + 1),
                    "note": "The actual AR-score controls are not an exchangeable full-pipeline permutation test; 1/21 is illustrative, not a valid p-value for this audit."},
        "latest_target": {"source": str(V3 / "latest_target_portfolio.csv"),
                          "stock_count": len(target), "invested_weight": sum(weights),
                          "top10_weight": sum(sorted(weights, reverse=True)[:10]),
                          "effective_stock_count_invested": sum(weights) ** 2 / sum(w*w for w in weights),
                          "sector_weights": dict(sector)},
        "features": features_inventory(),
        "calendar": {"weekday_count_inclusive": len(weekdays),
                     "after_excluding_TWSE_2026_10_26_holiday": len(weekdays) - 1,
                     "assumed_first_market_day": "2026-10-27",
                     "competition_submission_calendar": "Needs organizer confirmation; not inferred from exchange calendar."},
        "illustrations": {"initial_purchase_fee_at_98pct": 0.98 * 0.001425,
                          "one_extra_20pct_rotation_cost": 0.20 * (0.001425 + 0.004425),
                          "9pct_weight_stock_up10_others_down10": 0.09*1.1/(0.09*1.1+0.91*0.9),
                          "note": "Arithmetic examples, not measured strategy performance."},
        "sue_boundary_counterexamples": [
            {"actual_eps": a, "consensus_eps": b,
             "symmetric_surprise": 2 * (a - b) / (abs(a) + abs(b)),
             "either_input_zero": a == 0 or b == 0}
            for a, b in [(1.0, -1.0), (-1.0, 1.0), (1.0, 0.0)]
        ],
    }
    (OUT / "review_evidence.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "features"}, ensure_ascii=False, indent=2))
    for row in result["features"]:
        print(json.dumps({k: v for k, v in row.items() if k != "columns"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
