"""Jina Search client: finds web pages with one Jina API key.

One request is a POST to https://s.jina.ai/search with {"q": ..., "num": ...}
and the Authorization: Bearer JINA_API_KEY header. The same JINA_API_KEY is
used for Jina Search and Jina Reader.
"""

import logging
import time

import requests

from config.settings import settings


logger = logging.getLogger(__name__)

TIMEOUT = 25
ATTEMPTS = 2


def available() -> bool:
    """True when web search is on and a Jina API key is set."""

    return bool(
        settings.WEB_SEARCH_ENABLED
        and settings.JINA_API_KEY
        and settings.JINA_SEARCH_URL
    )


def _clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def search(query: str, limit: int = 5, news: bool = False) -> dict:
    """Search the web with Jina Search.

    Returns {"success": True, "query": ..., "results": [{title, url, snippet, content}]}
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

    if not settings.JINA_API_KEY:
        return {
            "success": False,
            "error": "Web search needs JINA_API_KEY on the server.",
        }

    count = max(1, min(int(limit or 5), 10))
    headers = {
        "Authorization": f"Bearer {settings.JINA_API_KEY}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        # Snippets only, without crawling every result page. This keeps the
        # search fast; the reader then fetches only the top pages it needs.
        "X-Respond-With": "no-content",
    }
    body = {"q": query, "num": count}
    if news:
        body["tbs"] = "qdr:d"

    response = None
    for attempt in range(ATTEMPTS):
        try:
            response = requests.post(
                settings.JINA_SEARCH_URL,
                json=body,
                headers=headers,
                timeout=TIMEOUT,
            )
            break
        except requests.RequestException as error:
            logger.info("Jina Search did not answer: %s", error)
            if attempt + 1 < ATTEMPTS:
                time.sleep(1.5)
    if response is None:
        return {"success": False, "error": "Could not reach Jina Search."}

    if response.status_code in (401, 403):
        return {
            "success": False,
            "error": "Jina Search refused the API key. Check JINA_API_KEY.",
        }
    if response.status_code == 429:
        return {
            "success": False,
            "error": "Jina Search rate limit reached. Try again in a minute.",
        }
    if response.status_code >= 400:
        return {
            "success": False,
            "error": f"Jina Search failed ({response.status_code}).",
        }

    try:
        payload = response.json()
    except ValueError:
        return {"success": False, "error": "Jina Search returned a bad reply."}

    items = payload.get("data") if isinstance(payload, dict) else None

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
            "snippet": _clean(item.get("description") or item.get("snippet"), 400),
            "content": str(item.get("content") or "").strip(),
        })

        if len(results) >= count:
            break

    if not results:
        return {"success": False, "error": f"No web results found for '{query}'."}

    return {"success": True, "query": query, "results": results}
