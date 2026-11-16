import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import TEAM, run, write_datapack
from fundsys.accounting import AccountingError
from fundsys.validate import DPlanValidator

OFFICIAL = Path(__file__).resolve().parents[2] / "TZZ" / "競賽繳交"


def load_plan(result):
    return json.loads(result.plan_path.read_text(encoding="utf-8"), parse_float=Decimal)


def test_first_day_end_to_end(day1):
    result = run(day1)
    assert result.status == "SHELL_OK" and result.report.status == "VALID"
    plan = load_plan(result)
    assert plan["schema_version"] == "4.3"
    assert result.plan_path.name == f"D-Plan_{TEAM}_2026-10-27.json"
    assert len(plan["decisions"]) == 20 and all(d["action"] == "BUY" for d in plan["decisions"])
    assert plan["no_trade_decisions"] == []
    assert all(o["shares"] % 1000 == 0 for o in plan["orders"])
    assert Decimal("0.03") <= result.report.estimated_cash / Decimal("1000000000") <= Decimal("0.07")


def test_manifest_never_claims_submit_ready(day1):
    result = run(day1)
    manifest = json.loads((result.run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["submit_ready"] is False
    reasons = " ".join(manifest["not_submittable_reasons"])
    assert "allocator is a stub" in reasons and "placeholders" in reasons and "status=fixture" in reasons
    assert manifest["plan"]["sha256"] and manifest["frozen_context_sha256"]
    assert (result.run_dir / "frozen" / "context.json").exists()


def test_with_holdings_every_holding_addressed(day2, holdings):
    result = run(day2)
    assert result.status == "SHELL_OK"
    plan = load_plan(result)
    addressed = {r["ticker"] for r in plan["decisions"] + plan["no_trade_decisions"]}
    assert {code for code, _, _ in holdings} <= addressed
    assert len(plan["orders"]) <= 60 and len(plan["inferences"]) <= 60


def test_rerun_is_deterministic(day2):
    first = run(day2)
    body = first.plan_path.read_text(encoding="utf-8")
    again = run(day2)
    strip = lambda text: json.loads(text, parse_float=Decimal)["orders"]
    assert strip(again.plan_path.read_text(encoding="utf-8")) == strip(body)


def test_datapack_for_another_day_rejected(day1):
    with pytest.raises(AccountingError, match="trade_date"):
        run(day1, trade_date="2026-10-28")


def test_datapack_session_must_match_price_book(day2, tmp_path, universe, holdings):
    write_datapack(day2["datapack"], trade_date="2026-10-28", as_of="2026-10-26", holdings=holdings, cash=135237741.0)
    with pytest.raises(AccountingError, match="as_of_date"):
        run(day2)


@pytest.fixture
def valid(day1, universe):
    result = run(day1)
    inputs = dict(plan=load_plan(result))
    from fundsys.inputs import PriceBook, load_datapack
    pack = load_datapack(day1["datapack"])
    _, closes = PriceBook.from_parquet(day1["closes"]).previous(day1["trade_date"])
    inputs.update(state=pack.state, previous_nav=pack.nav_tradable, previous_closes=closes,
                  validator=DPlanValidator(universe))
    return inputs


def check(valid, plan, **kwargs):
    return valid["validator"].validate(
        plan, state=valid["state"], previous_nav=valid["previous_nav"],
        previous_closes=valid["previous_closes"], **kwargs)


def codes(report):
    return {issue.code for issue in report.issues}


def test_valid_plan_passes(valid):
    assert check(valid, valid["plan"], authenticated_team=TEAM).status == "VALID"


def test_without_settled_inputs_is_unverified_not_valid(valid):
    report = valid["validator"].validate(valid["plan"])
    assert report.status == "UNVERIFIED" and "SETTLED_INPUT" in codes(report)


def test_id_gap_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["decisions"][1]["decision_id"] = "D9"
    assert "ID" in codes(check(valid, plan))


def test_broken_reference_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["inferences"][0]["premise_refs"] = ["O99"]
    assert "REF" in codes(check(valid, plan))


def test_tampered_order_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["orders"][0]["shares"] += 1000
    assert "ORDERS" in codes(check(valid, plan))


def test_weight_cap_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["decisions"][0]["target_weight"] = Decimal("0.12")
    report = check(valid, plan)
    # The cap breach is reported directly, and the mechanical derivation refuses the same weight.
    assert {"WEIGHT_CAP", "DERIVATION_INPUT"} <= codes(report) and report.status == "INVALID"


def test_posture_contradiction_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["market_view"]["posture"]["net_exposure_intent"] = "reduce"
    assert "POSTURE" in codes(check(valid, plan))


def test_cash_outside_declared_range_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["market_view"]["posture"]["target_cash_pct_range"] = [Decimal("0.15"), Decimal("0.20")]
    assert "CASH_DECLARED" in codes(check(valid, plan))


def test_future_dated_source_detected(valid):
    plan = copy.deepcopy(valid["plan"])
    plan["sources"][0]["content_as_of"] = "2099-01-01T00:00:00+08:00"
    assert "PIT_SOURCE" in codes(check(valid, plan))


def test_completion_after_receipt_detected(valid):
    assert "RUN_RECEIVED" in codes(check(valid, valid["plan"], received_at="2000-01-01T00:00:00+08:00"))


def test_run_completion_is_not_bounded_by_data_cutoff(valid):
    # The Joyce MVP fails every live run here (data cutoff precedes the run). This validator must not.
    report = check(valid, valid["plan"], data_cutoff="2026-10-27T05:00:00+08:00")
    assert report.status == "VALID"


def test_wrong_filename_detected(valid):
    assert "FILENAME" in codes(check(valid, valid["plan"], filename="D-Plan_TEAM_042_2026-10-28.json"))


def test_official_positive_example_passes_v4_3_schema(universe):
    sample = json.loads((OFFICIAL / "D-Plan_TEAM_042_2026-10-27.json").read_text(encoding="utf-8"))
    errors = list(DPlanValidator(universe).validator.iter_errors(sample))
    assert errors == [], [e.message for e in errors[:3]]
