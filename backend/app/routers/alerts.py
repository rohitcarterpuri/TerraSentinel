from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.utils import utcnow
from app.database import get_db
from app.models import Alert
from app.auth import get_current_user, require_role
from app.translations import translate_alert

# All alert endpoints require an authenticated user (writes additionally
# enforce role checks per-route).
router = APIRouter(prefix="/api/alerts", tags=["alerts"], dependencies=[Depends(get_current_user)])


@router.get("")
def get_alerts(
    status: str = None,
    risk_level: str = None,
    lang: str = "en",
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    query = db.query(Alert)
    if status:
        query = query.filter(Alert.status == status)
    if risk_level:
        query = query.filter(Alert.risk_level == risk_level)

    alerts = query.order_by(desc(Alert.created_at)).limit(limit).all()

    result = []
    for a in alerts:
        # Translate once per alert, not once per field.
        t_title, t_message = translate_alert(a.title, a.message, lang)
        result.append({
            "id": a.id,
            "station_id": a.station_id,
            "risk_level": a.risk_level,
            "title": t_title,
            "message": t_message,
            "status": a.status,
            "affected_population": a.affected_population,
            "latitude": a.latitude,
            "longitude": a.longitude,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        })
    return result


@router.get("/active")
def get_active_alerts(lang: str = "en", db: Session = Depends(get_db)):
    alerts = db.query(Alert).filter(
        Alert.status == "active"
    ).order_by(desc(Alert.created_at)).all()

    result = []
    for a in alerts:
        t_title, t_message = translate_alert(a.title, a.message, lang)
        result.append({
            "id": a.id,
            "station_id": a.station_id,
            "risk_level": a.risk_level,
            "title": t_title,
            "message": t_message,
            "affected_population": a.affected_population,
            "latitude": a.latitude,
            "longitude": a.longitude,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return result


@router.put("/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db), user: dict = Depends(require_role("admin", "field_officer", "district_admin"))):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = "acknowledged"
    alert.acknowledged_at = utcnow()
    db.commit()
    return {"message": "Alert acknowledged", "id": alert_id}


@router.put("/{alert_id}/resolve")
def resolve_alert(alert_id: int, db: Session = Depends(get_db), user: dict = Depends(require_role("admin"))):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = "resolved"
    alert.resolved_at = utcnow()
    db.commit()
    return {"message": "Alert resolved", "id": alert_id}


@router.get("/stats")
def get_alert_stats(db: Session = Depends(get_db)):
    total = db.query(Alert).count()
    active = db.query(Alert).filter(Alert.status == "active").count()
    acknowledged = db.query(Alert).filter(Alert.status == "acknowledged").count()
    resolved = db.query(Alert).filter(Alert.status == "resolved").count()

    critical = db.query(Alert).filter(
        Alert.status == "active", Alert.risk_level == "critical"
    ).count()
    high = db.query(Alert).filter(
        Alert.status == "active", Alert.risk_level == "high"
    ).count()

    return {
        "total": total,
        "active": active,
        "acknowledged": acknowledged,
        "resolved": resolved,
        "critical_active": critical,
        "high_active": high,
    }
