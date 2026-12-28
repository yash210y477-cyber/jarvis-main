"""One web research run: Endless Search -> Jina Reader -> numbered sources.

The result has no AI answer in it. The caller passes "context" to the existing
LLM (browser chat with the user's key, or local Ollama on the server), so no
new LLM integration is needed.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from config.settings import settings
from web_research import endless_search, jina_reader
from web_research.source_manager import SourceManager


logger = logging.getLogger(__name__)

MAX_RESULTS = 5
MAX_PAGES = 3


def available() -> bool:
    """True when web research is on and the search key is set."""

    return bool(settings.WEB_SEARCH_ENABLED and settings.ENDLESS_SEARCH_KEY)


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

    if not settings.ENDLESS_SEARCH_KEY:
        return {
            "success": False,
            "error": "Web research needs ENDLESS_SEARCH_KEY on the server.",
        }

    try:
        pages = max(0, min(int(max_sources), MAX_PAGES))
    except (TypeError, ValueError):
        pages = MAX_PAGES

    found = endless_search.search(query, limit=MAX_RESULTS)

    if not found.get("success"):
        return {
            "success": False,
            "query": query,
            "error": found.get("error") or "Search failed.",
        }

    manager = SourceManager()

    for item in found.get("results") or []:
        manager.add(
            item.get("title") or "",
            item.get("url") or "",
            snippet=item.get("snippet") or "",
        )

    urls = [source["url"] for source in manager.sources()[:pages]]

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

    return {
        "success": True,
        "query": query,
        "sources": manager.sources(),
        "context": manager.context(),
        "citations": manager.citation_text(),
    }
