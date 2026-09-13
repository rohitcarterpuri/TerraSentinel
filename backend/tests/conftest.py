"""
Pytest configuration — sets required environment variables before app import.
"""
import os
import sys

# Set a test-only JWT secret (NOT for production use)
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-pytest-only-not-for-production")

# Disable demo users to test auth properly; can be overridden per-test
os.environ.setdefault("ENABLE_DEMO_USERS", "true")

# Effectively disable rate limiting during tests — the suite performs many
# logins and would otherwise trip the auth limit.
os.environ.setdefault("RATE_LIMIT_GENERAL", "1000000")
os.environ.setdefault("RATE_LIMIT_AUTH", "1000000")

# Add backend to path so tests can import app
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
