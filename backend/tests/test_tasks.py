from brain import tasks
from config.settings import settings
from providers.manager import AIManager


def test_coding_messages_are_detected():
    assert tasks.detect("write a python function to reverse a list") == "coding"
    assert tasks.detect("fix this error in my react code") == "coding"
    assert tasks.detect("code likho for sorting") == "coding"


def test_research_messages_are_detected():
    assert tasks.detect("latest news about ai chips") == "research"
    assert tasks.detect("compare iphone and pixel") == "research"
    assert tasks.detect("batao detail me quantum computing ke baare me") == "research"


def test_plain_chat_stays_general():
    assert tasks.detect("how are you doing") == "general"
    assert tasks.detect("open spotify") == "general"
    assert tasks.detect("") == "general"


class FakeProvider:
    def __init__(self, name, answer):
        self._name = name
        self.answer = answer
        self.asked = []

    def name(self):
        return self._name

    def chat(self, prompt, model=None):
        self.asked.append(model)
        return {"success": True, "provider": self._name, "response": self.answer}


def build_manager():
    manager = AIManager.__new__(AIManager)

    manager.providers = [FakeProvider("ollama", "local answer")]

    return manager


def test_manager_chat_uses_the_local_provider():
    manager = build_manager()

    result = manager.chat("write a python function", task="coding")

    assert result["provider"] == "ollama"


def test_only_the_local_provider_is_loaded_even_with_env_keys(monkeypatch):
    """Server provider keys must do no work, even when they sit in the env."""

    for name in (
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "ZAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.setenv(name, "secret-test-key")

    names = [provider.name() for provider in AIManager().providers]

    assert names == (["ollama"] if settings.ENABLE_OLLAMA else [])

    for cloud in ("groq", "openrouter", "zai"):
        assert cloud not in names


def test_priority_has_no_cloud_or_vision_models(monkeypatch, tmp_path):
    from providers import ranking

    monkeypatch.setattr(ranking, "_file", lambda: tmp_path / "missing.json")

    manager = build_manager()

    plan = manager.priority()

    assert set(plan["tasks"]) == {"chat", "coding", "research", "vision"}
    assert plan["tasks"]["vision"] == []
    names = {row["provider"] for rows in plan["tasks"].values() for row in rows}
    assert names <= {"ollama"}
