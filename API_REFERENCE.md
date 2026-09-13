# API Reference

Complete reference for all GeoShield API endpoints. Base URL: `http://localhost:8000`

---

## Table of Contents

1. [Authentication](#1-authentication)
2. [Sensors](#2-sensors)
3. [Dashboard](#3-dashboard)
4. [Alerts](#4-alerts)
5. [Alerts Timeline](#5-alerts-timeline)
6. [Reports](#6-reports)
7. [Weather](#7-weather)
8. [Simulator](#8-simulator)
9. [Satellite](#9-satellite)
10. [Predict](#10-predict)
11. [Flood](#11-flood)
12. [ML Enhanced](#12-ml-enhanced)
13. [WebSocket](#13-websocket)

---

## Authentication

All endpoints except `/login` and `/` (health check) require a JWT Bearer token in the `Authorization` header:

```
Authorization: Bearer <your-jwt-token>
```

### Role Requirements

| Role | Can Access |
|------|-----------|
| `admin` | All endpoints |
| `district_admin` | Read + acknowledge/resolve alerts + verify/dismiss reports |
| `field_officer` | Read + acknowledge alerts + create reports |
| `citizen` | Read-only |

---

## 1. Authentication

### POST /login

Authenticate a user and receive a JWT token.

**Request Body:**
```json
{
  "email": "admin@geoshield.gov.in",
  "password": "admin123"
}
```

**Response (200):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "role": "admin",
  "email": "admin@geoshield.gov.in"
}
```

**Response (401):**
```json
{
  "detail": "Invalid credentials"
}
```

**Rate Limit:** 10 requests per minute per IP.

---

### GET /

Health check endpoint.

**Auth:** None

**Response (200):**
```json
{
  "status": "ok",
  "version": "1.0.0"
}
```

---

## 2. Sensors

**Prefix:** `/api/sensors`
**Tag:** `sensors`

### GET /api/sensors/stations

List all sensor stations with their latest readings.

**Query Parameters:**

| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `state` | string | No | None | Filter by state |
| `district` | string | No | None | Filter by district |
| `status` | string | No | None | Filter by status (active, inactive, maintenance) |
| `station_type` | string | No | None | Filter by type (rain_gauge, soil_sensor, weather_station) |

**Response (200):**
```json
[
  {
    "id": 1,
    "name": "Cherrapunji-01",
    "state": "Meghalaya",
    "district": "East Khasi Hills",
    "latitude": 25.5788,
    "longitude": 91.8933,
    "elevation": 1484,
    "station_type": "weather_station",
    "status": "active",
    "latest_reading": {
      "timestamp": "2026-09-12T10:30:00Z",
      "rainfall_mm": 45.2,
      "soil_moisture": 72.3,
      "temperature": 18.5,
      "humidity": 95
    },
    "latest_risk": {
      "risk_level": "HIGH",
      "risk_score": 68.7
    }
  }
]
```

---

### GET /api/sensors/stations/{id}

Get detailed information for a single station.

**Path Parameters:**

| Param | Type | Description |
|-------|------|-------------|
| `id` | int | Station ID |

**Response (200):**
```json
{
  "id": 1,
  "name": "Cherrapunji-01",
  "state": "Meghalaya",
  "district": "East Khasi Hills",
  "latitude": 25.5788,
  "longitude": 91.8933,
  "elevation": 1484,
  "station_type": "weather_station",
  "status": "active",
  "installed_date": "2026-01-15T00:00:00Z",
  "recent_readings": [...],
  "latest_risk": {...}
}
```

**Response (404):** `{"detail": "Station not found"}`

---

### GET /api/sensors/stations/{id}/readings

Get historical sensor readings for a station.

**Query Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `days` | int | 7 | Number of days of history |
| `limit` | int | 500 | Max records to return |

**Response (200):**
```json
[
  {
    "id": 1,
    "station_id": 1,
    "timestamp": "2026-09-12T10:30:00Z",
    "rainfall_mm": 45.2,
    "soil_moisture": 72.3,
    "temperature": 18.5,
    "humidity": 95,
    "wind_speed": 12.5
  }
]
```

---

### GET /api/sensors/latest

Get the latest reading for every station in a single response.

**Response (200):**
```json
[
  {
    "station_id": 1,
    "station_name": "Cherrapunji-01",
    "timestamp": "2026-09-12T10:30:00Z",
    "rainfall_mm": 45.2,
    "soil_moisture": 72.3
  }
]
```

---

### POST /api/sensors/stations

Create a new sensor station. **Requires: admin**

**Request Body:**
```json
{
  "name": "Tawang-02",
  "state": "Arunachal Pradesh",
  "district": "Tawang",
  "latitude": 27.5860,
  "longitude": 91.8594,
  "elevation": 3048,
  "station_type": "weather_station",
  "status": "active"
}
```

**Response (201):** Full station object.

---

### POST /api/sensors/stations/{id}/readings

Add a new sensor reading. **Requires: admin**

**Request Body:**
```json
{
  "rainfall_mm": 55.0,
  "soil_moisture": 78.5,
  "temperature": 16.2,
  "humidity": 92,
  "wind_speed": 15.0
}
```

**Response (201):** Full reading object.

---

### PUT /api/sensors/stations/{id}

Update station metadata. **Requires: admin**

**Request Body:** (all fields optional)
```json
{
  "name": "Cherrapunji-01-Updated",
  "status": "maintenance"
}
```

---

### DELETE /api/sensors/stations/{id}

Delete a station. **Requires: admin**

**Response (200):** `{"success": true, "message": "Station deleted"}`

---

## 3. Dashboard

**Prefix:** `/api/dashboard`
**Tag:** `dashboard`

### GET /api/dashboard/stats

Get aggregated overview statistics.

**Response (200):**
```json
{
  "total_stations": 15,
  "active_stations": 13,
  "active_alerts": 7,
  "avg_risk_score": 52.3,
  "at_risk_population": 125000,
  "high_risk_stations": 5,
  "severe_risk_stations": 2
}
```

---

### GET /api/dashboard/heatmap

Get risk data as GeoJSON for map overlay.

**Response (200):**
```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Point",
        "coordinates": [91.8933, 25.5788]
      },
      "properties": {
        "station_id": 1,
        "name": "Cherrapunji-01",
        "risk_level": "HIGH",
        "risk_score": 68.7
      }
    }
  ]
}
```

---

### GET /api/dashboard/rainfall-trend

Get 7-day rainfall trend (daily aggregate across all stations).

**Response (200):**
```json
[
  { "date": "2026-09-06", "rainfall": 32.5 },
  { "date": "2026-09-07", "rainfall": 45.1 },
  { "date": "2026-09-08", "rainfall": 67.8 },
  { "date": "2026-09-09", "rainfall": 89.2 },
  { "date": "2026-09-10", "rainfall": 55.3 },
  { "date": "2026-09-11", "rainfall": 42.0 },
  { "date": "2026-09-12", "rainfall": 38.6 }
]
```

---

### GET /api/dashboard/risk-trend

Get 7-day risk score trend.

**Response (200):**
```json
[
  { "date": "2026-09-06", "avg_risk": 45.2 },
  { "date": "2026-09-07", "avg_risk": 52.8 }
]
```

---

### GET /api/dashboard/state-summary

Get risk distribution per state.

**Response (200):**
```json
[
  {
    "state": "Meghalaya",
    "station_count": 5,
    "avg_risk": 68.5,
    "at_risk_population": 45000,
    "high_risk_count": 3
  }
]
```

---

## 4. Alerts

**Prefix:** `/api/alerts`
**Tag:** `alerts`

### GET /api/alerts/

List alerts with optional filters.

**Query Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `status` | string | None | ACTIVE, ACKNOWLEDGED, RESOLVED |
| `severity` | string | None | LOW, MODERATE, HIGH, SEVERE |
| `station_id` | int | None | Filter by station |
| `limit` | int | 50 | Max results |
| `offset` | int | 0 | Pagination offset |

**Response (200):**
```json
[
  {
    "id": 42,
    "station_id": 1,
    "timestamp": "2026-09-12T10:30:00Z",
    "severity": "HIGH",
    "title": "High landslide risk detected",
    "message": "Station Cherrapunji-01 reports critical rainfall of 120mm...",
    "status": "ACTIVE",
    "acknowledged_by": null,
    "affected_population": 12000
  }
]
```

---

### GET /api/alerts/{id}

Get a single alert by ID.

---

### POST /api/alerts/

Create a new alert. **Requires: field_officer+**

**Request Body:**
```json
{
  "station_id": 1,
  "severity": "HIGH",
  "title": "High landslide risk detected",
  "message": "Critical rainfall threshold exceeded",
  "affected_population": 12000
}
```

---

### POST /api/alerts/{id}/acknowledge

Acknowledge an alert. **Requires: field_officer+**

**Response (200):**
```json
{
  "id": 42,
  "status": "ACKNOWLEDGED",
  "acknowledged_by": "field@geoshield.gov.in"
}
```

---

### POST /api/alerts/{id}/resolve

Resolve an alert. **Requires: district_admin+**

**Response (200):**
```json
{
  "id": 42,
  "status": "RESOLVED"
}
```

---

### GET /api/alerts/stats

Get alert statistics summary.

**Response (200):**
```json
{
  "total": 150,
  "active": 7,
  "acknowledged": 12,
  "resolved": 131,
  "by_severity": {
    "LOW": 30,
    "MODERATE": 50,
    "HIGH": 45,
    "SEVERE": 25
  }
}
```

---

## 5. Alerts Timeline

**Prefix:** `/api/alerts`
**Tag:** `alerts-timeline`

### GET /api/alerts/timeline

Get alerts as a chronological timeline grouped by hour.

**Query Parameters:**

| Param | Type | Default | Range | Description |
|-------|------|---------|-------|-------------|
| `hours` | int | 72 | 1–720 | Hours of history |
| `risk_level` | string | None | — | Filter by risk level |

**Response (200):**
```json
[
  {
    "hour": "2026-09-12T10:00:00Z",
    "alert_count": 3,
    "alerts": [...],
    "max_severity": "HIGH"
  }
]
```

---

### GET /api/alerts/history

Get alert history with pagination.

**Query Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | int | 1 | Page number |
| `limit` | int | 50 | Items per page |

---

### GET /api/alerts/trends

Get alert trends over time (daily counts by severity).

**Response (200):**
```json
[
  { "date": "2026-09-06", "total": 5, "severe": 1, "high": 2, "moderate": 2, "low": 0 }
]
```

---

## 6. Reports

**Prefix:** `/api/reports`
**Tag:** `reports`

### GET /api/reports/

List citizen reports.

**Query Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `status` | string | None | pending, verified, dismissed |
| `report_type` | string | None | LANDSLIDE, FLOOD, ROAD_BLOCK, OTHER |

---

### POST /api/reports/

Submit a new citizen report. **Auth required.**

**Request Body (multipart/form-data or JSON):**
```json
{
  "reporter_name": "John Doe",
  "reporter_contact": "john@example.com",
  "report_type": "LANDSLIDE",
  "latitude": 25.5788,
  "longitude": 91.8933,
  "description": "Small landslide observed on NH-44 near Cherrapunji"
}
```

**With photo upload:**
```bash
curl -X POST http://localhost:8000/api/reports/ \
  -H "Authorization: Bearer <token>" \
  -F "reporter_name=John Doe" \
  -F "report_type=LANDSLIDE" \
  -F "latitude=25.5788" \
  -F "longitude=91.8933" \
  -F "description=Small landslide on NH-44" \
  -F "photo=@landslide.jpg"
```

---

### POST /api/reports/{id}/verify

Verify a citizen report. **Requires: district_admin+**

---

### POST /api/reports/{id}/dismiss

Dismiss a citizen report. **Requires: district_admin+**

---

### GET /api/reports/roads

List road statuses.

---

### POST /api/reports/roads

Create or update a road status. **Requires: admin**

---

### GET /api/reports/villages

List villages with risk levels.

---

### POST /api/reports/villages

Create or update a village. **Requires: admin**

---

## 7. Weather

**Prefix:** `/api/weather`
**Tag:** `weather`

### GET /api/weather/current

Get current weather for a station or coordinates.

**Query Parameters (one of):**

| Param | Type | Description |
|-------|------|-------------|
| `station_id` | int | Station ID (uses station coordinates) |
| `lat`, `lon` | float | Direct coordinates |

**Response (200):**
```json
{
  "temperature": 18.5,
  "rainfall": 12.3,
  "humidity": 95,
  "wind_speed": 15.0,
  "timestamp": "2026-09-12T10:30:00Z"
}
```

---

### GET /api/weather/forecast

Get 7-day weather forecast.

**Query Parameters:** Same as `/current`.

**Response (200):**
```json
{
  "forecast": [
    { "date": "2026-09-12", "temp_max": 22, "temp_min": 15, "rainfall": 35 },
    { "date": "2026-09-13", "temp_max": 20, "temp_min": 14, "rainfall": 55 }
  ]
}
```

---

## 8. Simulator

**Prefix:** `/api/simulator`
**Tag:** `simulator`

### POST /api/simulator/simulate

Run a landslide simulation. **Requires: admin**

**Request Body:**
```json
{
  "station_id": 1,
  "intensity": "critical"
}
```

**Intensity values:** `minor`, `moderate`, `major`, `critical`

**Response (200):**
```json
{
  "simulation_id": "sim-2026-09-12-001",
  "station_id": 1,
  "intensity": "critical",
  "risk_score": 95.4,
  "risk_level": "SEVERE",
  "alert": {
    "id": 42,
    "severity": "SEVERE",
    "title": "Severe landslide risk",
    "message": "Simulation indicates critical risk...",
    "affected_population": 12000
  },
  "contributing_factors": ["extreme rainfall", "steep slope", "saturated soil"]
}
```

---

### POST /api/simulator/batch-simulate

Run simulations across multiple stations. **Requires: admin**

**Request Body:**
```json
{
  "intensity": "major",
  "station_ids": [1, 2, 3, 4, 5]
}
```

---

### POST /api/simulator/reset

Clear all simulated data. **Requires: admin**

**Response (200):**
```json
{
  "success": true,
  "deleted_readings": 150,
  "deleted_assessments": 30,
  "deleted_alerts": 5
}
```

---

## 9. Satellite

**Prefix:** `/api/satellite`
**Tag:** `satellite`

### GET /api/satellite/data

Get satellite-derived terrain data for a location.

**Query Parameters:**

| Param | Type | Description |
|-------|------|-------------|
| `lat` | float | Latitude |
| `lon` | float | Longitude |

**Response (200):**
```json
{
  "latitude": 27.5860,
  "longitude": 91.8594,
  "elevation": 3048,
  "soil_moisture": 45.2,
  "ndvi": 0.32,
  "land_cover": "snow_and_ice",
  "source": "Open-Meteo",
  "cached": true
}
```

---

### GET /api/satellite/summary

Get aggregated satellite summary for the NER region.

**Response (200):**
```json
{
  "avg_elevation": 1245,
  "avg_soil_moisture": 58.3,
  "avg_ndvi": 0.45,
  "locations_count": 250,
  "highest_point": { "name": "Tawang", "elevation": 3048 },
  "lowest_point": { "name": "Agartala", "elevation": 12 }
}
```

---

### GET /api/satellite/risk-zones

Get satellite-derived risk zones with composite scoring.

**Response (200):** GeoJSON FeatureCollection.

---

## 10. Predict

**Prefix:** `/api`
**Tag:** `predict`

### POST /api/predict

AI risk prediction for any clicked location.

**Request Body:**
```json
{
  "lat": 25.5788,
  "lon": 91.8933,
  "rainfall": 120,
  "soil_moisture": 65,
  "slope": 35,
  "elevation": 1500
}
```

**Note:** `rainfall`, `soil_moisture`, `slope`, and `elevation` are optional. If omitted, the system auto-enriches from terrain lookup.

**Response (200):**
```json
{
  "risk_level": "HIGH",
  "risk_score": 78.3,
  "confidence": 0.82,
  "latitude": 25.5788,
  "longitude": 91.8933,
  "contributing_factors": [
    "steep slope (35°)",
    "high rainfall (120mm)",
    "elevated terrain (1500m)",
    "high soil moisture (65%)"
  ],
  "model": "VotingClassifier(RF+GB)"
}
```

---

### GET /api/predict/risk-zones/export

Export all risk zones as GeoJSON.

**Response (200):** `Content-Type: application/geo+json`
```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": { "type": "Point", "coordinates": [91.89, 25.57] },
      "properties": { "risk_level": "HIGH", "risk_score": 78.3 }
    }
  ]
}
```

---

### GET /api/predict/export/csv

Export risk data as CSV.

**Response (200):** `Content-Type: text/csv`
```csv
station_id,name,latitude,longitude,risk_level,risk_score,rainfall,soil_moisture,slope,elevation
1,Cherrapunji-01,25.5788,91.8933,HIGH,78.3,120,65,35,1500
2,Tawang-01,27.586,91.8594,SEVERE,92.1,150,78,45,3048
```

---

## 11. Flood

**Prefix:** `/api/flood`
**Tag:** `flood`

### GET /api/flood/data

Get district-level flood risk data for 19 NER districts.

**Response (200):**
```json
[
  {
    "district": "East Khasi Hills",
    "state": "Meghalaya",
    "flood_risk": 85,
    "historical_events": 42,
    "rivers": ["Umiam", "Wah Umkhrah"],
    "population_at_risk": 125000
  }
]
```

---

### GET /api/flood/summary

Get aggregated NER flood metrics.

**Response (200):**
```json
{
  "total_districts": 19,
  "high_risk_districts": 8,
  "total_events": 320,
  "total_population_at_risk": 2400000,
  "avg_flood_risk": 62.5
}
```

---

### GET /api/flood/correlation

Get flood × landslide compound risk scatter data.

**Response (200):**
```json
[
  {
    "district": "East Khasi Hills",
    "flood_risk": 85,
    "landslide_risk": 72,
    "compound_risk": 77.2,
    "correlation": "positive"
  }
]
```

**Compound Risk Formula:** `compound_risk = 0.4 * flood_risk + 0.6 * landslide_risk`

---

## 12. ML Enhanced

**Prefix:** `/api/ml`
**Tag:** `ml-enhanced`

### GET /api/ml/health

Check ML model health and status.

**Response (200):**
```json
{
  "status": "healthy",
  "model_trained": true,
  "model_type": "XGBoost",
  "training_accuracy": 0.87,
  "training_samples": 12000,
  "features": 9,
  "cached": true
}
```

---

### GET /api/ml/risk-grid

Generate a grid of risk predictions for map overlay.

**Query Parameters:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `bounds` | string | NER default | `lat_min,lat_max,lon_min,lon_max` |
| `resolution` | int | 50 | Grid size (n × n) |

**Response (200):** GeoJSON FeatureCollection with `resolution²` points.

---

### GET /api/ml/district-risk

Get risk summary per district.

**Response (200):**
```json
[
  {
    "district": "East Khasi Hills",
    "state": "Meghalaya",
    "avg_risk": 72.5,
    "max_risk": 95.4,
    "prediction_count": 25,
    "high_risk_points": 12
  }
]
```

---

### POST /api/ml/predict

Enhanced single-location predict with XGBoost and terrain enrichment.

**Request Body:**
```json
{
  "lat": 25.5788,
  "lon": 91.8933,
  "rainfall": 120
}
```

**Response (200):**
```json
{
  "risk_level": "HIGH",
  "risk_score": 81.2,
  "confidence": 0.89,
  "terrain_features": {
    "slope": 35,
    "elevation": 1484,
    "ndvi": 0.38,
    "soil_moisture": 68,
    "land_cover": "forest"
  },
  "model": "XGBoost"
}
```

---

### POST /api/ml/predict/batch

Enhanced batch predict. **Requires: admin**

**Request Body:**
```json
{
  "locations": [
    { "lat": 25.57, "lon": 91.89 },
    { "lat": 27.58, "lon": 91.85 },
    { "lat": 23.72, "lon": 91.80 }
  ]
}
```

---

### POST /api/ml/train

Trigger model retraining. **Requires: admin**

**Response (200):**
```json
{
  "success": true,
  "model_type": "XGBoost",
  "training_samples": 12000,
  "accuracy": 0.87,
  "duration_seconds": 12.5
}
```

---

## 13. WebSocket

### WS /ws/alerts

WebSocket endpoint for real-time alert push.

**Connection:**
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/alerts');
```

**Server → Client Message:**
```json
{
  "type": "alert",
  "id": 42,
  "severity": "HIGH",
  "title": "High landslide risk detected",
  "message": "Station Cherrapunji-01 reports critical rainfall...",
  "timestamp": "2026-09-12T10:30:00Z",
  "station_id": 5,
  "affected_population": 12000
}
```

**Connection lifecycle:**
- Client connects to `ws://host:8000/ws/alerts`
- Server adds connection to `ConnectionManager.active_connections`
- On new alert creation, server broadcasts to all connections
- On disconnect, server removes from active set

---

## Error Responses

All endpoints return standard HTTP error codes:

| Code | Description |
|------|-------------|
| 400 | Bad Request — invalid input (Pydantic validation failed) |
| 401 | Unauthorized — missing or invalid JWT token |
| 403 | Forbidden — insufficient role |
| 404 | Not Found — resource doesn't exist |
| 429 | Too Many Requests — rate limit exceeded |
| 500 | Internal Server Error — unexpected server error |

**Error response format:**
```json
{
  "detail": "Human-readable error message"
}
```

**Validation error (422):**
```json
{
  "detail": [
    {
      "loc": ["body", "rainfall"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

---

## Rate Limiting

| Scope | Limit | Window | Header |
|-------|-------|--------|--------|
| General API | 100 requests | per minute | `X-RateLimit-Limit` |
| Auth (`/login`) | 10 requests | per minute | `X-RateLimit-Limit` |

When rate limit is exceeded, the server returns HTTP 429:
```json
{
  "detail": "Rate limit exceeded. Try again in 42 seconds."
}
```

Rate limiting is IP-based (checks `X-Forwarded-For` header first, falls back to `request.client.host`).
