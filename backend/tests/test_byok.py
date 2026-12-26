"""Browser-side AI: members keep their own keys, the server keeps their data."""

import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import main as app_module


def fresh_client() -> TestClient:
    return TestClient(app_module.app)


def name(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:6]}"


def test_member_chat_uses_own_key_not_the_server_key(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    member = fresh_client()
    username = name("byok")

    assert member.post(
        "/auth/register", json={"username": username, "password": "secret123"}
    ).status_code == 200

    refused = member.post("/chat", json={"message": "hello"})

    assert refused.status_code == 403
    assert "own API key" in refused.json()["error"]


def test_chats_append_keeps_history_and_memory_per_account(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    alice = fresh_client()
    bob = fresh_client()
    a_name = name("alice")
    b_name = name("bob")

    alice.post("/auth/register", json={"username": a_name, "password": "secret123"})
    bob.post("/auth/register", json={"username": b_name, "password": "secret123"})

    saved = alice.post("/chats/append", json={
        "messages": [
            {"role": "user", "text": "remember my city is Jaipur"},
            {"role": "assistant", "text": "Saved."},
            {"role": "nonsense", "text": "ignored"},
            {"role": "user", "text": "   "},
        ]
    })

    assert saved.status_code == 200
    assert saved.json()["saved"] == 2

    memory_a = alice.get("/memory").json()
    assert memory_a["profile"]["city"].lower() == "jaipur"

    memory_b = bob.get("/memory").json()
    assert memory_b["profile"]["city"] == ""
    assert memory_b["notes"] == []

    chats_a = alice.get("/chats").json()
    assert chats_a["count"] >= 1

    first = chats_a["chats"][0]
    detail = alice.get(f"/chats/{first['id']}").json()
    texts = " ".join(m["text"] for m in detail["messages"])
    assert "remember my city is Jaipur" in texts


def test_member_can_change_own_password(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    member = fresh_client()
    username = name("pwd")

    member.post("/auth/register", json={"username": username, "password": "secret123"})

    short = member.post("/auth/password", json={"current": "secret123", "new": "123"})
    assert short.status_code == 400

    wrong = member.post("/auth/password", json={"current": "nope", "new": "newsecret1"})
    assert wrong.status_code == 401

    ok = member.post("/auth/password", json={"current": "secret123", "new": "newsecret1"})
    assert ok.status_code == 200

    other = fresh_client()
    assert other.post("/auth/login", json={"username": username, "password": "secret123"}).status_code == 401
    assert other.post("/auth/login", json={"username": username, "password": "newsecret1"}).status_code == 200

    # The main account password comes from the server env, not this endpoint.
    owner = fresh_client()
    owner.post("/auth/login", json={"username": "Owner", "password": "open-sesame"})
    owner_change = owner.post("/auth/password", json={"current": "open-sesame", "new": "another1"})
    assert owner_change.status_code == 400


def test_member_can_reset_password_with_recovery_code(monkeypatch):

    from api import auth as auth_api

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")
    monkeypatch.setattr(auth_api, "_attempts", {})

    member = fresh_client()
    username = name("reset")

    made = member.post("/auth/register", json={"username": username, "password": "secret123"})
    assert made.status_code == 200

    code = made.json()["recovery"]
    assert len(code) == 9 and "-" in code

    bad = fresh_client().post("/auth/reset", json={
        "username": username, "recovery": "AAAA-BBBB", "new_password": "newsecret1",
    })
    assert bad.status_code == 401

    short = fresh_client().post("/auth/reset", json={
        "username": username, "recovery": code, "new_password": "123",
    })
    assert short.status_code == 400

    ok = fresh_client().post("/auth/reset", json={
        "username": username, "recovery": code.lower(), "new_password": "newsecret1",
    })
    assert ok.status_code == 200
    new_code = ok.json()["recovery"]
    assert new_code != code

    # Every old session is signed out; old password and old code stop working.
    assert member.get("/memory").status_code == 401

    again = fresh_client()
    assert again.post("/auth/login", json={"username": username, "password": "secret123"}).status_code == 401
    assert again.post("/auth/login", json={"username": username, "password": "newsecret1"}).status_code == 200

    reuse = fresh_client().post("/auth/reset", json={
        "username": username, "recovery": code, "new_password": "another1",
    })
    assert reuse.status_code == 401


def test_member_reminders_stay_private(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    alice = fresh_client()
    bob = fresh_client()

    alice.post("/auth/register", json={"username": name("rema"), "password": "secret123"})
    bob.post("/auth/register", json={"username": name("remb"), "password": "secret123"})

    try:
        made = alice.post("/reminders", json={"text": "alice private task", "seconds": 3600})
        assert made.status_code == 200

        alice_list = alice.get("/reminders").json()["reminders"]
        bob_list = bob.get("/reminders").json()["reminders"]

        assert any(item["text"] == "alice private task" for item in alice_list)
        assert all(item["text"] != "alice private task" for item in bob_list)
    finally:
        alice.delete("/reminders")
        bob.delete("/reminders")


def test_ws_voice_stays_with_the_main_account(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    anon = fresh_client()
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect("/ws/voice") as socket:
            socket.receive_json()

    member = fresh_client()
    username = name("wsvoice")
    member.post("/auth/register", json={"username": username, "password": "secret123"})
    with pytest.raises(WebSocketDisconnect):
        with member.websocket_connect("/ws/voice") as socket:
            socket.receive_json()
