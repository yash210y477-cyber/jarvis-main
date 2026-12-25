"""Who is asking right now: login name and private data scope for a request."""

from contextvars import ContextVar


_CALLER = ContextVar("jarvis_caller", default="")
_SCOPE = ContextVar("jarvis_scope", default="")


def set_caller(name: str) -> None:
    """The name JARVIS greets for this request."""

    _CALLER.set((name or "").strip())


def caller_name() -> str:
    """The login username for this request, or "" when there is none."""

    return _CALLER.get() or ""


def set_user_scope(scope: str) -> None:
    """Empty scope = the main account; any other value = one member's own data."""

    _SCOPE.set((scope or "").strip())


def user_scope() -> str:
    """The private data scope of this request ("" for the main account)."""

    return _SCOPE.get() or ""


def is_owner() -> bool:
    """True for the main account and for local use (no login)."""

    return not user_scope()
