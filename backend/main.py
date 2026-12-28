import asyncio
import base64
import hmac
import json
import platform
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

import psutil
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from brain.brain import Brain
from api.auth import (
    identity_from_request,
    router as auth_router,
)
from api.files import router as files_router
from api.preferences import router as preferences_router
from api.voice import router as voice_router
from config.caller import set_caller, set_user_scope, user_scope
from config.security import check_request, is_same_origin
from config.settings import settings
from remote.device_bridge import BRIDGE, OFFLINE_ERROR, call_on_device

app = FastAPI(
    title="JARVIS AI",
    version="1.0.0"
)

brain = Brain()

WEB_DIR = Path(__file__).parent / "web"

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _same_origin(request) -> bool:
    origin = request.headers.get("origin")

    if not origin:
        return False

    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""

    scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0]

    return is_same_origin(origin, host, scheme)


@app.middleware("http")
async def password_guard(request, call_next):
    """Login for a public deploy: session cookie from /login, or the owner password."""

    password = settings.PASSWORD
    path = request.url.path

    # Host health checks must answer without a login.
    if not password or path == "/health":
        return await call_next(request)

    # The login page, its script, its API, the Windows setup script and the
    # favicon files are public, so the login tab shows the JARVIS icon too.
    public_files = (
        "/login",
        "/setup-ollama.ps1",
        "/device/agent.zip",
        "/device/installer.exe",
        "/favicon.ico",
        "/favicon.svg",
        "/favicon-16.png",
        "/favicon-32.png",
        "/favicon-48.png",
        "/favicon-192.png",
        "/favicon-512.png",
        "/apple-touch-icon.png",
    )
    if path in public_files or path.startswith(("/auth/", "/static/")):
        return await call_next(request)

    identity = identity_from_request(request)

    if identity is None:
        # A browser page goes to the login page; an API call gets a clear 401.
        if request.method in ("GET", "HEAD") and "text/html" in (
            request.headers.get("accept") or ""
        ):
            return RedirectResponse(url="/login", status_code=302)

        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Login required."},
        )

    user, scope = identity

    set_caller(user)
    set_user_scope(scope)

    # Browser chat runs on Local (Ollama) or the user's own Online key, so
    # the server /chat endpoint is only for the main account's local commands.
    if scope and path == "/chat":
        return JSONResponse(
            status_code=403,
            content={
                "success": False,
                "error": "Chat runs in the browser with Local (Ollama) or your own API key. This server endpoint is for the main account only.",
            },
        )

    # The main account greets with the name typed at login.
    if not scope and user:
        try:
            if brain.memory.get_profile().get("name") != user:
                brain.memory.remember("name", user)
        except Exception:
            pass

    return await call_next(request)


@app.middleware("http")
async def origin_guard(request, call_next):
    """Reject state-changing calls from foreign origins."""

    # The app's own page (same origin) is trusted, also behind a proxy.
    if not _same_origin(request):

        error = check_request(request.method, request.headers)

        if error:

            return JSONResponse(
                status_code=403,
                content={"success": False, "error": error},
            )

    return await call_next(request)


# The page may connect only to itself, the user's local Ollama and the three
# Online providers the user picks in Chat. No other script may run on the page.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' data: https://fonts.gstatic.com; "
    "img-src 'self' data: blob: https:; "
    "media-src 'self' blob:; "
    "connect-src 'self' http://localhost:11434 http://127.0.0.1:11434 "
    "https://generativelanguage.googleapis.com https://api.groq.com https://openrouter.ai; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


@app.middleware("http")
async def security_headers(request, call_next):
    """Add browser security headers to every response."""

    response = await call_next(request)

    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), geolocation=(), payment=(), microphone=(self)"
    )

    proto = (
        request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    ).split(",")[0].strip().lower()

    if proto == "https":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )

    if request.url.path.startswith(("/auth/", "/memory", "/chats", "/voice", "/device/", "/stats", "/system-info")):
        response.headers["Cache-Control"] = "no-store"

    return response


# Voice API
app.include_router(voice_router)

# Login page and accounts
app.include_router(auth_router)

# Generated files, downloadable from the chat
app.include_router(files_router)

# Reply language choice
app.include_router(preferences_router)

# The login page script. It is a file, not inline code, so the strict CSP
# lets it run without weakening script-src.
STATIC_DIR = Path(__file__).parent / "static"

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

MODES = ["assistant", "coder", "researcher", "friend"]

INTENTS = [
    "open_app",
    "close_app",
    "search_web",
    "open_website",
    "system_status",
    "remember",
    "recall",
]

def model_choices() -> list:
    """Model names the UI may offer: auto plus each provider this server has."""

    labels = {"ollama": "llama3 (local)"}

    names = ["auto"]

    for provider in brain.ai.providers:
        name = provider.name()
        names.append(labels.get(name, name))

    return names


def system_stats() -> dict:
    cpu = psutil.cpu_percent(interval=0.2)
    memory = psutil.virtual_memory()
    try:
        disk = psutil.disk_usage("C:\\")
    except OSError:
        disk = psutil.disk_usage("/")
    return {
        "cpu": round(cpu),
        "memory": round(memory.percent),
        "storage": round(disk.percent),
    }


def network_state() -> str:

    try:

        socket.create_connection(("8.8.8.8", 53), timeout=1)

        return "Online"

    except Exception:

        return "Offline"


@app.get("/health")
def health():
    """Liveness probe for the host (no login, no data)."""

    return {"status": "ok"}


@app.get("/device/status")
def device_status():
    """Whether the user's own PC is connected to run local actions."""

    return {"success": True, **BRIDGE.info(), "paused": BRIDGE.paused()}


@app.post("/device/pause")
def device_pause(data: dict, request: Request):
    """Pause or resume this account's PC agent from the website."""

    found = identity_from_request(request)

    if found is None:
        raise HTTPException(status_code=401, detail="Login required.")

    username, scope = found
    on = bool(data.get("paused", True))
    BRIDGE.set_paused(on, scope)
    return {"success": True, "online": BRIDGE.online(scope), "paused": on}


def _ps_quote(value: str) -> str:
    """A safe single-quoted PowerShell string literal."""

    return "'" + str(value).replace("'", "''") + "'"


def _device_setup_powershell(server: str, username: str, token: str) -> str:
    """Windows setup script: installs the PC agent and starts it with Windows."""

    run_line = (
        "  ('sh.Run \"\"\"' + $pythonw + '\"\" device_agent.py --server \"\"' + $server"
        " + '\"\" --username \"\"' + $username + '\"\" --token \"\"' + $token + '\"\"\", 0, False')"
    )
    return "\r\n".join([
        "$ErrorActionPreference = 'Stop'",
        "$ProgressPreference = 'SilentlyContinue'",
        "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12",
        f"$server = {_ps_quote(server)}",
        f"$username = {_ps_quote(username)}",
        f"$token = {_ps_quote(token)}",
        "$folder = Join-Path $env:LOCALAPPDATA 'JarvisAgent'",
        "$backend = Join-Path $folder 'backend'",
        "New-Item -ItemType Directory -Force -Path $folder | Out-Null",
        "Write-Host 'Setting up JARVIS Device Agent (one time)...'",
        "$zip = Join-Path $folder 'agent.zip'",
        "$url = $server + '/device/agent.zip?username=' + [uri]::EscapeDataString($username) + '&token=' + $token",
        "Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing",
        "Expand-Archive -Path $zip -DestinationPath $backend -Force",
        "Remove-Item -Path $zip -Force",
        "$python = Join-Path $folder 'python\\python.exe'",
        "if (-not (Test-Path $python)) {",
        "  Write-Host 'Downloading Python (one time, about 10 MB)...'",
        "  $embed = Join-Path $folder 'python-embed.zip'",
        "  $downloaded = $false",
        "  for ($i = 1; $i -le 3 -and -not $downloaded; $i++) {",
        "    try {",
        "      Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip' -OutFile $embed -UseBasicParsing",
        "      $downloaded = (Test-Path $embed) -and ((Get-Item $embed).Length -gt 5000000)",
        "    } catch { $downloaded = $false }",
        "    if (-not $downloaded) { Start-Sleep -Seconds 3 }",
        "  }",
        "  if ($downloaded) {",
        "    $pydir = Join-Path $folder 'python'",
        "    Expand-Archive -Path $embed -DestinationPath $pydir -Force",
        "    Remove-Item -Path $embed -Force -ErrorAction SilentlyContinue",
        "    $pth = Join-Path $pydir 'python311._pth'",
        "    if (Test-Path $pth) {",
        "      (Get-Content -Path $pth) -replace '^#\\s*import site', 'import site' | Set-Content -Path $pth -Encoding ASCII",
        "    }",
        "  }",
        "}",
        "if (-not (Test-Path $python)) {",
        "  Write-Host 'Python did not download. Check the internet connection and run this file again.'",
        "  exit 1",
        "}",
        "$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'",
        "if (-not (Test-Path $pythonw)) { $pythonw = $python }",
        "Write-Host 'Installing JARVIS PC support (one time)...'",
        "$getpip = Join-Path $folder 'get-pip.py'",
        "try {",
        "  Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip -UseBasicParsing",
        "  & $python $getpip --quiet --disable-pip-version-check --no-warn-script-location",
        "} catch {}",
        "Remove-Item -Path $getpip -Force -ErrorAction SilentlyContinue",
        "& $python -m pip install --quiet --disable-pip-version-check websockets requests psutil python-dotenv pillow edge-tts numpy pygame",
        "if ($LASTEXITCODE -ne 0) {",
        "  Write-Host 'Could not install the PC support files. Check the internet connection and run this file again.'",
        "  exit 1",
        "}",
        "$vbs = Join-Path $folder 'start.vbs'",
        "$lines = @(",
        "  'Set sh = CreateObject(\"WScript.Shell\")',",
        "  ('sh.CurrentDirectory = \"' + $backend.Replace('\"', '\"\"') + '\"'),",
        run_line,
        ")",
        "Set-Content -Path $vbs -Value $lines -Encoding ASCII",
        "$run = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'",
        "Set-ItemProperty -Path $run -Name 'JarvisDeviceAgent' -Value ('wscript.exe \"' + $vbs + '\"')",
        "Start-Process -FilePath 'wscript.exe' -ArgumentList ('\"' + $vbs + '\"')",
        "Write-Host 'Done. JARVIS Device Agent is running now and starts with Windows.'",
        "Start-Sleep -Seconds 2",
    ]) + "\r\n"


def _device_setup_for(request: Request) -> tuple[str, str, str]:
    """Server URL, username and device token for the logged-in account."""

    from auth import users

    found = identity_from_request(request)

    if found is None:
        raise HTTPException(status_code=401, detail="Login required.")

    username, scope = found

    secret = settings.PASSWORD

    if not secret:
        raise HTTPException(
            status_code=400,
            detail="The automatic setup needs a server with a login password.",
        )

    host = (
        request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    ).split(",")[0].strip()
    host = re.sub(r"[^A-Za-z0-9.\-:]", "", host)
    proto = (
        request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    ).split(",")[0].strip().lower()
    if proto not in ("http", "https"):
        proto = "https"

    server = f"{proto}://{host}"
    token = users.device_token(username, scope, secret)
    return server, username, token


@app.get("/device/setup.ps1")
def device_setup_powershell(request: Request):
    """PowerShell setup script for the installer; needs a logged-in account."""

    server, username, token = _device_setup_for(request)
    script = _device_setup_powershell(server, username, token)
    return Response(
        content=script,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/device/setup.cmd")
def device_setup_script(request: Request):
    """One-click Windows setup for the logged-in account's own device agent."""

    server, username, token = _device_setup_for(request)
    script = _device_setup_powershell(server, username, token)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    body = (
        "@echo off\r\n"
        "powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand "
        + encoded
        + "\r\necho.\r\npause\r\n"
    )
    return Response(
        content=body,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="JARVIS-Device-Agent-Setup.cmd"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/device/installer.exe", include_in_schema=False)
def device_installer():
    """Generic Windows installer (JARVIS-Setup.exe); asks for login at install time."""

    path = Path(__file__).resolve().parent / "static" / "JARVIS-Setup.exe"

    if not path.is_file():
        raise HTTPException(status_code=404, detail="Installer not found.")

    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename="JARVIS-Setup.exe",
        headers={"Cache-Control": "no-store"},
    )


_AGENT_BUNDLE = b""


def _agent_bundle() -> bytes:
    """Zip of the backend Python files the device agent needs on any PC."""

    global _AGENT_BUNDLE

    if _AGENT_BUNDLE:
        return _AGENT_BUNDLE

    import io
    import zipfile

    root = Path(__file__).resolve().parent
    skip = {
        "tests", "scripts", "data", "web", "static", ".venv", "venv",
        "__pycache__", ".pytest_cache", ".ruff_cache",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*.py")):
            relative = path.relative_to(root)
            if any(part in skip for part in relative.parts):
                continue
            archive.write(path, relative.as_posix())
    _AGENT_BUNDLE = buffer.getvalue()
    return _AGENT_BUNDLE


@app.get("/device/agent.zip")
def device_agent_zip(username: str = "", token: str = ""):
    """PC agent code for the one-click setup; needs the account's device token."""

    from auth import users

    secret = settings.PASSWORD
    username = users.clean_username(username)

    if not secret or not username or not token:
        raise HTTPException(status_code=401, detail="Login required.")

    valid = hmac.compare_digest(token, users.device_token(username, "", secret))
    if not valid and users.user_exists(username):
        valid = hmac.compare_digest(
            token, users.device_token(username, users.scope_for(username), secret)
        )
    if not valid:
        raise HTTPException(status_code=401, detail="Login required.")

    return Response(
        content=_agent_bundle(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="jarvis-agent.zip"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/setup-ollama.ps1", include_in_schema=False)
def setup_ollama_script():
    """Public Windows setup script, run from the one-line guide command."""

    path = Path(__file__).resolve().parent / "static" / "setup-ollama.ps1"

    if not path.is_file():
        raise HTTPException(status_code=404, detail="Setup script not found.")

    return FileResponse(
        path,
        media_type="text/plain; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/")
def home():
    index = WEB_DIR / "index.html"

    if index.is_file():
        return FileResponse(index)

    return {
        "assistant": "JARVIS",
        "status": "Running"
    }


@app.get("/capabilities")
def capabilities():
    """What this build can do, for the UI to advertise."""

    return {
        "success": True,
        "assistant": "JARVIS",
        "version": settings.APP_VERSION,
        "modes": MODES,
        "intents": INTENTS,
        "models": model_choices(),
        "auth": {"login_page": bool(settings.PASSWORD)},
        "voice": {
            "websocket": "/ws/voice",
            "record_endpoint": "/voice",
            "stt": True,
            "tts": True,
        },
        "tools": [tool["name"] for tool in brain.registry.metadata()],
        "memory": {
            "profile": True,
            "facts": True,
            "notes": True,
        },
    }


@app.get("/memory/search")
def memory_search(q: str = "", limit: int = 3):
    """Search everything JARVIS remembers by meaning, not exact words."""

    from memory.semantic import get_semantic

    semantic = get_semantic()

    semantic.sync()

    results = semantic.search(q, limit=limit)

    return {"success": True, "query": q, "results": results, **semantic.stats()}

@app.post("/documents/index")
def documents_index(data: dict = None):
    """Extract and index real folders so files can be found by meaning."""

    from memory.documents import index_documents

    payload = data or {}

    folders = payload.get("folders")

    if isinstance(folders, str):

        folders = [folders]

    return index_documents(folders, int(payload.get("limit") or 200))


@app.get("/documents/status")
def documents_status():

    from memory.documents import status

    return status()


@app.get("/models")
def models():
    """Configured providers and whether they can answer right now."""

    providers = []

    for provider in brain.ai.providers:

        try:

            available = bool(provider.health())

        except Exception:

            available = False

        model = getattr(provider, "model", None)

        if isinstance(model, dict):

            model = model.get("model_name") or model.get("name")

        providers.append({
            "name": provider.name(),
            "model": model,
            "available": available,
        })

    return {
        "success": True,
        "providers": providers,
        "any_available": any(item["available"] for item in providers),
    }


@app.get("/models/priority")
def models_priority():
    """Every free model, in the order chat, coding, research and vision ask it."""

    return brain.ai.priority()


@app.post("/chat")
def chat(data: dict):
    message = (data.get("message") or "").strip()

    if not message:
        raise HTTPException(status_code=400, detail="message is required")

    return brain.chat(message, model=data.get("model"))


@app.post("/command")
def command(data: dict):
    """Apps, websites and searches from the web chat, for every account.

    No AI model is used here: these are direct local commands. A message that
    is not a command returns {"handled": false}, so the chat uses the AI model.
    """

    from tools import commands

    message = (data.get("message") or "").strip()

    if not message:
        return {"handled": False}

    try:
        return commands.handle(message)
    except Exception as error:
        return {
            "handled": True,
            "success": False,
            "error": True,
            "reply": f"That command could not run: {error}",
        }


# Simple brake on web research: 12 searches per account per minute.
RESEARCH_LIMIT = 12
RESEARCH_WINDOW = 60
_RESEARCH_CALLS = {}
_RESEARCH_LOCK = threading.Lock()


def _allow_research(who: str) -> bool:
    now = time.time()
    with _RESEARCH_LOCK:
        recent = [
            stamp for stamp in _RESEARCH_CALLS.get(who, [])
            if now - stamp < RESEARCH_WINDOW
        ]
        if len(recent) >= RESEARCH_LIMIT:
            _RESEARCH_CALLS[who] = recent
            return False
        recent.append(now)
        _RESEARCH_CALLS[who] = recent
        return True


@app.post("/research")
def web_research_route(data: dict, request: Request):
    """Live web research for the browser chat: search, read pages, list sources."""

    from web_research import research_agent

    query = " ".join(str(data.get("query") or "").split())

    if not query:
        raise HTTPException(status_code=400, detail="query is required")

    found = identity_from_request(request)
    who = found[0] if found else (request.client.host if request.client else "unknown")
    if not _allow_research(who):
        raise HTTPException(
            status_code=429,
            detail="Too many web searches. Wait a minute and try again.",
        )

    return research_agent.research(query)


def _offline_pc_error() -> dict:
    """PC actions never fall back to the public server; the user's PC must be online."""
    return {"success": False, "offline": True, "error": OFFLINE_ERROR}


@app.get("/stats")
def stats():
    """Dashboard stats for the Mina frontend: {cpu, memory, storage}.

    On a public server the numbers come from the user's own PC. When that PC
    is offline the server does not show its own container stats.
    """
    try:
        if BRIDGE.online():
            result = call_on_device("stats", timeout=10)
            if result.get("success") and "cpu" in result:
                return {
                    "cpu": int(result.get("cpu", 0)),
                    "memory": int(result.get("memory", 0)),
                    "storage": int(result.get("storage", 0)),
                }
        if settings.PASSWORD:
            raise HTTPException(status_code=503, detail=OFFLINE_ERROR)
        return system_stats()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/images/draw")
def draw_image(data: dict):
    """Draw one keyless picture for the browser chat. No AI key is used."""

    from tools import image_gen

    result = image_gen.generate_image(str(data.get("prompt") or ""))

    if not result.get("success"):
        raise HTTPException(
            status_code=502,
            detail=result.get("error") or "Drawing failed.",
        )

    return result


@app.get("/images/{name}")
def get_image(name: str):
    """A generated picture, for the chat to show instead of opening a folder."""

    from tools import image_gen

    path = image_gen.images_dir() / Path(name).name

    if not path.is_file():
        raise HTTPException(status_code=404, detail="No such image")

    return FileResponse(path, media_type="image/png", filename=path.name)


@app.post("/images/{name}/download")
def download_image(name: str):
    """Copy a generated picture into Downloads/Jarvis, on request."""

    from tools import image_gen

    return image_gen.save_to_downloads(name)


@app.get("/system-info")
def get_system_info():
    try:
        if BRIDGE.online():
            result = call_on_device("system_info", timeout=10)
            if result.get("success"):
                return result

        if settings.PASSWORD:
            return _offline_pc_error()

        hostname = socket.gethostname()

        try:
            ip = socket.gethostbyname(hostname)
        except Exception:
            ip = "127.0.0.1"

        info = system_stats()

        return {
            "success": True,
            "cpu": int(info["cpu"]),
            "ram": int(info["memory"]),
            "storage": int(info["storage"]),
            "network": network_state(),
            "os": platform.system(),
            "hostname": hostname,
            "ip": ip,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


LAUNCH_COMMANDS = {
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
    "vscode": ["code"],
    "explorer": ["explorer"],
    "terminal": ["cmd", "/c", "start", "cmd"],
    "calculator": ["cmd", "/c", "start", "calc"],
    "settings": ["cmd", "/c", "start", "ms-settings:"],
}


def open_application(app_name: str) -> str:
    app_name = (app_name or "").lower().strip()

    if app_name in LAUNCH_COMMANDS:
        try:
            subprocess.Popen(LAUNCH_COMMANDS[app_name], shell=False)
        except FileNotFoundError:
            subprocess.Popen(LAUNCH_COMMANDS[app_name], shell=True)
        return f"Opening {app_name}."

    # WhatsApp, Telegram, Spotify and other installed apps go through the
    # normal launcher; unknown names that are websites open in the browser.
    from tools import apps

    result = apps.open_app(app_name)
    if result.get("success"):
        return result.get("message") or f"Opening {app_name}."

    raise HTTPException(
        status_code=404,
        detail=result.get("message") or f"Unknown application: {app_name}",
    )


@app.post("/launch")
def launch(data: dict):
    """Body: {app: "chrome"} -> {reply: "Opening chrome."}"""
    name = data.get("app", "")

    if BRIDGE.online():
        result = call_on_device(
            "tool", timeout=30, tool="open_app", args={"app_name": name}
        )
        if result.get("success"):
            return {
                "reply": result.get("message") or f"Opening {name}.",
                "success": True,
                "app": name,
            }
        return {
            "reply": result.get("error") or f"Could not open {name}.",
            "success": False,
            "offline": bool(result.get("offline")),
            "app": name,
        }

    if settings.PASSWORD:
        return {
            "reply": OFFLINE_ERROR,
            "error": OFFLINE_ERROR,
            "success": False,
            "offline": True,
            "app": name,
        }

    message = open_application(name)
    return {"reply": message, "success": True, "app": name}


@app.post("/open-app/{app_name}")
def open_app(app_name: str):
    if BRIDGE.online():
        result = call_on_device(
            "tool", timeout=30, tool="open_app", args={"app_name": app_name}
        )
        return {
            "success": bool(result.get("success")),
            "offline": bool(result.get("offline")),
            "message": result.get("message") or result.get("error") or f"Opening {app_name}.",
        }
    if settings.PASSWORD:
        return {"success": False, "offline": True, "message": OFFLINE_ERROR, "error": OFFLINE_ERROR}
    try:
        message = open_application(app_name)
        return {"success": True, "message": message}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/memory")
def get_memory():
    """Everything JARVIS remembers: profile, stored facts and free-form notes."""
    return {
        "success": True,
        "profile": brain.memory.get_profile(),
        "facts": brain.memory.all_facts(),
        "notes": brain.memory.notes(),
        "conversation_count": len(brain.memory.get_messages()),
    }


@app.post("/memory")
def add_memory(data: dict):
    text = (data.get("text") or data.get("note") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")

    result = brain.memory.add_note(text)

    return {
        "success": True,
        "reply": result.get("message", "Saved to memory."),
        "notes": brain.memory.notes(),
    }


@app.delete("/memory/note/{index}")
def delete_memory_note(index: int):
    result = brain.memory.delete_note(index)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "Note not found."))
    return {"success": True, "notes": result.get("notes", [])}


@app.delete("/memory/fact/{key}")
def delete_memory_fact(key: str):
    result = brain.memory.forget(key)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("message", "Fact not found."))
    return {"success": True, "facts": brain.memory.all_facts()}


@app.post("/memory/clear")
def clear_memory(data: dict | None = None):
    scope = (data or {}).get("scope", "all")

    if scope == "conversation":
        brain.memory.clear_messages()
    else:
        brain.memory.clear()

    return {
        "success": True,
        "profile": brain.memory.get_profile(),
        "facts": brain.memory.all_facts(),
        "notes": brain.memory.notes(),
    }


def _chat_when(stamp) -> str:
    """A chat's date in a form a person reads."""

    from datetime import datetime

    try:

        moment = datetime.fromtimestamp(float(stamp or 0))

    except (ValueError, OSError, OverflowError):

        return ""

    return moment.strftime("%d %b %Y, %I:%M %p").replace(" 0", " ")


@app.get("/chats")
def chats(limit: int = 60):
    """Past conversations, newest first, each with its date."""

    items = brain.memory.chats(limit)

    for item in items:

        item["date"] = _chat_when(item.get("started_at"))
        item["updated"] = _chat_when(item.get("updated_at"))

    return {"success": True, "chats": items, "count": len(items)}


@app.get("/chats/{chat_id}")
def chat_detail(chat_id: int):

    messages = brain.memory.chat_messages(chat_id)

    for message in messages:

        message["time"] = _chat_when(message.get("at"))

    return {"success": True, "id": chat_id, "messages": messages}


@app.post("/chats/new")
def chat_new(data: dict | None = None):

    title = ((data or {}).get("title") or "").strip()

    chat_id = brain.memory.start_chat(title)

    return {"success": True, "id": chat_id, "date": _chat_when(__import__("time").time())}


@app.post("/chats/append")
def chat_append(data: dict):
    """Save browser-side chat turns (Local or own-key Online) to this account.

    The browser talks to Ollama or the user's provider directly, so the server
    never sees the key or the model reply. This call only keeps the account's
    own chat history and memory notes up to date.
    """

    messages = data.get("messages") or []

    saved = 0

    for item in messages[:20]:

        if not isinstance(item, dict):
            continue

        role = str(item.get("role") or "").strip().lower()
        text = str(item.get("text") or "").strip()

        if not text:
            continue

        if role == "user":
            brain.memory.add_user_message(text)
            # "remember my city is Delhi" must still reach memory when the
            # answer came from Ollama or the user's own API key.
            try:
                from brain import memory_intent

                remembered = memory_intent.detect_remember(text)

                if remembered:
                    if "note" in remembered:
                        brain.memory.add_note(remembered["note"])
                    else:
                        brain.memory.remember(remembered["field"], remembered["value"])
            except Exception:
                pass
        elif role in ("assistant", "jarvis"):
            brain.memory.add_assistant_message(text)
        else:
            continue

        saved += 1

    return {"success": True, "saved": saved}


@app.delete("/chats/{chat_id}")
def chat_delete(chat_id: int):

    removed = brain.memory.delete_chat(chat_id)

    return {"success": removed, "id": chat_id}


@app.get("/tools")
def list_tools():
    """Tool catalogue the agent can call, with schemas and permissions."""
    return {
        "success": True,
        "tools": brain.registry.metadata(),
        "count": len(brain.registry.all()),
    }


@app.websocket("/ws/voice")
async def voice_socket(websocket: WebSocket):
    """Streaming voice channel: text in, JARVIS reply out."""

    await websocket.accept()

    # This channel answers on the server, so it stays with the main account.
    if settings.PASSWORD:

        identity = identity_from_request(websocket)

        if identity is None or identity[1]:

            await websocket.close(code=1008)

            return

    origin = (websocket.headers.get("origin") or "").rstrip("/")

    ws_host = websocket.headers.get("host") or ""

    ws_scheme = (websocket.headers.get("x-forwarded-proto") or "http").split(",")[0]

    if origin and origin not in settings.ALLOWED_ORIGINS and not is_same_origin(origin, ws_host, ws_scheme):

        await websocket.close(code=1008)

        return

    await websocket.send_json({"status": "ready"})

    try:

        while True:

            message = await websocket.receive_text()

            if not message.strip():

                continue

            reply = brain.chat(message)

            await websocket.send_json({"heard": message, **reply})

    except WebSocketDisconnect:

        return


@app.websocket("/device/ws")
async def device_socket(websocket: WebSocket):
    """A PC agent connects here for one account.

    The main account logs in with the server password (JARVIS_PASSWORD); a
    member logs in with `username` + their own password. Each account gets its
    own link, so one account's PC never runs another account's actions.
    """

    from auth import users

    password = settings.PASSWORD

    given = (
        websocket.query_params.get("password")
        or websocket.headers.get("x-jarvis-password")
        or ""
    )

    username = users.clean_username(websocket.query_params.get("username") or "")
    token = websocket.query_params.get("token") or ""

    # Only a server with a login password accepts an agent.
    if not password:
        await websocket.close(code=1008)
        return

    scope = None

    if given and hmac.compare_digest(given, password):
        scope = ""
    elif username and given and users.verify_user(username, given):
        scope = users.scope_for(username)
    elif username and token:
        # Token made by /device/setup.cmd: no password is stored on the PC.
        if hmac.compare_digest(
            token, users.device_token(username, "", password)
        ):
            scope = ""
        elif users.user_exists(username) and hmac.compare_digest(
            token, users.device_token(username, users.scope_for(username), password)
        ):
            scope = users.scope_for(username)

    if scope is None:
        await websocket.close(code=1008)
        return

    # The website can pause the agent for this account.
    if BRIDGE.paused(scope):
        await websocket.accept()
        await websocket.send_json({"status": "paused"})
        await websocket.close(code=1008)
        return

    await websocket.accept()

    BRIDGE.attach(websocket, asyncio.get_running_loop(), scope=scope)

    await websocket.send_json({"status": "ready"})

    try:

        while True:

            raw = await websocket.receive_text()

            try:
                message = json.loads(raw)
            except ValueError:
                continue

            if message.get("type") == "hello":
                BRIDGE.identify({
                    "name": message.get("name") or "PC",
                    "platform": message.get("platform") or "",
                }, scope=scope)
            elif "id" in message:
                BRIDGE.resolve(message)

    except WebSocketDisconnect:

        return

    except Exception:

        return

    finally:

        BRIDGE.detach(websocket)



@app.on_event("startup")
def start_services():
    from memory.semantic import warm_up_async
    from reminders.scheduler import SCHEDULER
    from remote.telegram import BRIDGE

    SCHEDULER.start(
        memory=brain.memory,
        briefing_hour=settings.MORNING_BRIEFING_HOUR,
        briefing_minute=settings.MORNING_BRIEFING_MINUTE,
    )

    BRIDGE.start(brain)

    # Load the embedding model off the request path.
    try:

        warm_up_async()

    except Exception:

        pass

    try:

        from remote.telegram_calls import CALL_BRIDGE

        CALL_BRIDGE.attach_brain(brain)

        CALL_BRIDGE.start()

    except Exception:

        pass

    # Push-to-talk: hold Ctrl+Alt anywhere and speak.
    if settings.COMPANION_AUTOSTART:

        try:

            from api.voice import voice as voice_engine
            from tools import companion

            companion.configure(handler=brain.chat, speaker=voice_engine)
            companion.start()

        except Exception:

            pass


@app.on_event("shutdown")
def stop_services():
    from reminders.scheduler import SCHEDULER
    from remote.telegram import BRIDGE

    SCHEDULER.stop()
    BRIDGE.stop()

    try:

        from remote.telegram_calls import CALL_BRIDGE

        CALL_BRIDGE.stop()

    except Exception:

        pass

    try:

        from tools import companion

        companion.stop()

    except Exception:

        pass

    # A reply still waiting on a provider must not keep Ctrl+C hanging.
    from brain.brain import shutdown_pool

    shutdown_pool()


@app.post("/companion/start")
def companion_start():

    if BRIDGE.online():
        return call_on_device("companion_start", timeout=30)

    from tools import companion

    companion.configure(handler=brain.chat, speaker=_voice_engine())

    return companion.start()


@app.post("/companion/stop")
def companion_stop():

    if BRIDGE.online():
        return call_on_device("companion_stop", timeout=15)

    from tools import companion

    return companion.stop()


@app.get("/companion/status")
def companion_status():

    if BRIDGE.online():
        return call_on_device("companion_status", timeout=10)

    from tools import companion

    return companion.status()


@app.get("/companion/events")
def companion_events():

    if BRIDGE.online():
        return call_on_device("companion_events", timeout=10)

    from tools import companion

    return companion.events()


@app.post("/screen/area")
def screen_area_ask(data: dict = None):

    question = ((data or {}).get("question") or "").strip()

    if BRIDGE.online():
        return call_on_device("screen_area", timeout=150, question=question)

    from tools import screen_area

    return screen_area.ask_area(question)


@app.post("/card/show")
def card_show(data: dict):

    text = (data.get("text") or "").strip()

    if not text:
        raise HTTPException(status_code=400, detail="text is required")

    if BRIDGE.online():
        return call_on_device(
            "card",
            timeout=30,
            title=data.get("title") or "JARVIS",
            text=text,
            seconds=int(data.get("seconds") or 25),
        )

    from tools import card

    return card.show_card(
        title=data.get("title") or "JARVIS",
        text=text,
        seconds=int(data.get("seconds") or 25),
    )


def _voice_engine():

    try:

        from api.voice import voice as engine

        return engine

    except Exception:

        return None


@app.get("/reminders")
def get_reminders():
    from reminders.scheduler import SCHEDULER

    reminders = SCHEDULER.list(user_scope())
    status = SCHEDULER.status()
    status["count"] = len(reminders)

    return {
        "success": True,
        "reminders": reminders,
        "status": status,
    }


@app.post("/reminders")
def create_reminder(data: dict):
    from reminders.scheduler import SCHEDULER

    text = (data.get("text") or "").strip() or "reminder"
    result = SCHEDULER.add(
        text,
        data.get("when") or "",
        data.get("seconds"),
        owner=user_scope(),
    )

    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))

    return result


@app.delete("/reminders/{reminder_id}")
def delete_reminder(reminder_id: str):
    from reminders.scheduler import SCHEDULER

    result = SCHEDULER.cancel(reminder_id, owner=user_scope())

    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("error"))

    return result


@app.delete("/reminders")
def clear_reminders():
    from reminders.scheduler import SCHEDULER

    return SCHEDULER.clear(owner=user_scope())


@app.get("/briefing")
def briefing():
    from reminders.scheduler import SCHEDULER

    return {
        "success": True,
        "briefing": SCHEDULER.briefing(user_scope()),
    }


@app.post("/notify")
def send_notification(data: dict):

    title = data.get("title") or "JARVIS"
    message = data.get("message") or ""
    app = data.get("app") or "JARVIS"

    if BRIDGE.online():
        return call_on_device("notify", timeout=30, title=title, message=message, app=app)

    from notify.toast import notify

    return notify(title, message, app)


@app.post("/screen/watch/start")
def screen_watch_start():

    if BRIDGE.online():
        return call_on_device("screen_watch", timeout=30, action="start")

    from tools import screen_watch

    return screen_watch.start()


@app.post("/screen/watch/stop")
def screen_watch_stop():

    if BRIDGE.online():
        return call_on_device("screen_watch", timeout=15, action="stop")

    from tools import screen_watch

    return screen_watch.stop()


@app.get("/screen/watch/status")
def screen_watch_status():

    if BRIDGE.online():
        return call_on_device("screen_watch", timeout=10, action="status")

    from tools import screen_watch

    return screen_watch.status()


@app.get("/screen/watch/events")
def screen_watch_events(since: int = 0):

    if BRIDGE.online():
        return call_on_device("screen_watch", timeout=10, action="events", since=since)

    from tools import screen_watch

    return {"success": True, "events": screen_watch.events(since)}


@app.get("/telegram/status")
def telegram_status():
    from remote.telegram import BRIDGE

    return BRIDGE.status()


# -----------------------------
# Telegram voice calls (user account)
# -----------------------------


@app.get("/telegram-call/status")
def telegram_call_status():

    if BRIDGE.online():
        return call_on_device("telegram_call_status", timeout=10)

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.status()


@app.post("/telegram-call/login/start")
async def telegram_call_login_start(data: dict):

    phone = (data.get("phone") or "").strip()

    if not phone:
        raise HTTPException(status_code=400, detail="phone is required")

    if BRIDGE.online():
        return await asyncio.to_thread(
            call_on_device, "telegram_call_login_start", 90, phone=phone
        )

    from remote.telegram_user import start_login

    return await start_login(phone)


@app.post("/telegram-call/login/verify")
async def telegram_call_login_verify(data: dict):

    code = str(data.get("code") or "").strip()

    if not code:
        raise HTTPException(status_code=400, detail="code is required")

    password = (data.get("password") or "").strip()

    if BRIDGE.online():
        return await asyncio.to_thread(
            call_on_device,
            "telegram_call_login_verify",
            90,
            code=code,
            password=password,
        )

    from remote.telegram_user import verify_login

    return await verify_login(code, password)


@app.post("/telegram-call/start")
def telegram_call_start():

    if BRIDGE.online():
        return call_on_device("telegram_call_start", timeout=60)

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.start()


@app.post("/telegram-call/stop")
def telegram_call_stop():

    if BRIDGE.online():
        return call_on_device("telegram_call_stop", timeout=20)

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.stop()


@app.post("/telegram-call/answer")
def telegram_call_answer(data: dict):

    chat_id = data.get("chat_id")

    if chat_id is None:
        raise HTTPException(status_code=400, detail="chat_id is required")

    seconds = int(data.get("seconds") or 0)

    if BRIDGE.online():
        return call_on_device(
            "telegram_call_answer", timeout=30, chat_id=chat_id, seconds=seconds
        )

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.answer(chat_id, seconds)


@app.post("/telegram-call/say")
def telegram_call_say(data: dict):

    text = (data.get("text") or "").strip()

    if not text:
        raise HTTPException(status_code=400, detail="text is required")

    if BRIDGE.online():
        return call_on_device(
            "telegram_call_say", timeout=60, text=text, chat_id=data.get("chat_id")
        )

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.say(text, data.get("chat_id"))


@app.post("/telegram-call/hangup")
def telegram_call_hangup(data: dict):

    chat_id = data.get("chat_id")

    if chat_id is None:
        raise HTTPException(status_code=400, detail="chat_id is required")

    if BRIDGE.online():
        return call_on_device("telegram_call_hangup", timeout=30, chat_id=chat_id)

    from remote.telegram_calls import CALL_BRIDGE

    return CALL_BRIDGE.hangup(chat_id)


# Built UI (Docker image): serve static files, let the SPA own the other routes.
if WEB_DIR.is_dir():
    from fastapi.staticfiles import StaticFiles

    _assets = WEB_DIR / "assets"

    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_files(path: str):
        target = (WEB_DIR / path).resolve()

        if path and WEB_DIR.resolve() in target.parents and target.is_file():
            return FileResponse(target)

        return FileResponse(WEB_DIR / "index.html")
