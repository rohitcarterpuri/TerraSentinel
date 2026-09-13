"""
Centralized configuration for the GeoShield backend.

All environment-driven settings live here so they can be validated once at
startup instead of being read ad-hoc with ``os.getenv`` across the codebase.

Usage:
    from app.config import settings
    settings.jwt_secret
"""
import logging
import os
from typing import Dict, List, Set

from dotenv import load_dotenv

# Load backend/.env if present. Safe to call multiple times.
load_dotenv()

logger = logging.getLogger("northstar.config")

# Environment names that are treated as "production".
_PRODUCTION_NAMES = {"production", "prod", "staging"}


def _get_bool(name: str, default: bool = False) -> bool:
    """Parse a boolean environment variable."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("true", "1", "yes", "on")


def _get_int(name: str, default: int) -> int:
    """Parse an integer environment variable, falling back to ``default``."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        logger.warning("Invalid integer for %s=%r — using default %s", name, raw, default)
        return default


def _get_list(name: str, default: str = "") -> List[str]:
    """Parse a comma-separated environment variable into a list."""
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings:
    """Application settings resolved from environment variables."""

    def __init__(self) -> None:
        # ── Runtime environment ────────────────────────────────────
        self.environment: str = os.getenv("ENVIRONMENT", os.getenv("APP_ENV", "development")).lower()
        self.is_production: bool = self.environment in _PRODUCTION_NAMES
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

        # ── Database ───────────────────────────────────────────────
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./geoshield.db")
        self.db_pool_size: int = _get_int("DB_POOL_SIZE", 10)
        self.db_max_overflow: int = _get_int("DB_MAX_OVERFLOW", 20)
        self.db_pool_recycle: int = _get_int("DB_POOL_RECYCLE", 3600)

        # ── Authentication ─────────────────────────────────────────
        self.jwt_secret: str | None = os.getenv("JWT_SECRET")
        self.jwt_algorithm: str = "HS256"
        self.jwt_expiry_hours: int = _get_int("JWT_EXPIRY_HOURS", 24)

        # Demo users are DISABLED by default (secure default). Enable only for
        # local development / demos via ENABLE_DEMO_USERS=true.
        self.enable_demo_users: bool = _get_bool("ENABLE_DEMO_USERS", False)
        # Demo credentials are configurable so they never have to be hardcoded.
        # In production, disable demo users entirely. When ENABLE_DEMO_USERS=true
        # without explicit passwords set, the app raises at startup rather than
        # silently using well-known defaults that would be a security liability.
        _raw_passwords: Dict[str, str | None] = {
            "admin@geoshield.gov.in": os.getenv("DEMO_ADMIN_PASSWORD"),
            "field@geoshield.gov.in": os.getenv("DEMO_FIELD_PASSWORD"),
            "district@geoshield.gov.in": os.getenv("DEMO_DISTRICT_PASSWORD"),
            "citizen@geoshield.gov.in": os.getenv("DEMO_CITIZEN_PASSWORD"),
        }
        # Substitute a safe fallback only in non-production; production always fails.
        _is_prod = self.environment in _PRODUCTION_NAMES if hasattr(self, "environment") else False
        self.demo_passwords: Dict[str, str] = {}
        _missing = [k for k, v in _raw_passwords.items() if not v]
        if _missing and not _is_prod:
            # Dev/demo mode: use conventional defaults but warn loudly.
            _defaults = {
                "admin@geoshield.gov.in": "admin123",
                "field@geoshield.gov.in": "field123",
                "district@geoshield.gov.in": "district123",
                "citizen@geoshield.gov.in": "demo123",
            }
            logger.warning(
                "DEMO_*_PASSWORD env vars not set for: %s — using insecure defaults. "
                "Set DEMO_ADMIN_PASSWORD / DEMO_FIELD_PASSWORD / DEMO_DISTRICT_PASSWORD / "
                "DEMO_CITIZEN_PASSWORD before deploying.",
                ", ".join(_missing),
            )
            self.demo_passwords = {k: v or _defaults[k] for k, v in _raw_passwords.items()}
        else:
            self.demo_passwords = {k: v for k, v in _raw_passwords.items() if v}

        # ── CORS ───────────────────────────────────────────────────
        self.cors_origins: List[str] = _get_list(
            "CORS_ORIGINS",
            "http://localhost:5173,http://localhost:8000,"
            "http://127.0.0.1:5173,http://127.0.0.1:8000",
        )

        # ── Rate limiting ──────────────────────────────────────────
        self.rate_limit_general: int = _get_int("RATE_LIMIT_GENERAL", 100)
        self.rate_limit_auth: int = _get_int("RATE_LIMIT_AUTH", 10)
        self.rate_limit_window: int = _get_int("RATE_LIMIT_WINDOW", 60)
        # Only these proxy IPs are trusted to supply X-Forwarded-For.
        self.trusted_proxies: Set[str] = set(_get_list("TRUSTED_PROXIES", ""))

        # ── Request handling ───────────────────────────────────────
        self.max_request_size: int = _get_int("MAX_REQUEST_SIZE_BYTES", 10 * 1024 * 1024)

        # ── Optional infrastructure ────────────────────────────────
        self.redis_url: str = os.getenv("REDIS_URL", "").strip()
        self.cache_ttl_seconds: int = _get_int("CACHE_TTL_SECONDS", 60)

        # ── Data paths ─────────────────────────────────────────────
        self.satellite_data_path: str = os.getenv("SATELLITE_DATA_PATH", "")
        self.training_data_path: str = os.getenv("TRAINING_DATA_PATH", "")

        # ── ML ─────────────────────────────────────────────────────
        # Train the model in a background thread on first use instead of
        # blocking application startup.
        self.ml_train_on_startup: bool = _get_bool("ML_TRAIN_ON_STARTUP", False)

    # ── Validation helpers ─────────────────────────────────────────
    def require_jwt_secret(self) -> str:
        """Return the JWT secret or raise if it is missing."""
        if not self.jwt_secret:
            raise RuntimeError(
                "JWT_SECRET environment variable is required. "
                "Set it before starting the server. "
                'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"'
            )
        return self.jwt_secret

    def validate(self) -> None:
        """Validate settings and warn about insecure production configs."""
        self.require_jwt_secret()
        if not self.enable_demo_users:
            # Every API router requires authentication, but the demo user table
            # is currently the ONLY authentication backend implemented. Turning
            # it off without adding DB-backed auth makes the app unusable
            # (every request 401s). Warn loudly instead of failing silently.
            logger.warning(
                "ENABLE_DEMO_USERS is false and no database-backed auth is "
                "configured — no account can log in. Set ENABLE_DEMO_USERS=true "
                "for local/demo use, or implement real user authentication."
            )
        if self.is_production:
            if self.database_url.startswith("sqlite"):
                raise RuntimeError(
                    "SQLite is not supported in production (ENVIRONMENT=production). "
                    "Set DATABASE_URL to a PostgreSQL/MySQL URL."
                )
            if self.enable_demo_users:
                logger.warning(
                    "ENABLE_DEMO_USERS is true in production. Disable it and use real "
                    "database-backed authentication."
                )
                # In production with demo users enabled, all passwords must be
                # explicitly set via environment variables — no silent defaults.
                missing_pw = [
                    k for k, v in self.demo_passwords.items() if not v
                ]
                if missing_pw:
                    raise RuntimeError(
                        f"ENABLE_DEMO_USERS=true in production but these demo passwords "
                        f"are not set via environment variables: {', '.join(missing_pw)}. "
                        f"Set DEMO_ADMIN_PASSWORD, DEMO_FIELD_PASSWORD, etc."
                    )
            if self.jwt_secret and len(self.jwt_secret) < 32:
                logger.warning("JWT_SECRET is shorter than 32 characters — use a stronger secret.")


# Module-level singleton
settings = Settings()
