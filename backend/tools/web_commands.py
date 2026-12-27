"""One-line website commands: open a site, search it, and play the first result.

Examples:
    open youtube and search freefire live
    open spotify search blue eye and play it
    play 1st video
    search python decorators on google

The last search is remembered so a follow-up like "play 1st video" works.
"""

import re
import time
from urllib.parse import quote, urlparse

import requests

from tools import browser

# Sites people name in a command: aliases plus the search engines we know.
_SITE_KEYS = sorted(
    set(browser.SITE_ALIASES) | set(browser.SEARCH_ENGINES), key=len, reverse=True
)

_SITE_RE = (
    r"(?:"
    + "|".join(re.escape(key) for key in _SITE_KEYS)
    + r"|[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)+(?:/[^\s]*)?)"
)

_HOST_SEARCH = {
    "youtube.com": "youtube",
    "google.com": "google",
    "github.com": "github",
    "wikipedia.org": "wikipedia",
    "en.wikipedia.org": "wikipedia",
    "amazon.in": "amazon",
    "amazon.com": "amazon",
    "flipkart.com": "flipkart",
    "open.spotify.com": "spotify",
}

_PLAY_WORDS = {"play", "bajao", "chalao", "start"}

# "blue eye and play it" -> query "blue eye", play True
_PLAY_TAIL = re.compile(
    r"\s*(?:,|\band\b|\bthen\b|\baur\b|\bphir\b)?\s*\bplay\b"
    r"(?:\s+(?:it|this|that|now|it\s+now|first(?:\s+\w+)?|"
    r"the\s+first(?:\s+\w+)?|1st(?:\s+\w+)?))?\s*$",
    re.I,
)

_OPEN_RE = re.compile(
    rf"^(?:jarvis[,\s]+)?(?:please\s+)?"
    rf"(?:open|visit|go\s+to|launch|start|kholo|khol)\s+(?:the\s+)?"
    rf"(?P<site>{_SITE_RE})(?![a-z0-9.-])(?P<rest>.*)$",
    re.I,
)

_COMPOUND_RE = re.compile(
    r"^(?:\s*(?:and|then|aur|phir|,)\s*)?"
    r"(?P<verb>search|find|look\s+for|browse|khojo|dhundo|play|bajao|chalao)"
    r"\s+(?P<query>.+)$",
    re.I,
)

_PLAY_FIRST_RE = re.compile(
    r"^(?:jarvis[,\s]+)?(?:please\s+)?(?:play|chalao|bajao)\s+"
    r"(?:the\s+)?(?:first|1st|top|pehla|pehli|one)\b(?:\s+.*)?$",
    re.I,
)

_PLAY_IT_RE = re.compile(
    r"^(?:jarvis[,\s]+)?(?:please\s+)?(?:play|chalao|bajao)\s+"
    r"(?:it|this|that)(?:\s+now)?\s*$",
    re.I,
)

_SEARCH_ON_RE = re.compile(
    rf"^(?:jarvis[,\s]+)?(?:please\s+)?(?:search|find|look\s+for|khojo|dhundo)\s+"
    rf"(?P<query>.+?)\s+(?:on|in|pe|par)\s+(?P<site>{_SITE_RE})\s*(?P<tail>.*)$",
    re.I,
)

_PLAY_ON_RE = re.compile(
    rf"^(?:jarvis[,\s]+)?(?:please\s+)?(?:play|bajao|chalao)\s+"
    rf"(?P<query>.+?)\s+(?:on|in|pe|par)\s+(?P<site>{_SITE_RE})\s*$",
    re.I,
)

# The latest search on the PC, so "play 1st video" knows what to open.
_LAST = {"site": "", "query": "", "app": False}


def canonical_site(site: str) -> str:
    """Turn an alias or domain into the name the search tools understand."""

    raw = (site or "").strip().lower()

    if raw in browser.SEARCH_ENGINES:
        return raw

    if raw in browser.SITE_ALIASES:
        raw = browser.SITE_ALIASES[raw]

    if raw.startswith(("http://", "https://")):
        host = urlparse(raw).netloc.lower()
    else:
        host = raw.split("/")[0].lower()

    if host.startswith("www."):
        host = host[4:]

    return _HOST_SEARCH.get(host, host)


def _clean(text: str) -> str:
    return (text or "").strip().strip(" .,!?")


def _split_play(query: str):
    """(query, wants_play) from 'blue eye and play it'."""

    query = _clean(query)

    if _PLAY_TAIL.search(query):
        before = _PLAY_TAIL.sub("", query)
        before = _clean(before)
        if before:
            return before, True

    return query, False


def _strip_site_suffix(query: str) -> str:
    """'free fire in youtube' -> 'free fire'."""

    query = _clean(query)

    for _ in range(2):
        match = re.search(
            rf"\s+(?:on|in|pe|par)\s+(?:the\s+)?(?:{_SITE_RE})\s*$", query, re.I
        )
        if not match:
            break
        query = _clean(query[: match.start()])

    return query


def _search_action(site: str, query: str, play: bool = False) -> dict:
    return {
        "action": "search",
        "site": canonical_site(site),
        "query": query,
        "play": bool(play),
    }


def parse(message: str):
    """Read one website command, or return None when it is normal chat."""

    text = " ".join((message or "").strip().split())

    if not text:
        return None

    if _PLAY_FIRST_RE.match(text) or _PLAY_IT_RE.match(text):
        return {"action": "play_first"}

    match = _PLAY_ON_RE.match(text)
    if match:
        query, _ = _split_play(match.group("query"))
        if query:
            return _search_action(match.group("site"), query, play=True)

    match = _OPEN_RE.match(text)
    if match:
        rest = (match.group("rest") or "").strip()
        compound = _COMPOUND_RE.match(rest)
        if compound:
            query = compound.group("query")
            play = compound.group("verb").lower() in _PLAY_WORDS
            query, also_play = _split_play(query)
            query = _strip_site_suffix(query)
            if query:
                return _search_action(match.group("site"), query, play=play or also_play)

    match = _SEARCH_ON_RE.match(text)
    if match:
        query, play = _split_play(match.group("query"))
        query = _strip_site_suffix(query)
        tail_play = bool(re.search(r"\bplay\b", match.group("tail") or "", re.I))
        if query:
            return _search_action(
                match.group("site"), query, play=play or tail_play
            )

    return None


def _first_youtube_url(query: str) -> str:
    """The watch URL of the first YouTube result, or '' when it cannot be read."""

    url = browser.SEARCH_ENGINES["youtube"] + quote(query)
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=8,
        )
    except Exception:
        return ""

    if not response.ok:
        return ""

    page = response.text

    for pattern in (
        r'"videoRenderer":\{"videoId":"([\w-]{11})"',
        r'"videoId":"([\w-]{11})"',
    ):
        found = re.search(pattern, page)
        if found:
            return "https://www.youtube.com/watch?v=" + found.group(1)

    return ""


def _focus_browser() -> bool:
    """Bring the browser or Spotify window to the front on Windows."""

    try:
        import ctypes

        from tools import windows

        for hints in (
            ("spotify",),
            ("google chrome", "chrome", "microsoft edge", "firefox"),
        ):
            window = windows.find_matching(hints)
            if not window:
                continue
            user32 = ctypes.windll.user32
            user32.ShowWindow(window["handle"], 9)
            user32.SetForegroundWindow(window["handle"])
            time.sleep(0.3)
            return True
    except Exception:
        pass
    return False


def _press(key: str) -> bool:
    try:
        from tools import screen_agent

        screen_agent.press(key)
        return True
    except Exception:
        return False


def _play_spotify(query: str, in_app: bool) -> dict:
    if not in_app:
        return {
            "success": False,
            "error": (
                "The Spotify app is not installed, so the web search is open. "
                "Click the first song to play it."
            ),
        }

    _focus_browser()
    time.sleep(1.2)
    _press("down")
    time.sleep(0.3)
    _press("enter")
    time.sleep(0.3)

    return {
        "success": True,
        "message": f"Playing the first Spotify result for '{query}'.",
    }


def play_first(site: str = "", query: str = "", in_app: bool = False) -> dict:
    """Play the first result of the last search (YouTube and Spotify)."""

    site = canonical_site(site or _LAST.get("site") or "")
    query = _clean(query or _LAST.get("query") or "")
    in_app = bool(in_app or _LAST.get("app"))

    if not query:
        return {
            "success": False,
            "error": (
                "There is no recent search to play. First say a command like "
                "\"open youtube and search freefire live\"."
            ),
        }

    if site == "youtube":
        watch = _first_youtube_url(query)
        if not watch:
            return {
                "success": False,
                "error": (
                    f"Could not find the first YouTube video for '{query}'. "
                    "The search page is open; click the video yourself."
                ),
            }
        browser.open_website(watch)
        return {
            "success": True,
            "url": watch,
            "message": f"Playing the first YouTube video for '{query}'.",
        }

    if site == "spotify":
        return _play_spotify(query, in_app)

    return {
        "success": False,
        "error": (
            f"Auto-play is ready for YouTube and Spotify only. "
            f"The {site or 'site'} search for '{query}' is open."
        ),
    }


def run(
    action: str = "search",
    site: str = "",
    query: str = "",
    play: bool = False,
    **_extra,
) -> dict:
    """Run one website command. Works on the PC or the server when no agent is on."""

    if action == "play_first":
        result = play_first()
        result["action"] = "play_first"
        return result

    site = canonical_site(site)
    query = _clean(query)

    if not query:
        return {"success": False, "error": "Tell me what to search for."}

    result = browser.search_site(query, site) if site else browser.google_search(query)
    if not isinstance(result, dict):
        result = {"success": False, "error": "The search could not start."}

    _LAST.update(
        {
            "site": site,
            "query": query,
            "app": bool(result.get("app")),
        }
    )

    message = result.get("message") or f"Searching {site or 'Google'} for '{query}'."
    final = {**result, "action": "search", "site": site, "query": query}

    if not result.get("success"):
        return final

    if not play:
        final["message"] = message
        return final

    time.sleep(1.5)
    played = play_first(site=site, query=query, in_app=bool(result.get("app")))
    final["played"] = played
    final["success"] = bool(played.get("success"))
    if played.get("success"):
        final["message"] = f"{message} {played.get('message', '')}".strip()
    else:
        final["message"] = (
            f"{message} {played.get('error') or 'Could not play the first result.'}"
        ).strip()
        final["error"] = played.get("error") or "Could not play the first result."

    return final
