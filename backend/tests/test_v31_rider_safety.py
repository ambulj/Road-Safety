import pytest

from app.services.rider_safety_service import (
    RiderSafetyService,
    classify_hard_negative,
    compute_rider_balance_risk,
    evaluate_work_order_gate,
)
from scripts.evaluate_models import evaluate_rows


def test_rider_balance_risk_scales_with_depth_night_rain():
    dry = compute_rider_balance_risk(pothole_depth_cm=4.0, waterlogging_depth_cm=0.0)
    wet_night = compute_rider_balance_risk(
        pothole_depth_cm=6.0, waterlogging_depth_cm=8.0, is_night=True, is_rain=True, near_school_zone=True
    )
    assert 0.0 <= dry["score"] <= 100.0
    assert 0.0 <= wet_night["score"] <= 100.0
    assert wet_night["score"] > dry["score"]
    assert wet_night["tier"] in {"HIGH", "CRITICAL"}


def test_work_order_gate_requires_three_independent_passes():
    assert evaluate_work_order_gate(2)["can_dispatch"] is False
    assert evaluate_work_order_gate(2)["remaining_passes"] == 1
    assert evaluate_work_order_gate(3)["can_dispatch"] is True
    assert evaluate_work_order_gate(1, admin_override=True, is_admin=False)["can_dispatch"] is False
    assert evaluate_work_order_gate(1, admin_override=True, is_admin=True)["can_dispatch"] is True


def test_hard_negative_flagged_as_needs_review():
    res = classify_hard_negative("puddle", confidence=0.55, specular_glare_ratio=0.72)
    assert res["is_hard_negative"] is True
    assert res["review_status"] == "NEEDS_REVIEW"

    clean = classify_hard_negative("pothole_d40", confidence=0.92)
    assert clean["is_hard_negative"] is False
    assert clean["review_status"] == "AUTO_CLEAR"


def test_reverification_state_machine_and_reports():
    svc = RiderSafetyService()
    # Pending case (2/3 passes) must block dispatch
    with pytest.raises(PermissionError):
        svc.transition_case("V31-CASE-003", "DISPATCHED")

    # Verified case (3/3 passes) can dispatch -> claimed -> repass -> reopened
    svc.transition_case("V31-CASE-002", "DISPATCHED")
    svc.transition_case("V31-CASE-002", "CLAIMED_REPAIRED")
    rechecked = svc.transition_case("V31-CASE-002", "REPASS_CHECK", hazard_still_present=True)
    assert rechecked["reverification_status"] == "REOPENED"

    # Weekly reports generate non-empty outputs
    csv_text = svc.generate_weekly_report_csv()
    html_text = svc.generate_weekly_report_html()
    assert "Rider Balance Risk" in csv_text
    assert "DPDP Act 2023" in html_text


def test_evaluate_rows_computes_metrics_and_fp_breakdown():
    rows = [
        {"ground_truth": "1", "predicted": "1", "condition": "day", "fp_category": ""},
        {"ground_truth": "0", "predicted": "1", "condition": "night", "fp_category": "shadow"},
        {"ground_truth": "1", "predicted": "0", "condition": "rain_monsoon", "fp_category": ""},
    ]
    report = evaluate_rows(rows)
    assert report["overall"]["precision"] == 0.5
    assert report["overall"]["recall"] == 0.5
    assert report["false_positive_breakdown"]["shadow"] == 1
