from fastapi import APIRouter, Depends, HTTPException, Form, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from typing import Optional
from app.database import get_db
from app.models import CitizenReport, RoadStatus, Village
from app.auth import get_current_user, require_role
from app.utils import sanitize_text, sanitize_phone
from app.schemas import ReportType

# All report/roads/villages endpoints require an authenticated user
# (write operations additionally enforce role checks per-route).
router = APIRouter(prefix="/api", tags=["reports"], dependencies=[Depends(get_current_user)])


# ---- Citizen Reports ----

@router.post("/reports")
def create_report(
    report_type: ReportType = Form(...),
    description: str = Form(..., min_length=10, max_length=2000),
    latitude: float = Form(..., ge=-90, le=90),
    longitude: float = Form(..., ge=-180, le=180),
    reporter_name: Optional[str] = Form(None, max_length=100),
    reporter_phone: Optional[str] = Form(None, pattern=r"^\+?[\d\s-]{7,15}$"),
    reporter_language: str = Form("en", pattern=r"^(en|hi|bn|as|ne)$"),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user)
):
    report = CitizenReport(
        report_type=report_type.value,
        description=sanitize_text(description),  # Fix 1.8: sanitize user input
        latitude=latitude,
        longitude=longitude,
        reporter_name=sanitize_text(reporter_name, 100) if reporter_name else None,
        reporter_phone=sanitize_phone(reporter_phone),
        reporter_language=reporter_language,
        status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return {
        "id": report.id,
        "status": "success",
        "message": "Report submitted successfully. Thank you for your contribution!",
        "report_id": report.id,
    }


@router.get("/reports")
def get_reports(
    status: str = None,
    report_type: str = None,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    query = db.query(CitizenReport)
    if status:
        query = query.filter(CitizenReport.status == status)
    if report_type:
        query = query.filter(CitizenReport.report_type == report_type)

    reports = query.order_by(desc(CitizenReport.created_at)).limit(limit).all()

    return [{
        "id": r.id,
        "report_type": r.report_type,
        "description": r.description,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "reporter_name": r.reporter_name,
        "reporter_language": r.reporter_language,
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in reports]


@router.put("/reports/{report_id}/verify")
def verify_report(report_id: int, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    report = db.query(CitizenReport).filter(CitizenReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.status = "verified"
    # Attribute the verification to the authenticated user, never to a
    # client-supplied value.
    report.verified_by = user.get("email") or user.get("name") or "admin"
    db.commit()
    return {"message": "Report verified", "id": report_id, "verified_by": report.verified_by}


@router.put("/reports/{report_id}/dismiss")
def dismiss_report(report_id: int, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "field_officer", "district_admin"))):
    report = db.query(CitizenReport).filter(CitizenReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.status = "dismissed"
    db.commit()
    return {"message": "Report dismissed", "id": report_id}


# ---- Road Status ----

@router.get("/roads")
def get_roads(db: Session = Depends(get_db)):
    roads = db.query(RoadStatus).all()
    return [{
        "id": r.id,
        "road_name": r.road_name,
        "road_type": r.road_type,
        "start_lat": r.start_lat,
        "start_lng": r.start_lng,
        "end_lat": r.end_lat,
        "end_lng": r.end_lng,
        "status": r.status,
        "blockage_reason": r.blockage_reason,
        "alternative_route": r.alternative_route,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    } for r in roads]


# ---- Villages ----

@router.get("/villages")
def get_villages(
    risk_zone: str = None,
    db: Session = Depends(get_db)
):
    query = db.query(Village)
    if risk_zone:
        query = query.filter(Village.risk_zone == risk_zone)

    villages = query.all()
    return [{
        "id": v.id,
        "name": v.name,
        "state": v.state,
        "district": v.district,
        "latitude": v.latitude,
        "longitude": v.longitude,
        "population": v.population,
        "risk_zone": v.risk_zone,
        "nearest_hospital_km": v.nearest_hospital_km,
        "nearest_police_km": v.nearest_police_km,
    } for v in villages]
