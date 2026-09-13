"""
Shared helpers for the GeoShield test suite.
"""
from fastapi.testclient import TestClient


def admin_headers(client: TestClient) -> dict:
    """Log in as the demo admin and return an Authorization header dict."""
    import os
    password = os.getenv("DEMO_ADMIN_PASSWORD", "admin123")
    r = client.post(
        "/api/auth/login",
        data={"email": "admin@geoshield.gov.in", "password": password},
    )
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    return {"Authorization": f"Bearer {r.json()['token']}"}


def authenticated_client(client: TestClient) -> TestClient:
    """Return the client with admin credentials applied to every request."""
    client.headers.update(admin_headers(client))
    return client
