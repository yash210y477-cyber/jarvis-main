import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import main as app_module


client = TestClient(app_module.app)


def test_home():

    response = client.get("/")

    assert response.status_code == 200

    assert response.json()["assistant"] == "JARVIS"


def test_password_guard_asks_for_login_when_password_is_set(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    assert client.get("/").status_code == 401

    assert client.get("/", headers={"Authorization": "Basic bad"}).status_code == 401

    # The host health check stays open.
    assert client.get("/health").status_code == 200

    ok = client.get("/", auth=("jarvis", "open-sesame"))

    assert ok.status_code == 200

    assert ok.json()["assistant"] == "JARVIS"


def test_system_info_always_returns_numbers():

    response = client.get("/system-info")

    body = response.json()

    assert response.status_code == 200

    assert body["success"] is True

    for key in ("cpu", "ram", "storage"):

        assert isinstance(body[key], int)

    assert "network" in body


def test_priority_endpoint_returns_the_task_lists(monkeypatch):

    plan = {"success": True, "tasks": {"chat": [{"provider": "groq", "model": "qwen/qwen3.8-27b"}]}}

    monkeypatch.setattr(app_module.brain.ai, "priority", lambda: plan)

    response = client.get("/models/priority")

    assert response.status_code == 200

    assert response.json() == plan


def test_security_headers_are_set():

    response = client.get("/health")

    headers = response.headers

    assert "default-src 'self'" in headers["content-security-policy"]
    assert "script-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert "microphone=(self)" in headers["permissions-policy"]


def test_login_page_uses_an_external_script_for_the_csp(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    page = client.get("/login")

    assert '<script src="/static/login.js"' in page.text
    assert "<script>" not in page.text

    script = client.get("/static/login.js")

    assert script.status_code == 200
    assert "/auth/login" in script.text


def test_server_env_ai_keys_do_no_work(monkeypatch):

    for name in (
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "ZAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.setenv(name, "secret-test-key")

    from providers.manager import AIManager

    names = [provider.name() for provider in AIManager().providers]

    assert "groq" not in names
    assert "openrouter" not in names
    assert "zai" not in names

    plan = client.get("/models/priority").json()

    assert plan["tasks"]["vision"] == []

    served = {item["name"] for item in client.get("/models").json()["providers"]}

    assert served <= {"ollama"}


def test_capabilities_lists_websocket_and_modes():

    body = client.get("/capabilities").json()

    assert body["voice"]["websocket"] == "/ws/voice"

    assert "assistant" in body["modes"]

    assert "open_app" in body["intents"]


def test_models_exposes_provider_state():

    body = client.get("/models").json()

    assert body["success"] is True

    assert isinstance(body["providers"], list)

    assert all("available" in provider for provider in body["providers"])


def test_memory_endpoint():

    body = client.get("/memory").json()

    assert body["success"] is True

    assert set(("profile", "facts", "conversation_count") ).issubset(body)


def test_chat_rejects_empty_message():

    assert client.post("/chat", json={"message": "   "}).status_code == 400


def test_chat_remembers_and_recalls_without_ai():

    first = client.post("/chat", json={"message": "my name is TestUser"}).json()

    assert first["success"] is True

    second = client.post("/chat", json={"message": "what is my name"}).json()

    assert second["success"] is True

    assert "TestUser" in second["response"]

    # Router replies carry the action for the frontend.
    assert second["action"] == "recall"


def test_chat_system_status_is_local():

    body = client.post("/chat", json={"message": "system status"}).json()

    assert body["success"] is True

    assert "CPU" in body["response"]

    assert body["provider"] == "router"


def test_memory_clear():

    body = client.post(
        "/memory/clear",
        json={"scope": "conversation"},
    ).json()

    assert body["success"] is True


def test_state_changing_request_from_foreign_origin_is_rejected():

    response = client.post(
        "/chat",
        json={"message": "system status"},
        headers={"Origin": "http://evil.example"},
    )

    assert response.status_code == 403


def test_cross_site_fetch_metadata_is_rejected():

    response = client.post(
        "/memory/clear",
        json={"scope": "conversation"},
        headers={
            "Origin": "http://localhost:5173",
            "Sec-Fetch-Site": "cross-site",
        },
    )

    assert response.status_code == 403


def test_allowed_local_origin_is_accepted():

    response = client.post(
        "/memory/clear",
        json={"scope": "conversation"},
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 200


def test_same_site_local_request_is_accepted():

    # The UI on :5173 -> API on :8000 is same-site, not cross-site.
    response = client.post(
        "/memory/clear",
        json={"scope": "conversation"},
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Sec-Fetch-Site": "same-site",
        },
    )

    assert response.status_code == 200


def test_read_only_request_allows_foreign_origin():

    # A foreign page may read public status, but it cannot cause effects.
    assert client.get("/", headers={"Origin": "http://evil.example"}).status_code == 200


def test_voice_websocket_rejects_foreign_origin():

    with pytest.raises(WebSocketDisconnect) as error:

        with client.websocket_connect(
            "/ws/voice",
            headers={"origin": "http://evil.example"},
        ) as websocket:

            websocket.receive_text()

    assert error.value.code == 1008


def test_device_agent_needs_the_password_and_marks_the_pc_online(monkeypatch):

    from remote.device_bridge import BRIDGE

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    with pytest.raises(WebSocketDisconnect) as error:

        with client.websocket_connect("/device/ws?password=wrong") as websocket:

            websocket.receive_json()

    assert error.value.code == 1008
    assert BRIDGE.online() is False

    with client.websocket_connect("/device/ws?password=open-sesame") as websocket:

        assert websocket.receive_json() == {"status": "ready"}

        status = client.get("/device/status", auth=("jarvis", "open-sesame")).json()

        assert status["online"] is True

    assert BRIDGE.online() is False


def test_device_agent_can_be_paused_and_resumed_from_the_website(monkeypatch):

    from remote.device_bridge import BRIDGE

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")
    auth = ("jarvis", "open-sesame")

    assert client.post("/device/pause", json={"paused": True}).status_code == 401

    pause = client.post("/device/pause", json={"paused": True}, auth=auth)
    assert pause.status_code == 200
    assert pause.json()["paused"] is True

    # The pause is saved in the database, so it survives a server restart.
    from auth import users
    assert users.device_paused("") is True
    with BRIDGE._lock:
        BRIDGE._paused.clear()
    assert BRIDGE.paused() is True

    # A paused agent is refused until the website resumes it.
    with client.websocket_connect("/device/ws?password=open-sesame") as websocket:
        assert websocket.receive_json() == {"status": "paused"}
    status = client.get("/device/status", auth=auth).json()
    assert status["online"] is False
    assert status["paused"] is True

    resume = client.post("/device/pause", json={"paused": False}, auth=auth)
    assert resume.status_code == 200
    assert client.get("/device/status", auth=auth).json()["paused"] is False

    with client.websocket_connect("/device/ws?password=open-sesame") as websocket:
        assert websocket.receive_json() == {"status": "ready"}
        assert client.get("/device/status", auth=auth).json()["online"] is True


def test_pc_tools_run_on_the_connected_device(monkeypatch):

    from remote.device_bridge import BRIDGE, device_tool
    from tools import builtin

    assert device_tool("open_app") is True

    # Web search and reminders need the server's keys and data.
    assert device_tool("search_web") is False

    sent = []

    def fake_call(op, timeout=30, **payload):

        sent.append((op, payload))

        if payload.get("tool") == "get_volume" and len(sent) == 1:

            return {"ok": True, "result": {"success": True, "volume": 10}}

        return {"ok": False, "error": "The device agent failed."}

    monkeypatch.setattr(BRIDGE, "online", lambda: True)
    monkeypatch.setattr(BRIDGE, "call", fake_call)

    result = builtin.EXECUTOR.execute("get_volume")

    assert result["success"] is True
    assert result["result"] == {"success": True, "volume": 10}
    assert sent[0][1]["tool"] == "get_volume"

    failed = builtin.EXECUTOR.execute("get_volume")

    assert failed["success"] is False
    assert "device agent failed" in failed["error"].lower()


def test_login_username_becomes_the_name_jarvis_greets(monkeypatch):

    before = app_module.brain.memory.get_profile().get("name") or ""

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    try:

        # Logging in with a name updates the profile and the greeting.
        assert client.get("/", auth=("Rahul", "open-sesame")).status_code == 200

        assert app_module.brain.memory.get_profile().get("name") == "Rahul"

        reply = client.post(
            "/chat",
            json={"message": "hello"},
            auth=("Rahul", "open-sesame"),
        ).json()

        assert "Rahul" in reply["response"]

        # The voice preview sample uses the same login name.
        from api import voice as voice_api

        spoken = []

        def fake_call(op, timeout=30, **payload):
            spoken.append(payload.get("text", ""))
            return {"ok": True, "result": {"success": True}}

        monkeypatch.setattr(voice_api.BRIDGE, "online", lambda: True)
        monkeypatch.setattr(voice_api.BRIDGE, "call", fake_call)

        preview = client.post(
            "/voice/preview",
            json={"voice": "default"},
            auth=("Rahul", "open-sesame"),
        )

        assert preview.status_code == 200
        assert "Rahul" in spoken[0]
        assert "Yash" not in spoken[0]

    finally:

        app_module.brain.memory.remember("name", before)


def test_voice_say_tells_the_page_when_no_pc_is_connected(monkeypatch):

    from remote.device_bridge import BRIDGE

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")
    monkeypatch.setattr(BRIDGE, "online", lambda: False)

    response = client.post(
        "/voice/say",
        json={"text": "hello"},
        auth=("jarvis", "open-sesame"),
    )

    assert response.status_code == 503

    # Stop never blows up any more (it called a method that did not exist).
    assert client.post(
        "/voice/stop",
        auth=("jarvis", "open-sesame"),
    ).status_code == 200
