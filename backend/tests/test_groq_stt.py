"""Server API keys are never used for speech; calls use the local model."""

import numpy as np

from config.settings import settings


class Local:
    def transcribe(self, audio, language=None):
        return "local answer"


def test_groq_key_in_env_is_ignored(monkeypatch):
    """A GROQ_API_KEY left in the server env must not enable Groq speech."""

    from voice import stt

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GROQ_STT", True, raising=False)
    monkeypatch.setattr(stt, "shared", lambda: Local())

    assert stt.calls().transcribe(np.zeros(16000, dtype=np.float32)) == "local answer"


def test_there_is_no_keyed_speech_client_anymore():
    from voice import stt

    assert not hasattr(stt, "GroqSpeechToText")
    assert not hasattr(stt, "network_stt")
