"""The local AI manager.

The web app uses no server AI key. Free-form chat runs in the browser: Local
(Ollama on the user's own PC) or Online (the user's own API key). The only
provider the server can load is a local Ollama model on the same machine, so
env keys such as GROQ_API_KEY or ZAI_API_KEY never do any work here.
"""

import inspect
import logging

from config.settings import settings
from providers import ranking
from providers.ollama import OllamaProvider


logger = logging.getLogger(__name__)


class AIManager:

    def __init__(self):

        self.providers = []

        if settings.ENABLE_OLLAMA:

            try:

                provider = OllamaProvider()
                self.providers.append(provider)
                logger.info(f"{provider.name()} loaded")

            except Exception as e:

                logger.error(f"ollama failed to initialize: {e}")

    def available_providers(self):
        return [provider.name() for provider in self.providers]

    # What the model picker in the UI sends, and the provider it means.
    ALIASES = {
        "llama3 (local)": "ollama",
        "llama3": "ollama",
        "local": "ollama",
    }

    def find(self, name):
        """The provider for a picked name, or None for auto/unknown."""

        key = (name or "").strip().lower()

        if key in ("", "auto", "default"):
            return None

        key = self.ALIASES.get(key, key)

        for provider in self.providers:

            if provider.name().lower() == key:
                return provider

        return None

    def model_for(self, provider_name: str, task):
        """The measured best model for this provider, if a benchmark ran."""

        for name, model in ranking.models("text"):

            if name == provider_name:
                return model

        return None

    @staticmethod
    def takes_model(provider) -> bool:
        """True when a provider accepts a per-call model id."""

        try:

            params = inspect.signature(provider.chat).parameters

        except (TypeError, ValueError):

            return False

        return "model" in params or any(
            param.kind is param.VAR_KEYWORD for param in params.values()
        )

    @staticmethod
    def _by_measured_speed(order, role="text"):
        """Best measured model's provider first; the rest keep their place."""

        preferred = [
            name
            for name in ranking.providers(role)
            if any(item.name() == name for item in order)
        ]

        if not preferred:

            return order

        ranked = [item for name in preferred for item in order if item.name() == name]

        return ranked + [item for item in order if item not in ranked]

    def _order_for(self, task=None, chosen=None):
        """The providers to try: the chosen one first, else the local one."""

        if chosen is not None:

            order = [chosen] + [item for item in self.providers if item is not chosen]

        else:

            order = list(self.providers)

        return self._by_measured_speed(order)

    def priority(self):
        """Free models in the order each kind of work asks them."""

        tasks = {}

        for task in ("chat", "coding", "research"):

            tasks[task] = [
                {"provider": provider.name(), "model": model}
                for provider in self._order_for(task)
                for model in self._models_for(provider, task)
                if model
            ]

        # No server vision key, so the server has no vision models.
        tasks["vision"] = []

        return {"success": True, "tasks": tasks}

    def _models_for(self, provider, task):
        """The provider's models, the one picked for the task first."""

        wanted = self.model_for(provider.name(), task)

        if hasattr(provider, "free_models"):
            return provider.free_models(wanted)

        return [wanted or getattr(provider, "model", None)]

    def chat(self, prompt: str, provider=None, task=None):

        errors = []

        chosen = self.find(provider) if isinstance(provider, str) else provider

        order = self._order_for(task, chosen)

        if not self.providers:

            return {
                "success": False,
                "provider": "manager",
                "error": "No AI providers available.",
            }

        for provider in order:

            logger.info(f"Trying {provider.name()}")

            try:

                wanted_model = self.model_for(provider.name(), task)

                result = (
                    provider.chat(prompt, model=wanted_model)
                    if wanted_model and self.takes_model(provider)
                    else provider.chat(prompt)
                )

                if result.get("success"):
                    logger.info(f"{provider.name()} success")
                    return result

                logger.warning(f"{provider.name()} failed")

                errors.append({
                    "provider": provider.name(),
                    "error": result.get("error"),
                })

            except Exception as e:

                logger.exception(f"{provider.name()} crashed")

                errors.append({
                    "provider": provider.name(),
                    "error": str(e),
                })

        return {
            "success": False,
            "provider": "manager",
            "message": "All AI providers failed.",
            "errors": errors,
        }

    def chat_with_tools(self, messages, tools):

        errors = []

        for provider in self._by_measured_speed(list(self.providers)):

            if not getattr(provider, "supports_tools", False):

                errors.append({
                    "provider": provider.name(),
                    "error": "tool calling not supported",
                })

                continue

            try:

                result = provider.chat_with_tools(messages, tools)

            except Exception as error:

                errors.append({
                    "provider": provider.name(),
                    "error": str(error),
                })

                continue

            if result.get("success"):
                return result

            errors.append({
                "provider": provider.name(),
                "error": result.get("error"),
            })

        return {
            "success": False,
            "provider": "manager",
            "error": "No provider could run tools.",
            "errors": errors,
        }
