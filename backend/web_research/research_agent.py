"""One web research run: Jina Search -> Jina Reader -> numbered sources.

The result has no AI answer in it. The caller passes "context" to the existing
LLM (browser chat with the user's key, or local Ollama on the server), so no
new LLM integration is needed.
"""

import copy
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from config.settings import settings
from web_research import jina_reader, jina_search
from web_research.source_manager import SourceManager


logger = logging.getLogger(__name__)

MAX_RESULTS = 5
MAX_PAGES = 3

# Short cache: the same question within 5 minutes reuses the last research run.
CACHE_TTL = 300
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _cache_get(key):
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if not item:
            return None
        stamp, value = item
        if time.time() - stamp > CACHE_TTL:
            _CACHE.pop(key, None)
            return None
        return copy.deepcopy(value)


def _cache_put(key, value) -> None:
    with _CACHE_LOCK:
        if len(_CACHE) >= 100:
            oldest = min(_CACHE, key=lambda item: _CACHE[item][0])
            _CACHE.pop(oldest, None)
        _CACHE[key] = (time.time(), copy.deepcopy(value))


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def available() -> bool:
    """True when web research is on and the Jina API key is set."""

    return bool(settings.WEB_SEARCH_ENABLED and settings.JINA_API_KEY)


def research(query: str, max_sources: int = MAX_PAGES) -> dict:
    """Search the web, read the best pages and return sources plus context."""

    query = " ".join(str(query or "").split())

    if not query:
        return {"success": False, "error": "Tell me what to research."}

    if not settings.WEB_SEARCH_ENABLED:
        return {
            "success": False,
            "error": "Web research is turned off (WEB_SEARCH_ENABLED).",
        }

    if not settings.JINA_API_KEY:
        return {
            "success": False,
            "error": "Web research needs JINA_API_KEY on the server.",
        }

    try:
        pages = max(0, min(int(max_sources), MAX_PAGES))
    except (TypeError, ValueError):
        pages = MAX_PAGES

    cache_key = (query.lower(), pages)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    found = jina_search.search(query, limit=MAX_RESULTS)

    if not found.get("success"):
        return {
            "success": False,
            "query": query,
            "error": found.get("error") or "Search failed.",
        }

    manager = SourceManager()
    needs_read = []

    for item in found.get("results") or []:
        manager.add(
            item.get("title") or "",
            item.get("url") or "",
            snippet=item.get("snippet") or "",
            content=item.get("content") or "",
        )
        if not item.get("content") and item.get("url"):
            needs_read.append(item["url"])

    urls = needs_read[:pages]

    if urls:
        try:
            with ThreadPoolExecutor(max_workers=min(len(urls), 3)) as pool:
                pages_read = list(pool.map(jina_reader.read, urls))
        except Exception as error:
            logger.info("Page reading failed: %s", error)
            pages_read = []

        for page in pages_read:
            if page.get("success") and page.get("content"):
                manager.add(
                    page.get("title") or "",
                    page.get("url") or "",
                    content=page.get("content") or "",
                )

    if not len(manager):
        return {
            "success": False,
            "query": query,
            "error": "No web sources were found.",
        }

    result = {
        "success": True,
        "query": query,
        "sources": manager.sources(),
        "context": manager.context(),
        "citations": manager.citation_text(),
    }
    _cache_put(cache_key, result)
    return result
