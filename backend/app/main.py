"""
TerraSentinel - Landslide Risk Intelligence and Monitoring System
Backend API Server for Smart India Hackathon 2026
"""
import os
import sys
import logging
import uuid
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import List
from contextlib import asynccontextmanager

# Load .env file from backend/ directory if present (for CLI/terminal usage)
from dotenv import load_dotenv
load_dotenv()

from app.config import settings

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Configure logging (replaces all print() calls throughout the backend)
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("northstar")

# Validate configuration at startup (raises on missing JWT_SECRET, rejects
# SQLite when ENVIRONMENT=production, warns about insecure settings).
try:
    settings.validate()
except RuntimeError as _cfg_err:
    logger.error("Configuration error: %s", _cfg_err)
    raise

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Form, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.staticfiles import StaticFiles
from starlette.responses import FileResponse
from sqlalchemy import text
from app.middleware.rate_limiter import create_rate_limiter

from app.database import engine, Base, SessionLocal, get_db
from app.routers import sensors, dashboard, alerts, reports, weather, simulator, satellite, history, predict, alerts_timeline, flood, ml_enhanced
from app.auth import authenticate_user, create_token, verify_token, get_current_user


class ConnectionManager:
    """Manages WebSocket connections with a hard cap to prevent resource exhaustion."""
    MAX_CONNECTIONS = 100

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> bool:
        """Accept a WebSocket connection. Returns False if the server is at capacity."""
        if len(self.active_connections) >= self.MAX_CONNECTIONS:
            await websocket.close(code=1013, reason="Server overloaded")
            return False
        await websocket.accept()
        self.active_connections.append(websocket)
        return True

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except WebSocketDisconnect:
                disconnected.append(connection)
            except RuntimeError:
                # Connection closed or other runtime error
                disconnected.append(connection)

        # Remove disconnected connections after iteration
        for conn in disconnected:
            self.disconnect(conn)


manager = ConnectionManager()


def _ensure_indexes():
    """Create indexes on hot columns if they do not already exist.

    ``Base.metadata.create_all`` only creates indexes for brand-new tables, so
    existing databases need the indexes added explicitly. ``CREATE INDEX IF NOT
    EXISTS`` is supported by both SQLite and PostgreSQL.
    """
    statements = [
        "CREATE INDEX IF NOT EXISTS ix_sensor_stations_state ON sensor_stations (state)",
        "CREATE INDEX IF NOT EXISTS ix_sensor_readings_timestamp ON sensor_readings (timestamp)",
        "CREATE INDEX IF NOT EXISTS ix_risk_assessments_timestamp ON risk_assessments (timestamp)",
        "CREATE INDEX IF NOT EXISTS ix_risk_assessments_risk_level ON risk_assessments (risk_level)",
        "CREATE INDEX IF NOT EXISTS ix_risk_assessments_model_version ON risk_assessments (model_version)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_created_at ON alerts (created_at)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_status ON alerts (status)",
        "CREATE INDEX IF NOT EXISTS ix_alerts_risk_level ON alerts (risk_level)",
        "CREATE INDEX IF NOT EXISTS ix_citizen_reports_status ON citizen_reports (status)",
        "CREATE INDEX IF NOT EXISTS ix_citizen_reports_created_at ON citizen_reports (created_at)",
        "CREATE INDEX IF NOT EXISTS ix_weather_data_timestamp ON weather_data (timestamp)",
        "CREATE INDEX IF NOT EXISTS ix_road_status_status ON road_status (status)",
        "CREATE INDEX IF NOT EXISTS ix_villages_risk_zone ON villages (risk_zone)",
    ]
    try:
        with engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))
    except Exception as e:
        logger.warning("Index creation skipped: %s", e)


def _refresh_stale_readings(db) -> None:
    """Re-anchor seed sensor_reading timestamps to the current time.

    When the application starts against a database that was seeded days or weeks
    ago, all SensorReading.timestamp values are old.  The history endpoint uses
    a 24-hour window and the dashboard "active stations" metric uses a 2-hour
    window — both return empty/zero results against stale data.

    This function checks whether the most-recent reading is older than 1 hour.
    If so, it shifts EVERY reading's timestamp forward by the exact offset needed
    to make the newest reading land at ``utcnow()``.  The 7-day spread between
    readings is preserved; only the absolute anchor moves.

    This is safe to call on every startup because:
    - It is a no-op when readings are already fresh (< 1h old).
    - It never changes sensor values, only timestamps.
    """
    # Local import required: this function is defined at module scope but
    # utcnow lives in app.utils which is only available after the full import
    # chain completes.  Using a local import avoids a NameError on first load.
    from app.utils import utcnow as _utcnow
    from app.models import SensorReading
    from datetime import timedelta

    try:
        newest = (
            db.query(SensorReading.timestamp)
            .order_by(SensorReading.timestamp.desc())
            .first()
        )
        if newest is None:
            return  # No readings at all — seed hasn't run yet

        newest_ts = newest[0]
        now = _utcnow()
        age_hours = (now - newest_ts).total_seconds() / 3600

        if age_hours < 1.0:
            logger.info("Sensor readings are fresh (newest is %.1fh old). No refresh needed.", age_hours)
            return

        # Shift all readings forward so the newest lands at now.
        offset_secs = int((now - newest_ts).total_seconds())
        logger.info(
            "Sensor readings are stale (newest is %.1fh old). "
            "Re-anchoring timestamps forward by %.1fh.",
            age_hours,
            offset_secs / 3600,
        )
        # Use julianday arithmetic — universally supported by SQLite.
        # julianday() returns a floating-point day count; dividing seconds by
        # 86400 converts the offset to fractional days.
        db.execute(
            text(
                "UPDATE sensor_readings "
                "SET timestamp = datetime(julianday(timestamp) + :offset_days)"
            ),
            {"offset_days": offset_secs / 86400.0},
        )
        db.commit()
        logger.info("Sensor reading timestamps refreshed successfully.")
    except Exception as exc:
        logger.warning("Could not refresh stale reading timestamps: %s", exc)
        db.rollback()


def init_database():
    """Create database tables and seed initial data.

    Uses Alembic Python API for production (PostgreSQL), create_all for local dev (SQLite).
    """
    database_url = os.getenv("DATABASE_URL", "")
    if database_url and not database_url.startswith("sqlite"):
        # Production: run Alembic migrations via Python API (not subprocess)
        try:
            from alembic.config import Config
            from alembic import command
            alembic_ini = os.path.join(os.path.dirname(__file__), "..", "alembic.ini")
            alembic_cfg = Config(alembic_ini)
            command.upgrade(alembic_cfg, "head")
            logger.info("Alembic migrations applied")
        except Exception as e:
            logger.warning(f"Alembic failed: {e}, falling back to create_all")
            Base.metadata.create_all(bind=engine)
    else:
        # Development: create_all for instant setup
        Base.metadata.create_all(bind=engine)

    # Add indexes to existing tables (create_all does not alter existing tables).
    _ensure_indexes()

    db = SessionLocal()
    try:
        from app.models import SensorStation
        if db.query(SensorStation).count() == 0:
            from app.seed_data import seed_database
            seed_database()
        else:
            logger.info("Database already seeded, skipping.")
            # FIX QA-002 / QA-005: If all sensor readings are older than 25 hours,
            # the 24h history window and the 2h "active stations" window will always
            # return empty results, making the history chart blank and active_stations
            # appear as 0.  Roll the timestamps of existing seed readings forward so
            # that they remain relative to the current time, preserving the full 7-day
            # spread of historical data while keeping recent readings in window.
            _refresh_stale_readings(db)
    finally:
        db.close()
    logger.info("Database ready")


def _check_satellite_freshness() -> None:
    """Log a warning when the cached satellite data is older than 6 hours.

    Called once from the lifespan hook — NOT from init_database — so the check
    only fires a single time per server start, never on the import-time fallback.
    """
    # Auto-refresh satellite data if stale (>6 hours old)
    try:
        import json as _json
        from datetime import timedelta as _td
        sat_path = os.path.join(os.path.dirname(__file__), "..", "..", "datasets", "processed", "real_satellite_data.json")
        if os.path.exists(sat_path):
            with open(sat_path) as f:
                sat_data = _json.load(f)
            if sat_data:
                last_update = sat_data[0].get("last_updated", "")
                if last_update:
                    try:
                        last_dt = datetime.fromisoformat(last_update)
                        if datetime.now(timezone.utc).replace(tzinfo=None) - last_dt > _td(hours=6):
                            logger.info("Satellite data stale (>6h), run 'python datasets/download_real_data.py' to refresh")
                        else:
                            logger.info(f"Satellite data fresh (updated {last_update})")
                    except (ValueError, TypeError):
                        pass
    except Exception as e:
        logger.warning(f"Satellite check skipped: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database during app startup (Fix 2.3)."""
    init_database()
    # Satellite freshness check runs once here — NOT inside init_database — so
    # it fires exactly once per server start regardless of the import-time
    # fallback init call below.
    _check_satellite_freshness()
    logger.info(
        "Rate limiter mode: %s",
        f"redis ({settings.redis_url})" if settings.redis_url else "in-memory (single-worker only)",
    )
    
    # Pre-warm ML model
    try:
        from app.ai_engine.risk_predictor import get_predictor
        get_predictor()
        logger.info("✅ ML Model successfully pre-warmed in memory")
    except Exception as e:
        logger.warning(f"Failed to pre-warm ML model during startup (fallback will be used): {e}")

    yield


# Also initialize at import time, wrapped in try/except so the module never
# crashes if the DB is unavailable (addresses audit concern 2.3). The lifespan
# call above is the primary init; this is a backward-compatibility fallback for
# scripts and tests that import app.main directly.
try:
    init_database()
except Exception as e:
    logger.warning(f"Database init at import time failed (will retry in lifespan): {e}")


FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))

# --- CORS: environment-driven origin list (from centralized settings) ---
ALLOWED_ORIGINS = settings.cors_origins

app = FastAPI(
    title="TerraSentinel API",
    description="Landslide Risk Intelligence and Monitoring System for NER",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(create_rate_limiter)


# --- Request size limit middleware (prevents memory exhaustion from huge bodies) ---
@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.max_request_size:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body too large"},
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})
    return await call_next(request)


# --- Security headers middleware (Fix 1.6) ---
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        # Map tiles / remote images
        "img-src 'self' data: blob: https:; "
        # 'unsafe-inline' is required for React inline styles + Leaflet runtime
        # styles; the two remote origins host the Leaflet stylesheet and the
        # Inter webfont stylesheet declared in index.html.
        "style-src 'self' 'unsafe-inline' https://unpkg.com https://fonts.googleapis.com; "
        # Production bundles are external files only — no inline script needed,
        # so 'unsafe-inline' is deliberately omitted here (main XSS mitigation).
        "script-src 'self'; "
        "font-src 'self' data: https://fonts.gstatic.com; "
        "connect-src 'self' https://api.open-meteo.com https://*.tile.openstreetmap.org wss: ws:; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )
    return response


# --- Global exception handlers (Fix 2.7) ---
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    error_id = str(uuid.uuid4())
    logger.error(f"Unhandled exception [{error_id}]: {exc}\n{traceback.format_exc()}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error_id": error_id},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation error", "errors": exc.errors()},
    )


app.include_router(sensors.router)
app.include_router(dashboard.router)
app.include_router(alerts.router)
app.include_router(reports.router)
app.include_router(weather.router)
app.include_router(simulator.router)
app.include_router(satellite.router)
app.include_router(history.router)
app.include_router(predict.router)
app.include_router(alerts_timeline.router)
app.include_router(flood.router)
app.include_router(ml_enhanced.router)


# --- Health check with dependency verification (Fix 5.2, Fix 2.1) ---
@app.get("/health", response_class=JSONResponse)
@app.get("/api/health", response_class=JSONResponse)
def health_check(db: Session = Depends(get_db)):
    checks = {"api": "healthy"}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception:
        checks["database"] = "unhealthy"
    try:
        from app.ai_engine.risk_predictor import get_predictor
        get_predictor()
        checks["ml_model"] = "healthy"
    except Exception:
        checks["ml_model"] = "unhealthy"
    all_healthy = all(v == "healthy" for v in checks.values())
    return JSONResponse(
        content={
            "status": "healthy" if all_healthy else "degraded",
            "checks": checks,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        status_code=200 if all_healthy else 503,
    )


@app.post("/api/auth/login")
def login(email: str = Form(...), password: str = Form(...)):
    user = authenticate_user(email, password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_token(user)
    return {
        "token": token,
        "user": {
            "email": user["email"],
            "name": user["name"],
            "role": user["role"],
        },
    }


@app.post("/api/auth/refresh")
def refresh_token(user: dict = Depends(get_current_user)):
    """Issue a new JWT with extended expiry from a valid (non-expired) token.

    FIX QA-001: get_current_user() returns the raw decoded JWT payload, which
    stores the email under the RFC-7519 'sub' claim, not 'email'.  create_token()
    expects a dict with an 'email' key, so we remap the payload before passing it.
    """
    user_data = {
        "email": user.get("sub") or user.get("email", ""),
        "name": user.get("name", ""),
        "role": user.get("role", ""),
    }
    new_token = create_token(user_data)
    return {
        "token": new_token,
        "user": {
            "email": user_data["email"],
            "name": user_data["name"],
            "role": user_data["role"],
        },
    }


# Roles allowed to receive alert streams (any authenticated stakeholder).
_WS_ALLOWED_ROLES = {"admin", "district_admin", "field_officer", "citizen"}


def _ws_role_is_allowed(token: str) -> bool:
    """Verify a WebSocket JWT and enforce role-based access.

    Returns True only for tokens that are valid AND whose role is in the
    allowed set. Verifying the token here additionally enforces the issuer,
    audience and expiry checks from ``verify_token``.
    """
    try:
        payload = verify_token(token)
    except HTTPException:
        return False
    return payload.get("role") in _WS_ALLOWED_ROLES


# --- WebSocket with JWT authentication + RBAC (Fix 1.4, security hardening) ---
@app.websocket("/ws/alerts/{district}")
async def websocket_alerts(websocket: WebSocket, district: str = "all"):
    """District-scoped WebSocket for real-time alert broadcasting."""
    # Extract token from query param (browsers can't set Authorization header on WS)
    token = websocket.query_params.get("token")
    if not token or not _ws_role_is_allowed(token):
        await websocket.close(code=4001, reason="Authentication required")
        return
    if not await manager.connect(websocket):
        return
    try:
        await websocket.send_json({"type": "connected", "district": district, "message": f"Connected to {district} alert stream"})
        while True:
            try:
                data = await websocket.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                break
            if data == "ping":
                await websocket.send_json({"type": "pong"})
            elif data.startswith("subscribe:"):
                new_district = data.split(":", 1)[1]
                await websocket.send_json({"type": "subscribed", "district": new_district})
    finally:
        manager.disconnect(websocket)


@app.websocket("/ws/alerts")
async def websocket_alerts_all(websocket: WebSocket):
    """Legacy endpoint - connects to all districts."""
    token = websocket.query_params.get("token")
    if not token or not _ws_role_is_allowed(token):
        await websocket.close(code=4001, reason="Authentication required")
        return
    if not await manager.connect(websocket):
        return
    try:
        await websocket.send_json({"type": "connected", "district": "all"})
        while True:
            try:
                data = await websocket.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                break
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    finally:
        manager.disconnect(websocket)


# Serve frontend static files
if os.path.exists(os.path.join(FRONTEND_DIR, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIR, "assets")), name="assets")

if os.path.exists(FRONTEND_DIR):
    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str):
        # Skip ALL API, WebSocket, and health routes - never return HTML for these
        if (full_path.startswith("api/") or full_path.startswith("ws")
            or full_path == "health" or full_path == "api"):
            return JSONResponse({"message": "API endpoint not found", "path": full_path}, status_code=404)
        # Path traversal protection using pathlib.resolve() (Fix 1.7)
        frontend_dir = Path(FRONTEND_DIR).resolve()
        file_path = (frontend_dir / full_path).resolve()
        try:
            file_path.relative_to(frontend_dir)
        except ValueError:
            # Resolved path escapes FRONTEND_DIR
            return JSONResponse({"message": "Not found", "version": "1.0.0"}, status_code=404)
        if file_path.is_file():
            return FileResponse(str(file_path))
        # Serve index.html for all other routes (SPA routing)
        index_path = frontend_dir / "index.html"
        if index_path.is_file():
            return FileResponse(str(index_path))
        return JSONResponse({"message": "TerraSentinel API", "version": "1.0.0"})
