"""
JWT Authentication for GeoShield API.
Provides token creation, verification, and FastAPI dependency injection.
"""
import logging
import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.config import settings

logger = logging.getLogger("northstar.auth")

# --- JWT config (centralized in app.config) ---
# Fail fast if the secret is missing so the server never starts with a weak
# or absent signing key.
JWT_SECRET = settings.require_jwt_secret()
JWT_ALGORITHM = settings.jwt_algorithm
JWT_EXPIRY_HOURS = settings.jwt_expiry_hours
# Token issuer/audience — validates the token belongs to this application and
# cannot be replayed against other services signed with the same secret.
JWT_ISSUER = "geoshield-backend"
JWT_AUDIENCE = "geoshield-frontend"

# Demo users are DISABLED by default (secure default) and only seeded when
# ENABLE_DEMO_USERS=true. Never enable this in production.
ENABLE_DEMO_USERS = settings.enable_demo_users


def _hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def _verify_password(password: str, hashed: str) -> bool:
    """Verify a password against a bcrypt hash."""
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))


security = HTTPBearer(auto_error=False)

# Demo user database — only populated when ENABLE_DEMO_USERS=true.
# Passwords are read from the environment (DEMO_*_PASSWORD) so they are never
# hardcoded in source. In production, disable demo users and use real
# DB-backed authentication.
DEMO_USERS = {}
if ENABLE_DEMO_USERS:
    logger.warning("Demo users are ENABLED. Set ENABLE_DEMO_USERS=false in production.")
    _pw = settings.demo_passwords
    DEMO_USERS = {
        "admin@geoshield.gov.in": {"password_hash": _hash_password(_pw["admin@geoshield.gov.in"]), "name": "Admin", "role": "admin"},
        "field@geoshield.gov.in": {"password_hash": _hash_password(_pw["field@geoshield.gov.in"]), "name": "Field Officer", "role": "field_officer"},
        "district@geoshield.gov.in": {"password_hash": _hash_password(_pw["district@geoshield.gov.in"]), "name": "District Admin", "role": "district_admin"},
        "citizen@geoshield.gov.in": {"password_hash": _hash_password(_pw["citizen@geoshield.gov.in"]), "name": "Citizen", "role": "citizen"},
    }


def authenticate_user(email: str, password: str) -> dict | None:
    """Authenticate a user against the demo user database."""
    user = DEMO_USERS.get(email)
    if user and _verify_password(password, user["password_hash"]):
        return {"email": email, "name": user["name"], "role": user["role"]}
    return None


def create_token(user_data: dict) -> str:
    """Create a JWT token for the given user data."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_data["email"],
        "name": user_data["name"],
        "role": user_data["role"],
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "exp": now + timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> dict:
    """Verify and decode a JWT token. Returns the payload or raises.

    Validates the signature, expiry, issuer and audience so tokens signed
    with the same secret but intended for a different service (or minted by
    an untrusted issuer) are rejected.
    """
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """FastAPI dependency that extracts and verifies the current user from the
    Authorization header. Raises 401 if missing or invalid."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_token(credentials.credentials)


def require_role(*allowed_roles: str):
    """Return a FastAPI dependency that enforces role-based access control.

    Usage:
        @router.put("/admin-only")
        def admin_action(user: dict = Depends(require_role("admin"))):
            ...

        @router.put("/staff-or-above")
        def staff_action(user: dict = Depends(require_role("admin", "field_officer", "district_admin"))):
            ...
    """
    def _role_checker(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.get('role')}' is not authorized. Required: {', '.join(allowed_roles)}",
            )
        return user
    return _role_checker
