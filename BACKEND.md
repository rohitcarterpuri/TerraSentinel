# Backend Documentation

This document covers every module in the `backend/app/` directory — its responsibility, public API (endpoints, classes, functions), inputs/outputs, dependencies, and usage patterns.

---

## Table of Contents

1. [Entry Point: `main.py`](#1-entry-point-mainpy)
2. [Authentication: `auth.py`](#2-authentication-authpy)
3. [Database: `database.py`](#3-database-databasepy)
4. [ORM Models: `models.py`](#4-orm-models-modelspy)
5. [Validation Schemas: `schemas.py`](#5-validation-schemas-schemaspy)
6. [Shared Utilities: `utils.py`](#6-shared-utilities-utilspy)
7. [Data Seeder: `seed_data.py`](#7-data-seeder-seed_datapy)
8. [AI Engine](#8-ai-engine)
   - [risk_predictor.py](#81-risk_predictorpy)
   - [enhanced_predictor.py](#82-enhanced_predictorpy)
   - [terrain_lookup.py](#83-terrain_lookuppy)
9. [Middleware: `rate_limiter.py`](#9-middleware-rate_limiterpy)
10. [Routers](#10-routers)
    - [sensors.py](#101-sensorspy)
    - [dashboard.py](#102-dashboardpy)
    - [alerts.py](#103-alertspy)
    - [alerts_timeline.py](#104-alerts_timelinepy)
    - [reports.py](#105-reportspy)
    - [weather.py](#106-weatherpy)
    - [simulator.py](#107-simulatorpy)
    - [satellite.py](#108-satellitepy)
    - [predict.py](#109-predictpy)
    - [flood.py](#1010-floodpy)
    - [ml_enhanced.py](#1011-ml_enhancedpy)
11. [Tests](#11-tests)

---

## 1. Entry Point: `main.py`

**Path:** `backend/app/main.py`

**Responsibility:** Creates the FastAPI application instance, configures CORS, mounts all 11 routers, initializes the database, sets up the WebSocket connection manager, serves the built frontend SPA, and provides health/login endpoints.

### Public API

| Route | Method | Auth | Description |
|-------|--------|------|-------------|
| `/` | GET | No | Health check — returns `{"status": "ok"}` |
| `/login` | POST | No | Authenticates user, returns JWT token |
| `/ws/alerts` | WS | No | WebSocket endpoint for real-time alert push |
| `/api/*` | Various | Varies | All 11 routers are mounted under `/api` prefix |
| `/{path:path}` | GET | No | Serves frontend SPA (with path traversal protection) |

### Key Components

```python
app = FastAPI(title="GeoShield API", ...)

# CORS middleware (configurable via CORS_ORIGINS env var)
app.add_middleware(CORSMiddleware, ...)

# Router registration (11 routers)
app.include_router(sensors.router)
app.include_router(dashboard.router)
# ... (11 total)

# Database initialization at module level
init_database()

# WebSocket connection manager
class ConnectionManager:
    def connect(self, websocket: WebSocket): ...
    def broadcast(self, message: dict): ...
```

### Dependencies
- All 11 routers (`app.routers.*`)
- `app.auth` for JWT validation
- `app.database` for DB initialization
- `app.models` for table creation
- `app.seed_data` for demo data seeding
- FastAPI, uvicorn, starlette

---

## 2. Authentication: `auth.py`

**Path:** `backend/app/auth.py`

**Responsibility:** JWT-based authentication with bcrypt password hashing and Role-Based Access Control (RBAC).

### Public API

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `create_access_token` | `(data: dict) -> str` | JWT string | Creates a signed JWT token (HS256, 24h expiry) |
| `verify_token` | `(token: str) -> dict` | Payload dict | Verifies and decodes a JWT token |
| `get_current_user` | `(token: str = Depends) -> dict` | User dict | FastAPI dependency — extracts and validates user from Bearer token |
| `require_role` | `(role: str) -> Callable` | Dependency | Returns a FastAPI dependency that enforces the given role |

### Usage Examples

```python
from fastapi import Depends
from app.auth import get_current_user, require_role

# Protect any endpoint with auth
@router.get("/protected")
def protected(user: dict = Depends(get_current_user)):
    return {"user": user["email"]}

# Restrict to admin only
@router.post("/admin-action")
def admin_action(user: dict = Depends(require_role("admin"))):
    ...
```

### Role Hierarchy

| Role | Can Access |
|------|-----------|
| `admin` | Everything — full CRUD, simulator, verify/dismiss reports |
| `field_officer` | Read + acknowledge alerts, create reports |
| `district_admin` | Read + acknowledge/resolve alerts, verify/dismiss reports |
| `citizen` | Read-only access to dashboard, maps, alerts |

### Dependencies
- `PyJWT` for JWT encoding/decoding
- `bcrypt` for password hashing
- `app.database` for user lookup

---

## 3. Database: `database.py`

**Path:** `backend/app/database.py`

**Responsibility:** SQLAlchemy engine and session management.

### Public API

| Component | Description |
|-----------|-------------|
| `engine` | SQLAlchemy engine created from `DATABASE_URL` env var |
| `SessionLocal` | Session factory for creating DB sessions |
| `Base` | Declarative base class for all models |
| `get_db()` | FastAPI dependency — yields a session, auto-closes on exit |

### Configuration

```python
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./geoshield.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
```

For production, set `DATABASE_URL=postgresql://user:pass@host:5432/dbname`.

### Usage

```python
from fastapi import Depends
from app.database import get_db

@router.get("/items")
def list_items(db: Session = Depends(get_db)):
    return db.query(Item).all()
```

---

## 4. ORM Models: `models.py`

**Path:** `backend/app/models.py`

**Responsibility:** 8 SQLAlchemy ORM models and 3 enums representing the entire database schema.

### Enums

| Enum | Values | Used By |
|------|--------|---------|
| `RiskLevel` | LOW, MODERATE, HIGH, SEVERE | RiskAssessment, Alert |
| `AlertStatus` | ACTIVE, ACKNOWLEDGED, RESOLVED | Alert |
| `ReportType` | LANDSLIDE, FLOOD, ROAD_BLOCK, OTHER | CitizenReport |

### Models

#### SensorStation
```python
class SensorStation(Base):
    __tablename__ = "sensor_stations"
    id: int (PK)
    name: str
    state: str
    district: str
    latitude: float
    longitude: float
    elevation: float
    station_type: str  # "rain_gauge", "soil_sensor", "weather_station"
    status: str        # "active", "inactive", "maintenance"
    installed_date: datetime
    readings: relationship -> [SensorReading]
    risk_assessments: relationship -> [RiskAssessment]
```

#### SensorReading
```python
class SensorReading(Base):
    __tablename__ = "sensor_readings"
    id: int (PK)
    station_id: int (FK -> SensorStation.id)
    timestamp: datetime
    rainfall_mm: float
    soil_moisture: float
    temperature: float
    humidity: float
    wind_speed: float
```

#### RiskAssessment
```python
class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id: int (PK)
    station_id: int (FK -> SensorStation.id)
    timestamp: datetime
    risk_level: RiskLevel (enum)
    risk_score: float (0-100)
    rainfall: float
    soil_moisture: float
    slope: float
    elevation: float
    contributing_factors: str (JSON string)
```

#### Alert
```python
class Alert(Base):
    __tablename__ = "alerts"
    id: int (PK)
    station_id: int (FK -> SensorStation.id, nullable)
    timestamp: datetime
    severity: RiskLevel (enum)
    title: str
    message: str
    status: AlertStatus (enum)
    acknowledged_by: str (nullable)
    affected_population: int
```

#### CitizenReport
```python
class CitizenReport(Base):
    __tablename__ = "citizen_reports"
    id: int (PK)
    reporter_name: str
    reporter_contact: str
    report_type: ReportType (enum)
    latitude: float
    longitude: float
    description: str
    photo_path: str (nullable)
    status: str  # "pending", "verified", "dismissed"
    created_at: datetime
```

#### WeatherData
```python
class WeatherData(Base):
    __tablename__ = "weather_data"
    id: int (PK)
    station_id: int (FK -> SensorStation.id, nullable)
    latitude: float
    longitude: float
    timestamp: datetime
    temperature: float
    rainfall: float
    humidity: float
    wind_speed: float
    forecast: str (JSON)
```

#### RoadStatus
```python
class RoadStatus(Base):
    __tablename__ = "road_status"
    id: int (PK)
    road_name: str
    state: str
    district: str
    status: str  # "clear", "blocked", "partial"
    blocked_since: datetime (nullable)
    notes: str
```

#### Village
```python
class Village(Base):
    __tablename__ = "villages"
    id: int (PK)
    name: str
    state: str
    district: str
    latitude: float
    longitude: float
    population: int
    risk_level: RiskLevel (enum)
```

### Dependencies
- SQLAlchemy 2.0 ORM
- `app.database.Base`

---

## 5. Validation Schemas: `schemas.py`

**Path:** `backend/app/schemas.py`

**Responsibility:** Pydantic models for request validation on all POST/PUT endpoints.

### Request Schemas

```python
class LoginRequest(BaseModel):
    email: str
    password: str

class PredictRequest(BaseModel):
    lat: float
    lon: float
    rainfall: float
    soil_moisture: float
    slope: float
    elevation: float

class SimulateRequest(BaseModel):
    station_id: int
    intensity: str  # "minor", "moderate", "major", "critical"

class AlertCreateRequest(BaseModel):
    station_id: Optional[int]
    severity: str
    title: str
    message: str
    affected_population: int = 0

class ReportCreateRequest(BaseModel):
    reporter_name: str
    reporter_contact: str
    report_type: str
    latitude: float
    longitude: float
    description: str
```

### Response Wrappers

```python
class ApiResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict] = None
```

### Usage

```python
from app.schemas import PredictRequest

@router.post("/predict")
def predict(req: PredictRequest, db: Session = Depends(get_db)):
    # req.lat, req.lon, req.rainfall, etc. are validated
    ...
```

---

## 6. Shared Utilities: `utils.py`

**Path:** `backend/app/utils.py`

**Responsibility:** Common utility functions shared across modules.

### Public API

| Function | Description |
|----------|-------------|
| `utcnow()` | Returns current UTC datetime (timezone-aware) |

---

## 7. Data Seeder: `seed_data.py`

**Path:** `backend/app/seed_data.py`

**Responsibility:** Seeds the database with realistic NER sensor stations, historical readings, risk assessments, alerts, road statuses, villages, and weather data on first run.

### Key Function

```python
def seed_database(db: Session):
    """Populate DB with NER data if tables are empty."""
    # Creates 10+ stations across NER states
    # Generates 30 days of readings per station
    # Creates historical risk assessments and alerts
    # Seeds road statuses and villages
```

Called automatically from `main.py` during `init_database()`.

---

## 8. AI Engine

**Path:** `backend/app/ai_engine/`

The AI engine provides landslide risk prediction using ensemble ML models trained on real NER terrain data.

### 8.1 `risk_predictor.py`

**Responsibility:** Primary landslide risk predictor using a Random Forest + Gradient Boosting `VotingClassifier` ensemble.

#### Public API

| Function/Class | Description |
|----------------|-------------|
| `LandslideRiskPredictor` | Main predictor class |
| `get_predictor() -> LandslideRiskPredictor` | Singleton accessor (lazy-loads model) |

#### Key Methods

```python
class LandslideRiskPredictor:
    def __init__(self):
        self.model = None  # VotingClassifier(RF + GB)
        self.scaler = None  # StandardScaler
        self._trained = False

    def train(self, data_path: str = None) -> dict:
        """Train on real NER data (12,000 samples) or synthetic fallback."""

    def predict(self, features: dict) -> dict:
        """
        Predict risk for a single location.
        Input: {rainfall, soil_moisture, slope, elevation, ...}
        Output: {risk_level, risk_score, confidence, contributing_factors}
        """

    def predict_batch(self, locations: list[dict]) -> list[dict]:
        """Batch predict for multiple locations."""
```

#### Features Used (9)

| Feature | Source | Range |
|---------|--------|-------|
| `rainfall` | Sensor / input | 0–500 mm |
| `soil_moisture` | Sensor / input | 0–100% |
| `slope` | Terrain data | 0–90 degrees |
| `elevation` | Terrain data | 0–8000 m |
| `temperature` | Weather data | -10–45 C |
| `humidity` | Weather data | 0–100% |
| `wind_speed` | Weather data | 0–100 km/h |
| `latitude` | Geographic | 21–29 N |
| `longitude` | Geographic | 88–97 E |

#### Risk Classification

| Score Range | Level |
|-------------|-------|
| 0–25 | LOW |
| 25–50 | MODERATE |
| 50–75 | HIGH |
| 75–100 | SEVERE |

#### Dependencies
- `scikit-learn` (RandomForestClassifier, GradientBoostingClassifier, VotingClassifier)
- `numpy`, `pandas`
- `joblib` for model persistence
- `app.ai_engine.terrain_lookup` for terrain enrichment

---

### 8.2 `enhanced_predictor.py`

**Responsibility:** Alternative predictor using XGBoost with terrain enrichment via nearest-neighbor lookup.

#### Public API

| Function/Class | Description |
|----------------|-------------|
| `EnhancedLandslidePredictor` | XGBoost-based predictor |
| `get_enhanced_predictor() -> EnhancedLandslidePredictor` | Singleton accessor |

#### Key Methods

```python
class EnhancedLandslidePredictor:
    def predict(self, lat: float, lon: float, rainfall: float = None) -> dict:
        """
        Predict risk with automatic terrain enrichment.
        Looks up nearest terrain data for slope, elevation, NDVI, soil moisture.
        """

    def generate_risk_grid(self, bounds: dict, resolution: int = 50) -> list[dict]:
        """Generate a grid of risk predictions for map overlay."""

    def predict_batch(self, locations: list[dict]) -> list[dict]:
        """Batch predict with terrain enrichment."""

    def train(self, data_path: str = None) -> dict:
        """Train XGBoost model on real NER data."""
```

#### Rule-Based Fallback

If XGBoost is unavailable or model is not trained, the predictor falls back to a heuristic model that uses terrain thresholds:

```python
def _rule_based_predict(self, features: dict) -> dict:
    """Heuristic prediction based on domain knowledge."""
    # Slope > 30° + Rainfall > 100mm → HIGH
    # Slope > 45° + Rainfall > 50mm → SEVERE
    # etc.
```

#### Dependencies
- `xgboost` (XGBClassifier)
- `app.ai_engine.terrain_lookup`
- `numpy`, `pandas`, `joblib`

---

### 8.3 `terrain_lookup.py`

**Responsibility:** Nearest-neighbor lookup against real NER terrain datasets to enrich predictions with location-specific features.

#### Public API

| Class/Function | Description |
|----------------|-------------|
| `TerrainLookup` | Main lookup class |
| `get_terrain_lookup() -> TerrainLookup` | Singleton accessor |

#### Key Methods

```python
class TerrainLookup:
    def get_terrain_at(self, lat: float, lon: float) -> dict:
        """
        Find the nearest terrain data point for given coordinates.
        Returns: {slope, elevation, ndvi, soil_moisture, land_cover}
        """

    def enrich_features(self, features: dict) -> dict:
        """Add terrain features to a prediction input dict."""
```

#### Data Source

Reads from `datasets/processed/real_ner_training_data.csv` (12,000 samples with real terrain features). Lazy-loads on first use.

#### Dependencies
- `pandas` (CSV reading)
- `numpy` (distance computation)

---

## 9. Middleware: `rate_limiter.py`

**Path:** `backend/app/middleware/rate_limiter.py`

**Responsibility:** In-memory rate limiter to prevent API abuse.

### Configuration

| Scope | Limit | Window |
|-------|-------|--------|
| General API | 100 requests | per minute |
| Auth endpoints (`/login`) | 10 requests | per minute |

### Implementation

- IP-based tracking (checks `X-Forwarded-For` header first, falls back to `request.client.host`)
- Sliding window using a deque per IP
- Returns HTTP 429 when limit exceeded

### Usage

```python
from app.middleware.rate_limiter import rate_limiter

@router.post("/endpoint")
def endpoint(request: Request):
    rate_limiter.check(request, limit=100, window=60)
    # ... endpoint logic
```

---

## 10. Routers

All routers are mounted under the `/api` prefix (except `alerts_timeline` which uses `/api/alerts`).

### 10.1 `sensors.py`

**Prefix:** `/api/sensors`
**Tags:** `sensors`

**Responsibility:** CRUD operations for sensor stations and their readings. Uses window-function subqueries to fetch the latest reading per station without N+1 queries.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/stations` | GET | Yes | List all stations with latest readings |
| `/stations/{id}` | GET | Yes | Get station details + recent readings |
| `/stations/{id}/readings` | GET | Yes | Get historical readings for a station |
| `/stations/{id}/readings` | POST | admin | Add a new sensor reading |
| `/stations/latest` | GET | Yes | Get latest readings for all stations |
| `/stations` | POST | admin | Create a new station |
| `/stations/{id}` | PUT | admin | Update station metadata |
| `/stations/{id}` | DELETE | admin | Delete a station |

**Query Optimization:**
```sql
-- Uses a window function subquery to avoid N+1:
SELECT * FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY station_id ORDER BY timestamp DESC) as rn
    FROM sensor_readings
) t WHERE rn = 1
```

---

### 10.2 `dashboard.py`

**Prefix:** `/api/dashboard`
**Tags:** `dashboard`

**Responsibility:** Aggregated dashboard statistics, risk heatmap data, rainfall trends, risk trends, and state-level summaries. All queries use window-function subqueries for efficient latest-risk-per-station retrieval.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/stats` | GET | Yes | Overview: station count, active alerts, avg risk, at-risk population |
| `/heatmap` | GET | Yes | GeoJSON points with risk levels for map overlay |
| `/rainfall-trend` | GET | Yes | 7-day rainfall trend (daily aggregate) |
| `/risk-trend` | GET | Yes | 7-day risk score trend |
| `/state-summary` | GET | Yes | Risk distribution per state |

---

### 10.3 `alerts.py`

**Prefix:** `/api/alerts`
**Tags:** `alerts`

**Responsibility:** Alert CRUD with i18n translation support, alert statistics, and acknowledgment/resolution workflow with RBAC.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/` | GET | Yes | List alerts (filterable by status, severity, station) |
| `/{id}` | GET | Yes | Get alert details |
| `/` | POST | field_officer+ | Create a new alert |
| `/{id}/acknowledge` | POST | field_officer+ | Acknowledge an alert |
| `/{id}/resolve` | POST | district_admin+ | Resolve an alert |
| `/stats` | GET | Yes | Alert counts by severity and status |

**i18n Support:**
```python
def translate_alert(message_key: str, lang: str = "en") -> str:
    """Translate alert message using the i18n dictionary."""
```

---

### 10.4 `alerts_timeline.py`

**Prefix:** `/api/alerts`
**Tags:** `alerts-timeline`

**Responsibility:** Chronological timeline view of alerts for dashboard visualization. Groups alerts by hour and includes risk assessment context.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/timeline` | GET | Yes | Alert timeline (grouped by hour, configurable window) |
| `/history` | GET | Yes | Alert history with pagination |
| `/trends` | GET | Yes | Alert trends over time |

**Query Parameters:**
- `hours` (int, default 72, range 1–720): Hours of history to include
- `risk_level` (str, optional): Filter by risk level

---

### 10.5 `reports.py`

**Prefix:** `/api/reports`
**Tags:** `reports`

**Responsibility:** Citizen reports CRUD, road status, and village data. Report verification/dismissal is RBAC-protected.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/` | GET | Yes | List citizen reports (filterable) |
| `/` | POST | Yes | Submit a new citizen report |
| `/{id}/verify` | POST | district_admin+ | Verify a report |
| `/{id}/dismiss` | POST | district_admin+ | Dismiss a report |
| `/roads` | GET | Yes | List road statuses |
| `/roads` | POST | admin | Create/update road status |
| `/villages` | GET | Yes | List villages with risk levels |
| `/villages` | POST | admin | Create/update village |

---

### 10.6 `weather.py`

**Prefix:** `/api/weather`
**Tags:** `weather`

**Responsibility:** Current weather data and forecasts. Fetches from external API if not cached in DB.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/current` | GET | Yes | Current weather for a station or coordinates |
| `/forecast` | GET | Yes | Weather forecast (next 7 days) |

**Query Parameters:**
- `station_id` (int, optional): Use station coordinates
- `lat`, `lon` (float, optional): Direct coordinates

---

### 10.7 `simulator.py`

**Prefix:** `/api/simulator`
**Tags:** `simulator`

**Responsibility:** Landslide simulation engine. Creates realistic sensor readings, risk assessments, and alerts for scenario analysis. RBAC-protected (admin only).

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/simulate` | POST | admin | Run a single simulation (creates readings + risk + alerts) |
| `/batch-simulate` | POST | admin | Run simulations across multiple stations |
| `/reset` | POST | admin | Clear all simulated data |

**Intensity Levels:**

| Level | Rainfall | Soil Moisture | Risk Score |
|-------|----------|---------------|------------|
| `minor` | 50 mm | 40% | 30–45 |
| `moderate` | 100 mm | 60% | 50–65 |
| `major` | 150 mm | 75% | 70–85 |
| `critical` | 200 mm | 90% | 85–100 |

---

### 10.8 `satellite.py`

**Prefix:** `/api/satellite`
**Tags:** `satellite`

**Responsibility:** Real satellite data integration from Open-Meteo API. Data is file-cached for performance.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/data` | GET | Yes | Satellite data for a location (elevation, soil moisture, NDVI) |
| `/summary` | GET | Yes | Aggregated satellite summary for NER |
| `/risk-zones` | GET | Yes | Risk zones with composite scoring |

**Data Flow:**
```
Request -> Check file cache -> If miss, fetch from Open-Meteo -> Cache -> Return
```

**Dependencies:** `httpx` for HTTP requests, `datasets/processed/real_satellite_data.json` for cached data

---

### 10.9 `predict.py`

**Prefix:** `/api`
**Tags:** `predict`

**Responsibility:** Click-to-predict API and data export (GeoJSON/CSV).

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/predict` | POST | Yes | AI risk prediction for any location |
| `/predict/risk-zones/export` | GET | Yes | Export all risk zones as GeoJSON |
| `/predict/export/csv` | GET | Yes | Export risk data as CSV |

**Prediction Flow:**
```
Input (lat, lon, rainfall, etc.)
    -> TerrainLookup.enrich_features() (adds slope, elevation, NDVI if missing)
    -> LandslideRiskPredictor.predict()
    -> Output: {risk_level, risk_score, confidence, contributing_factors}
```

---

### 10.10 `flood.py`

**Prefix:** `/api/flood`
**Tags:** `flood`

**Responsibility:** Flood risk data for 19 NER districts, sourced from Asia Flood Atlas and IMD historical records. Computes compound flood-landslide risk.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/data` | GET | Yes | District-level flood risk data |
| `/summary` | GET | Yes | Aggregated NER flood metrics |
| `/correlation` | GET | Yes | Flood x landslide compound risk scatter data |

**Compound Risk Formula:**
```
compound_risk = 0.4 * flood_risk + 0.6 * landslide_risk
```

---

### 10.11 `ml_enhanced.py`

**Prefix:** `/api/ml`
**Tags:** `ml-enhanced`

**Responsibility:** Enhanced ML routes including risk grid generation, district-level risk, and model training trigger.

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/health` | GET | Yes | ML model health check (trained? accuracy?) |
| `/risk-grid` | GET | Yes | Risk grid for map overlay (n x n predictions) |
| `/district-risk` | GET | Yes | Risk summary per district |
| `/predict` | POST | Yes | Enhanced single-location predict |
| `/predict/batch` | POST | Yes | Enhanced batch predict |
| `/train` | POST | admin | Trigger model retraining |

---

## 11. Tests

**Path:** `backend/app/tests/`

### `test_api.py` — 35 Unit Tests

Covers: auth, all router endpoints, input validation, error handling, RBAC enforcement.

### `test_e2e.py` — 40 Integration Tests

Covers: full user journeys — login → dashboard → simulate → alerts → ML predict → export. Includes 8 ML-specific tests for model training, prediction, and risk grid generation.

### Running Tests

```bash
cd backend
source venv/bin/activate
python -m pytest tests/ -v --tb=short
```

### Running with Coverage

```bash
python -m pytest tests/ --cov=app --cov-report=html
# Open htmlcov/index.html in browser
```
