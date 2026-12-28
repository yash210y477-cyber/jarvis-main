"""App names stay names: URLs, paths and code text never launch anything."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.launcher import WindowsLauncher, _matches


def test_app_names_reject_urls_paths_and_code_text():

    launcher = WindowsLauncher()

    for bad in (
        "javascript:alert(1)",
        "https://example.com",
        "..\\windows\\system32",
        "cmd /c calc",
        "file:///C:/secret.txt",
    ):
        ok, message = launcher.open(bad)
        assert ok is False
        assert "not found" in message


def test_short_names_only_match_whole_words():

    assert _matches("java", "javascript alert") is False
    assert _matches("chrome", "google chrome") is True
    assert _matches("calc", "open calc now") is True
    assert _matches("a", "a very long target") is False
