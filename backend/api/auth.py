"""Login page and accounts: each member gets a private data folder."""

import base64
import hmac
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse

from auth import users
from config.settings import settings

router = APIRouter()

COOKIE = "jarvis_session"
PAGE = Path(__file__).resolve().parents[1] / "static" / "login.html"


def _secure(request: Request) -> bool:
    proto = (
        request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    ).split(",")[0].strip().lower()

    return proto == "https"


def set_session_cookie(response, request: Request, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=users.SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=_secure(request),
        path="/",
    )


def identity_from_request(request: Request):
    """(username, scope) for a logged-in request, or None.

    - A session cookie from the login page.
    - HTTP Basic with the server password (main account, used by scripts and
      the device agent setup).
    """

    token = request.cookies.get(COOKIE) or ""

    found = users.session_identity(token)

    if found:
        return found

    password = settings.PASSWORD

    header = request.headers.get("authorization", "")

    if password and header.lower().startswith("basic "):
        try:
            raw = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
            user, _, given = raw.partition(":")
        except Exception:
            return None

        if hmac.compare_digest(given, password):
            return user.strip(), ""

    return None


# A simple brake on password guessing: 10 failed tries per IP in 10 minutes.
ATTEMPT_LIMIT = 10
ATTEMPT_WINDOW = 600
_attempts: dict[str, list[float]] = {}
_attempts_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _too_many_failures(ip: str) -> bool:
    now = time.time()
    with _attempts_lock:
        recent = [stamp for stamp in _attempts.get(ip, []) if now - stamp < ATTEMPT_WINDOW]
        _attempts[ip] = recent
        return len(recent) >= ATTEMPT_LIMIT


def _record_failure(ip: str) -> None:
    with _attempts_lock:
        _attempts.setdefault(ip, []).append(time.time())


def _clear_failures(ip: str) -> None:
    with _attempts_lock:
        _attempts.pop(ip, None)


def _member_memory(scope: str):
    from memory.memory import Memory
    from memory.storage import Storage, data_dir

    folder = Path(data_dir()) / "users" / scope

    return Memory(Storage(folder / "jarvis.db"))


@router.get("/login", include_in_schema=False)
def login_page():
    if not PAGE.is_file():
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": "Login page is missing."},
        )

    return FileResponse(
        PAGE,
        media_type="text/html",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/auth/login")
def login(data: dict, request: Request):
    ip = _client_ip(request)

    if _too_many_failures(ip):
        return JSONResponse(
            status_code=429,
            content={
                "success": False,
                "error": "Too many failed attempts. Wait a few minutes and try again.",
            },
        )

    username = users.clean_username(data.get("username"))
    password = str(data.get("password") or "")

    if not username or not password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Enter a username and password."},
        )

    server_password = settings.PASSWORD

    # The main account logs in with the server password and keeps the old data.
    if server_password and hmac.compare_digest(password, server_password):
        _clear_failures(ip)
        token = users.create_session(username, "")
        response = JSONResponse({"success": True, "username": username, "owner": True})
        set_session_cookie(response, request, token)
        return response

    if not users.verify_user(username, password):
        _record_failure(ip)
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Wrong username or password."},
        )

    _clear_failures(ip)
    scope = users.scope_for(username)
    token = users.create_session(username, scope)
    response = JSONResponse({"success": True, "username": username, "owner": False})
    set_session_cookie(response, request, token)
    return response


@router.post("/auth/register")
def register(data: dict, request: Request):
    username = users.clean_username(data.get("username"))
    password = str(data.get("password") or "")

    result = users.create_user(username, password)

    if not result.get("success"):
        return JSONResponse(status_code=400, content=result)

    scope = users.scope_for(username)

    # Every member starts with their own empty memory and their own name.
    try:
        _member_memory(scope).remember("name", username)
    except Exception:
        pass

    token = users.create_session(username, scope)
    response = JSONResponse({
        "success": True,
        "username": username,
        "recovery": result.get("recovery", ""),
    })
    set_session_cookie(response, request, token)
    return response


@router.post("/auth/reset")
def reset_password_route(data: dict, request: Request):
    """Forgot password: reset with the recovery code shown at signup.

    The owner password (JARVIS_PASSWORD) also works, for a member who lost
    the code. Every old session is signed out and a new code is issued.
    """

    ip = _client_ip(request)

    if _too_many_failures(ip):
        return JSONResponse(
            status_code=429,
            content={
                "success": False,
                "error": "Too many failed attempts. Wait a few minutes and try again.",
            },
        )

    username = users.clean_username(data.get("username"))
    recovery = str(data.get("recovery") or "")
    new_password = str(data.get("new_password") or "")

    server_password = settings.PASSWORD
    owner_ok = bool(
        server_password
        and recovery.strip()
        and hmac.compare_digest(recovery.strip(), server_password)
    )

    result = users.reset_password(username, recovery, new_password, owner_ok=owner_ok)

    if not result.get("success"):
        _record_failure(ip)
        error = str(result.get("error") or "Could not reset the password.")
        status = 400 if error.startswith(("Enter your", "New password")) else 401
        return JSONResponse(status_code=status, content={"success": False, "error": error})

    _clear_failures(ip)

    return {
        "success": True,
        "username": result["username"],
        "recovery": result["recovery"],
    }


@router.post("/auth/password")
def change_password(data: dict, request: Request):
    """Change a member's own password (old password required)."""

    found = identity_from_request(request)

    if found is None:
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Login required."},
        )

    username, scope = found

    if not scope:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "The main account password is set by the server (JARVIS_PASSWORD).",
            },
        )

    current = str(data.get("current") or "")
    new = str(data.get("new") or "")

    if len(new) < 6:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "New password must be at least 6 characters.",
            },
        )

    if not users.verify_user(username, current):
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Current password is wrong."},
        )

    users.set_password(username, new)
    users.drop_other_sessions(username, request.cookies.get(COOKIE) or "")

    return {"success": True, "username": username}


@router.post("/auth/logout")
def logout(request: Request):
    users.delete_session(request.cookies.get(COOKIE) or "")

    response = JSONResponse({"success": True})
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/auth/me")
def me(request: Request):
    found = identity_from_request(request)

    if found is None:
        if settings.PASSWORD:
            return JSONResponse(
                status_code=401,
                content={"success": False, "error": "Login required."},
            )

        # Local use: no login needed. Greet with the saved profile name.
        from memory.storage import Storage

        name = (Storage().get_profile().get("name") or "").strip()

        return {"success": True, "username": "", "name": name, "authed": False}

    username, scope = found

    name = username

    if scope:
        try:
            saved = (_member_memory(scope).get_profile().get("name") or "").strip()
            name = saved or username
        except Exception:
            name = username

    return {
        "success": True,
        "username": username,
        "name": name,
        "authed": True,
        "owner": not scope,
    }
