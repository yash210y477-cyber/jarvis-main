"""Endless Search client (private SearXNG search with a free API key).

Get a free key at https://search.endless.sbs and set ENDLESS_SEARCH_KEY.
One request is one GET to https://api.endless.sbs/search?q=...&format=json
with the X-API-Key header. The free plan allows 100 calls a day.
"""

import logging

import requests

from config.settings import settings


logger = logging.getLogger(__name__)

TIMEOUT = 15


def available() -> bool:
    """True when web search is on and an Endless Search key is set."""

    return bool(
        settings.WEB_SEARCH_ENABLED
        and settings.ENDLESS_SEARCH_KEY
        and settings.ENDLESS_SEARCH_URL
    )


def _clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def search(query: str, limit: int = 5, news: bool = False) -> dict:
    """Search the web with Endless Search.

    Returns {"success": True, "query": ..., "results": [{title, url, snippet}]}
    or {"success": False, "error": ...}.
    """

    query = " ".join(str(query or "").split())

    if not query:
        return {"success": False, "error": "Tell me what to search for."}

    if not settings.WEB_SEARCH_ENABLED:
        return {
            "success": False,
            "error": "Web search is turned off (WEB_SEARCH_ENABLED).",
        }

    if not settings.ENDLESS_SEARCH_KEY:
        return {
            "success": False,
            "error": "Web search needs ENDLESS_SEARCH_KEY on the server.",
        }

    count = max(1, min(int(limit or 5), 10))
    params = {"q": query, "format": "json"}
    if news:
        params["categories"] = "news"
    headers = {
        "X-API-Key": settings.ENDLESS_SEARCH_KEY,
        "Accept": "application/json",
    }

    try:
        response = requests.get(
            settings.ENDLESS_SEARCH_URL,
            params=params,
            headers=headers,
            timeout=TIMEOUT,
        )
    except requests.RequestException as error:
        logger.info("Endless Search did not answer: %s", error)
        return {"success": False, "error": "Could not reach Endless Search."}

    if response.status_code in (401, 403):
        return {
            "success": False,
            "error": "Endless Search refused the API key. Check ENDLESS_SEARCH_KEY.",
        }
    if response.status_code == 429:
        return {
            "success": False,
            "error": "Endless Search daily limit reached. Try again later.",
        }
    if response.status_code >= 400:
        return {
            "success": False,
            "error": f"Endless Search failed ({response.status_code}).",
        }

    try:
        payload = response.json()
    except ValueError:
        return {"success": False, "error": "Endless Search returned a bad reply."}

    items = payload.get("results") if isinstance(payload, dict) else None

    results = []
    seen = set()

    for item in items or []:
        if not isinstance(item, dict):
            continue

        url = str(item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or url in seen:
            continue

        seen.add(url)
        results.append({
            "title": _clean(item.get("title"), 200) or url,
            "url": url,
            "snippet": _clean(item.get("content") or item.get("snippet"), 400),
        })

        if len(results) >= count:
            break

    if not results:
        return {"success": False, "error": f"No web results found for '{query}'."}

    return {"success": True, "query": query, "results": results}
