"""
Enhanced Prediction API — Risk Grid, Batch Predict, District Risk, Model Training
Merged from winning reference repo (ArindamTripathi619/landslide-risk-monitoring)
"""
import os
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional

from app.ai_engine.enhanced_predictor import get_enhanced_predictor
from app.auth import get_current_user, require_role

# All ML endpoints require authentication; model training is admin-only.
router = APIRouter(prefix="/api/ml", tags=["ML Enhanced"], dependencies=[Depends(get_current_user)])


class LocationPoint(BaseModel):
    """A single location with optional feature overrides."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    slope: Optional[float] = Field(None, ge=0, le=90)
    elevation: Optional[float] = Field(None, ge=-500, le=9000)
    rainfall_24hr: Optional[float] = Field(None, ge=0, le=2000)
    soil_moisture: Optional[float] = Field(None, ge=0, le=1)
    ndvi: Optional[float] = Field(None, ge=-1, le=1)


class MLBatchRequest(BaseModel):
    """Batch prediction for multiple locations."""
    locations: List[LocationPoint] = Field(..., min_length=1, max_length=1000)


class MLPredictRequest(LocationPoint):
    """Single-location prediction request (validated)."""


@router.get("/health")
def ml_health():
    """ML service health check."""
    predictor = get_enhanced_predictor()
    return {
        "status": "ok",
        "model_loaded": predictor.model_loaded,
        "model_type": "xgboost" if predictor.model_loaded else "rule_based",
        "terrain_lookup": True,
        "version": "2.0-merged",
    }


@router.get("/risk/grid")
def get_risk_grid(
    lat_min: float = Query(21.0, ge=-90, le=90),
    lat_max: float = Query(30.0, ge=-90, le=90),
    lon_min: float = Query(88.0, ge=-180, le=180),
    lon_max: float = Query(98.0, ge=-180, le=180),
    resolution: int = Query(10, ge=5, le=30),
):
    """Generate a risk grid across the NER region using real terrain data."""
    predictor = get_enhanced_predictor()
    grid = predictor.generate_risk_grid(lat_min, lat_max, lon_min, lon_max, resolution)
    return grid


@router.get("/risk/district/{district}")
def get_district_risk(district: str):
    """Get aggregated risk assessment for a NER district."""
    predictor = get_enhanced_predictor()
    result = predictor.get_district_risk(district)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.post("/predict")
def ml_predict(request: MLPredictRequest):
    """Predict landslide risk for a single location with terrain enrichment."""
    features = {
        k: v
        for k, v in request.model_dump().items()
        if k not in ("latitude", "longitude") and v is not None
    }
    predictor = get_enhanced_predictor()
    return predictor.predict(request.latitude, request.longitude, features)


@router.post("/predict/batch")
def ml_predict_batch(request: MLBatchRequest):
    """Predict risk for multiple locations (batched terrain lookup)."""
    predictor = get_enhanced_predictor()
    predictions = []
    for loc in request.locations:
        features = {
            k: v
            for k, v in loc.model_dump().items()
            if k not in ("latitude", "longitude") and v is not None
        }
        predictions.append(predictor.predict(loc.latitude, loc.longitude, features))
    return {"predictions": predictions, "count": len(predictions)}


@router.post("/train", dependencies=[Depends(require_role("admin"))])
def train_model(csv_path: Optional[str] = None):
    """Train or retrain the XGBoost prediction model (admin only).

    Security: arbitrary CSV paths are rejected to prevent reading sensitive
    files on the server filesystem. The supplied path (if any) is clamped to
    the project's datasets/processed/ directory.
    """
    if csv_path:
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..")
        )
        allowed_dir = os.path.abspath(
            os.path.join(project_root, "datasets", "processed")
        )
        resolved = os.path.abspath(csv_path)
        # Reject any path outside the allowed training-data directory.
        if not resolved.startswith(allowed_dir + os.sep) and resolved != allowed_dir:
            raise HTTPException(
                status_code=400,
                detail="csv_path must point to a file inside datasets/processed/",
            )
    predictor = get_enhanced_predictor()
    result = predictor.train(csv_path)
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return {"message": "Model trained successfully", "details": result}
