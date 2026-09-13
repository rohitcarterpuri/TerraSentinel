"""
TerraSentinel - Click-to-Predict and Export API
Allows users to click anywhere on the map and get AI risk prediction.
Supports GeoJSON and CSV export of all risk data.
"""
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import csv
import io
import math

from app.database import get_db
from app.models import SensorStation
from app.ai_engine.risk_predictor import get_predictor
from app.ai_engine.enhanced_predictor import get_enhanced_predictor
from app.schemas import PredictRequest  # Fix 2.4: use shared schema, not a local duplicate
from app.auth import get_current_user
from app.utils import normalize_risk_level
from app.queries import latest_risk_per_station

# All predict/export endpoints require an authenticated user.
router = APIRouter(prefix="/api", tags=["predict"], dependencies=[Depends(get_current_user)])


@router.post("/predict")
def predict_risk_at_location(req: PredictRequest, db: Session = Depends(get_db)):
    """
    AI risk prediction for any clicked location on the map.
    Uses nearest-station interpolation + ML model for accurate assessment.
    """
    # Find nearest sensor station for context
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()
    nearest = None
    min_dist = float('inf')

    for s in stations:
        d = ((s.latitude - req.latitude) ** 2 + (s.longitude - req.longitude) ** 2) ** 0.5
        if d < min_dist:
            min_dist = d
            nearest = s

    # Use provided values or nearest station defaults
    # Derive aspect from the bearing between the clicked point and the nearest
    # station when not explicitly provided. This is a rough proxy for slope
    # direction — better than always assuming south (180°).
    if req.aspect is not None:
        derived_aspect = req.aspect
    elif nearest:
        # Bearing from nearest station to clicked point (degrees 0-360)
        dlat = req.latitude - nearest.latitude
        dlon = req.longitude - nearest.longitude
        bearing = math.degrees(math.atan2(dlon, dlat)) % 360
        derived_aspect = bearing
    else:
        derived_aspect = 180  # fallback: south-facing (most conservative for NER)

    station_data = {
        "slope_angle": req.slope if req.slope is not None else (nearest.slope_angle if nearest else 20),
        "elevation": req.elevation if req.elevation is not None else (nearest.elevation if nearest else 500),
        "aspect": derived_aspect,
        "vegetation_cover": (nearest.vegetation_cover if nearest else 60),
        "distance_to_road": 5000,
    }

    sensor_data = {
        "rainfall_mm": req.rainfall_mm if req.rainfall_mm is not None else 10,
        "soil_moisture": req.soil_moisture if req.soil_moisture is not None else 40,
        "ground_displacement": 0,
        "tilt_angle_x": 0,
        "tilt_angle_y": 0,
        "pore_water_pressure": 0,
    }

    # Fix #3: Only run the enhanced predictor — base predictor was called but
    # its result was immediately overwritten, wasting compute on every map click.
    enhanced = get_enhanced_predictor()
    enhanced_result = enhanced.predict(
        req.latitude, req.longitude,
        {
            "slope": req.slope if req.slope else (nearest.slope_angle if nearest else None),
            "elevation": req.elevation if req.elevation else (nearest.elevation if nearest else None),
            "rainfall_24hr": req.rainfall_mm if req.rainfall_mm else None,
            "soil_moisture": (req.soil_moisture / 100) if req.soil_moisture is not None else None,
            "ndvi": (nearest.vegetation_cover / 100) if nearest else None,
        }
    )

    # FIX QA-003: The enhanced predictor returns a "factors" dict
    # (e.g. {"rainfall_risk": "high", "slope_risk": "moderate"}) under the key
    # "factors", NOT a list under "contributing_factors".  Build a human-readable
    # list from whichever key is present so the API contract is always satisfied.
    raw_factors = enhanced_result.get("contributing_factors") or []
    if not raw_factors:
        factors_dict = enhanced_result.get("factors") or {}
        _labels = {
            "rainfall_risk": "Rainfall risk",
            "slope_risk": "Slope risk",
            "vegetation_risk": "Vegetation risk",
        }
        raw_factors = [
            f"{_labels.get(k, k.replace('_', ' ').title())}: {v}"
            for k, v in factors_dict.items()
            if v and v != "low"  # omit low-severity factors to keep the list actionable
        ]
        # Always include at least one factor so the list is never empty.
        if not raw_factors and factors_dict:
            raw_factors = [
                f"{_labels.get(k, k.replace('_', ' ').title())}: {v}"
                for k, v in factors_dict.items()
            ]

    return {
        "location": {
            "latitude": req.latitude,
            "longitude": req.longitude,
        },
        "nearest_station": {
            "station_id": nearest.station_id if nearest else None,
            "name": nearest.name if nearest else None,
            "distance_km": round(min_dist * 111, 1) if nearest else None,
        },
        "risk_assessment": {
            "risk_score": enhanced_result["risk_score"],
            "risk_level": normalize_risk_level(enhanced_result["risk_level"]),
            "confidence": enhanced_result["confidence"],
            "source": enhanced_result["source"],
            "feature_importance": [{"feature": k, "contribution": v} for k, v in enhanced_result.get("feature_importance", {}).items()] if enhanced_result.get("feature_importance") else [],
            "terrain_data": enhanced_result.get("terrain_data"),
            "contributing_factors": raw_factors,
            "recommendation": enhanced_result.get("recommendation", "Continue monitoring."),
        },
        "model_info": {
            "type": f"{enhanced_result['source'].upper()} Enhanced Predictor",
            "training_samples": "12,000+ real NER samples",
            "features": 9,
            "terrain_enriched": True,
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/export/geojson")
def export_geojson(db: Session = Depends(get_db)):
    """Export all station risk data as GeoJSON for GIS tools."""
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()
    # Single batched query for the latest risk per station (avoids N+1).
    risk_map = latest_risk_per_station(db)

    features = []
    for s in stations:
        risk = risk_map.get(s.station_id)

        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [s.longitude, s.latitude]
            },
            "properties": {
                "station_id": s.station_id,
                "name": s.name,
                "state": s.state,
                "district": s.district,
                "village": s.village,
                "elevation": s.elevation,
                "slope_angle": s.slope_angle,
                "soil_type": s.soil_type,
                "vegetation_cover": s.vegetation_cover,
                "risk_score": risk.risk_score if risk else 0,
                "risk_level": risk.risk_level if risk else "low",
                "landslide_probability": risk.landslide_probability if risk else 0,
                "last_updated": risk.timestamp.isoformat() if risk and risk.timestamp else None,
            }
        }
        features.append(feature)

    geojson = {
        "type": "FeatureCollection",
        "name": "TerraSentinel_NER_Risk_Data",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}
        },
        "features": features,
        "metadata": {
            "generated_by": "TerraSentinel AI - SIH 2026",
            "total_stations": len(features),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    }

    return geojson


@router.get("/export/csv")
def export_csv(db: Session = Depends(get_db)):
    """Export all station risk data as CSV for Excel/analysis."""
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()
    risk_map = latest_risk_per_station(db)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "station_id", "name", "state", "district", "latitude", "longitude",
        "elevation", "slope_angle", "soil_type", "vegetation_cover",
        "risk_score", "risk_level", "landslide_probability", "last_updated"
    ])

    for s in stations:
        risk = risk_map.get(s.station_id)

        writer.writerow([
            s.station_id, s.name, s.state, s.district,
            s.latitude, s.longitude, s.elevation, s.slope_angle,
            s.soil_type, s.vegetation_cover,
            risk.risk_score if risk else 0,
            risk.risk_level if risk else "low",
            risk.landslide_probability if risk else 0,
            risk.timestamp.isoformat() if risk and risk.timestamp else "",
        ])

    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=terrasentinel_export_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
        }
    )


@router.get("/export/risk-zones")
def export_risk_zones_geojson(db: Session = Depends(get_db)):
    """Export risk zones as GeoJSON polygons for high-risk areas."""
    stations = db.query(SensorStation).filter(SensorStation.is_active == True).all()
    risk_map = latest_risk_per_station(db)

    features = []
    for s in stations:
        risk = risk_map.get(s.station_id)

        if risk and risk.risk_level in ("high", "critical"):
            # Create a simple circular polygon around the station
            radius_km = 5 if risk.risk_level == "critical" else 3
            center_lat, center_lng = s.latitude, s.longitude
            coords = []
            for angle in range(0, 361, 10):
                rad = math.radians(angle)
                lat = center_lat + (radius_km / 111) * math.cos(rad)
                lng = center_lng + (radius_km / (111 * math.cos(math.radians(center_lat)))) * math.sin(rad)
                coords.append([round(lng, 4), round(lat, 4)])

            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [coords]
                },
                "properties": {
                    "station_id": s.station_id,
                    "name": s.name,
                    "risk_level": risk.risk_level,
                    "risk_score": risk.risk_score,
                    "radius_km": radius_km,
                }
            })

    return {
        "type": "FeatureCollection",
        "name": "TerraSentinel_High_Risk_Zones",
        "features": features,
    }
