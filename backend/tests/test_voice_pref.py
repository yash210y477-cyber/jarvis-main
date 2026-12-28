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


def test_long_text_is_made_as_short_lines(monkeypatch):

    from fastapi.testclient import TestClient

    import main as app_module
    from api import voice as voice_api
    from voice import speech

    client = TestClient(app_module.app)
    monkeypatch.setattr(app_module.settings, "PASSWORD", "")

    text = " ".join(f"This is sentence number {n} of a long reply." for n in range(1, 15))
    asked = []

    def fake_piece(chunk, voice_name):
        asked.append(chunk)
        return b"ID3" + b"0" * 1200

    monkeypatch.setattr(voice_api, "_mp3_piece", fake_piece)

    response = client.post("/voice/audio", json={"text": text, "voice": "default"})

    assert response.status_code == 200
    assert len(asked) > 1
    assert all(len(chunk) <= 220 for chunk in asked)
    assert len(response.content) == len(asked) * 1203


def test_chunks_keep_all_words_and_short_text_whole():

    from voice import speech

    assert speech.chunks("Hello there.") == ["Hello there."]
    assert speech.chunks("   ") == []

    long_text = "One two three. " * 60
    parts = speech.chunks(long_text, limit=80)

    assert len(parts) > 1
    assert " ".join(parts).split() == long_text.split()
    assert all(len(part) <= 80 for part in parts)


def test_falling_voice_uses_the_backup_voice_and_remembers(monkeypatch, tmp_path):

    from api import voice as voice_api

    monkeypatch.setattr(voice_api, "_cache_folder", lambda: tmp_path)
    monkeypatch.setattr(voice_api, "_VOICE_DOWN", {})
    monkeypatch.setattr(voice_api.time, "sleep", lambda seconds: None)

    calls = []

    async def fake_render(path, text, voice_name):
        calls.append(voice_name)
        if voice_name == "en-US-AndrewMultilingualNeural":
            raise RuntimeError("No audio was received.")
        path.write_bytes(b"ID3" + b"0" * 1200)

    monkeypatch.setattr(voice_api, "_render_audio", fake_render)

    first = voice_api._mp3_piece("Hello fallback.", "en-US-AndrewMultilingualNeural")

    assert len(first) > 1024
    assert calls[0] == "en-US-AndrewMultilingualNeural"
    assert "en-US-GuyNeural" in calls
    assert voice_api._VOICE_DOWN["en-US-AndrewMultilingualNeural"] > 0

    # The next line goes to the working voice at once, without the slow retry.
    calls.clear()
    voice_api._mp3_piece("A second line after the failure.", "en-US-AndrewMultilingualNeural")

    assert calls == ["en-US-GuyNeural"]


def test_audio_endpoint_returns_quiet_204_when_no_voice_works(monkeypatch, tmp_path):

    from fastapi.testclient import TestClient

    import main as app_module
    from api import voice as voice_api

    client = TestClient(app_module.app)
    monkeypatch.setattr(app_module.settings, "PASSWORD", "")
    monkeypatch.setattr(voice_api, "_cache_folder", lambda: tmp_path)
    monkeypatch.setattr(voice_api, "_VOICE_DOWN", {})
    monkeypatch.setattr(voice_api.time, "sleep", lambda seconds: None)

    async def broken_render(path, text, voice_name):
        raise RuntimeError("No audio was received.")

    monkeypatch.setattr(voice_api, "_render_audio", broken_render)

    response = client.post(
        "/voice/audio",
        json={"text": "This one cannot be spoken by the server.", "voice": "en-US-JennyNeural"},
    )

    assert response.status_code == 204
    assert response.headers.get("x-voice-fallback") == "browser"


def test_audio_endpoint_refuses_empty_text(monkeypatch):

    from fastapi.testclient import TestClient

    import main as app_module

    client = TestClient(app_module.app)
    monkeypatch.setattr(app_module.settings, "PASSWORD", "")

    response = client.post("/voice/audio", json={"text": "   "})

    assert response.status_code == 400
