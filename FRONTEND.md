# Frontend Documentation

This document covers every module in the `frontend/src/` directory — its responsibility, public API (components, props, functions), inputs/outputs, dependencies, and usage patterns.

---

## Table of Contents

1. [Entry Point: `App.tsx`](#1-entry-point-apptsx)
2. [Pages](#2-pages)
   - [Dashboard.tsx](#21-dashboardtsx)
   - [RiskMap.tsx](#22-riskmaptsx)
   - [Alerts.tsx](#23-alertstsx)
   - [Reports.tsx](#24-reportstsx)
   - [Stations.tsx](#25-stationstsx)
   - [StationDetail.tsx](#26-stationdetailtsx)
   - [Simulator.tsx](#27-simulatortsx)
   - [SatelliteData.tsx](#28-satellitedatatxs)
   - [FloodData.tsx](#29-flooddatatsx)
   - [DemoFlow.tsx](#210-demoflowtsx)
3. [Components](#3-components)
   - [ErrorBoundary.tsx](#31-errorboundarytsx)
   - [MobileFAB.tsx](#32-mobilefabtsx)
4. [Services: `api.ts`](#4-services-apits)
5. [i18n: `translations.ts`](#5-i18n-translationsts)
6. [Configuration](#6-configuration)
7. [Build & Deployment](#7-build--deployment)

---

## 1. Entry Point: `App.tsx`

**Path:** `frontend/src/App.tsx` (~774 lines)

**Responsibility:** Application root — defines routing (HashRouter), authentication context, login flow, main layout with sidebar navigation, and JWT session persistence.

### Key Components

#### `App` (default export)
The root component that renders either `LoginPage` or `MainLayout` based on auth state.

#### `AuthContext`
React context providing authentication state:
```typescript
interface AuthContextValue {
  user: { email: string; role: string } | null;
  login: (token: string, role: string, email: string) => void;
  logout: () => void;
  token: string | null;
}
```

#### `LoginPage`
- Detects server URL automatically (Electron vs dev vs production)
- Accepts email/password
- Calls `POST /login` on the backend
- Shows demo login buttons for quick access

#### `MainLayout`
- Sidebar navigation with icons and labels
- Language selector dropdown (5 languages)
- Renders the active route's page component
- Includes `ErrorBoundary` wrapper
- Includes `MobileFAB` for mobile navigation

### Routes

| Path | Component | Description |
|------|-----------|-------------|
| `/` | `Dashboard` | Overview stats, charts, rankings |
| `/risk-map` | `RiskMap` | Interactive Leaflet map + click-to-predict |
| `/alerts` | `Alerts` | Alert timeline and history |
| `/reports` | `Reports` | Citizen reports management |
| `/stations` | `Stations` | Station list |
| `/stations/:id` | `StationDetail` | Single station deep dive |
| `/simulator` | `Simulator` | Landslide simulation UI |
| `/satellite` | `SatelliteData` | Real satellite metrics |
| `/flood` | `FloodData` | Flood risk and correlation |
| `/demo` | `DemoFlow` | 8-step demo guide for judges |

### JWT Session Persistence

On mount, `App` checks `localStorage` for a saved JWT token. If found and valid, it restores the session without requiring re-login.

```typescript
// On login success
localStorage.setItem('geoshield_token', token);
localStorage.setItem('geoshield_role', role);

// On app mount
const savedToken = localStorage.getItem('geoshield_token');
if (savedToken) { /* restore session */ }
```

### Dependencies
- `react-router-dom` (HashRouter, Routes, Route, useNavigate)
- `lucide-react` (sidebar icons)
- `./services/api` (login API call)
- `./i18n/translations` (language context)

---

## 2. Pages

### 2.1 `Dashboard.tsx`

**Path:** `frontend/src/pages/Dashboard.tsx`

**Responsibility:** Main dashboard with 3 tabs — Overview, Risk Analysis, and Station Rankings.

#### Tabs

| Tab | Content |
|-----|---------|
| Overview | Stat cards (stations, alerts, avg risk, at-risk pop), risk distribution chart, recent alerts |
| Risk Analysis | Risk heatmap data, rainfall trend chart (Recharts LineChart), risk trend chart |
| Rankings | Top 10 at-risk stations table, state summary table |

#### API Calls
```typescript
// On mount
api.getDashboardStats();
api.getRiskHeatmap();
api.getRainfallTrend();
api.getRiskTrend();
api.getStateSummary();
api.getRecentAlerts();
```

#### Dependencies
- `recharts` (LineChart, BarChart, PieChart, ResponsiveContainer)
- `lucide-react` (icons)
- `../services/api`

---

### 2.2 `RiskMap.tsx`

**Path:** `frontend/src/pages/RiskMap.tsx`

**Responsibility:** Interactive GIS map using React-Leaflet. Supports click-to-predict, risk zone overlays, and station markers with popups.

#### Features
- Renders NER region map centered on `[25.5, 91.9]`
- Station markers color-coded by risk level
- Click anywhere on the map to get AI risk prediction
- Risk zone overlay (GeoJSON polygons)
- Station popups with latest readings

#### Click-to-Predict Flow
```typescript
const handleMapClick = async (e: LeafletMouseEvent) => {
  const { lat, lng } = e.latlng;
  const result = await api.predictRisk({ lat, lon: lng });
  // Show popup with risk_level, risk_score, contributing_factors
};
```

#### Dependencies
- `react-leaflet` (MapContainer, TileLayer, Marker, Popup, CircleMarker)
- `leaflet` (core library)
- `recharts` (mini gauge in popup)
- `../services/api`

---

### 2.3 `Alerts.tsx`

**Path:** `frontend/src/pages/Alerts.tsx`

**Responsibility:** Alert management page with timeline view, 30-day history, filtering, and acknowledgment workflow.

#### Features
- Chronological timeline of alerts (grouped by hour)
- Filter by severity (LOW/MODERATE/HIGH/SEVERE) and status (ACTIVE/ACKNOWLEDGED/RESOLVED)
- Acknowledge/Resolve buttons (role-gated)
- Alert statistics summary cards
- 30-day alert history chart

#### API Calls
```typescript
api.getAlertTimeline({ hours: 72 });
api.getAlertHistory({ page: 1, limit: 50 });
api.getAlertStats();
api.acknowledgeAlert(id);    // field_officer+
api.resolveAlert(id);         // district_admin+
```

#### Dependencies
- `recharts` (timeline chart)
- `lucide-react` (status icons)
- `../services/api`

---

### 2.4 `Reports.tsx`

**Path:** `frontend/src/pages/Reports.tsx`

**Responsibility:** Citizen reports management — submit, view, verify, and dismiss reports. Also shows road statuses and village data.

#### Features
- Report submission form (type, location, description, optional photo)
- Report list with filter by type and status
- Verify/Dismiss buttons (district_admin+)
- Road status table
- Village list with risk levels

#### API Calls
```typescript
api.getCitizenReports({ status, type });
api.createReport(formData);
api.verifyReport(id);
api.dismissReport(id);
api.getRoadStatuses();
api.getVillages();
```

#### Dependencies
- `lucide-react` (form and status icons)
- `../services/api`

---

### 2.5 `Stations.tsx`

**Path:** `frontend/src/pages/Stations.tsx`

**Responsibility:** Station list page with search and filtering.

#### Features
- Searchable, filterable table of all sensor stations
- Columns: name, state, district, type, status, latest risk
- Click a station to navigate to `/stations/:id`
- Filter by state, district, status, type

#### API Calls
```typescript
api.getStations({ state, district, status });
api.getLatestReadings();
```

---

### 2.6 `StationDetail.tsx`

**Path:** `frontend/src/pages/StationDetail.tsx`

**Responsibility:** Deep dive into a single station — sensor charts, AI risk gauge, weather data, contributing factors.

#### Features
- Station metadata card (location, elevation, type, status)
- Sensor readings chart (rainfall, soil moisture, temperature over 7 days)
- AI risk gauge (circular progress 0-100)
- Risk assessment history
- Weather data card
- Contributing factors list
- Recommendation text

#### API Calls
```typescript
api.getStation(id);
api.getStationReadings(id, { days: 7 });
api.getRiskAssessments(id);
api.getWeather({ station_id: id });
```

#### Dependencies
- `recharts` (LineChart, RadialBarChart)
- `lucide-react`

---

### 2.7 `Simulator.tsx`

**Path:** `frontend/src/pages/Simulator.tsx`

**Responsibility:** Landslide simulation UI — select a station, choose intensity, run simulation, view results.

#### Features
- Station selector dropdown
- Intensity selector (Minor, Moderate, Major, Critical) with visual indicators
- "Run Simulation" button (admin only)
- Results display: risk score gauge, generated alerts, affected population
- Batch simulation option (run across all stations)
- Reset button to clear simulated data

#### API Calls
```typescript
api.simulate({ station_id, intensity });
api.batchSimulate({ intensity });
api.resetSimulation();
```

#### Dependencies
- `recharts` (results gauge)
- `lucide-react`

---

### 2.8 `SatelliteData.tsx`

**Path:** `frontend/src/pages/SatelliteData.tsx`

**Responsibility:** Display real satellite-derived metrics (elevation, soil moisture, NDVI) for NER locations.

#### Features
- Summary cards: avg elevation, avg soil moisture, avg NDVI for NER
- Location comparison table (e.g., Tawang 2791m vs Agartala 12m)
- Risk zones with composite scoring
- Map preview with risk overlays

#### API Calls
```typescript
api.getSatelliteData();
api.getSatelliteSummary();
api.getSatelliteRiskZones();
```

---

### 2.9 `FloodData.tsx`

**Path:** `frontend/src/pages/FloodData.tsx`

**Responsibility:** Flood risk data for 19 NER districts with flood-landslide correlation analysis.

#### Features
- District table with flood risk, historical events, rivers
- Flood summary cards
- Scatter plot of flood risk vs landslide risk (correlation)
- Compound risk indicator

#### API Calls
```typescript
api.getFloodData();
api.getFloodSummary();
api.getFloodCorrelation();
```

#### Dependencies
- `recharts` (ScatterChart)

---

### 2.10 `DemoFlow.tsx`

**Path:** `frontend/src/pages/DemoFlow.tsx`

**Responsibility:** 8-step guided demo flow designed for hackathon judges. Walks through the key features in a specific order with timing guidance.

#### Steps

| Step | Duration | Action |
|------|----------|--------|
| 1 | 30s | Dashboard overview |
| 2 | 30s | Risk Map + click-to-predict |
| 3 | 30s | Run a simulation |
| 4 | 30s | Satellite data |
| 5 | 30s | Switch language |
| 6 | 30s | Station deep dive |
| 7 | 30s | Alerts timeline |
| 8 | 30s | Flood correlation |

---

## 3. Components

### 3.1 `ErrorBoundary.tsx`

**Path:** `frontend/src/components/ErrorBoundary.tsx`

**Responsibility:** React error boundary that catches unhandled render errors and shows a fallback UI instead of a white screen.

#### Props
```typescript
interface ErrorBoundaryProps {
  children: React.ReactNode;
  fallback?: React.ReactNode;  // Optional custom fallback
}
```

#### Fallback UI
Shows a card with:
- Error message
- "Reload Page" button
- "Go to Dashboard" button

#### Usage
```tsx
<ErrorBoundary>
  <MainLayout />
</ErrorBoundary>
```

---

### 3.2 `MobileFAB.tsx`

**Path:** `frontend/src/components/MobileFAB.tsx`

**Responsibility:** Floating action button for mobile navigation. Shows a quick-access menu of key pages when tapped.

#### Features
- Visible only on screens < 768px (Tailwind `md:` breakpoint)
- Expands to show navigation shortcuts
- Icons from `lucide-react`

#### Usage
```tsx
<MobileFAB />
// Rendered inside MainLayout
```

---

## 4. Services: `api.ts`

**Path:** `frontend/src/services/api.ts` (~445 lines)

**Responsibility:** Centralized Axios HTTP client and TypeScript interfaces for all backend API calls.

### Configuration

```typescript
const api = axios.create({
  baseURL: getApiBaseURL(),  // Auto-detects: Electron → localhost:8000, Dev → same origin
  timeout: 30000,
});

// JWT token interceptor
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('geoshield_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
```

### Environment Detection

```typescript
function getApiBaseURL(): string {
  // Electron: backend runs on localhost:8000
  if (window.electronAPI) return 'http://localhost:8000';
  // Dev: Vite proxy handles /api → localhost:8000
  if (import.meta.env.DEV) return '';
  // Production: same origin (FastAPI serves frontend)
  return '';
}
```

### TypeScript Interfaces

```typescript
interface Station { id: number; name: string; state: string; ... }
interface SensorReading { timestamp: string; rainfall_mm: number; ... }
interface RiskAssessment { risk_level: string; risk_score: number; ... }
interface Alert { id: number; severity: string; title: string; status: string; ... }
interface CitizenReport { id: number; report_type: string; status: string; ... }
interface WeatherData { temperature: number; rainfall: number; ... }
interface SatelliteData { elevation: number; soil_moisture: number; ndvi: number; ... }
interface FloodData { district: string; flood_risk: number; events: number; ... }
interface PredictionResult { risk_level: string; risk_score: number; confidence: number; ... }
```

### API Functions (45 endpoints)

| Category | Functions |
|----------|-----------|
| **Auth** | `login(email, password)` |
| **Dashboard** | `getDashboardStats()`, `getRiskHeatmap()`, `getRainfallTrend()`, `getRiskTrend()`, `getStateSummary()` |
| **Sensors** | `getStations()`, `getStation(id)`, `getStationReadings(id)`, `getLatestReadings()`, `createStation()`, `updateStation()`, `deleteStation()` |
| **Alerts** | `getAlerts()`, `getAlertTimeline()`, `getAlertHistory()`, `getAlertStats()`, `createAlert()`, `acknowledgeAlert(id)`, `resolveAlert(id)` |
| **Reports** | `getCitizenReports()`, `createReport()`, `verifyReport(id)`, `dismissReport(id)`, `getRoadStatuses()`, `getVillages()` |
| **Weather** | `getCurrentWeather()`, `getForecast()` |
| **Simulator** | `simulate()`, `batchSimulate()`, `resetSimulation()` |
| **Satellite** | `getSatelliteData()`, `getSatelliteSummary()`, `getSatelliteRiskZones()` |
| **Predict** | `predictRisk()`, `exportRiskZonesGeoJSON()`, `exportRiskCSV()` |
| **Flood** | `getFloodData()`, `getFloodSummary()`, `getFloodCorrelation()` |
| **ML** | `getMLHealth()`, `getRiskGrid()`, `getDistrictRisk()`, `mlPredict()`, `mlBatchPredict()`, `trainModel()` |

### Usage

```typescript
import { api } from '../services/api';

// In a component
const [stations, setStations] = useState<Station[]>([]);

useEffect(() => {
  api.getStations().then(res => setStations(res.data));
}, []);
```

---

## 5. i18n: `translations.ts`

**Path:** `frontend/src/i18n/translations.ts`

**Responsibility:** Internationalization system supporting 5 languages with 150+ translation keys.

### Supported Languages

| Language | Code | Script |
|----------|------|--------|
| English | `en` | Latin |
| Hindi | `hi` | Devanagari |
| Bengali | `bn` | Bengali |
| Assamese | `as` | Bengali (Assamese) |
| Odia | `or` | Odia |

### Usage

```typescript
import { useTranslation } from '../i18n/translations';

function MyComponent() {
  const { t, lang, setLang } = useTranslation();

  return (
    <div>
      <h1>{t('dashboard.title')}</h1>
      <button onClick={() => setLang('hi')}>हिंदी</button>
    </div>
  );
}
```

### Translation Key Categories

| Category | Example Keys | Count |
|----------|-------------|-------|
| Navigation | `nav.dashboard`, `nav.risk_map`, `nav.alerts` | 15 |
| Dashboard | `dashboard.title`, `dashboard.stats.stations`, `dashboard.charts.rainfall` | 30 |
| Alerts | `alerts.title`, `alerts.severity.high`, `alerts.acknowledge` | 20 |
| Map | `map.click_to_predict`, `map.risk_level`, `map.contributing_factors` | 15 |
| Reports | `reports.submit`, `reports.type.landslide`, `reports.verify` | 15 |
| Simulator | `simulator.intensity`, `simulator.run`, `simulator.results` | 12 |
| Common | `common.loading`, `common.error`, `common.save`, `common.cancel` | 20 |
| Stations | `stations.title`, `stations.detail.readings`, `stations.risk` | 15 |
| Satellite | `satellite.elevation`, `satellite.soil_moisture`, `satellite.ndvi` | 8 |

---

## 6. Configuration

### `vite.config.ts`

```typescript
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',    // API proxy
      '/ws': { target: 'ws://localhost:8000', ws: true },  // WebSocket proxy
    }
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-charts': ['recharts'],
          'vendor-maps': ['leaflet', 'react-leaflet'],
        }
      }
    }
  }
});
```

### `tsconfig.json`

Standard Vite React TypeScript config with strict mode, path aliases (`@/*` → `src/*`), and JSX preservation.

### `tailwind.config.js`

Custom theme with:
- Extended color palette (risk-level colors)
- Custom breakpoints
- Dark mode support (`class` strategy)

---

## 7. Build & Deployment

### Development

```bash
cd frontend
npm install
npm run dev    # http://localhost:5173 (with HMR)
```

### Production Build

```bash
npm run build  # Outputs to frontend/dist/
```

The built files are served by FastAPI in production (no separate web server needed).

### Electron Build

```bash
# From project root
npm run build    # Builds frontend + packages Electron app
# Output: dist/ with platform-specific binaries
```

### Capacitor (Android) Build

```bash
cd frontend
npm run build
npx cap sync android
npx cap open android    # Opens Android Studio for APK build
```

### Dependencies

See `frontend/package.json` for the full dependency list. Key packages:

| Package | Purpose |
|---------|---------|
| `react` (18) | UI framework |
| `react-dom` (18) | DOM rendering |
| `react-router-dom` (7) | Client-side routing |
| `axios` | HTTP client |
| `leaflet` + `react-leaflet` | GIS maps |
| `recharts` | Charts |
| `lucide-react` | Icons |
| `@capacitor/core` + `@capacitor/android` | Mobile wrapper |
| `tailwindcss` | Styling |
| `vite` | Build tool |
| `typescript` | Type checking |
