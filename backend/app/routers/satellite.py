"""
Satellite Data API - Serves real satellite-derived data for NER stations.
Data sources: Open-Meteo (elevation, soil moisture, weather), NDVI estimates.
"""
import json
import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import SensorStation

# All satellite endpoints require an authenticated user.
router = APIRouter(prefix="/api/satellite", tags=["satellite"], dependencies=[Depends(get_current_user)])

# Configurable data path for Docker deployments
SATELLITE_DATA_FILE = os.getenv(
    "SATELLITE_DATA_PATH",
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "processed", "real_satellite_data.json")
)

_satellite_cache = None
_satellite_cache_mtime = None


def _load_satellite_data():
    global _satellite_cache, _satellite_cache_mtime
    try:
        mtime = os.path.getmtime(SATELLITE_DATA_FILE)
    except OSError:
        mtime = None
    if _satellite_cache is None or mtime != _satellite_cache_mtime:
        try:
            with open(SATELLITE_DATA_FILE, "r", encoding="utf-8") as f:
                _satellite_cache = json.load(f)
        except FileNotFoundError:
            _satellite_cache = []
        except (OSError, json.JSONDecodeError):
            _satellite_cache = _satellite_cache or []
        _satellite_cache_mtime = mtime
    return _satellite_cache


@router.get("/data")
def get_all_satellite_data():
    """Get real satellite data for all stations."""
    data = _load_satellite_data()
    return {
        "stations": data,
        "source": "Open-Meteo API + NDVI estimation",
        "total_stations": len(data),
    }


@router.get("/data/{station_id}")
def get_station_satellite_data(station_id: str):
    """Get real satellite data for a specific station."""
    data = _load_satellite_data()
    for station in data:
        if station.get("id") == station_id:
            return station
    raise HTTPException(status_code=404, detail="Station not found")


@router.get("/summary")
def get_satellite_summary():
    """Get aggregated satellite data summary across NER."""
    data = _load_satellite_data()
    if not data:
        return {"error": "No satellite data available"}

    last_updated = None
    for s in data:
        ts = s.get("last_updated")
        if ts and (last_updated is None or ts > last_updated):
            last_updated = ts

    # Fix #2: Use .get() with safe defaults to prevent KeyError crashes
    elevations = [s.get("real_elevation", 0) for s in data if s.get("real_elevation") is not None]
    sm_0_7 = [s.get("real_soil_moisture_0_7cm", 0) for s in data if s.get("real_soil_moisture_0_7cm") is not None]
    rain_24h = [s.get("real_rainfall_24h", 0) for s in data if s.get("real_rainfall_24h") is not None]
    rain_7d = [s.get("real_rainfall_7d", 0) for s in data if s.get("real_rainfall_7d") is not None]
    ndvi_vals = [s.get("estimated_ndvi", 0) for s in data if s.get("estimated_ndvi") is not None]
    temps = [s.get("real_temperature", 0) for s in data if s.get("real_temperature") is not None]
    humidity = [s.get("real_humidity", 0) for s in data if s.get("real_humidity") is not None]

    def safe_stats(vals):
        if not vals:
            return {"min": 0, "max": 0, "avg": 0}
        return {
            "min": round(min(vals), 3),
            "max": round(max(vals), 3),
            "avg": round(sum(vals) / len(vals), 3),
        }

    return {
        "total_stations": len(data),
        "elevation": {**safe_stats(elevations), "unit": "meters"},
        "soil_moisture_surface": {**safe_stats(sm_0_7), "unit": "m³/m³"},
        "rainfall_24h": {**safe_stats(rain_24h), "total": round(sum(rain_24h), 1), "unit": "mm"},
        "rainfall_7d": {**safe_stats(rain_7d), "total": round(sum(rain_7d), 1), "unit": "mm"},
        "ndvi": {**safe_stats(ndvi_vals), "description": "Normalized Difference Vegetation Index (0-1)"},
        "temperature": {**safe_stats(temps), "unit": "°C"},
        "humidity": {**safe_stats(humidity), "unit": "%"},
        "data_source": "Open-Meteo API (real-time satellite-derived)",
        "last_updated": last_updated or "Unknown",
    }


@router.get("/risk-zones")
def get_satellite_risk_zones(db: Session = Depends(get_db)):
    """Calculate risk zones based on real satellite data.

    Fix #5: Incorporates slope_angle from DB stations into the risk formula —
    slope is the single most important landslide predictor and was missing.
    """
    data = _load_satellite_data()

    # Build a slope lookup from the DB in one query (no N+1)
    stations_db = db.query(SensorStation.station_id, SensorStation.slope_angle).all()
    slope_map = {s.station_id: s.slope_angle for s in stations_db}

    risk_zones = []
    for station in data:
        station_id = station.get("id", "")
        slope_angle = slope_map.get(station_id, 20)  # Default 20° if not found

        # Risk scoring based on real satellite metrics
        elevation_risk = min(1.0, station.get("real_elevation", 0) / 3000)
        sm_risk = min(1.0, station.get("real_soil_moisture_0_7cm", 0) / 0.6)
        rain_risk = min(1.0, station.get("real_rainfall_24h", 0) / 50)
        ndvi_risk = max(0, 1 - station.get("estimated_ndvi", 0.5))
        # Fix #5: slope is the most critical landslide factor — now included
        slope_risk = min(1.0, slope_angle / 60)

        composite_risk = (
            elevation_risk * 0.20 +
            sm_risk        * 0.25 +
            rain_risk      * 0.20 +
            ndvi_risk      * 0.15 +
            slope_risk     * 0.20   # was missing entirely before
        ) * 100

        risk_level = "low"
        if composite_risk >= 70:
            risk_level = "critical"
        elif composite_risk >= 50:
            risk_level = "high"
        elif composite_risk >= 30:
            risk_level = "moderate"

        risk_zones.append({
            "station_id": station_id,
            "name": station.get("name", ""),
            "state": station.get("state", ""),
            "lat": station.get("lat"),
            "lng": station.get("lng"),
            "satellite_risk_score": round(composite_risk, 1),
            "risk_level": risk_level,
            "factors": {
                "elevation_risk": round(elevation_risk * 100, 1),
                "soil_moisture_risk": round(sm_risk * 100, 1),
                "rainfall_risk": round(rain_risk * 100, 1),
                "vegetation_risk": round(ndvi_risk * 100, 1),
                "slope_risk": round(slope_risk * 100, 1),
            },
            "real_data": {
                "elevation": station.get("real_elevation"),
                "soil_moisture": station.get("real_soil_moisture_0_7cm"),
                "rainfall_24h": station.get("real_rainfall_24h"),
                "ndvi": station.get("estimated_ndvi"),
                "slope_angle": slope_angle,
            },
        })

    return sorted(risk_zones, key=lambda x: x["satellite_risk_score"], reverse=True)