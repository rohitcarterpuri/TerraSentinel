"""
Shared SQLAlchemy query helpers.

Centralizes the "latest risk assessment per station" pattern so it is defined
once (instead of being duplicated inline) and executed as a single window-
function query rather than N per-station queries.
"""
from typing import Dict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import RiskAssessment


def latest_risk_per_station(db: Session) -> Dict[str, object]:
    """Return ``{station_id: row}`` with the most recent risk assessment each.

    Executes a single window-function query (ROW_NUMBER partitioned by station)
    instead of one query per station.
    """
    sq = db.query(
        RiskAssessment.station_id,
        RiskAssessment.risk_level,
        RiskAssessment.risk_score,
        RiskAssessment.landslide_probability,
        RiskAssessment.timestamp,
        func.row_number().over(
            partition_by=RiskAssessment.station_id,
            order_by=RiskAssessment.timestamp.desc(),
        ).label("rn"),
    ).subquery()
    rows = db.query(sq).filter(sq.c.rn == 1).all()
    return {r.station_id: r for r in rows}


def hour_bucket_expression(column, dialect_name: str):
    """Return a SQL expression that truncates a datetime column to the hour.

    Portable across SQLite (``strftime``) and PostgreSQL (``date_trunc`` +
    ``to_char``), so aggregation can happen in the database instead of Python.
    """
    if dialect_name == "sqlite":
        return func.strftime("%Y-%m-%d %H:00", column)
    # PostgreSQL / others that support date_trunc + to_char
    return func.to_char(func.date_trunc("hour", column), "YYYY-MM-DD HH24:00")
