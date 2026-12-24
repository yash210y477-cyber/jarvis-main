"""Name typed in the browser login popup for the current request."""

from contextvars import ContextVar


_CALLER = ContextVar("jarvis_caller", default="")


def set_caller(name: str) -> None:

    _CALLER.set((name or "").strip())


def caller_name() -> str:
    """The login username for this request, or "" when there is none."""

    return _CALLER.get() or ""
