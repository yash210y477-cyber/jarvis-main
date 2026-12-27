"""One-line website commands: open a site, search it, then play the first result."""

from tools import commands, web_commands


def test_open_site_and_search_in_one_command():
    action = web_commands.parse("open youtube and search freefire live")

    assert action == {
        "action": "search",
        "site": "youtube",
        "query": "freefire live",
        "play": False,
    }


def test_open_spotify_search_and_play_in_one_command():
    action = web_commands.parse("open spotify search blue eye and play it")

    assert action == {
        "action": "search",
        "site": "spotify",
        "query": "blue eye",
        "play": True,
    }


def test_play_first_and_play_it_continue_the_last_search():
    assert web_commands.parse("play 1st video") == {"action": "play_first"}
    assert web_commands.parse("play first video") == {"action": "play_first"}
    assert web_commands.parse("play it") == {"action": "play_first"}
    assert web_commands.parse("play 1st vdeo") == {"action": "play_first"}


def test_search_on_site_and_play_and_visit_forms():
    assert web_commands.parse("play blue eye on spotify") == {
        "action": "search",
        "site": "spotify",
        "query": "blue eye",
        "play": True,
    }

    assert web_commands.parse("search python on google and play first video") == {
        "action": "search",
        "site": "google",
        "query": "python",
        "play": True,
    }

    assert web_commands.parse("open youtube.com and search freefire live") == {
        "action": "search",
        "site": "youtube",
        "query": "freefire live",
        "play": False,
    }

    assert web_commands.parse("visit youtube and search free fire in youtube") == {
        "action": "search",
        "site": "youtube",
        "query": "free fire",
        "play": False,
    }


def test_normal_chat_is_not_a_website_command():
    assert web_commands.parse("hello, how are you?") is None
    assert web_commands.parse("open chrome") is None
    assert web_commands.parse("explain what a python decorator is") is None


def test_site_aliases_and_domains_map_to_the_right_search_site():
    assert web_commands.canonical_site("yt") == "youtube"
    assert web_commands.canonical_site("https://www.youtube.com/results") == "youtube"
    assert web_commands.canonical_site("open.spotify.com") == "spotify"
    assert web_commands.canonical_site("example.com") == "example.com"


def test_first_youtube_video_url_is_read_from_the_search_page(monkeypatch):
    class FakeResponse:
        ok = True
        text = '{"videoRenderer":{"videoId":"dQw4w9WgXcQ"},"title":{"runs":[{"text":"Free Fire"}]}}'

    seen = {}

    def fake_get(url, **kwargs):
        seen["url"] = url
        return FakeResponse()

    monkeypatch.setattr(web_commands.requests, "get", fake_get)

    url = web_commands._first_youtube_url("freefire live")

    assert url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert "youtube.com/results?search_query=freefire%20live" in seen["url"]


def test_run_search_remembers_last_search_and_play_first_uses_it(monkeypatch):
    opened = {}
    played = []

    monkeypatch.setattr(
        web_commands.browser,
        "search_site",
        lambda query, site="google": {
            "success": True,
            "message": f"Searching {site.capitalize()} for '{query}'",
            "url": "https://www.youtube.com/results?search_query=x",
        },
    )
    monkeypatch.setattr(
        web_commands,
        "_first_youtube_url",
        lambda query: "https://www.youtube.com/watch?v=abc123XYZ_-",
    )
    monkeypatch.setattr(
        web_commands.browser,
        "open_website",
        lambda url: opened.setdefault("url", url) or {"success": True},
    )
    monkeypatch.setattr(web_commands.time, "sleep", lambda seconds: None)

    first = web_commands.run(action="search", site="youtube", query="freefire live")
    assert first["success"] is True
    assert web_commands._LAST["site"] == "youtube"
    assert web_commands._LAST["query"] == "freefire live"

    second = web_commands.run(action="play_first")
    assert second["success"] is True
    assert opened["url"] == "https://www.youtube.com/watch?v=abc123XYZ_-"

    played.append(second)


def test_search_with_play_runs_the_first_result(monkeypatch):
    monkeypatch.setattr(
        web_commands.browser,
        "search_site",
        lambda query, site="google": {
            "success": True,
            "message": f"Searching {site.capitalize()} for '{query}'",
            "url": "https://www.youtube.com/results?search_query=x",
        },
    )
    monkeypatch.setattr(
        web_commands,
        "_first_youtube_url",
        lambda query: "https://www.youtube.com/watch?v=abc123XYZ_-",
    )
    monkeypatch.setattr(
        web_commands.browser,
        "open_website",
        lambda url: {"success": True, "message": f"Opening {url}"},
    )
    monkeypatch.setattr(web_commands.time, "sleep", lambda seconds: None)

    result = web_commands.run(
        action="search", site="youtube", query="freefire live", play=True
    )

    assert result["success"] is True
    assert "Playing the first YouTube video" in result["message"]


def test_play_first_without_a_search_says_what_to_do(monkeypatch):
    monkeypatch.setattr(web_commands, "_LAST", {"site": "", "query": "", "app": False})

    result = web_commands.run(action="play_first")

    assert result["success"] is False
    assert "no recent search" in result["error"].lower()


def test_command_runner_runs_web_commands_for_every_account(monkeypatch):
    calls = []

    def fake_tool(tool, arguments):
        calls.append((tool, arguments))
        return {"success": True, "message": "Searching YouTube for 'freefire live'"}

    monkeypatch.setattr(commands, "_run_tool", fake_tool)

    result = commands.handle("open youtube and search freefire live")

    assert result["handled"] is True
    assert calls == [
        (
            "web_command",
            {
                "action": "search",
                "site": "youtube",
                "query": "freefire live",
                "play": False,
            },
        )
    ]


def test_command_runner_runs_app_and_multi_commands(monkeypatch):
    calls = []

    def fake_tool(tool, arguments):
        calls.append((tool, arguments))
        return {"success": True, "message": f"{tool} done."}

    monkeypatch.setattr(commands, "_run_tool", fake_tool)

    one = commands.handle("open whatsapp")
    assert one["handled"] is True
    assert calls[0] == ("open_app", {"app_name": "whatsapp"})

    calls.clear()
    many = commands.handle("close terminal and open calculator")
    assert many["handled"] is True
    assert "- close terminal:" in many["reply"]
    assert "- open calculator:" in many["reply"]
    assert [tool for tool, _ in calls] == ["close_app", "open_special"]


def test_command_runner_leaves_normal_chat_for_the_ai(monkeypatch):
    monkeypatch.setattr(
        commands,
        "_run_tool",
        lambda tool, arguments: {"success": True, "message": "should not run"},
    )

    assert commands.handle("what is the capital of France?")["handled"] is False
    assert commands.handle("write a python function to reverse a list")["handled"] is False
