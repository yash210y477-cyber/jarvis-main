import pytest
from fastapi.testclient import TestClient

import main as app_module
from config.settings import settings
from web_research import jina_reader, jina_search, research_agent
from web_research.source_manager import SourceManager


client = TestClient(app_module.app)


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


@pytest.fixture()
def search_key(monkeypatch):
    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(settings, "JINA_API_KEY", "jina_test")
    monkeypatch.setattr(settings, "JINA_SEARCH_URL", "https://s.jina.ai/search")
    monkeypatch.setattr(settings, "JINA_READER_URL", "https://r.jina.ai")


def test_search_needs_a_key_and_sends_the_query(monkeypatch):

    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(settings, "JINA_API_KEY", "")

    called = []
    monkeypatch.setattr(jina_search.requests, "post", lambda *a, **k: called.append(1))

    missing = jina_search.search("latest moon mission")

    assert missing["success"] is False
    assert "JINA_API_KEY" in missing["error"]
    assert called == []


def test_search_cleans_results_and_skips_bad_links(search_key, monkeypatch):

    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(200, {"data": [
            {"title": "  Chandrayaan   4 ", "url": "https://isro.gov.in/c4", "description": " ISRO  plans ", "content": "  Full text  "},
            {"title": "Duplicate", "url": "https://isro.gov.in/c4", "description": "again"},
            {"title": "No link", "url": "", "description": "skip"},
            {"title": "Other", "url": "https://example.com/news", "description": "More news"},
        ]})

    monkeypatch.setattr(jina_search.requests, "post", fake_post)

    found = jina_search.search("chandrayaan 4 launch", limit=4)

    assert found["success"] is True
    assert [item["url"] for item in found["results"]] == [
        "https://isro.gov.in/c4",
        "https://example.com/news",
    ]
    assert found["results"][0]["title"] == "Chandrayaan 4"
    assert found["results"][0]["snippet"] == "ISRO plans"
    assert found["results"][0]["content"] == "Full text"
    assert calls[0]["url"] == "https://s.jina.ai/search"
    assert calls[0]["json"] == {"q": "chandrayaan 4 launch", "num": 4}
    assert calls[0]["headers"]["Authorization"] == "Bearer jina_test"
    assert calls[0]["headers"]["X-Respond-With"] == "no-content"


def test_search_retries_once_after_a_network_error(search_key, monkeypatch):

    import requests as real_requests

    attempts = []

    def flaky_post(url, json=None, headers=None, timeout=None):
        attempts.append(timeout)
        if len(attempts) == 1:
            raise real_requests.Timeout("slow")
        return FakeResponse(200, {"data": [
            {"title": "One", "url": "https://one.example/a", "description": "ok"},
        ]})

    monkeypatch.setattr(jina_search.requests, "post", flaky_post)
    monkeypatch.setattr(jina_search.time, "sleep", lambda seconds: None)

    found = jina_search.search("retry question")

    assert found["success"] is True
    assert len(attempts) == 2

    monkeypatch.setattr(jina_search.requests, "post", lambda *a, **k: (_ for _ in ()).throw(real_requests.ConnectionError("down")))
    down = jina_search.search("retry question two")
    assert down["success"] is False
    assert "Could not reach Jina Search" in down["error"]


def test_search_reports_key_and_limit_errors(search_key, monkeypatch):

    monkeypatch.setattr(
        jina_search.requests, "post", lambda *a, **k: FakeResponse(401)
    )
    assert "API key" in jina_search.search("hello world")["error"]

    monkeypatch.setattr(
        jina_search.requests, "post", lambda *a, **k: FakeResponse(429)
    )
    assert "limit" in jina_search.search("hello world")["error"].lower()


def test_jina_reader_returns_clean_text_and_uses_the_key(search_key, monkeypatch):

    calls = []

    def fake_get(url, headers=None, timeout=None):
        calls.append({"url": url, "headers": headers})
        return FakeResponse(200, text="Title: ISRO News\n\nMarkdown body of the page.")

    monkeypatch.setattr(jina_reader.requests, "get", fake_get)

    page = jina_reader.read("https://isro.gov.in/c4")

    assert page["success"] is True
    assert page["title"] == "ISRO News"
    assert "Markdown body" in page["content"]
    assert calls[0]["url"] == "https://r.jina.ai/https://isro.gov.in/c4"
    assert calls[0]["headers"]["Authorization"] == "Bearer jina_test"


def test_jina_reader_rejects_unknown_links(search_key, monkeypatch):

    monkeypatch.setattr(jina_reader.requests, "get", lambda *a, **k: FakeResponse(200))
    assert jina_reader.read("file:///etc/passwd")["success"] is False


def test_sources_are_numbered_once_and_cut_to_budget():

    manager = SourceManager(max_context_chars=600)

    first = manager.add("Page A", "https://example.com/a#part", content="A" * 400)
    again = manager.add("Page A copy", "https://example.com/a/", snippet="short")
    second = manager.add("Page B", "https://example.com/b", content="B" * 400)

    assert (first, again, second) == (1, 1, 2)
    assert len(manager) == 2
    assert "Page A copy" not in [item["title"] for item in manager.sources()]

    context = manager.context()

    assert context.startswith("[1] Page A")
    assert len(context) <= 600
    assert manager.citation_text().splitlines()[0] == "[1] Page A - https://example.com/a#part"


def test_research_reads_only_pages_without_content(search_key, monkeypatch):

    monkeypatch.setattr(jina_search, "search", lambda query, limit=5: {
        "success": True,
        "query": query,
        "results": [
            {"title": "One", "url": "https://one.example/a", "snippet": "first snippet", "content": "Search gave the page text"},
            {"title": "Two", "url": "https://two.example/b", "snippet": "second snippet", "content": ""},
        ],
    })

    read = []

    def fake_read(url, max_chars=5000):
        read.append(url)
        return {"success": True, "url": url, "title": "Read " + url, "content": "Full text of " + url}

    monkeypatch.setattr(jina_reader, "read", fake_read)

    result = research_agent.research("new telescope news")

    assert result["success"] is True
    assert [item["id"] for item in result["sources"]] == [1, 2]
    assert read == ["https://two.example/b"]
    assert "[1] One" in result["context"]
    assert "Search gave the page text" in result["context"]
    assert "Full text of https://two.example/b" in result["context"]
    assert "Sources" not in result  # the caller adds the answer and the citation list


def test_research_reports_missing_key(monkeypatch):

    monkeypatch.setattr(settings, "WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(settings, "JINA_API_KEY", "")

    result = research_agent.research("latest news")

    assert result["success"] is False
    assert "JINA_API_KEY" in result["error"]
    assert research_agent.available() is False


def test_research_endpoint_needs_login_and_returns_sources(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")

    assert client.post("/research", json={"query": "latest news"}).status_code == 401

    monkeypatch.setattr(research_agent, "research", lambda query: {
        "success": True,
        "query": query,
        "sources": [{"id": 1, "title": "One", "url": "https://example.com", "snippet": ""}],
        "context": "[1] One\nURL: https://example.com\ntext",
        "citations": "[1] One - https://example.com",
    })

    response = client.post(
        "/research",
        json={"query": " latest news "},
        auth=("owner", "open-sesame"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["query"] == "latest news"
    assert body["sources"][0]["url"] == "https://example.com"
    assert client.post(
        "/research", json={"query": "   "}, auth=("owner", "open-sesame")
    ).status_code == 400


def test_research_caches_the_same_question_for_a_short_time(search_key, monkeypatch):

    research_agent.clear_cache()
    calls = []

    def fake_search(query, limit=5):
        calls.append(query)
        return {
            "success": True,
            "query": query,
            "results": [
                {"title": "One", "url": "https://one.example/a", "snippet": "first", "content": "Search text"},
            ],
        }

    monkeypatch.setattr(jina_search, "search", fake_search)
    monkeypatch.setattr(jina_reader, "read", lambda *a, **k: {"success": False})

    first = research_agent.research("cache test question")
    second = research_agent.research("  Cache   Test Question  ")

    assert first["success"] is True
    assert second["success"] is True
    assert len(calls) == 1

    # Callers get their own copy, so a change in one reply cannot spoil the cache.
    first["sources"].clear()
    assert research_agent.research("cache test question")["sources"][0]["url"] == "https://one.example/a"
    research_agent.clear_cache()


def test_research_endpoint_has_a_per_user_rate_limit(monkeypatch):

    monkeypatch.setattr(app_module.settings, "PASSWORD", "open-sesame")
    monkeypatch.setattr(app_module, "_RESEARCH_CALLS", {})
    monkeypatch.setattr(research_agent, "research", lambda query: {
        "success": True,
        "query": query,
        "sources": [{"id": 1, "title": "One", "url": "https://example.com", "snippet": ""}],
        "context": "text",
        "citations": "[1] One",
    })

    for _ in range(app_module.RESEARCH_LIMIT):
        ok = client.post("/research", json={"query": "news"}, auth=("owner", "open-sesame"))
        assert ok.status_code == 200

    blocked = client.post("/research", json={"query": "news"}, auth=("owner", "open-sesame"))
    assert blocked.status_code == 429
    assert "Too many web searches" in blocked.json()["detail"]

    # Another account has its own limit.
    other = client.post("/research", json={"query": "news"}, auth=("member", "open-sesame"))
    assert other.status_code == 200


def test_web_research_tool_runs_on_the_server():

    from remote.device_bridge import device_tool
    from tools import builtin

    assert device_tool("web_research") is False
    assert builtin.REGISTRY.get("web_research")["handler"] is research_agent.research
