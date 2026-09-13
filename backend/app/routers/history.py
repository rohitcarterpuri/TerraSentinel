from fastapi import APIRouter, Depends
import csv
import logging
import os
from app.auth import get_current_user

logger = logging.getLogger("northstar.history")

router = APIRouter(prefix="/api/history", tags=["history"], dependencies=[Depends(get_current_user)])

HISTORY_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "raw", "ner_historical_landslides.csv")

@router.get("/landslides")
def get_historical_landslides():
    """Returns historical landslide events from the raw dataset for map visualization."""
    events = []
    if not os.path.exists(HISTORY_FILE):
        return []
        
    with open(HISTORY_FILE, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # FIX QA-008: Wrap per-row parsing in try/except so a single
            # malformed row (missing column, non-numeric lat/lng, empty deaths
            # field that is not "0") never crashes the entire endpoint.
            try:
                events.append({
                    "date": row.get("date"),
                    "lat": float(row.get("lat") or 0),
                    "lng": float(row.get("lng") or 0),
                    "state": row.get("state"),
                    "district": row.get("district"),
                    "trigger": row.get("trigger"),
                    "size": row.get("size"),
                    "deaths": int(row.get("deaths") or 0),
                    "injuries": int(row.get("injuries") or 0),
                    "description": row.get("description")
                })
            except (ValueError, KeyError, TypeError) as exc:
                logger.warning("Skipping malformed CSV row: %s — %s", dict(row), exc)
                continue
    return events
