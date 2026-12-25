"""Each account keeps its own voice, and the server makes audio the browser can play."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from voice import preference


def test_the_saved_voice_survives_and_rejects_nonsense():

    assert preference.current() == "default"

    preference.save("en-IN-NeerjaNeural")

    assert preference.current() == "en-IN-NeerjaNeural"
    assert preference.resolve() == "en-IN-NeerjaNeural"

    with pytest.raises(ValueError):
        preference.save("en-US-NotARealVoice")

    assert preference.current() == "en-IN-NeerjaNeural"


def test_the_default_choice_names_a_real_voice():

    preference.save("default")

    name = preference.resolve()

    assert name.startswith(("en-", "hi-"))


def test_options_show_the_chosen_voice_id(monkeypatch):

    from fastapi.testclient import TestClient

    import main as app_module

    client = TestClient(app_module.app)

    monkeypatch.setattr(app_module.settings, "PASSWORD", "")

    preference.save("en-GB-RyanNeural")

    body = client.get("/voice/options").json()

    assert body["current"] == "en-GB-RyanNeural"
    assert any(item["id"] == body["current"] for item in body["voices"])

    confirmed = client.post(
        "/voice/voice", json={"voice": "en-IN-PrabhatNeural"}
    ).json()

    assert confirmed["success"] is True
    assert confirmed["current"] == "en-IN-PrabhatNeural"
    assert preference.current() == "en-IN-PrabhatNeural"


def test_audio_endpoint_speaks_in_the_picked_voice(monkeypatch):

    from fastapi.testclient import TestClient

    import main as app_module
    from api import voice as voice_api

    client = TestClient(app_module.app)
    monkeypatch.setattr(app_module.settings, "PASSWORD", "")

    asked = {}

    def fake_piece(text, voice_name):
        asked["text"] = text
        asked["voice"] = voice_name
        return b"ID3" + b"0" * 2000

    monkeypatch.setattr(voice_api, "_mp3_piece", fake_piece)

    response = client.post(
        "/voice/audio",
        json={"text": "Hello there", "voice": "en-US-JennyNeural"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/")
    assert asked["voice"] == "en-US-JennyNeural"
    assert "Hello there" in asked["text"]


def test_audio_endpoint_refuses_empty_text(monkeypatch):

    from fastapi.testclient import TestClient

    import main as app_module

    client = TestClient(app_module.app)
    monkeypatch.setattr(app_module.settings, "PASSWORD", "")

    response = client.post("/voice/audio", json={"text": "   "})

    assert response.status_code == 400
