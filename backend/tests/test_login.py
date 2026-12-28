"""Login page and private data for each account."""

import time
import uuid

import pytest

import main as app_module
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def fresh_client() -> TestClient:
    return TestClient(app_module.app)


def name(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:6]}"


def test_login_page_answers_without_a_session(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    browser = fresh_client()

    page = browser.get("/login")

    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert 'src="/static/login.js"' in page.text

    # A browser that opens the app without a session is sent to the login page.
    redirect = browser.get("/", headers={"Accept": "text/html"}, follow_redirects=False)

    assert redirect.status_code == 302
    assert redirect.headers["location"] == "/login"

    # API calls still get a clear 401.
    assert browser.get("/memory").status_code == 401


def test_windows_setup_script_is_public_and_safe(monkeypatch):
    """The one-click script works before login and only touches Ollama."""

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    browser = fresh_client()
    script = browser.get("/setup-ollama.ps1")

    assert script.status_code == 200
    assert "text/plain" in script.headers["content-type"]
    assert "OLLAMA_ORIGINS" in script.text
    assert "https://jarvis-oc13.onrender.com" in script.text
    assert "ollama pull" not in script.text or "pull $model" in script.text
    # The script must not wipe settings, read private files or call the JARVIS API.
    for bad in ("Remove-Item", "Get-Content", "/memory", "/chat", "password"):
        assert bad.lower() not in script.text.lower()


def test_register_login_logout_cycle(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    browser = fresh_client()
    username = name("user")

    bad = browser.post("/auth/register", json={"username": username, "password": "123"})
    assert bad.status_code == 400

    made = browser.post("/auth/register", json={"username": username, "password": "secret123"})
    assert made.status_code == 200
    assert made.json()["username"] == username

    # The new session is already logged in.
    me = browser.get("/auth/me").json()
    assert me["username"] == username
    assert me["authed"] is True

    # The same name cannot be taken twice.
    other = fresh_client()
    taken = other.post("/auth/register", json={"username": username, "password": "secret123"})
    assert taken.status_code == 400

    browser.post("/auth/logout")
    assert browser.get("/memory").status_code == 401

    wrong = other.post("/auth/login", json={"username": username, "password": "wrong-password"})
    assert wrong.status_code == 401

    good = other.post("/auth/login", json={"username": username, "password": "secret123"})
    assert good.status_code == 200
    assert other.get("/memory").status_code == 200


def test_each_account_has_its_own_data(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    first = fresh_client()
    second = fresh_client()

    alice = name("alice")
    bob = name("bob")

    assert first.post("/auth/register", json={"username": alice, "password": "secret123"}).status_code == 200
    assert second.post("/auth/register", json={"username": bob, "password": "secret123"}).status_code == 200

    # Alice saves a note, a fact and a name through the profile. Member chats
    # run in the browser (local Ollama or their own key), so the server never
    # uses the main account's key for them; the turns are saved through
    # /chats/append instead.
    assert first.post("/memory", json={"text": "Alice likes tea"}).status_code == 200
    saved = first.post("/chats/append", json={
        "messages": [
            {"role": "user", "text": "remember my city is Delhi"},
            {"role": "assistant", "text": "Got it."},
        ]
    })
    assert saved.status_code == 200 and saved.json()["saved"] == 2

    memory_a = first.get("/memory").json()
    assert "Alice likes tea" in memory_a["notes"]
    assert memory_a["profile"]["name"] == alice
    assert memory_a["profile"]["city"].lower() == "delhi"

    # Bob sees none of it.
    memory_b = second.get("/memory").json()
    assert memory_b["notes"] == []
    assert memory_b["facts"] == []
    assert memory_b["profile"]["name"] == bob
    assert memory_b["profile"]["city"] == ""
    assert second.get("/chats").json()["chats"] == []

    # Alice keeps seeing her own data after a fresh login.
    again = fresh_client()
    assert again.post("/auth/login", json={"username": alice, "password": "secret123"}).status_code == 200
    assert "Alice likes tea" in again.get("/memory").json()["notes"]


def test_owner_password_keeps_the_main_account_data(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    before = app_module.brain.memory.get_profile().get("name") or ""

    try:
        browser = fresh_client()

        bad = browser.post("/auth/login", json={"username": "OwnerTest", "password": "not-the-password"})
        assert bad.status_code == 401

        good = browser.post("/auth/login", json={"username": "OwnerTest", "password": "open-sesame"})
        assert good.status_code == 200
        assert good.json()["owner"] is True

        # The main account greets with the login name.
        assert browser.get("/").status_code == 200
        assert app_module.brain.memory.get_profile().get("name") == "OwnerTest"

        # Basic auth still works for scripts and the device agent setup.
        basic = fresh_client().get("/device/status", auth=("OwnerTest", "open-sesame"))
        assert basic.status_code == 200
    finally:
        app_module.brain.memory.remember("name", before)


def test_login_is_throttled_after_repeated_failures(monkeypatch):

    from api import auth as auth_api

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")
    monkeypatch.setattr(auth_api, "_attempts", {})

    browser = fresh_client()
    username = name("throttle")

    for _ in range(auth_api.ATTEMPT_LIMIT):
        wrong = browser.post("/auth/login", json={"username": username, "password": "wrong-password"})
        assert wrong.status_code == 401

    blocked = browser.post("/auth/login", json={"username": username, "password": "wrong-password"})

    assert blocked.status_code == 429
    assert "Too many" in blocked.json()["error"]


def test_member_cannot_run_pc_actions(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    member = fresh_client()
    username = name("member")

    assert member.post("/auth/register", json={"username": username, "password": "secret123"}).status_code == 200

    # Opening apps and PC stats work for every account, but on a public server
    # they need the member's own PC. Without the device agent they get a clear
    # offline answer, never the Render server's apps or stats.
    monkeypatch.setattr(app_module.BRIDGE, "online", lambda: False)
    launched = member.post("/launch", json={"app": "calculator"})
    assert launched.status_code == 200
    assert launched.json()["success"] is False
    assert launched.json()["offline"] is True
    opened = member.post("/open-app/calculator")
    assert opened.status_code == 200 and opened.json()["success"] is False
    assert member.get("/stats").status_code == 503
    assert member.get("/system-info").json()["offline"] is True

    # PC commands from the chat also ask for the device agent.
    offline = member.post("/command", json={"message": "open whatsapp"}).json()
    assert offline["handled"] is True and offline["error"] is True
    assert "not connected" in offline["reply"].lower()

    # Members can run app and website commands from the chat.
    from tools import commands as command_tools

    monkeypatch.setattr(
        command_tools,
        "_run_tool",
        lambda tool, arguments: {"success": True, "message": f"{tool} done."},
    )
    command = member.post("/command", json={"message": "open whatsapp"})
    assert command.status_code == 200
    assert command.json()["handled"] is True

    # Every account can use the PC features on its own PC; offline, voice says so.
    assert member.post("/voice/say", json={"text": "hi"}).status_code == 503
    assert member.post("/chat", json={"message": "hi"}).status_code == 403

    # Member chats use their own browser key or local Ollama, never the
    # server key. The server only keeps their history.
    members_chat = member.post("/chats/append", json={"messages": [{"role": "user", "text": "hello"}]})
    assert members_chat.status_code == 200
    assert member.get("/chats").status_code == 200


def test_each_member_connects_its_own_device_agent(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    member = fresh_client()
    other = fresh_client()
    username = name("pcuser")

    assert member.post("/auth/register", json={"username": username, "password": "secret123"}).status_code == 200
    assert other.post("/auth/register", json={"username": name("other"), "password": "secret456"}).status_code == 200

    # A wrong member password is rejected.
    with pytest.raises(WebSocketDisconnect) as error:
        with member.websocket_connect(
            f"/device/ws?username={username}&password=wrong-password"
        ) as websocket:
            websocket.receive_json()
    assert error.value.code == 1008

    # The member's device agent logs in with the member's own username and password.
    with member.websocket_connect(
        f"/device/ws?username={username}&password=secret123"
    ) as websocket:
        assert websocket.receive_json() == {"status": "ready"}
        websocket.send_json({"type": "hello", "name": "MemberPC", "platform": "Windows"})
        status = member.get("/device/status").json()
        for _ in range(40):
            if status["device"].get("name") == "MemberPC":
                break
            time.sleep(0.05)
            status = member.get("/device/status").json()
        assert status["online"] is True
        assert status["device"]["name"] == "MemberPC"
        # Other accounts do not see or share this PC.
        assert other.get("/device/status").json()["online"] is False
        owner_view = fresh_client().get("/device/status", auth=("owner", "open-sesame")).json()
        assert owner_view["online"] is False

    assert member.get("/device/status").json()["online"] is False


def test_favicon_is_public_on_the_login_page(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    browser = fresh_client()

    # The browser asks for the icon without a session; it must not get a 401.
    for path in ("/favicon.svg", "/favicon.ico", "/favicon-32.png", "/apple-touch-icon.png"):
        response = browser.get(path)
        assert response.status_code not in (401, 302)


def test_device_installer_download_needs_no_login(monkeypatch):

    from pathlib import Path

    if not (Path(app_module.__file__).resolve().parent / "static" / "JARVIS-Setup.exe").is_file():
        pytest.skip("installer exe is not built")

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    response = fresh_client().get("/device/installer.exe")

    assert response.status_code == 200
    assert "JARVIS-Setup.exe" in response.headers["content-disposition"]
    assert not response.content.startswith(b"{")


def test_device_setup_script_uses_a_device_token(monkeypatch):

    import base64

    from auth import users

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    member = fresh_client()
    username = name("setup")

    assert member.post("/auth/register", json={"username": username, "password": "secret123"}).status_code == 200

    # Without a login there is no setup file.
    assert fresh_client().get("/device/setup.cmd").status_code == 401

    setup = member.get("/device/setup.cmd")
    assert setup.status_code == 200
    assert "JARVIS-Device-Agent-Setup.cmd" in setup.headers["content-disposition"]
    assert "EncodedCommand" in setup.text

    encoded = setup.text.split("EncodedCommand ", 1)[1].split("\r\n", 1)[0]
    script = base64.b64decode(encoded).decode("utf-16-le")
    assert username in script
    assert "device_agent.py" in script
    assert "agent.zip" in script
    assert "CurrentVersion\\Run" in script
    assert "secret123" not in script  # the member password is never saved on the PC

    token = users.device_token(username, users.scope_for(username), "open-sesame")
    assert token in script

    # The installer logs in and fetches the same script as plain PowerShell.
    assert fresh_client().get("/device/setup.ps1").status_code == 401
    ps_script = member.get("/device/setup.ps1")
    assert ps_script.status_code == 200
    assert username in ps_script.text
    assert token in ps_script.text
    assert "device_agent.py" in ps_script.text
    assert "Read-Host" not in ps_script.text
    assert "secret123" not in ps_script.text

    # The script downloads the agent code from this server with that token.
    assert fresh_client().get("/device/agent.zip").status_code == 401
    assert fresh_client().get(
        f"/device/agent.zip?username={username}&token=wrong"
    ).status_code == 401

    import io
    import zipfile

    bundle = fresh_client().get(f"/device/agent.zip?username={username}&token={token}")
    assert bundle.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(bundle.content)).namelist()
    assert "device_agent.py" in names
    assert "tools/builtin.py" in names
    assert not any(name.startswith("tests/") for name in names)

    # A wrong token is rejected, and a token never works without its username.
    with pytest.raises(WebSocketDisconnect) as error:
        with fresh_client().websocket_connect(f"/device/ws?username={username}&token=wrong") as websocket:
            websocket.receive_json()
    assert error.value.code == 1008

    with pytest.raises(WebSocketDisconnect) as error:
        with fresh_client().websocket_connect(f"/device/ws?token={token}") as websocket:
            websocket.receive_json()
    assert error.value.code == 1008

    # The setup token connects this member's PC without the login password.
    with member.websocket_connect(f"/device/ws?username={username}&token={token}") as websocket:
        assert websocket.receive_json() == {"status": "ready"}
        websocket.send_json({"type": "hello", "name": "SetupPC", "platform": "Windows"})
        status = member.get("/device/status").json()
        for _ in range(40):
            if status["device"].get("name") == "SetupPC":
                break
            time.sleep(0.05)
            status = member.get("/device/status").json()
        assert status["online"] is True
        assert status["device"]["name"] == "SetupPC"

    assert member.get("/device/status").json()["online"] is False


def test_login_session_lasts_48_hours(monkeypatch):

    from auth import users

    assert users.SESSION_DAYS == 2

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    browser = fresh_client()
    username = name("expiry")

    started = time.time()
    response = browser.post("/auth/register", json={"username": username, "password": "secret123"})
    assert response.status_code == 200

    cookie = response.headers.get("set-cookie", "")
    assert f"Max-Age={48 * 3600}" in cookie

    login = browser.post("/auth/login", json={"username": username, "password": "secret123"})
    assert login.status_code == 200
    token = browser.cookies.get("jarvis_session")

    conn = users._connection()
    try:
        row = conn.execute(
            "SELECT expires_at FROM sessions WHERE token = ?", (token,)
        ).fetchone()
    finally:
        conn.close()

    assert row is not None
    assert 48 * 3600 - 60 < row["expires_at"] - started <= 48 * 3600 + 60
