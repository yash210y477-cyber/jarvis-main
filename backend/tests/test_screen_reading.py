from pathlib import Path

from tools import local_intents, screen_reader


def test_page_questions_route_to_screen_reading():
    for message in (
        "summarize this page",
        "yeh page kya hai samjhao",
        "read my screen",
        "screen dekho kya likha hai",
    ):
        intent = local_intents.detect(message)

        assert intent["tool"] == "read_screen"
        assert intent["arguments"]["question"] == message


def test_a_plain_screenshot_stays_a_screenshot():
    assert local_intents.detect("take a screenshot")["tool"] == "screenshot"


def test_vision_answer_is_rendered(tmp_path):
    result = {"success": True, "result": {"answer": "A GitHub page about Python."}}

    assert "GitHub" in local_intents.render("read_screen", result)


def test_shrink_makes_a_smaller_jpeg(tmp_path):
    from PIL import Image

    source = tmp_path / "shot.png"

    Image.new("RGB", (3000, 1200), "white").save(source)

    small = screen_reader.shrink(str(source))

    assert small.exists()
    assert small.suffix == ".jpg"

    with Image.open(small) as image:
        assert image.width == screen_reader.MAX_WIDTH


def test_read_screen_returns_the_answer(monkeypatch, tmp_path):
    shot = tmp_path / "shot.png"

    from PIL import Image

    Image.new("RGB", (60, 40), "white").save(shot)

    monkeypatch.setattr(
        screen_reader.screenshot,
        "capture_screen",
        lambda label="": {"success": True, "path": str(shot)},
    )

    seen = {}

    def fake_see(question, image_path):
        seen["question"] = question
        seen["image"] = image_path
        return {"success": True, "model": "glm-4.6v-flash", "answer": "A browser page."}

    monkeypatch.setattr(screen_reader.vision, "see", fake_see)

    result = screen_reader.read_screen("yeh page kya hai")

    assert result["success"] is True
    assert result["answer"] == "A browser page."
    assert seen["question"] == "yeh page kya hai"
    assert Path(seen["image"]).exists()


def test_capture_failure_is_reported(monkeypatch):
    monkeypatch.setattr(
        screen_reader.screenshot,
        "capture_screen",
        lambda label="": {"success": False, "error": "no display"},
    )

    result = screen_reader.read_screen("read my screen")

    assert result["success"] is False
    assert "no display" in result["error"]


def test_vision_never_uses_a_server_key(monkeypatch):
    """Even if server keys sit in the env, vision stays off."""

    from tools import vision

    monkeypatch.setenv("ZAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    result = vision.see("what is this", "any-image.png")

    assert result["success"] is False
    assert "no server AI key" in result["error"]


def test_a_failed_vision_model_says_so_plainly(monkeypatch, tmp_path):
    shot = tmp_path / "shot.png"

    from PIL import Image

    Image.new("RGB", (40, 30), "white").save(shot)

    monkeypatch.setattr(
        screen_reader.screenshot,
        "capture_screen",
        lambda label="": {"success": True, "path": str(shot)},
    )

    monkeypatch.setattr(
        screen_reader.vision,
        "see",
        lambda question, image_path: {
            "success": False,
            "error": "Error code: 429 - {'error': {'code': '1113', 'message': 'Insufficient balance'}}",
        },
    )

    result = screen_reader.read_screen("summarize this page")

    assert result["success"] is False
    assert "no free vision model" in result["error"].lower()
