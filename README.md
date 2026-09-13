<div align="center">

<img src="frontend/public/northstar-mark.svg" alt="TerraSentinel mark" width="120" />

# TerraSentinel

### AI-Based Early Warning & Landslide Risk Monitoring System
**North Eastern Region, India — Smart India Hackathon 2026 (SIH 2026)**

![SIH 2026](https://img.shields.io/badge/SIH-2026-green?style=for-the-badge)
![Problem ID](https://img.shields.io/badge/Problem_ID-26001-blue?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![AI/ML](https://img.shields.io/badge/AI/ML-RF+GB+XGBoost-orange?style=for-the-badge)

**Ministry of Development of North Eastern Region (MDoNER)**

</div>

---

## Table of Contents

1. [Overview](#overview)
2. [Purpose & Problem Statement](#purpose--problem-statement)
3. [Key Features](#key-features)
4. [Tech Stack](#tech-stack)
5. [Installation](#installation)
6. [Configuration](#configuration)
7. [Usage Examples](#usage-examples)
8. [Project Structure](#project-structure)
9. [Architecture Notes](#architecture-notes)
10. [Testing](#testing)
11. [Deployment](#deployment)
12. [Contributing](#contributing)
13. [License](#license)
14. [Team](#team)

---

## Overview

**TerraSentinel** is a full-stack platform for landslide early warning and risk monitoring across India's North Eastern Region (NER) — 8 states, 45 million people, and some of the highest landslide vulnerability in the world. The system combines real-time sensor data, satellite-derived terrain features, and ensemble ML models to produce actionable risk assessments, alerts, and GIS visualizations.

Built for **Smart India Hackathon 2026** (Problem ID 26001, MDoNER), the project delivers a web app, desktop (Electron), and mobile (Capacitor/Android) client from a single codebase.

### What It Does

| Capability | Description |
|---|---|
| **AI Risk Prediction** | Random Forest + Gradient Boosting ensemble (with XGBoost alternative) trained on 12,000 real NER terrain samples. Predicts 4-class risk (Low/Moderate/High/Severe) from 9 features. |
| **GIS Risk Mapping** | Interactive Leaflet map with click-to-predict, risk zone overlays, and GeoJSON/CSV export. |
| **Real-Time Alerts** | WebSocket-based alert pipeline with i18n translation, severity levels, and acknowledgment workflow. |
| **Sensor Monitoring** | CRUD for sensor stations, latest readings via optimized window-function queries (no N+1). |
| **Landslide Simulator** | 4-intensity simulation engine that creates sensor readings, risk assessments, and alerts for scenario analysis. |
| **Satellite Integration** | Real elevation, soil moisture, and NDVI data from Open-Meteo, file-cached for performance. |
| **Flood Correlation** | 19 NER districts with compound flood-landslide risk scoring (0.4×flood + 0.6×landslide). |
| **Multilingual UI** | 5 languages: English, Hindi, Bengali, Assamese, Odia. |

---

## Purpose & Problem Statement

The NER is geologically young, tectonically active, and receives extreme monsoon rainfall (Cherrapunji: 11,777 mm/year). Landslides kill dozens and displace thousands annually. The MDoNER problem statement (SIH 2026, ID 26001) calls for an AI-driven early warning system that can:

1. Predict landslide risk at any geographic coordinate in NER
2. Monitor sensor stations and trigger alerts in real time
3. Integrate satellite-derived terrain data for accuracy
4. Provide multilingual alerts to local administrators and citizens
5. Simulate landslide scenarios for preparedness planning

TerraSentinel addresses all five requirements with a production-grade architecture.

---

## Key Features

### AI/ML Engine
- **Ensemble Model**: `VotingClassifier` combining Random Forest and Gradient Boosting, trained on 12,000 real NER samples with 9 terrain/meteorological features
- **XGBoost Alternative**: `EnhancedLandslidePredictor` with XGBoost and terrain enrichment via nearest-neighbor lookup
- **Lazy-Loading**: Models are cached after first training; persisted with `joblib` across restarts
- **Rule-Based Fallback**: If ML libraries are unavailable, a heuristic model kicks in

### Backend (FastAPI)
- 11 API routers covering sensors, dashboard, alerts, reports, weather, simulator, satellite, predict, flood, ml_enhanced, and alerts_timeline
- JWT authentication (HS256, 24h expiry) with bcrypt password hashing
- Role-Based Access Control: admin, field_officer, district_admin, citizen
- In-memory rate limiting (100 req/min general, 10 req/min auth)
- WebSocket connection manager for real-time alert push
- Pydantic schema validation on all POST endpoints
- Path-traversal-protected static file serving for SPA frontend

### Frontend (React + TypeScript)
- 9 pages: Dashboard, RiskMap, Alerts, Reports, Stations, StationDetail, Simulator, SatelliteData, FloodData, DemoFlow
- Interactive Leaflet maps with click-to-predict
- Recharts-based data visualizations (trends, rankings, gauges)
- Axios API client with Electron/mobile detection and JWT token management
- Error boundary for crash recovery
- Mobile floating action button (FAB) for responsive navigation
- 5-language i18n system (150+ translation keys)

### Cross-Platform
- **Web**: Served by FastAPI (production) or Vite dev server (development)
- **Desktop**: Electron wrapper that auto-starts the Python backend
- **Mobile**: Capacitor Android wrapper with splash screen

---

## Tech Stack

| Layer | Technology | Version | Purpose |
|-------|------------|---------|---------|
| **Frontend** | React | 18 | UI framework |
| **Language** | TypeScript | 5.x | Type safety |
| **Bundler** | Vite | 5.x | Dev server + build |
| **Styling** | Tailwind CSS | 3.x | Responsive design |
| **Maps** | React-Leaflet | 4.x | GIS visualization |
| **Charts** | Recharts | 2.x | Data visualization |
| **Icons** | Lucide React | Latest | UI icons |
| **Backend** | Python FastAPI | 0.115 | REST API + WebSocket |
| **ORM** | SQLAlchemy | 2.0 | Database abstraction |
| **Database** | SQLite | 3.x | Dev database (PostgreSQL for prod) |
| **AI/ML** | scikit-learn | 1.x | RF + GB ensemble |
| **AI/ML** | XGBoost | 2.x | Enhanced predictor |
| **Data** | pandas + numpy | Latest | Data manipulation |
| **Caching** | joblib | Latest | Model persistence |
| **Auth** | PyJWT + bcrypt | Latest | JWT + password hashing |
| **HTTP** | httpx | Latest | External API calls (Open-Meteo) |
| **Client** | Axios | 1.x | API client (frontend) |
| **Desktop** | Electron | 44.x | Cross-platform desktop |
| **Mobile** | Capacitor | 6.x | Android wrapper |
| **Testing** | pytest + TestClient | Latest | 75 tests (35 API + 40 E2E) |
| **Container** | Docker | Latest | Deployment |

---

## Installation

### Prerequisites

- **Python** 3.12 or later
- **Node.js** 18 or later (22 recommended)
- **npm** 9+ or **pnpm**
- **Git**

### Option 1: One-Command Setup (Windows)

Double-click `start.bat` in the project root. It creates the backend environment,
installs dependencies, builds the frontend, and starts the server on port 8000.

### Option 2: Manual Setup

```bash
# 1. Clone the repository
cd GeoShield

# 2. Backend setup
cd backend
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate        # Linux/Mac
# venv\Scripts\activate         # Windows (PowerShell)
# venv/Scripts/activate         # Windows (Git Bash)

pip install -r requirements.txt

# 3. Start the backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 4. Frontend setup (separate terminal)
cd frontend
npm install
npm run dev    # Dev server at http://localhost:5173
```

### Option 4: Docker

```bash
docker build -t geoshield .
docker run -p 8000:8000 geoshield
```

### Verify Installation

Open `http://localhost:8000` — you should see the TerraSentinel login page.

**Demo credentials:**

| Email | Password | Role |
|-------|----------|------|
| `admin@geoshield.gov.in` | `admin123` | admin |
| `field@geoshield.gov.in` | `field123` | field_officer |
| `district@geoshield.gov.in` | `district123` | district_admin |
| `citizen@geoshield.gov.in` | `citizen123` | citizen |

---

## Configuration

All configuration is driven by environment variables via a `.env` file in `backend/.env`. The application loads it automatically at startup.

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite:///./geoshield.db` | SQLAlchemy database URL. Use `postgresql://user:pass@host:5432/dbname` for production. |
| `JWT_SECRET` | _(set in .env)_ | Secret key for JWT token signing (HS256). **Change this in production.** |
| `JWT_EXPIRY_HOURS` | `24` | Token lifetime in hours. |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:8000` | Comma-separated allowed origins. |
| `LOG_LEVEL` | `INFO` | Python logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `ENABLE_DEMO_USERS` | `false` | If `true`, enables the four in-memory demo users. Set to `true` only for an explicitly configured demo deployment. |

### Render deployment

For the current demo deployment, set these Render environment variables explicitly:

```text
ENVIRONMENT=development
DATABASE_URL=sqlite:///./geoshield.db
JWT_SECRET=<generate a unique random secret>
ENABLE_DEMO_USERS=true
DEMO_ADMIN_PASSWORD=<strong unique password>
DEMO_FIELD_PASSWORD=<strong unique password>
DEMO_DISTRICT_PASSWORD=<strong unique password>
DEMO_CITIZEN_PASSWORD=<strong unique password>
```

`ENABLE_DEMO_USERS=true` is required because the current application has no
database-backed user authentication; setting it to `false` makes every login
fail with no account available. Do not enable demo users for a real production
deployment. Instead, keep `ENABLE_DEMO_USERS=false`, use a managed PostgreSQL
`DATABASE_URL`, and add a database-backed authentication provider before
exposing the service to users.

### Example `.env` File

```env
DATABASE_URL=sqlite:///./geoshield.db
JWT_SECRET=your-super-secret-key-change-me
JWT_EXPIRY_HOURS=24
CORS_ORIGINS=http://localhost:5173,http://localhost:8000,http://127.0.0.1:5173
LOG_LEVEL=INFO
ENABLE_DEMO_USERS=true
```

### Frontend Configuration

The frontend detects the API URL automatically:
- **Development**: Proxied through Vite to `http://localhost:8000`
- **Electron**: Communicates with the bundled backend on `localhost:8000`
- **Production (web)**: Same origin (frontend served by FastAPI)

No additional frontend `.env` is required for standard operation.

### Vite Proxy Configuration

Defined in `frontend/vite.config.ts`:

```typescript
server: {
  proxy: {
    '/api': 'http://localhost:8000',
    '/ws': { target: 'ws://localhost:8000', ws: true },
  }
}
```

---

## Usage Examples

### 1. Login and Get a JWT Token

```bash
curl -X POST http://localhost:8000/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@geoshield.gov.in", "password": "admin123"}'
```

Response:
```json
{
  "access_token": "eyJhbGciOi...",
  "token_type": "bearer",
  "role": "admin"
}
```

### 2. Fetch Dashboard Stats

```bash
curl http://localhost:8000/api/dashboard/stats \
  -H "Authorization: Bearer <your-token>"
```

### 3. Get All Sensor Stations

```bash
curl http://localhost:8000/api/sensors/stations \
  -H "Authorization: Bearer <your-token>"
```

### 4. Predict Risk at a Location (Click-to-Predict)

```bash
curl -X POST http://localhost:8000/api/predict \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "lat": 25.5788,
    "lon": 91.8933,
    "rainfall": 120,
    "soil_moisture": 65,
    "slope": 35,
    "elevation": 1500
  }'
```

Response:
```json
{
  "risk_level": "HIGH",
  "risk_score": 78.3,
  "confidence": 0.82,
  "contributing_factors": ["steep slope", "high rainfall", "elevated terrain"]
}
```

### 5. Run a Landslide Simulation

```bash
curl -X POST http://localhost:8000/api/simulator/simulate \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "station_id": 1,
    "intensity": "critical"
  }'
```

### 6. Subscribe to Real-Time Alerts via WebSocket

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/alerts');
ws.onmessage = (event) => {
  const alert = JSON.parse(event.data);
  console.log(`[${alert.severity}] ${alert.message}`);
};
```

### 7. Export Risk Zones as GeoJSON

```bash
curl http://localhost:8000/api/predict/risk-zones/export \
  -H "Authorization: Bearer <your-token>" \
  -o risk_zones.geojson
```

---

## Project Structure

```
GeoShield/
├── README.md                              # This file
├── BACKEND.md                             # Backend module documentation
├── FRONTEND.md                            # Frontend module documentation
├── ARCHITECTURE.md                        # System architecture notes
├── API_REFERENCE.md                       # Full API endpoint reference
├── GODLY_PROMPT.md                        # Codebase audit & fix prompt
├── Dockerfile                             # Docker deployment
├── start.bat                              # Windows one-click launcher
├── package.json                           # Electron root config
├── electron/
│   ├── main.js                            # Electron main process
│   └── preload.js                         # Secure IPC bridge
│
├── backend/                               # Python FastAPI backend
│   ├── app/
│   │   ├── main.py                        # App entry, CORS, WS, SPA serving
│   │   ├── auth.py                        # JWT auth, bcrypt, RBAC
│   │   ├── database.py                    # SQLAlchemy engine/session
│   │   ├── models.py                      # 8 SQLAlchemy ORM models
│   │   ├── schemas.py                     # Pydantic validation schemas
│   │   ├── seed_data.py                   # NER data seeder
│   │   ├── utils.py                       # Shared utilities (utcnow, etc.)
│   │   ├── ai_engine/
│   │   │   ├── risk_predictor.py          # RF + GB ensemble predictor
│   │   │   ├── enhanced_predictor.py      # XGBoost + terrain enrichment
│   │   │   └── terrain_lookup.py          # Nearest-neighbor terrain data
│   │   ├── middleware/
│   │   │   └── rate_limiter.py            # In-memory rate limiter
│   │   └── routers/
│   │       ├── sensors.py                 # Station CRUD + readings
│   │       ├── dashboard.py               # Stats, heatmap, trends
│   │       ├── alerts.py                  # Alert management + i18n
│   │       ├── alerts_timeline.py         # Chronological alert timeline
│   │       ├── reports.py                 # Citizen reports + roads + villages
│   │       ├── weather.py                 # Current weather + forecast
│   │       ├── simulator.py               # Landslide simulator
│   │       ├── satellite.py               # Real satellite data (Open-Meteo)
│   │       ├── predict.py                 # Click-to-predict + export
│   │       ├── flood.py                   # Flood risk + correlation
│   │       └── ml_enhanced.py             # Enhanced ML routes + risk grid
│   ├── requirements.txt                   # Python dependencies
│   ├── .env                               # Environment config
│   └── tests/
│       ├── test_api.py                    # 35 unit tests
│       └── test_e2e.py                    # 40 integration tests
│
├── frontend/                              # React + TypeScript frontend
│   ├── src/
│   │   ├── App.tsx                        # Router + Auth + Layout
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx              # 3-tab dashboard with charts
│   │   │   ├── RiskMap.tsx                # Leaflet map + click-to-predict
│   │   │   ├── Alerts.tsx                 # Alert timeline + history
│   │   │   ├── Reports.tsx                # Citizen reports management
│   │   │   ├── Stations.tsx               # Station list
│   │   │   ├── StationDetail.tsx          # Station deep dive
│   │   │   ├── Simulator.tsx              # Landslide simulator UI
│   │   │   ├── SatelliteData.tsx          # Satellite metrics
│   │   │   ├── FloodData.tsx              # 19 districts + correlation
│   │   │   └── DemoFlow.tsx               # 8-step judge demo guide
│   │   ├── components/
│   │   │   ├── ErrorBoundary.tsx          # Crash recovery
│   │   │   └── MobileFAB.tsx              # Mobile navigation
│   │   ├── services/
│   │   │   └── api.ts                     # Axios client (45 endpoints)
│   │   └── i18n/
│   │       └── translations.ts           # 5 languages, 150+ keys
│   ├── package.json                       # Node dependencies
│   ├── vite.config.ts                     # Vite config + proxy
│   ├── tsconfig.json                      # TypeScript config
│   └── tailwind.config.js                 # Tailwind theme
│
├── datasets/                              # Data sources
│   ├── processed/
│   │   ├── real_satellite_data.json        # Live Open-Meteo data
│   │   ├── real_ner_training_data.csv      # 12,000 training samples
│   │   └── ner_landslide_events.csv        # Historical events
│   └── raw/
│       ├── ner_historical_landslides.csv   # 44 events (2011-2024)
│       ├── nasa_landslide_catalog.csv      # NASA GLC
│       └── india_district_rainfall.csv     # IMD rainfall
│
└── .vscode/
    ├── launch.json                         # 3 debug configs + Full Stack
    └── tasks.json                          # 5 build/run tasks
```

---

## Architecture Notes

For a detailed system architecture diagram, data flow, and deployment patterns, see **[ARCHITECTURE.md](./ARCHITECTURE.md)**.

**High-level flow:**

```
Browser / Electron / Android
        │
        ▼
   React SPA (Vite/Vite SSR)
        │  Axios / WebSocket
        ▼
   FastAPI (uvicorn :8000)
    ├── 11 API Routers (REST)
    ├── WebSocket ConnectionManager
    ├── Rate Limiter Middleware
    └── Auth Middleware (JWT)
        │
        ├── SQLAlchemy ORM ──▶ SQLite / PostgreSQL
        │
        └── AI Engine
             ├── risk_predictor.py (RF + GB ensemble)
             ├── enhanced_predictor.py (XGBoost)
             └── terrain_lookup.py (nearest-neighbor)
                    │
                    └── datasets/processed/*.csv
```

---

## Testing

The project includes 75 automated tests:

### Run All Tests

```bash
cd backend
source venv/bin/activate    # or venv\Scripts\activate on Windows
python -m pytest tests/ -v
```

### Run Unit Tests Only

```bash
python -m pytest tests/test_api.py -v
```

### Run E2E Tests Only

```bash
python -m pytest tests/test_e2e.py -v
```

### Test Categories

| Suite | File | Tests | Coverage |
|-------|------|-------|----------|
| Unit | `tests/test_api.py` | 35 | API endpoints, auth, validation |
| E2E | `tests/test_e2e.py` | 40 | Full flow: login → dashboard → simulate → alerts → ML predict |

### VS Code Integration

Use the pre-configured debug profiles in `.vscode/launch.json`:
- **Backend FastAPI Debug** — Debug the FastAPI server with breakpoints
- **Frontend Vite Dev** — Debug the React frontend
- **Backend Tests (pytest)** — Debug tests with breakpoints
- **Full Stack** — Compound config that launches both backend and frontend

---

## Deployment

### Docker (Recommended for Production)

```bash
docker build -t geoshield .
docker run -d -p 8000:8000 --name geoshield geoshield
```

The `Dockerfile` builds the frontend in a Node 22 stage, installs the pinned
Python dependencies in `python:3.12-slim`, and serves everything via Uvicorn.
It honors Render's injected `PORT` value and defaults to port 8000 locally.

### Railway / Render (Cloud PaaS)

The repository `Dockerfile` is the deployment source of truth. Configure the
Render service as a Docker web service; it starts Uvicorn on
`0.0.0.0:${PORT}` and serves the built frontend and API from one process.
Set Render's health check path to `/health`.

If using a native Python web service instead of Docker, use:

```text
Build command: pip install -r backend/requirements.txt && cd frontend && npm ci && npm run build
Start command: cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

For a separate frontend origin, include that exact HTTPS origin in
`CORS_ORIGINS`. Same-origin Docker deployment does not require an additional
frontend origin.

### Electron Desktop Build

```bash
# Build frontend
cd frontend && npm run build

# Package Electron app
cd .. && npm run build
```

Output: `dist/` directory with platform-specific packages (Windows `.exe`, Linux `AppImage`/`.deb`).

### Capacitor Android Build

```bash
cd frontend
npm run build
npx cap sync android
npx cap open android   # Opens Android Studio
```

---

## Contributing

### Development Workflow

1. **Fork** the repository
2. **Clone** your fork: `git clone https://github.com/<your-username>/GeoShield.git`
3. **Create a branch**: `git checkout -b feature/your-feature-name`
4. **Make changes** following the code style below
5. **Run tests**: `cd backend && python -m pytest tests/ -v`
6. **Commit** with a descriptive message:
   ```bash
   git commit -m "feat: add real-time rainfall threshold alerts"
   ```
7. **Push** and open a Pull Request

### Commit Message Convention

Use [Conventional Commits](https://www.conventionalcommits.org/):

| Prefix | Use For |
|--------|---------|
| `feat:` | New feature |
| `fix:` | Bug fix |
| `docs:` | Documentation only |
| `refactor:` | Code restructuring without behavior change |
| `test:` | Adding or fixing tests |
| `chore:` | Build, deps, config changes |

### Code Style

**Backend (Python):**
- Follow PEP 8 (line length 100)
- Type hints on all function signatures
- Docstrings on all public functions (Google style)
- Pydantic schemas for all request/response bodies

**Frontend (TypeScript/React):**
- Functional components with hooks only
- TypeScript interfaces for all API data models
- Tailwind CSS classes for styling (no inline styles)
- Named exports preferred over default exports

### Pull Request Checklist

- [ ] Tests pass (`python -m pytest tests/ -v`)
- [ ] No console errors in the frontend dev server
- [ ] New endpoints have Pydantic schemas
- [ ] New UI text is added to `i18n/translations.ts` in all 5 languages
- [ ] No hardcoded secrets or credentials committed

---

## License

This project is developed for **Smart India Hackathon 2026**. All rights reserved by the team.

---

## Team

Built by **Team TerraSentinel** for SIH 2026, Problem ID 26001 (MDoNER).

For questions, open an issue on GitHub or contact the team via the hackathon portal.
