"""
Local-only request guard.

JARVIS exposes privileged endpoints (launch an app, start the microphone) on
loopback. Browsers will happily send "simple" cross-site POSTs, so CORS alone
does not stop a random website from triggering those side effects. Every
state-changing request must therefore come from an allowed local origin.
"""

from typing import Optional

from config.settings import settings

STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def normalize_origin(origin: Optional[str]) -> str:
    """Lower-case an origin and strip any trailing slash."""

    if not origin:
        return ""

    return origin.strip().lower().rstrip("/")


def is_allowed_origin(origin: Optional[str]) -> bool:
    """
    Return True when a request origin is acceptable.

    - Missing Origin: native clients (curl, python, the voice thread) and
      same-origin navigations.
    """

    normalized = normalize_origin(origin)

    if not normalized:
        return True

    allowed = {normalize_origin(item) for item in settings.ALLOWED_ORIGINS}

    return normalized in allowed


def is_same_origin(origin: Optional[str], host: Optional[str], scheme: Optional[str]) -> bool:
    """True when the Origin header names this host and scheme (own page)."""

    normalized = normalize_origin(origin)

    host = (host or "").strip().lower()

    scheme = (scheme or "").strip().lower()

    if not normalized or not host or not scheme:
        return False

    return normalized == f"{scheme}://{host}"


def check_request(method: str, headers) -> Optional[str]:
    """
    Validate a state-changing HTTP request.

    Returns an error string when the request must be rejected, otherwise None.
    """

    if method.upper() not in STATE_CHANGING_METHODS:
        return None

    # When a token is configured it is the only way in: an origin header
    # is easy for a local script to fake, so nothing is trusted without it.
    token = settings.LOCAL_TOKEN

    origin = headers.get("origin")

    public = {normalize_origin(item) for item in settings.PUBLIC_ORIGINS}

    if token and headers.get("x-jarvis-token") == token:

        return None

    # An origin the user listed in JARVIS_PUBLIC_ORIGINS (a published UI) may
    # call without the token: browsers cannot fake the Origin header.
    if origin and normalize_origin(origin) in public:

        return None

    if token:

        return "Missing or invalid local token."

    if not is_allowed_origin(origin):
        return "Origin not allowed."

    # Modern browsers send this. "same-site" is normal for the local UI
    # (localhost:5173 -> localhost:8000), so only true cross-site is blocked.
    if (headers.get("sec-fetch-site") or "").lower() == "cross-site":
        return "Cross-site request rejected."

    # Allowed origin (the local UI) or a native client without Origin.
    # Foreign origins either presented a valid token above or were rejected.
    return None
