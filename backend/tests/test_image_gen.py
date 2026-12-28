"""Drawing uses a keyless image service; no server provider key is needed."""

import io
from pathlib import Path

from PIL import Image

from tools import image_gen


class FakePicture:
    """An image reply from the keyless image service."""

    status_code = 200
    headers = {"content-type": "image/jpeg"}

    def __init__(self, content, status_code=200, text="", headers=None):
        self.content = content
        self.status_code = status_code
        self.text = text
        if headers is not None:
            self.headers = headers


def jpeg_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buffer, format="JPEG")
    return buffer.getvalue()


def test_pictures_never_land_in_the_data_folder():
    """Only the Download button may leave a picture on the machine."""

    from memory.storage import data_dir

    folder = image_gen.images_dir()

    assert folder != data_dir() / "images"
    assert data_dir() not in folder.parents


def test_the_cache_drops_pictures_nobody_downloaded(tmp_path, monkeypatch):
    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)

    old = tmp_path / "old.png"
    old.write_bytes(b"x")
    fresh = tmp_path / "fresh.png"
    fresh.write_bytes(b"y")

    stale = 1700000000

    import os

    os.utime(old, (stale, stale))

    image_gen.prune(hours=1)

    assert not old.exists()
    assert fresh.exists()


def test_drawing_needs_no_server_api_key(tmp_path, monkeypatch):
    """The public server has no provider key; drawing must still work."""

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("IMAGE_ENABLED", raising=False)
    monkeypatch.delenv("IMAGE_SERVICE_URL", raising=False)
    monkeypatch.delenv("IMAGE_SERVICE_MODEL", raising=False)
    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)

    asked = {}

    def fake_get(url, timeout=None):
        asked["url"] = url
        return FakePicture(jpeg_bytes())

    monkeypatch.setattr(image_gen.requests, "get", fake_get)

    result = image_gen.generate_image("a cat on the moon")

    assert result["success"] is True
    assert result["prompt"] == "a cat on the moon"
    assert result["count"] == 1
    assert result["provider"] == "pollinations/flux"

    saved = tmp_path / Path(result["paths"][0]).name
    assert saved.exists()

    with Image.open(saved) as picture:
        assert picture.format == "PNG"

    assert "model=flux" in asked["url"]
    assert "a%20cat%20on%20the%20moon" in asked["url"]


def test_no_keyed_request_is_ever_sent(tmp_path, monkeypatch):
    """The old keyed OpenRouter images call must be gone."""

    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)
    monkeypatch.delenv("IMAGE_ENABLED", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("a keyed request was tried")

    monkeypatch.setattr(image_gen.requests, "post", forbidden)
    monkeypatch.setattr(
        image_gen.requests, "get", lambda url, timeout=None: FakePicture(jpeg_bytes())
    )

    assert image_gen.generate_image("a red square")["success"] is True


def test_empty_prompt_is_refused(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    result = image_gen.generate_image("   ")

    assert result["success"] is False


def test_image_sentences_reach_the_tool():
    from tools import nlu

    assert nlu.interpret("generate an image of a cat on the moon") == {
        "tool": "generate_image",
        "arguments": {"prompt": "a cat on the moon"},
    }

    assert nlu.interpret("draw a dragon")["tool"] == "generate_image"

    # Searching the web for a picture is not drawing one: it is a web search.
    web_search = nlu.interpret("search image on google")
    assert web_search == {"tool": "search_site", "arguments": {"query": "image", "site": "google"}}


def test_model_picker_maps_to_a_provider():
    from providers.manager import AIManager

    manager = AIManager()

    assert manager.find("auto") is None
    assert manager.find("") is None
    assert manager.find("llama3 (local)").name() == "ollama"
    assert manager.find("openrouter") is None
    assert manager.find("nonsense") is None


def test_a_jpeg_reply_is_stored_as_real_png(tmp_path, monkeypatch):
    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)
    monkeypatch.delenv("IMAGE_ENABLED", raising=False)

    monkeypatch.setattr(
        image_gen.requests, "get", lambda url, timeout=None: FakePicture(jpeg_bytes())
    )

    result = image_gen.generate_image("a red square")

    assert result["success"] is True

    saved = tmp_path / Path(result["paths"][0]).name

    with Image.open(saved) as picture:
        assert picture.format == "PNG"


def test_a_broken_image_service_is_reported_not_crashed(tmp_path, monkeypatch):
    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)
    monkeypatch.delenv("IMAGE_ENABLED", raising=False)

    monkeypatch.setattr(
        image_gen.requests,
        "get",
        lambda url, timeout=None: FakePicture(
            b"",
            status_code=500,
            text="service down",
            headers={"content-type": "text/plain"},
        ),
    )

    result = image_gen.generate_image("a cat")

    assert result["success"] is False
    assert "500" in result["error"]


def test_free_limit_is_retried_once(tmp_path, monkeypatch):
    monkeypatch.setattr(image_gen, "images_dir", lambda: tmp_path)
    monkeypatch.delenv("IMAGE_ENABLED", raising=False)
    monkeypatch.setattr(image_gen.time, "sleep", lambda seconds: None)

    calls = {"count": 0}

    def fake_get(url, timeout=None):
        calls["count"] += 1
        if calls["count"] == 1:
            return FakePicture(b"", status_code=402, text="free limit", headers={"content-type": "text/plain"})
        return FakePicture(jpeg_bytes())

    monkeypatch.setattr(image_gen.requests, "get", fake_get)

    result = image_gen.generate_image("a blue bird")

    assert result["success"] is True
    assert calls["count"] == 2


def test_drawing_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("IMAGE_ENABLED", "0")

    called = {"get": False}

    def fake_get(url, timeout=None):
        called["get"] = True
        return FakePicture(jpeg_bytes())

    monkeypatch.setattr(image_gen.requests, "get", fake_get)

    result = image_gen.generate_image("a red square")

    assert result["success"] is False
    assert called["get"] is False
