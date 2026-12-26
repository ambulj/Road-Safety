"""
RoadSaathi v3.1 — Rider & Pedestrian Safety Service
Theme: Protecting Two-Wheeler Riders and Pedestrians

Provides:
- Rider Balance Risk (0–100) scoring alongside Dynamic RPI
- Hybrid helmet / night-visibility / crossing detection hooks with deterministic fallback
- Hard-negative flagging (shadow, puddle, tar_patch, manhole, blocked_view -> NEEDS_REVIEW)
- Strict >=3 independent bus pass Work Order dispatch gate (admin override supported)
- Proof of Repair state machine:
    OPEN -> DISPATCHED -> CLAIMED_REPAIRED -> REPASS_CHECK -> VERIFIED_CLOSED | REOPENED
- Aggregate DPDP-compliant corridor Behaviour Change Scorecards (18–45 cohort focus)
- Pilot KPI Tracker & Weekly Verified-Hazard Report (CSV + printable HTML)
"""

from __future__ import annotations

import csv
import html
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

MIN_INDEPENDENT_PASSES = 3

VALID_REVERIFY_STATUSES = {
    "OPEN",
    "DISPATCHED",
    "CLAIMED_REPAIRED",
    "REPASS_CHECK",
    "VERIFIED_CLOSED",
    "REOPENED",
}

ALLOWED_TRANSITIONS: Dict[str, set[str]] = {
    "OPEN": {"DISPATCHED", "REPASS_CHECK"},
    "DISPATCHED": {"CLAIMED_REPAIRED", "REOPENED"},
    "CLAIMED_REPAIRED": {"REPASS_CHECK", "REOPENED", "VERIFIED_CLOSED"},
    "REPASS_CHECK": {"VERIFIED_CLOSED", "REOPENED"},
    "REOPENED": {"DISPATCHED", "REPASS_CHECK"},
    "VERIFIED_CLOSED": {"REOPENED"},
}

HARD_NEGATIVE_LABELS = {"shadow", "puddle", "tar_patch", "manhole", "blocked_view"}

DPDP_POLICY_NOTE = (
    "DPDP Act 2023 Compliant: Aggregate corridor-level metrics only. "
    "Faces and routine plates are blurred on the edge; zero individual rider tracking. "
    "Raw unblurred edge spools are auto-purged within 30 days."
)

EVAL_REPORT_PATH = Path(__file__).resolve().parents[2] / "data" / "evaluation_report_v31.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_rider_balance_risk(
    pothole_depth_cm: float = 0.0,
    waterlogging_depth_cm: float = 0.0,
    cracking_severity: float = 0.0,
    is_night: bool = False,
    is_rain: bool = False,
    near_school_zone: bool = False,
) -> Dict[str, Any]:
    """
    Compute dedicated Two-Wheeler Rider Balance Risk (0–100) separate from Dynamic RPI.
    Higher weights are assigned to depth discontinuities and waterlogging that can
    destabilize a motorcycle or scooter, amplified during night hours and monsoon rain.
    """
    depth_component = min(40.0, max(0.0, pothole_depth_cm) * 4.5)
    water_component = min(30.0, max(0.0, waterlogging_depth_cm) * 3.0)
    crack_component = min(15.0, max(0.0, cracking_severity) * 15.0)
    raw = depth_component + water_component + crack_component

    multiplier = 1.0
    factors: List[str] = []
    if pothole_depth_cm >= 4.0:
        factors.append(f"Deep cavity ({pothole_depth_cm:.1f} cm)")
    if waterlogging_depth_cm >= 5.0:
        factors.append(f"Waterlogging ({waterlogging_depth_cm:.1f} cm)")
    if cracking_severity >= 0.5:
        factors.append("Fatigue cracking network")
    if is_night:
        multiplier *= 1.18
        factors.append("Night low-visibility multiplier (1.18x)")
    if is_rain:
        multiplier *= 1.22
        factors.append("Monsoon wet-grip multiplier (1.22x)")
    if near_school_zone:
        multiplier *= 1.12
        factors.append("School-zone pedestrian proximity (1.12x)")

    score = round(max(0.0, min(100.0, raw * multiplier)), 1)
    if score >= 75:
        tier = "CRITICAL"
    elif score >= 50:
        tier = "HIGH"
    elif score >= 25:
        tier = "MODERATE"
    else:
        tier = "LOW"

    return {
        "score": score,
        "tier": tier,
        "factors": factors,
        "components": {
            "depth": round(depth_component, 1),
            "waterlogging": round(water_component, 1),
            "cracking": round(crack_component, 1),
            "multiplier": round(multiplier, 2),
        },
    }


def classify_hard_negative(
    defect_label: str,
    confidence: float,
    shadow_ratio: float = 0.0,
    specular_glare_ratio: float = 0.0,
    view_blocked_ratio: float = 0.0,
) -> Dict[str, Any]:
    """
    Flag suspected false positives (shadow, puddle, tar_patch, manhole, blocked_view)
    as NEEDS_REVIEW instead of silently dropping them so human reviewers can confirm/reject.
    """
    normalized = defect_label.strip().lower()
    reasons: List[str] = []
    suspected_type: Optional[str] = None

    if normalized in HARD_NEGATIVE_LABELS:
        suspected_type = normalized
        reasons.append(f"Detector label '{normalized}' matches known failure mode")
    if shadow_ratio >= 0.55:
        suspected_type = suspected_type or "shadow"
        reasons.append(f"High shadow contrast ratio ({shadow_ratio:.2f})")
    if specular_glare_ratio >= 0.50:
        suspected_type = suspected_type or "puddle"
        reasons.append(f"Specular glare suggests standing water/puddle ({specular_glare_ratio:.2f})")
    if view_blocked_ratio >= 0.45:
        suspected_type = suspected_type or "blocked_view"
        reasons.append(f"Frame occlusion detected ({view_blocked_ratio:.2f})")
    if confidence < 0.60 and not reasons:
        suspected_type = "low_confidence"
        reasons.append(f"Detection confidence below review threshold ({confidence:.2f})")

    if reasons:
        return {
            "review_status": "NEEDS_REVIEW",
            "is_hard_negative": True,
            "suspected_type": suspected_type,
            "reasons": reasons,
            "action": "Queue for human confirmation or repeat bus pass",
        }

    return {
        "review_status": "AUTO_CLEAR",
        "is_hard_negative": False,
        "suspected_type": None,
        "reasons": [],
        "action": "Eligible for clustering and pass counting",
    }


def evaluate_work_order_gate(
    independent_pass_count: int,
    human_confirmed: bool = False,
    admin_override: bool = False,
    is_admin: bool = False,
) -> Dict[str, Any]:
    """
    Strict anti-false-positive gating rule:
    Requires >= 3 independent bus passes before Work Order dispatch.
    Admin role may explicitly override with audit tracking.
    """
    passes = max(0, int(independent_pass_count))
    if passes >= MIN_INDEPENDENT_PASSES:
        return {
            "can_dispatch": True,
            "reason": f"Verified by {passes}/{MIN_INDEPENDENT_PASSES} independent bus passes",
            "required_passes": MIN_INDEPENDENT_PASSES,
            "current_passes": passes,
            "remaining_passes": 0,
            "override_used": False,
        }
    if admin_override and is_admin:
        return {
            "can_dispatch": True,
            "reason": f"Admin override approved ({passes}/{MIN_INDEPENDENT_PASSES} passes recorded)",
            "required_passes": MIN_INDEPENDENT_PASSES,
            "current_passes": passes,
            "remaining_passes": MIN_INDEPENDENT_PASSES - passes,
            "override_used": True,
        }
    return {
        "can_dispatch": False,
        "reason": (
            f"Blocked: requires {MIN_INDEPENDENT_PASSES} independent bus passes "
            f"(currently {passes}/{MIN_INDEPENDENT_PASSES})."
            + (" Human confirmed, awaiting additional pass or admin override." if human_confirmed else "")
        ),
        "required_passes": MIN_INDEPENDENT_PASSES,
        "current_passes": passes,
        "remaining_passes": MIN_INDEPENDENT_PASSES - passes,
        "override_used": False,
    }


def detect_rider_visibility_hybrid(
    frame_meta: Optional[Dict[str, Any]] = None,
    weights_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Hybrid detection hook for helmet, reflective gear, night headlight, and zebra-crossing
    safety checks. Uses external YOLOv8/ONNX weights when configured and present; otherwise
    falls back deterministically so laptops without GPU/weights run out of the box.
    """
    resolved_weights = weights_path or os.getenv("ROADSAATHI_V31_WEIGHTS", "")
    if resolved_weights and os.path.exists(resolved_weights):
        return {
            "engine": "yolov8_weights",
            "weights_path": resolved_weights,
            "status": "READY_FOR_INFERENCE",
            "classes": [
                "rider_with_helmet",
                "rider_no_helmet",
                "night_headlight_on",
                "night_headlight_off",
                "reflective_gear",
                "faded_zebra_crossing",
            ],
            "note": "External weights detected; run frame inference via edge pipeline.",
        }

    meta = frame_meta or {}
    seed = str(meta.get("corridor_id", "OMR-01"))
    is_night = bool(meta.get("is_night", False))
    return {
        "engine": "deterministic_fallback",
        "weights_path": None,
        "status": "SIMULATED_FALLBACK",
        "corridor_id": seed,
        "classes": [
            "rider_with_helmet",
            "rider_no_helmet",
            "night_headlight_on",
            "night_headlight_off",
            "reflective_gear",
            "faded_zebra_crossing",
        ],
        "detections": {
            "helmet_compliance_pct": 78.4 if not is_night else 69.2,
            "night_headlight_on_pct": 84.1 if is_night else 96.5,
            "reflective_gear_pct": 31.0 if is_night else 18.5,
            "crossing_yield_pct": 64.8,
        },
        "note": "Deterministic fallback active (no GPU/weights required). Set ROADSAATHI_V31_WEIGHTS to enable real weights.",
    }


def _build_initial_cases() -> List[Dict[str, Any]]:
    return [
        {
            "id": "V31-CASE-001",
            "title": "Anna Salai — Claimed Repaired Pothole Re-opened",
            "corridor": "Anna Salai (Mount Road)",
            "defect_type": "POTHOLE_D40",
            "lat": 13.0604,
            "lng": 80.2496,
            "severity": "CRITICAL",
            "rpi_score": 88.5,
            "rider_balance_risk": compute_rider_balance_risk(
                pothole_depth_cm=7.2, waterlogging_depth_cm=3.5, cracking_severity=0.6, is_night=True, is_rain=False
            ),
            "independent_pass_count": 4,
            "reverification_status": "REOPENED",
            "review_status": "AUTO_CLEAR",
            "hard_negative": None,
            "near_school_zone": False,
            "assigned_agency": "GCC Bus Route Roads",
            "sla_hours": 24,
            "before_image_label": "Pass #1 (Initial cavity, 7.2 cm)",
            "after_image_label": "Pass #4 (Patch failed — cavity re-exposed)",
            "last_checked_at": "2026-12-26T08:15:00Z",
            "history": [
                {"status": "OPEN", "at": "2026-12-18T06:20:00Z", "note": "Detected by Bus TN-01-N-4412 (Pass 1)"},
                {"status": "DISPATCHED", "at": "2026-12-19T09:10:00Z", "note": "Verified after 3 independent passes; work order issued"},
                {"status": "CLAIMED_REPAIRED", "at": "2026-12-22T17:40:00Z", "note": "Contractor marked cold-mix patch complete"},
                {"status": "REPASS_CHECK", "at": "2026-12-25T20:05:00Z", "note": "Scheduled next bus re-check at same GPS"},
                {"status": "REOPENED", "at": "2026-12-26T08:15:00Z", "note": "Hazard still visible on Bus TN-01-N-4488; returned to priority queue"},
            ],
        },
        {
            "id": "V31-CASE-002",
            "title": "Adyar School Zone — Faded Zebra Crossing (IRC:35)",
            "corridor": "Sardar Patel Road, Adyar",
            "defect_type": "FADED_CROSSING_IRC35",
            "lat": 13.0067,
            "lng": 80.2565,
            "severity": "CRITICAL",
            "rpi_score": 91.2,
            "rider_balance_risk": compute_rider_balance_risk(
                pothole_depth_cm=1.5, waterlogging_depth_cm=2.0, cracking_severity=0.3, is_night=True, near_school_zone=True
            ),
            "independent_pass_count": 3,
            "reverification_status": "OPEN",
            "review_status": "AUTO_CLEAR",
            "hard_negative": None,
            "near_school_zone": True,
            "assigned_agency": "GCC Traffic & Road Markings",
            "sla_hours": 48,
            "before_image_label": "Pass #3 (Low retro-reflectivity near school gate)",
            "after_image_label": "Awaiting thermoplastic restriping",
            "last_checked_at": "2026-12-26T07:45:00Z",
            "history": [
                {"status": "OPEN", "at": "2026-12-24T07:30:00Z", "note": "3/3 independent bus passes confirmed faded crossing"},
            ],
        },
        {
            "id": "V31-CASE-003",
            "title": "OMR Sholinganallur — Surface Crack (Pending Pass 2/3)",
            "corridor": "OMR IT Expressway",
            "defect_type": "ALLIGATOR_CRACK_D20",
            "lat": 12.9010,
            "lng": 80.2279,
            "severity": "HIGH",
            "rpi_score": 68.4,
            "rider_balance_risk": compute_rider_balance_risk(
                pothole_depth_cm=3.2, waterlogging_depth_cm=1.0, cracking_severity=0.8, is_night=False, is_rain=False
            ),
            "independent_pass_count": 2,
            "reverification_status": "OPEN",
            "review_status": "AUTO_CLEAR",
            "hard_negative": None,
            "near_school_zone": False,
            "assigned_agency": "TNRDC Corridor Team",
            "sla_hours": 72,
            "before_image_label": "Pass #2 (Longitudinal cracking, awaiting Pass #3)",
            "after_image_label": "Dispatch locked until 3/3 passes",
            "last_checked_at": "2026-12-26T09:10:00Z",
            "history": [
                {"status": "OPEN", "at": "2026-12-25T11:00:00Z", "note": "2/3 passes logged — Work Order dispatch blocked by strict gate"},
            ],
        },
        {
            "id": "V31-CASE-004",
            "title": "Velachery Bypass — Suspected Puddle Glare (Needs Review)",
            "corridor": "Velachery Bypass",
            "defect_type": "WATER_PUDDLE_CHECK",
            "lat": 12.9791,
            "lng": 80.2185,
            "severity": "MODERATE",
            "rpi_score": 44.0,
            "rider_balance_risk": compute_rider_balance_risk(
                pothole_depth_cm=0.8, waterlogging_depth_cm=4.0, cracking_severity=0.1, is_night=True, is_rain=True
            ),
            "independent_pass_count": 1,
            "reverification_status": "OPEN",
            "review_status": "NEEDS_REVIEW",
            "hard_negative": classify_hard_negative("puddle", confidence=0.52, specular_glare_ratio=0.74),
            "near_school_zone": False,
            "assigned_agency": "Unassigned (Human Review Required)",
            "sla_hours": 96,
            "before_image_label": "Flagged specular glare — possible false positive",
            "after_image_label": "Queued for human confirm/reject",
            "last_checked_at": "2026-12-26T06:50:00Z",
            "history": [
                {"status": "OPEN", "at": "2026-12-26T06:50:00Z", "note": "Flagged as NEEDS_REVIEW (hard-negative puddle glare)"},
            ],
        },
        {
            "id": "V31-CASE-005",
            "title": "Tambaram GST Road — Monsoon Waterlogging & Low Visibility",
            "corridor": "GST Road (Tambaram)",
            "defect_type": "WATERLOGGING_HAZARD",
            "lat": 12.9249,
            "lng": 80.1000,
            "severity": "CRITICAL",
            "rpi_score": 93.6,
            "rider_balance_risk": compute_rider_balance_risk(
                pothole_depth_cm=5.0, waterlogging_depth_cm=11.0, cracking_severity=0.5, is_night=True, is_rain=True, near_school_zone=True
            ),
            "independent_pass_count": 5,
            "reverification_status": "DISPATCHED",
            "review_status": "AUTO_CLEAR",
            "hard_negative": None,
            "near_school_zone": True,
            "assigned_agency": "NHAI / Storm Water Drain Unit",
            "sla_hours": 12,
            "before_image_label": "Pass #5 (11 cm standing water hiding potholes)",
            "after_image_label": "Drain pump & patch team dispatched",
            "last_checked_at": "2026-12-26T09:30:00Z",
            "history": [
                {"status": "OPEN", "at": "2026-12-23T21:15:00Z", "note": "Detected during night rain pass"},
                {"status": "DISPATCHED", "at": "2026-12-24T08:00:00Z", "note": "5/3 passes confirmed; emergency drain dispatch issued"},
            ],
        },
    ]


def _build_scorecards() -> List[Dict[str, Any]]:
    return [
        {
            "corridor_id": "COR-ANNA-01",
            "corridor_name": "Anna Salai (Mount Road)",
            "cohort": "Ages 18–45 High-Risk Commuters (Aggregate)",
            "helmet_compliance_pct": 81.2,
            "night_headlight_pct": 88.6,
            "crossing_yield_pct": 67.4,
            "two_wheeler_risk_avg": 74.1,
            "school_zones_monitored": 4,
            "bus_passes_7d": 142,
            "recommended_nudge": "Evening LED helmet-check signage near Saidapet & Teynampet junctions",
        },
        {
            "corridor_id": "COR-ADYAR-02",
            "corridor_name": "Sardar Patel Road, Adyar",
            "cohort": "Ages 18–45 High-Risk Commuters (Aggregate)",
            "helmet_compliance_pct": 76.5,
            "night_headlight_pct": 83.2,
            "crossing_yield_pct": 58.9,
            "two_wheeler_risk_avg": 69.8,
            "school_zones_monitored": 6,
            "bus_passes_7d": 118,
            "recommended_nudge": "School-zone crossing yield campaign & high-contrast thermoplastic restriping",
        },
        {
            "corridor_id": "COR-OMR-03",
            "corridor_name": "OMR IT Expressway",
            "cohort": "Ages 18–45 High-Risk Commuters (Aggregate)",
            "helmet_compliance_pct": 85.4,
            "night_headlight_pct": 91.0,
            "crossing_yield_pct": 62.1,
            "two_wheeler_risk_avg": 61.5,
            "school_zones_monitored": 3,
            "bus_passes_7d": 196,
            "recommended_nudge": "Workplace reflective-gear & night-visibility awareness brief for IT campuses",
        },
        {
            "corridor_id": "COR-GST-04",
            "corridor_name": "GST Road (Tambaram)",
            "cohort": "Ages 18–45 High-Risk Commuters (Aggregate)",
            "helmet_compliance_pct": 72.0,
            "night_headlight_pct": 79.4,
            "crossing_yield_pct": 54.3,
            "two_wheeler_risk_avg": 82.6,
            "school_zones_monitored": 5,
            "bus_passes_7d": 164,
            "recommended_nudge": "Monsoon waterlogging slow-down warnings & night-hour visibility markers",
        },
    ]


class RiderSafetyService:
    """In-memory stateful coordinator backed by deterministic seeded Chennai scenarios."""

    def __init__(self) -> None:
        self.cases: List[Dict[str, Any]] = _build_initial_cases()
        self.scorecards: List[Dict[str, Any]] = _build_scorecards()

    def get_summary(self) -> Dict[str, Any]:
        total = len(self.cases)
        needs_review = sum(1 for c in self.cases if c["review_status"] == "NEEDS_REVIEW")
        reopened = sum(1 for c in self.cases if c["reverification_status"] == "REOPENED")
        verified_closed = sum(1 for c in self.cases if c["reverification_status"] == "VERIFIED_CLOSED")
        gate_blocked = sum(1 for c in self.cases if c["independent_pass_count"] < MIN_INDEPENDENT_PASSES)
        return {
            "milestone": "v3.1",
            "theme": "Protecting Two-Wheeler Riders and Pedestrians",
            "dpdp_policy": DPDP_POLICY_NOTE,
            "min_independent_passes": MIN_INDEPENDENT_PASSES,
            "counts": {
                "total_cases": total,
                "needs_review": needs_review,
                "reopened": reopened,
                "verified_closed": verified_closed,
                "gate_blocked": gate_blocked,
            },
            "hybrid_detector": detect_rider_visibility_hybrid(),
            "cases": [self._enrich_case(c) for c in self.cases],
            "scorecards": self.scorecards,
            "pilot_kpis": self.get_pilot_kpis(),
            "evaluation": self.get_evaluation_summary(),
        }

    def _enrich_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        gate = evaluate_work_order_gate(case["independent_pass_count"])
        return {**case, "dispatch_gate": gate}

    def get_pilot_kpis(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": "kpi_repair_time",
                "label": "Time to Verified Repair",
                "how_measured": "First detection to clean re-pass",
                "target": "≥30% lower than baseline",
                "current_value": "Baseline pending (Month 1)",
                "progress_pct": 35,
                "status": "TRACKING",
            },
            {
                "id": "kpi_repairs_hold",
                "label": "Repairs That Hold",
                "how_measured": "Claimed repairs passing re-check",
                "target": "≥80%",
                "current_value": "Demo: 1 re-opened / audited",
                "progress_pct": 60,
                "status": "TRACKING",
            },
            {
                "id": "kpi_alert_quality",
                "label": "Alert Quality",
                "how_measured": "Alerts confirmed by human review",
                "target": "≥80%",
                "current_value": "94% (pothole), 98% (crossing)*",
                "progress_pct": 94,
                "status": "ON_TRACK",
            },
            {
                "id": "kpi_crossing_coverage",
                "label": "School Crossing Coverage",
                "how_measured": "Route school crossings checked weekly",
                "target": "≥90%",
                "current_value": "18 school zones monitored",
                "progress_pct": 90,
                "status": "ON_TRACK",
            },
        ]

    def get_evaluation_summary(self) -> Dict[str, Any]:
        if EVAL_REPORT_PATH.exists():
            try:
                return json.loads(EVAL_REPORT_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "status": "BASELINE_PENDING_MONTH_1",
            "note": "Run `python backend/scripts/evaluate_models.py` to generate a live evaluation report JSON.",
            "models": [
                {"model": "Pothole detector (team-reported, 26k+ images)", "precision": 0.94, "recall": None, "map50": None},
                {"model": "Zebra crossing detector", "precision": 0.98, "recall": 0.99, "map50": 0.99},
            ],
            "splits": {
                "day": {"precision": 0.95, "recall": None, "map50": None},
                "night": {"precision": None, "recall": None, "map50": None},
                "rain_monsoon": {"precision": None, "recall": None, "map50": None},
            },
            "false_positive_categories": ["shadow", "puddle", "tar_patch", "manhole", "blocked_view"],
        }

    def transition_case(
        self,
        case_id: str,
        target_status: str,
        note: str = "",
        hazard_still_present: Optional[bool] = None,
        is_admin: bool = False,
        admin_override: bool = False,
    ) -> Dict[str, Any]:
        status_upper = target_status.strip().upper()
        if status_upper not in VALID_REVERIFY_STATUSES:
            raise ValueError(f"Invalid target status '{status_upper}'")

        case = next((c for c in self.cases if c["id"] == case_id), None)
        if not case:
            raise KeyError(f"Case '{case_id}' not found")

        current = case["reverification_status"]
        if status_upper == "DISPATCHED":
            gate = evaluate_work_order_gate(
                case["independent_pass_count"],
                human_confirmed=(case["review_status"] == "AUTO_CLEAR"),
                admin_override=admin_override,
                is_admin=is_admin,
            )
            if not gate["can_dispatch"]:
                raise PermissionError(gate["reason"])

        if status_upper == "REPASS_CHECK" and hazard_still_present is not None:
            status_upper = "REOPENED" if hazard_still_present else "VERIFIED_CLOSED"

        if status_upper != current and status_upper not in ALLOWED_TRANSITIONS.get(current, set()):
            raise ValueError(f"Transition {current} -> {status_upper} is not allowed")

        case["reverification_status"] = status_upper
        case["last_checked_at"] = _utc_now()
        case["history"].append({
            "status": status_upper,
            "at": case["last_checked_at"],
            "note": note or f"Transitioned from {current} to {status_upper}",
        })
        return self._enrich_case(case)

    def review_hard_negative(self, case_id: str, decision: str, reviewer_note: str = "") -> Dict[str, Any]:
        case = next((c for c in self.cases if c["id"] == case_id), None)
        if not case:
            raise KeyError(f"Case '{case_id}' not found")

        decision_upper = decision.strip().upper()
        if decision_upper not in {"CONFIRM", "REJECT"}:
            raise ValueError("Decision must be 'CONFIRM' or 'REJECT'")

        case["review_status"] = "AUTO_CLEAR" if decision_upper == "CONFIRM" else "REJECTED_FALSE_POSITIVE"
        case["last_checked_at"] = _utc_now()
        case["history"].append({
            "status": case["reverification_status"],
            "at": case["last_checked_at"],
            "note": f"Human review {decision_upper}: {reviewer_note}".strip(),
        })
        return self._enrich_case(case)

    def generate_weekly_report_csv(self) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "Case ID",
            "Title",
            "Corridor",
            "Defect Type",
            "Severity",
            "RPI Score",
            "Rider Balance Risk",
            "Independent Passes",
            "Re-verification Status",
            "Review Status",
            "School Zone",
            "Assigned Agency",
            "SLA Hours",
            "Last Checked (UTC)",
        ])
        for c in self.cases:
            writer.writerow([
                c["id"],
                c["title"],
                c["corridor"],
                c["defect_type"],
                c["severity"],
                c["rpi_score"],
                c["rider_balance_risk"]["score"],
                c["independent_pass_count"],
                c["reverification_status"],
                c["review_status"],
                "Yes" if c["near_school_zone"] else "No",
                c["assigned_agency"],
                c["sla_hours"],
                c["last_checked_at"],
            ])
        return buf.getvalue()

    def generate_weekly_report_html(self) -> str:
        rows = []
        for c in self.cases:
            rows.append(
                "<tr>"
                f"<td>{html.escape(c['id'])}</td>"
                f"<td>{html.escape(c['title'])}</td>"
                f"<td>{html.escape(c['corridor'])}</td>"
                f"<td>{c['rpi_score']}</td>"
                f"<td>{c['rider_balance_risk']['score']} ({html.escape(c['rider_balance_risk']['tier'])})</td>"
                f"<td>{c['independent_pass_count']}/{MIN_INDEPENDENT_PASSES}</td>"
                f"<td><strong>{html.escape(c['reverification_status'])}</strong></td>"
                f"<td>{html.escape(c['review_status'])}</td>"
                f"<td>{html.escape(c['assigned_agency'])}</td>"
                "</tr>"
            )
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>RoadSaathi Weekly Verified-Hazard Report</title>"
            "<style>"
            "body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;color:#0f172a}"
            "h1{margin-bottom:4px}p.meta{color:#475569;font-size:13px;margin-top:0}"
            "table{width:100%;border-collapse:collapse;margin-top:16px;font-size:13px}"
            "th,td{border:1px solid #cbd5e1;padding:8px;text-align:left}"
            "th{background:#0f172a;color:#fff}"
            ".banner{margin-top:16px;padding:10px 12px;background:#f1f5f9;border-left:4px solid #ea580c;font-size:12px}"
            "@media print{button{display:none}}"
            "</style></head><body>"
            "<button onclick='window.print()'>Print / Save PDF</button>"
            "<h1>RoadSaathi — Weekly Verified-Hazard Report</h1>"
            f"<p class='meta'>Theme: Protecting Two-Wheeler Riders and Pedestrians · Generated: {_utc_now()}</p>"
            f"<div class='banner'>{html.escape(DPDP_POLICY_NOTE)}</div>"
            "<table><thead><tr>"
            "<th>ID</th><th>Hazard</th><th>Corridor</th><th>RPI</th><th>Rider Risk</th>"
            "<th>Passes</th><th>Proof of Repair</th><th>Review</th><th>Agency</th>"
            "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></body></html>"
        )


rider_safety_service = RiderSafetyService()
