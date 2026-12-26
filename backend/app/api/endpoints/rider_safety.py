"""
RoadSaathi v3.1 API Endpoints — Rider & Pedestrian Safety
Mounted at /api/v31
"""

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.auth import get_current_user
from app.services.rider_safety_service import (
    classify_hard_negative,
    compute_rider_balance_risk,
    detect_rider_visibility_hybrid,
    evaluate_work_order_gate,
    rider_safety_service,
)

router = APIRouter()


def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    x_demo_role: Optional[str] = Header(None),
) -> Optional[dict]:
    try:
        return get_current_user(authorization=authorization, x_demo_role=x_demo_role)
    except HTTPException:
        return None


class BalanceRiskRequest(BaseModel):
    pothole_depth_cm: float = 0.0
    waterlogging_depth_cm: float = 0.0
    cracking_severity: float = 0.0
    is_night: bool = False
    is_rain: bool = False
    near_school_zone: bool = False


class ReverifyRequest(BaseModel):
    target_status: str
    note: str = ""
    hazard_still_present: Optional[bool] = None
    admin_override: bool = False


class HardNegativeReviewRequest(BaseModel):
    decision: str
    note: str = ""


class HardNegativeClassifyRequest(BaseModel):
    defect_label: str
    confidence: float
    shadow_ratio: float = 0.0
    specular_glare_ratio: float = 0.0
    view_blocked_ratio: float = 0.0


def _is_admin(user: Optional[dict]) -> bool:
    if not user:
        return False
    return str(user.get("role", "")).lower() in {"admin", "admin2"}


@router.get("/summary")
def get_v31_summary():
    """Return full v3.1 dashboard summary (cases, scorecards, KPIs, evaluation, DPDP note)."""
    return rider_safety_service.get_summary()


@router.get("/scorecards")
def get_behaviour_scorecards():
    """Return aggregate DPDP-compliant 18–45 corridor behaviour change scorecards."""
    return {
        "dpdp_compliant": True,
        "individual_tracking": False,
        "scorecards": rider_safety_service.scorecards,
    }


@router.get("/pilot-kpis")
def get_pilot_kpis():
    """Return Month 1–4 pilot KPI tracking metrics."""
    return {"kpis": rider_safety_service.get_pilot_kpis()}


@router.get("/evaluation")
def get_evaluation_report():
    """Return model evaluation report summary (or honest Month 1 pending status)."""
    return rider_safety_service.get_evaluation_summary()


@router.get("/hybrid-detector")
def get_hybrid_detector_status(corridor_id: str = "OMR-01", is_night: bool = False):
    """Return active hybrid YOLOv8/OpenCV or deterministic fallback detector status."""
    return detect_rider_visibility_hybrid({"corridor_id": corridor_id, "is_night": is_night})


@router.post("/rider-balance-risk")
def calculate_rider_balance_risk(payload: BalanceRiskRequest):
    """Compute Two-Wheeler Rider Balance Risk (0–100)."""
    return compute_rider_balance_risk(**payload.model_dump())


@router.post("/hard-negative/classify")
def classify_detection(payload: HardNegativeClassifyRequest):
    """Classify a detection for known false-positive failure modes (NEEDS_REVIEW)."""
    return classify_hard_negative(**payload.model_dump())


@router.get("/gate-check/{independent_passes}")
def check_work_order_gate(independent_passes: int, admin_override: bool = False, user=Depends(get_current_user_optional)):
    """Check strict >=3 independent bus pass Work Order dispatch eligibility."""
    return evaluate_work_order_gate(
        independent_pass_count=independent_passes,
        admin_override=admin_override,
        is_admin=_is_admin(user),
    )


@router.post("/cases/{case_id}/reverify")
def transition_case_status(
    case_id: str,
    payload: ReverifyRequest,
    user=Depends(get_current_user_optional),
):
    """Advance a hazard through the Proof of Repair state machine."""
    try:
        return rider_safety_service.transition_case(
            case_id=case_id,
            target_status=payload.target_status,
            note=payload.note,
            hazard_still_present=payload.hazard_still_present,
            is_admin=_is_admin(user),
            admin_override=payload.admin_override,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cases/{case_id}/review")
def review_hard_negative_case(case_id: str, payload: HardNegativeReviewRequest):
    """Human confirmation or rejection for a NEEDS_REVIEW hard-negative case."""
    try:
        return rider_safety_service.review_hard_negative(
            case_id=case_id,
            decision=payload.decision,
            reviewer_note=payload.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/weekly.csv")
def download_weekly_report_csv():
    """Download weekly verified-hazard report as CSV for PWD / municipal teams."""
    csv_text = rider_safety_service.generate_weekly_report_csv()
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="roadsaathi_weekly_verified_hazards.csv"'},
    )


@router.get("/reports/weekly.html", response_class=HTMLResponse)
def view_weekly_report_html():
    """Render printable HTML/PDF weekly verified-hazard report."""
    return HTMLResponse(content=rider_safety_service.generate_weekly_report_html())
