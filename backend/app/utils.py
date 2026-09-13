"""
Shared utilities for the GeoShield API: time helpers, input sanitization,
and risk-level normalization.
"""
import html
import logging
import re
from datetime import datetime, timezone

try:
    import bleach  # type: ignore
    _HAS_BLEACH = True
except ImportError:  # pragma: no cover - bleach is a declared dependency
    _HAS_BLEACH = False

logger = logging.getLogger("northstar.sanitize")


def utcnow() -> datetime:
    """Return current UTC time as a naive datetime.

    Replaces the deprecated datetime.utcnow() while maintaining
    backward compatibility with SQLite (which stores naive datetimes).
    Timezone-aware datetimes break SQLite string comparison.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Canonical 4-level risk scale used across models, dashboard and alerts.
CANONICAL_RISK_LEVELS = ("low", "moderate", "high", "critical")

# The ML engine emits an extra "very_high" bucket; map it onto the canonical
# scale so every consumer agrees on the set of possible levels.
_RISK_LEVEL_ALIASES = {
    "very_high": "high",
    "very high": "high",
    "severe": "critical",
    "extreme": "critical",
}


def normalize_risk_level(level: str | None) -> str:
    """Normalize any risk level string onto the canonical 4-level scale.

    Unknown values fall back to "low" so downstream code never receives an
    unexpected level.
    """
    if not level:
        return "low"
    key = str(level).strip().lower()
    key = _RISK_LEVEL_ALIASES.get(key, key)
    return key if key in CANONICAL_RISK_LEVELS else "low"


# Fallback tag-stripping pattern used only if bleach is unavailable.
_FALLBACK_TAG_RE = re.compile(r"<[^>]*>")


def sanitize_text(text: str, max_length: int = 2000) -> str:
    """Strip HTML markup and limit the length of user-submitted text.

    Uses ``bleach`` (an HTML5 parser) rather than a regex, so malformed or
    obfuscated markup cannot slip through. Any residual angle brackets are
    removed as defense-in-depth.

    Args:
        text: Raw user-submitted string.
        max_length: Maximum allowed character count.

    Returns:
        Sanitized plain-text string.
    """
    if not text:
        return text

    if _HAS_BLEACH:
        # Remove every tag/attribute and HTML comments, keeping text content.
        cleaned = bleach.clean(
            text,
            tags=[],
            attributes={},
            protocols=[],
            strip=True,
            strip_comments=True,
        )
        # bleach returns HTML-escaped text; decode entities to plain text and
        # then drop any remaining angle brackets so no markup can survive.
        cleaned = html.unescape(cleaned)
        cleaned = cleaned.replace("<", "").replace(">", "")
    else:  # pragma: no cover - defensive fallback
        logger.warning("bleach is not installed — using fallback sanitizer")
        cleaned = html.unescape(_FALLBACK_TAG_RE.sub("", text))
        cleaned = cleaned.replace("<", "").replace(">", "")

    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
        logger.warning("Input truncated to %s characters", max_length)

    return cleaned.strip()


def sanitize_phone(phone: str | None) -> str | None:
    """Sanitize a phone number: keep digits, spaces, dashes and a leading +."""
    if not phone:
        return phone
    cleaned = re.sub(r"[^\d+\-\s]", "", str(phone)).strip()
    return cleaned[:20] if cleaned else None
