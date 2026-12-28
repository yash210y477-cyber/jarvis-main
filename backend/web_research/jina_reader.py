"""Jina Reader client: turns one web page into clean Markdown.

A plain GET to https://r.jina.ai/<url> works without a key (about 20 requests
a minute). Set JINA_API_KEY for higher limits; the key is sent as a Bearer
token and is never logged.
"""

import logging

import requests

from config.settings import settings


logger = logging.getLogger(__name__)

TIMEOUT = 15
MAX_CHARS = 5000


def configured() -> bool:
    return bool(settings.JINA_READER_URL)


def _title_of(markdown: str) -> str:
    """Jina puts the page title in a short header at the top of the text."""

    for line in markdown.splitlines()[:8]:
        if line.lower().startswith("title:"):
            return " ".join(line.split(":", 1)[1].split())[:200]
    return ""


def read(url: str, max_chars: int = MAX_CHARS) -> dict:
    """Read one page and return its title and clean text."""

    url = str(url or "").strip()

    if not url.startswith(("http://", "https://")):
        return {"success": False, "url": url, "error": "Not a web address."}

    base = (settings.JINA_READER_URL or "https://r.jina.ai").rstrip("/")
    headers = {"Accept": "text/plain", "X-Return-Format": "markdown"}
    if settings.JINA_API_KEY:
        headers["Authorization"] = f"Bearer {settings.JINA_API_KEY}"

    try:
        response = requests.get(
            f"{base}/{url}",
            headers=headers,
            timeout=TIMEOUT,
        )
    except requests.RequestException as error:
        logger.info("Jina Reader did not answer for %s: %s", url, error)
        return {"success": False, "url": url, "error": "Jina Reader did not answer."}

    if response.status_code in (401, 403):
        return {
            "success": False,
            "url": url,
            "error": "Jina Reader refused the API key. Check JINA_API_KEY.",
        }
    if response.status_code == 429:
        return {
            "success": False,
            "url": url,
            "error": "Jina Reader rate limit reached.",
        }
    if response.status_code >= 400:
        return {
            "success": False,
            "url": url,
            "error": f"Jina Reader failed ({response.status_code}).",
        }

    text = (response.text or "").strip()
    if not text:
        return {"success": False, "url": url, "error": "The page was empty."}

    title = _title_of(text)

    limit = max(200, int(max_chars or MAX_CHARS))
    if len(text) > limit:
        text = text[:limit].rsplit("\n", 1)[0] + "\n..."

    return {"success": True, "url": url, "title": title, "content": text}
