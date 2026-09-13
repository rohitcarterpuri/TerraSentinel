# Architecture Notes

This document describes the system architecture, data flow, component relationships, deployment patterns, and key design decisions for GeoShield (Northstar).

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Backend Architecture](#3-backend-architecture)
4. [Frontend Architecture](#4-frontend-architecture)
5. [AI/ML Pipeline](#5-aiml-pipeline)
6. [Data Flow](#6-data-flow)
7. [Authentication & Authorization](#7-authentication--authorization)
8. [Real-Time Alert Pipeline](#8-real-time-alert-pipeline)
9. [Database Schema & Relationships](#9-database-schema--relationships)
10. [Cross-Platform Strategy](#10-cross-platform-strategy)
11. [Deployment Patterns](#11-deployment-patterns)
12. [Security Architecture](#12-security-architecture)
13. [Performance Considerations](#13-performance-considerations)
14. [Key Design Decisions](#14-key-design-decisions)

---

## 1. System Overview

GeoShield is a **monolithic full-stack application** with a Python/FastAPI backend and a React/TypeScript frontend. The same backend serves both the REST API and the compiled frontend SPA, eliminating the need for a separate web server in production.

The system is designed for the **North Eastern Region (NER) of India** — 8 states, 45 million people, extreme monsoon rainfall, and high landslide vulnerability.

### Design Principles

| Principle | Implementation |
|-----------|---------------|
| **Single-source-of-truth** | FastAPI serves API + frontend in production; no separate Nginx/Apache needed |
| **Progressive enhancement** | Web app works without Electron/Capacitor; desktop/mobile are wrappers |
| **Lazy ML loading** | Models train on first use and persist via joblib; no cold-start penalty after first run |
| **Rule-based fallback** | If ML libraries fail, heuristic model provides predictions |
| **i18n from day one** | All UI text is key-based, not hardcoded |
| **RBAC everywhere** | Every mutating endpoint checks role authorization |

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    CLIENT TIER                              │
│                                                             │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐ │
│  │  Browser  │  │ Electron │  │ Android  │  │  Dev     │  │
│  │  (Web)    │  │ (Desktop)│  │(Capacitor)│  │ (Vite)   │  │
│  └─────┬────┘  └─────┬────┘  └─────┬────┘  └─────┬────┘ │
│        │              │              │              │       │
│        └──────────────┴──────┬───────┴──────────────┘      │
│                              │                              │
│         React SPA (TypeScript)                             │
│         ├── 9 Pages                                         │
│         ├── 2 Components                                    │
│         ├── api.ts (Axios client)                          │
│         └── translations.ts (5 languages)                  │
└──────────────────────────────┬─────────────────────────────┘
                               │
                    HTTP / WebSocket / JWT
                               │
┌──────────────────────────────┴─────────────────────────────┐
│                   APPLICATION TIER                           │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              FastAPI (uvicorn :8000)                 │   │
│  │                                                       │   │
│  │  ┌─────────┐  ┌──────────┐  ┌──────────────────┐   │   │
│  │  │  CORS   │  │  Rate    │  │  Auth Middleware  │   │   │
│  │  │Middleware│  │ Limiter  │  │  (JWT + RBAC)    │   │   │
│  │  └─────────┘  └──────────┘  └──────────────────┘   │   │
│  │                                                       │   │
│  │  ┌──────────────────────────────────────────────┐   │   │
│  │  │              11 API Routers                   │   │   │
│  │  │  sensors │ dashboard │ alerts │ timeline     │   │   │
│  │  │  reports │ weather │ simulator │ satellite   │   │   │
│  │  │  predict │ flood │ ml_enhanced               │   │   │
│  │  └──────────────────────────────────────────────┘   │   │
│  │                                                       │   │
│  │  ┌──────────────────────────────────────────────┐   │   │
│  │  │           WebSocket ConnectionManager         │   │   │
│  │  │           (real-time alert broadcast)         │   │   │
│  │  └──────────────────────────────────────────────┘   │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                  AI ENGINE                            │   │
│  │                                                       │   │
│  │  ┌─────────────────┐  ┌──────────────────────────┐ │   │
│  │  │  RiskPredictor   │  │  EnhancedPredictor        │ │   │
│  │  │  (RF + GB        │  │  (XGBoost + terrain)      │ │   │
│  │  │   ensemble)      │  │                           │ │   │
│  │  └─────────────────┘  └──────────────────────────┘ │   │
│  │  ┌──────────────────────────────────────────────┐   │   │
│  │  │           TerrainLookup                      │   │   │
│  │  │     (nearest-neighbor enrichment)             │   │   │
│  │  └──────────────────────────────────────────────┘   │   │
│  └─────────────────────────────────────────────────────┘   │
└──────────────────────────────┬─────────────────────────────┘
                               │
┌──────────────────────────────┴─────────────────────────────┐
│                    DATA TIER                                │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────┐ │
│  │ SQLite /     │  │  datasets/   │  │  External APIs  │ │
│  │ PostgreSQL   │  │  processed/  │  │  (Open-Meteo)    │ │
│  │              │  │  raw/        │  │                   │ │
│  │ 8 ORM models │  │  12K samples │  │  Weather, SAT    │ │
│  └──────────────┘  └──────────────┘  └─────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Backend Architecture

### Request Lifecycle

```
1. Incoming HTTP request
       │
2. CORS middleware (check CORS_ORIGINS)
       │
3. Rate limiter middleware (IP-based, 100/min or 10/min for auth)
       │
4. Router matching (prefix: /api/*)
       │
5. Auth dependency (if endpoint requires it)
   ├── Extract Bearer token from Authorization header
   ├── verify_token() → decode JWT (HS256)
   ├── Check expiry
   └── require_role() → check user role
       │
6. Pydantic schema validation (on POST/PUT body)
       │
7. Handler function
   ├── Business logic
   ├── Database query (SQLAlchemy ORM, Session via Depends(get_db))
   ├── AI prediction (if needed — lazy-loads model on first call)
   └── External API call (if needed — httpx, file-cached)
       │
8. Response serialization (JSON, StreamingResponse for CSV)
       │
9. Session cleanup (auto-close via get_db dependency)
```

### Router Organization

Routers are organized by domain entity, not by HTTP verb. Each router file:
- Defines its own `APIRouter` with a prefix and tags
- Handles all CRUD operations for its entity
- Imports shared dependencies (`get_db`, `get_current_user`, `require_role`)
- Uses Pydantic schemas from `app.schemas` for validation

### Database Session Management

```python
# FastAPI dependency injection pattern
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Used in every handler:
@router.get("/items")
def list_items(db: Session = Depends(get_db)):
    return db.query(Item).all()
```

This ensures:
- One session per request
- Automatic cleanup (no connection leaks)
- Testable handlers (inject mock session)

### Query Optimization

The backend uses **window-function subqueries** to avoid N+1 query patterns when fetching "latest reading per station" or "latest risk per station":

```sql
SELECT * FROM (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY station_id ORDER BY timestamp DESC) as rn
    FROM sensor_readings
) ranked
WHERE rn = 1
```

This pattern is used in `sensors.py`, `dashboard.py`, and `alerts_timeline.py`.

---

## 4. Frontend Architecture

### Component Tree

```
App (HashRouter)
├── AuthContext.Provider
│   ├── LoginPage
│   │   └── (server URL auto-detection)
│   └── MainLayout
│       ├── Sidebar
│       │   └── Nav links (lucide icons)
│       ├── LanguageSelector
│       ├── ErrorBoundary
│       │   └── <Routes>
│       │       ├── Dashboard (3 tabs)
│       │       ├── RiskMap (Leaflet)
│       │       ├── Alerts (timeline + history)
│       │       ├── Reports (CRUD + roads + villages)
│       │       ├── Stations (list)
│       │       ├── StationDetail (charts + AI gauge)
│       │       ├── Simulator (intensity selector)
│       │       ├── SatelliteData (metrics)
│       │       ├── FloodData (19 districts + scatter)
│       │       └── DemoFlow (8-step guide)
│       └── MobileFAB (mobile only)
```

### State Management

GeoShield uses **local component state** (React `useState`) with no global state library. This is sufficient because:

- Each page fetches its own data on mount
- Auth state is the only cross-cutting concern (handled via React Context)
- No complex state transitions between pages

### API Client Architecture

The `api.ts` service is a **singleton Axios instance** with:
- Automatic JWT injection via request interceptor
- Environment-aware base URL (Electron vs dev vs production)
- TypeScript interfaces for all request/response types
- One function per backend endpoint (45 total)

---

## 5. AI/ML Pipeline

### Training Flow

```
1. App starts → init_database() → seed_data.seed_database()
       │
2. First prediction request arrives
       │
3. get_predictor() → LandslideRiskPredictor singleton
       │
4. If not _trained:
   ├── Check for cached model file (.joblib)
   │   └── If exists → load from disk (fast)
   └── If no cache:
       ├── Load datasets/processed/real_ner_training_data.csv (12K samples)
       ├── Split into train/test (80/20)
       ├── Train VotingClassifier(RF + GB)
       ├── Evaluate accuracy
       ├── Save model to disk (joblib)
       └── Set _trained = True
       │
5. Model is ready for predictions
```

### Prediction Flow

```
Input: { lat, lon, rainfall, soil_moisture, slope, elevation }
       │
       ▼
   TerrainLookup.enrich_features()
       │ (fills in missing features via nearest-neighbor
       │  lookup against 12K real NER terrain samples)
       │
       ▼
   Scaler.transform() (StandardScaler, fitted during training)
       │
       ▼
   Model.predict() (VotingClassifier: RF + GB)
       │
       ▼
   Output: {
       risk_level: "HIGH",
       risk_score: 78.3,
       confidence: 0.82,
       contributing_factors: ["steep slope", "high rainfall", ...]
   }
```

### Two Predictor Variants

| Predictor | Algorithm | Features | Use Case |
|-----------|-----------|----------|----------|
| `LandslideRiskPredictor` | RF + GB ensemble (VotingClassifier) | 9 features (user-supplied) | Primary — `/api/predict` |
| `EnhancedLandslidePredictor` | XGBoost + terrain enrichment | Auto-enriched from terrain lookup | Enhanced — `/api/ml/predict` |

### Risk Grid Generation

For map overlays, the enhanced predictor generates a grid of predictions:

```
1. Define bounds (lat_min, lat_max, lon_min, lon_max)
2. Create n×n grid (default 50×50 = 2500 points)
3. For each grid point:
   ├── TerrainLookup.get_terrain_at(lat, lon)
   └── EnhancedPredictor.predict(lat, lon)
4. Return as GeoJSON FeatureCollection
```

---

## 6. Data Flow

### Primary Data Flow (Dashboard)

```
User opens Dashboard
       │
       ├── api.getDashboardStats()
       │   └── Dashboard router → queries SensorStation, Alert, RiskAssessment
       │       └── Returns: { station_count, active_alerts, avg_risk, at_risk_population }
       │
       ├── api.getRiskHeatmap()
       │   └── Dashboard router → latest RiskAssessment per station (window function)
       │       └── Returns: GeoJSON FeatureCollection with risk levels
       │
       ├── api.getRainfallTrend()
       │   └── Dashboard router → aggregates SensorReading by day (7 days)
       │       └── Returns: [{ date, rainfall }, ...]
       │
       └── api.getStateSummary()
           └── Dashboard router → groups stations by state, averages risk
               └── Returns: [{ state, avg_risk, station_count, at_risk_pop }, ...]
```

### Simulation Data Flow

```
User clicks "Run Simulation"
       │
       ├── api.simulate({ station_id, intensity })
       │   └── Simulator router
       │       ├── Validate intensity (minor/moderate/major/critical)
       │       ├── Create SensorReading (elevated rainfall, soil moisture)
       │       ├── Create RiskAssessment (via AI predict)
       │       ├── Create Alert (with i18n message)
       │       ├── Broadcast via WebSocket (ConnectionManager.broadcast)
       │       └── Return: { risk_score, alert, affected_population }
       │
       └── Frontend updates UI with results
```

### Satellite Data Flow

```
User opens SatelliteData page
       │
       ├── api.getSatelliteData()
       │   └── Satellite router
       │       ├── Check file cache: datasets/processed/real_satellite_data.json
       │       │   └── If cached → return immediately (fast)
       │       └── If not cached → fetch from Open-Meteo API
       │           ├── httpx.get(open-meteo-url)
       │           ├── Cache to file
       │           └── Return data
       │
       └── Frontend renders summary cards + comparison table
```

---

## 7. Authentication & Authorization

### Authentication Flow

```
1. User submits login form (email + password)
       │
2. Frontend: api.login(email, password) → POST /login
       │
3. Backend auth.py:
   ├── Look up user by email
   ├── Verify password with bcrypt.checkpw()
   ├── If valid → create_access_token({ email, role })
   │   └── JWT (HS256, JWT_SECRET, 24h expiry)
   └── Return: { access_token, token_type: "bearer", role }
       │
4. Frontend:
   ├── Store token in localStorage
   ├── Set in AuthContext
   └── Axios interceptor adds Authorization: Bearer <token> to all requests
       │
5. Subsequent requests:
   ├── FastAPI handler calls get_current_user dependency
   ├── verify_token(token) → decode JWT
   ├── Check expiry
   └── Return user dict { email, role }
       │
6. If token expired → 401 response → frontend redirects to login
```

### RBAC Matrix

| Action | admin | district_admin | field_officer | citizen |
|--------|-------|----------------|---------------|---------|
| View dashboard/maps/alerts | Yes | Yes | Yes | Yes |
| Create station/reading | Yes | No | No | No |
| Run simulation | Yes | No | No | No |
| Create alert | Yes | Yes | Yes | No |
| Acknowledge alert | Yes | Yes | Yes | No |
| Resolve alert | Yes | Yes | No | No |
| Verify/dismiss report | Yes | Yes | No | No |
| Train ML model | Yes | No | No | No |

---

## 8. Real-Time Alert Pipeline

```
┌─────────────┐                        ┌─────────────────────┐
│  Simulator   │                        │  ConnectionManager │
│  or Sensor   │                        │  (in-memory)        │
│  Reading     │                        │                     │
└──────┬──────┘                        └──────────┬──────────┘
       │                                          │
       │  1. Create Alert in DB                    │
       │  2. ConnectionManager.broadcast(alert)    │
       │                                          │
       └──────────────────────────────────────────┤
                                                  │
                    ┌─────────────────────────────┤
                    │                             │
                    ▼                             ▼
          ┌──────────────┐              ┌──────────────┐
          │  WebSocket   │              │  WebSocket   │
          │  Client 1    │              │  Client 2    │
          │  (browser)   │              │  (browser)   │
          └──────────────┘              └──────────────┘
```

### WebSocket Protocol

**Connect:**
```
ws://localhost:8000/ws/alerts
```

**Receive (server → client):**
```json
{
  "type": "alert",
  "id": 42,
  "severity": "HIGH",
  "title": "High landslide risk detected",
  "message": "Station Cherrapunji-01 reports critical rainfall...",
  "timestamp": "2026-09-12T11:30:00Z",
  "station_id": 5
}
```

The `ConnectionManager` class maintains a set of active WebSocket connections and broadcasts to all on new alert creation.

---

## 9. Database Schema & Relationships

### Entity Relationship Diagram

```
┌──────────────────┐         ┌──────────────────┐
│  SensorStation   │1───<────│  SensorReading   │
│──────────────────│         │──────────────────│
│ id (PK)          │         │ id (PK)          │
│ name             │         │ station_id (FK)  │
│ state            │         │ timestamp        │
│ district         │         │ rainfall_mm      │
│ latitude         │         │ soil_moisture    │
│ longitude        │         │ temperature      │
│ elevation        │         │ humidity         │
│ station_type     │         │ wind_speed        │
│ status           │         └──────────────────┘
│ installed_date   │
└────────┬─────────┘
         │1
         │
         ├──<──────────────────────────────┐
         │                                 │
         ▼                                 ▼
┌──────────────────┐         ┌──────────────────┐
│ RiskAssessment   │         │     Alert        │
│──────────────────│         │──────────────────│
│ id (PK)          │         │ id (PK)          │
│ station_id (FK)  │         │ station_id (FK)  │
│ timestamp        │         │ timestamp        │
│ risk_level (enum)│         │ severity (enum)  │
│ risk_score       │         │ title            │
│ rainfall         │         │ message          │
│ soil_moisture    │         │ status (enum)    │
│ slope            │         │ acknowledged_by  │
│ elevation        │         │ affected_pop     │
│ contributing_fctr│         └──────────────────┘
└──────────────────┘

┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
│ CitizenReport    │  │   WeatherData    │  │   RoadStatus     │
│──────────────────│  │──────────────────│  │──────────────────│
│ id (PK)          │  │ id (PK)          │  │ id (PK)          │
│ reporter_name    │  │ station_id (FK)  │  │ road_name        │
│ report_type(enum)│  │ latitude         │  │ state            │
│ latitude         │  │ longitude        │  │ district         │
│ longitude        │  │ timestamp        │  │ status           │
│ description      │  │ temperature      │  │ blocked_since    │
│ photo_path       │  │ rainfall         │  │ notes            │
│ status           │  │ humidity         │  └──────────────────┘
│ created_at       │  │ wind_speed       │
└──────────────────┘  │ forecast (JSON)  │
                      └──────────────────┘

┌──────────────────┐
│     Village      │
│──────────────────│
│ id (PK)          │
│ name             │
│ state            │
│ district         │
│ latitude         │
│ longitude        │
│ population       │
│ risk_level (enum)│
└──────────────────┘
```

### Key Relationships

| Parent | Child | Cardinality | FK |
|--------|-------|-------------|-----|
| SensorStation | SensorReading | 1:N | `station_id` |
| SensorStation | RiskAssessment | 1:N | `station_id` |
| SensorStation | Alert | 1:N | `station_id` (nullable) |
| SensorStation | WeatherData | 1:N | `station_id` (nullable) |

### Enum Types

- `RiskLevel`: LOW, MODERATE, HIGH, SEVERE
- `AlertStatus`: ACTIVE, ACKNOWLEDGED, RESOLVED
- `ReportType`: LANDSLIDE, FLOOD, ROAD_BLOCK, OTHER

---

## 10. Cross-Platform Strategy

GeoShield delivers three platforms from one codebase:

```
                    ┌─────────────────┐
                    │  frontend/src/  │
                    │  (React + TS)   │
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              │              │              │
              ▼              ▼              ▼
     ┌────────────┐  ┌────────────┐  ┌────────────┐
     │    Web     │  │  Electron  │  │  Capacitor │
     │            │  │            │  │  (Android) │
     │ Served by  │  │ Bundles   │  │ Wraps the  │
     │ FastAPI    │  │ backend   │  │ built SPA  │
     │ (same :8000)│  │ + frontend│  │ in WebView │
     │            │  │            │  │            │
     │ Production │  │ Desktop    │  │ APK        │
     │ target     │  │ app        │  │            │
     └────────────┘  └────────────┘  └────────────┘
```

### Platform Detection (api.ts)

```typescript
// Electron: window.electronAPI is injected by preload.js
if (window.electronAPI) → API at http://localhost:8000

// Capacitor: window.Capacitor is available
if (window.Capacitor) → API at same origin

// Dev: Vite proxy
if (import.meta.env.DEV) → API at same origin (proxied)

// Production web: FastAPI serves frontend
→ API at same origin
```

### Electron Architecture

```
electron/main.js
├── Spawns Python backend (uvicorn) as child process
├── Creates BrowserWindow
├── Loads frontend/dist/index.html
└── On close → kills backend process

electron/preload.js
├── Exposes window.electronAPI (safe IPC)
└── No direct Node.js access from renderer
```

---

## 11. Deployment Patterns

### Pattern 1: Single-Container (Docker)

```
Dockerfile:
  Python 3.12-slim
    ├── Install Node.js 22
    ├── npm install + build frontend
    ├── pip install backend deps
    └── CMD: uvicorn app.main:app --host 0.0.0.0 --port 8000

Single container serves:
  ├── /api/* → FastAPI routes
  ├── /ws/* → WebSocket endpoints
  └── /* → frontend/dist/index.html (SPA)
```

### Pattern 2: Cloud PaaS (Railway/Render)

```
Procfile: web: cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT

Build steps:
  1. npm install + build frontend
  2. pip install requirements
  3. Run uvicorn
```

### Pattern 3: Local Development

```
Terminal 1 (backend):
  cd backend && source venv/bin/activate
  python -m uvicorn app.main:app --reload --port 8000

Terminal 2 (frontend):
  cd frontend && npm run dev
  → Vite dev server at :5173 with HMR
  → /api proxied to :8000
```

### Pattern 4: Desktop Distribution

```
1. Build frontend: npm run build → frontend/dist/
2. Package Electron: npm run build (root)
   ├── electron-builder packages for target OS
   ├── Bundles Python runtime + backend deps
   └── Output: dist/ with .exe / .AppImage / .deb
3. User runs the binary → Electron spawns backend → loads frontend
```

---

## 12. Security Architecture

### Defense in Depth

```
Layer 1: CORS Middleware
  └── Only allows requests from CORS_ORIGINS

Layer 2: Rate Limiter
  └── 100 req/min per IP (general), 10 req/min (auth)
  └── Returns HTTP 429 on exceeded

Layer 3: JWT Authentication
  └── HS256 signed tokens, 24h expiry
  └── Bearer token in Authorization header
  └── Verified on every protected endpoint

Layer 4: RBAC (Role-Based Access Control)
  └── 4 roles: admin, district_admin, field_officer, citizen
  └── require_role() dependency on mutating endpoints

Layer 5: Input Validation
  └── Pydantic schemas on all POST/PUT bodies
  └── Type checking, range validation, required fields

Layer 6: Path Traversal Protection
  └── Static file serving validates file paths
  └── Prevents ../../etc/passwd style attacks

Layer 7: bcrypt Password Hashing
  └── Passwords never stored in plaintext
  └── bcrypt with automatic salt generation
```

### Known Security Considerations

| Concern | Status | Notes |
|---------|--------|-------|
| JWT secret | **Change in production** | Default set in `.env`, must be rotated |
| Demo users | **Disable in production** | `ENABLE_DEMO_USERS=false` |
| SQLite | OK for dev | Switch to PostgreSQL for production |
| HTTPS | **Add reverse proxy** | Use nginx/Caddy for TLS termination |
| CORS | Configurable | Set `CORS_ORIGINS` to exact domains in production |

---

## 13. Performance Considerations

### Database

| Optimization | Where Applied |
|-------------|-------------|
| Window function subqueries (avoid N+1) | `sensors.py`, `dashboard.py`, `alerts_timeline.py` |
| Lazy-loading model (train once, persist) | `risk_predictor.py`, `enhanced_predictor.py` |
| File-based caching | `satellite.py` (satellite data cache) |
| Connection pooling | SQLAlchemy engine (default pool) |

### Frontend

| Optimization | Where Applied |
|-------------|-------------|
| Code splitting (manual chunks) | `vite.config.ts` (vendor-react, vendor-charts, vendor-maps) |
| JWT session restore | `App.tsx` (avoid re-login on page refresh) |
| Axios interceptor | `api.ts` (one interceptor, not per-request) |
| Error boundary | `ErrorBoundary.tsx` (prevent full-page crash) |

### ML Model

| Optimization | Where Applied |
|-------------|-------------|
| Singleton pattern | `get_predictor()` — one instance per process |
| Joblib persistence | Model saved to disk after first training |
| Lazy loading | Model only trains on first prediction request |
| Rule-based fallback | If ML fails, heuristic model provides predictions |

---

## 14. Key Design Decisions

### 1. FastAPI serves the frontend (no separate web server)

**Decision:** In production, FastAPI serves both the API and the built React SPA.

**Rationale:** Simplifies deployment — one container, one port, no Nginx. The Dockerfile builds the frontend and FastAPI's `StaticFiles` serves it.

**Trade-off:** Slightly less efficient than Nginx for static files, but for the expected load (government monitoring, not high-traffic consumer app), it's perfectly adequate.

### 2. SQLite as default database

**Decision:** SQLite is the default; PostgreSQL is supported via `DATABASE_URL`.

**Rationale:** Zero-configuration setup for development and hackathon demos. For production, simply change the env var.

### 3. In-memory rate limiter (not Redis)

**Decision:** Rate limiter uses an in-memory dict, not Redis.

**Rationale:** Avoids external dependency for a single-instance deployment. For multi-instance production, would need to switch to Redis-based rate limiter.

### 4. Two ML predictors (not one)

**Decision:** Both `LandslideRiskPredictor` (RF+GB) and `EnhancedLandslidePredictor` (XGBoost) coexist.

**Rationale:** RF+GB is the stable, always-available predictor. XGBoost provides better accuracy but requires the xgboost package. Having both means the system works even if XGBoost is unavailable.

### 5. HashRouter (not BrowserRouter)

**Decision:** Frontend uses `HashRouter` instead of `BrowserRouter`.

**Rationale:** HashRouter doesn't require server-side route handling. When FastAPI serves the SPA, all routes work without additional server config. This is important for Electron and Capacitor where there's no server-side routing at all.

### 6. Window function subqueries (not SQLAlchemy relationships)

**Decision:** Uses raw SQL window functions in subqueries instead of SQLAlchemy relationship lazy-loading.

**Rationale:** Avoids the N+1 query problem when fetching "latest reading per station." A single query with `ROW_NUMBER() OVER (PARTITION BY ...)` is far more efficient than looping through stations and querying each one.
