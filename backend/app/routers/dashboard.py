from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta, timezone
from app.database import get_db
from app.utils import utcnow
from app.models import (
    SensorStation, SensorReading, RiskAssessment, Alert,
    CitizenReport, RoadStatus, Village
)
from app.auth import get_current_user
from app.queries import latest_risk_per_station, hour_bucket_expression

# All dashboard endpoints require an authenticated user.
router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(get_current_user)])


@router.get("/stats")
def get_dashboard_stats(db: Session = Depends(get_db)):
    total_stations = db.query(SensorStation).filter(SensorStation.is_active == True).count()

    # Fix #7: active = stations that reported a reading in the last 2 hours
    two_hours_ago = utcnow() - timedelta(hours=2)
    active_stations = db.query(SensorReading.station_id).filter(
        SensorReading.timestamp >= two_hours_ago
    ).distinct().count()

    # Risk distribution
    risk_counts = db.query(
        RiskAssessment.risk_level,
        func.count(RiskAssessment.id)
    ).group_by(RiskAssessment.risk_level).all()
    risk_dist = {level: count for level, count in risk_counts}

    active_alerts = db.query(Alert).filter(Alert.status == "active").count()
    pending_reports = db.query(CitizenReport).filter(CitizenReport.status == "pending").count()

    # Road status
    road_stats = db.query(
        RoadStatus.status,
        func.count(RoadStatus.id)
    ).group_by(RoadStatus.status).all()
    road_dist = {status: count for status, count in road_stats}

    # Total affected population from active alerts
    affected = db.query(func.sum(Alert.affected_population)).filter(
        Alert.status == "active"
    ).scalar() or 0

    # Total villages
    total_villages = db.query(Village).count()
    high_risk_villages = db.query(Village).filter(
        Village.risk_zone == "high_risk"
    ).count()

    # Average risk score
    avg_risk = db.query(func.avg(RiskAssessment.risk_score)).scalar() or 0

    # Recent reports count (last 24h)
    yesterday = utcnow() - timedelta(hours=24)
    recent_reports = db.query(CitizenReport).filter(
        CitizenReport.created_at >= yesterday
    ).count()

    return {
        "total_stations": total_stations,
        "active_stations": active_stations,
        "risk_distribution": {
            "low": risk_dist.get("low", 0),
            "moderate": risk_dist.get("moderate", 0),
            "high": risk_dist.get("high", 0),
            "critical": risk_dist.get("critical", 0),
        },
        "active_alerts": active_alerts,
        "pending_reports": pending_reports,
        "recent_reports_24h": recent_reports,
        "road_status": {
            "open": road_dist.get("open", 0),
            "partially_blocked": road_dist.get("partially_blocked", 0),
            "blocked": road_dist.get("blocked", 0),
        },
        "affected_population": int(affected),
        "total_villages": total_villages,
        "high_risk_villages": high_risk_villages,
        "average_risk_score": round(float(avg_risk), 1),
        "last_updated": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/risk-heatmap")
def get_risk_heatmap(db: Session = Depends(get_db)):
    # Latest risk assessment per station in a single batched query.
    risk_map = latest_risk_per_station(db)

    # Single query for all active stations
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()

    heatmap_data = []
    for station in stations:
        risk = risk_map.get(station.station_id)
        if risk:
            heatmap_data.append({
                "lat": station.latitude,
                "lng": station.longitude,
                "risk_score": risk.risk_score,
                "risk_level": risk.risk_level,
                "station_name": station.name,
                "station_id": station.station_id,
                "state": station.state,
                "district": station.district,
            })

    return heatmap_data


@router.get("/rainfall-trend")
def get_rainfall_trend(db: Session = Depends(get_db)):
    """Average rainfall per hour across all stations, last 48 hours.

    Aggregation happens in SQL (GROUP BY hour) instead of loading every row
    into memory and grouping in Python.
    """
    current_hour = utcnow().replace(minute=0, second=0, microsecond=0)
    since = current_hour - timedelta(hours=47)
    bucket = hour_bucket_expression(SensorReading.timestamp, db.get_bind().dialect.name)
    hour_col = bucket.label("hour")
    rows = (
        db.query(
            hour_col,
            func.avg(SensorReading.rainfall_mm).label("avg_rainfall"),
        )
        .filter(SensorReading.timestamp >= since)
        .group_by(hour_col)
        .order_by(hour_col)
        .all()
    )
    values = {str(hour): round(float(avg or 0), 1) for hour, avg in rows}
    return [
        {
            "timestamp": (since + timedelta(hours=index)).strftime("%Y-%m-%d %H:00"),
            "avg_rainfall": values.get(
                (since + timedelta(hours=index)).strftime("%Y-%m-%d %H:00"),
                0,
            ),
        }
        for index in range(48)
    ]


@router.get("/risk-trend")
def get_risk_trend(db: Session = Depends(get_db)):
    """Average risk score per hour, last 48 hours (aggregated in SQL)."""
    current_hour = utcnow().replace(minute=0, second=0, microsecond=0)
    since = current_hour - timedelta(hours=47)
    bucket = hour_bucket_expression(RiskAssessment.timestamp, db.get_bind().dialect.name)
    hour_col = bucket.label("hour")
    rows = (
        db.query(
            hour_col,
            func.avg(RiskAssessment.risk_score).label("avg_risk"),
        )
        .filter(RiskAssessment.timestamp >= since)
        .group_by(hour_col)
        .order_by(hour_col)
        .all()
    )
    values = {str(hour): round(float(avg or 0), 1) for hour, avg in rows}
    return [
        {
            "timestamp": (since + timedelta(hours=index)).strftime("%Y-%m-%d %H:00"),
            "avg_risk": values.get(
                (since + timedelta(hours=index)).strftime("%Y-%m-%d %H:00"),
                0,
            ),
        }
        for index in range(48)
    ]


@router.get("/state-summary")
def get_state_summary(db: Session = Depends(get_db)):
    # Latest risk assessment per station in a single batched query.
    risk_map = latest_risk_per_station(db)

    # Single query for all active stations
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()

    state_data = {}
    for s in stations:
        risk = risk_map.get(s.station_id)

        if s.state not in state_data:
            state_data[s.state] = {
                "state": s.state,
                "stations": 0,
                "avg_risk_score": 0,
                "risk_scores": [],
                "critical_count": 0,
            }
        state_data[s.state]["stations"] += 1
        if risk:
            state_data[s.state]["risk_scores"].append(risk.risk_score)
            if risk.risk_level == "critical":
                state_data[s.state]["critical_count"] += 1

    result = []
    for state, data in state_data.items():
        scores = data["risk_scores"]
        result.append({
            "state": data["state"],
            "stations": data["stations"],
            "avg_risk_score": round(sum(scores) / len(scores), 1) if scores else 0,
            "critical_count": data["critical_count"],
        })

    return sorted(result, key=lambda x: x["avg_risk_score"], reverse=True)
