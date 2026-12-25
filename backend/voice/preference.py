"""The voice each account picked in Settings, kept across restarts."""

import os
from pathlib import Path

DEFAULT = "default"


def _options() -> set:
    """The six voice ids Settings offers."""

    from config.settings import settings

    return {item["id"] for item in settings.VOICE_OPTIONS}


def _file() -> Path:
    """Where the choice is kept for this account (main or member)."""

    from memory.storage import user_data_dir

    return Path(user_data_dir()) / "voice.txt"


def _cloud() -> bool:
    from memory import db

    return db.tidb_enabled()


def saved() -> str:
    """The raw saved choice, or "" when nothing was chosen yet."""

    if _cloud():

        try:
            from memory.storage import Storage

            return (Storage().get_meta("voice") or "").strip()

        except Exception:

            return ""

    try:

        return _file().read_text(encoding="utf-8").strip()

    except Exception:

        return ""


def current() -> str:
    """The saved choice as one of the option ids, or "default"."""

    choice = saved()

    return choice if choice in _options() else DEFAULT


def save(choice: str) -> str:
    """Remember the choice for this account; raises ValueError on a bad id."""

    choice = (choice or "").strip()

    if choice not in _options() | {DEFAULT}:

        raise ValueError("That voice is not one of the six options.")

    if _cloud():

        from memory.storage import Storage

        Storage().set_meta("voice", choice)

        return choice

    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(choice, encoding="utf-8")

    return choice


def default_name() -> str:
    """The real edge voice the app ships with."""

    name = (os.getenv("TTS_VOICE", "en-US-AndrewMultilingualNeural") or "").strip()

    return name or "en-US-AndrewMultilingualNeural"


def resolve(choice: str = "") -> str:
    """A real edge voice name for an option id, or for the saved choice."""

    choice = (choice or current()).strip()

    if choice not in _options() | {DEFAULT}:

        choice = current()

    return default_name() if choice == DEFAULT else choice
