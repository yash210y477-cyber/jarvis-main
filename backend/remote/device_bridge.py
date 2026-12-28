"""Link a public JARVIS server to the device agents on the users' own PCs.

The web page talks to the server (Render, VPS). PC-only work - opening apps,
volume, screenshots, the speaker, push-to-talk, Telegram calls - runs on the
user's own computer through `device_agent.py`, which connects out to the server
over a WebSocket. Every request from the server is one JSON frame and the
agent answers with the same `id`.

Each account has its own link: the main account uses the empty scope, a member
uses their private scope (`users.scope_for(username)`).
"""

import asyncio
import threading
import time
import uuid

from config.caller import user_scope


# These tools stay on the server: they need the server's keys, data or files.
# Every other tool runs on the user's PC while its agent is connected.
SERVER_TOOLS = {
    "search_web",
    "web_research",
    "generate_image",
    "send_email",
    "read_inbox",
    "add_event",
    "list_events",
    "set_reminder",
    "list_reminders",
    "cancel_reminder",
    "send_message",
    "confirm_send",
    "cancel_send",
}

OFFLINE_ERROR = (
    "Your PC is not connected. Start the device agent on your PC "
    "(python device_agent.py --server <this URL> --username <your username> "
    "--password <your password>)."
)


def device_tool(name: str) -> bool:
    """True when this tool must run on the user's PC, not on the server."""

    return name not in SERVER_TOOLS


def _scope_of(scope) -> str:
    """The requested scope, or the scope of the current request."""

    return (user_scope() if scope is None else scope) or ""


class DeviceBridge:
    """Connected PC agents, one per account scope, and calls waiting for answers."""

    def __init__(self):

        self._lock = threading.Lock()

        # scope -> {"ws": websocket, "loop": loop, "device": {...}, "connected_at": stamp}
        self._links = {}

        # call id -> (scope, future)
        self._pending = {}

        # accounts whose PC agent is paused from the website
        self._paused = set()

    def online(self, scope=None) -> bool:

        key = _scope_of(scope)

        with self._lock:

            return key in self._links

    def info(self, scope=None) -> dict:

        key = _scope_of(scope)

        with self._lock:

            link = self._links.get(key)

            return {
                "online": link is not None,
                "device": dict(link["device"]) if link else {},
                "connected_at": link["connected_at"] if link else None,
            }

    def paused(self, scope=None) -> bool:

        key = _scope_of(scope)

        with self._lock:

            if key in self._paused:
                return True

        # The switch is saved in the database, so a server restart or sleep
        # keeps the agent paused until the website resumes it.
        try:
            from auth import users
            return users.device_paused(key)
        except Exception:
            return False

    def set_paused(self, on: bool, scope=None) -> None:
        """Pause or resume an account's PC agent. Pausing drops its link."""

        key = _scope_of(scope)
        link = None
        pending = []

        try:
            from auth import users
            users.set_device_paused(key, on)
        except Exception:
            pass

        with self._lock:

            if on:

                self._paused.add(key)
                link = self._links.pop(key, None)

                if link is not None:

                    for call_id, (call_scope, future) in list(self._pending.items()):

                        if call_scope == key:

                            self._pending.pop(call_id, None)
                            pending.append(future)
            else:

                self._paused.discard(key)

        for future in pending:

            if not future.done():

                future.cancel()

        if link is not None:

            try:

                asyncio.run_coroutine_threadsafe(
                    link["ws"].close(code=1008), link["loop"]
                )

            except Exception:

                pass

    def attach(self, websocket, loop, scope="") -> None:

        key = scope or ""

        with self._lock:

            self._links[key] = {
                "ws": websocket,
                "loop": loop,
                "device": {},
                "connected_at": time.time(),
            }

    def detach(self, websocket=None, scope=None) -> None:
        """Drop an agent; calls waiting on it fail at once."""

        dropped = []

        with self._lock:

            if websocket is not None:

                for key, link in list(self._links.items()):

                    if link["ws"] is websocket:

                        self._links.pop(key, None)
                        dropped.append(key)

                if not dropped:

                    # The websocket was already replaced by a newer agent.
                    return

            else:

                key = _scope_of(scope)

                if self._links.pop(key, None) is not None:

                    dropped.append(key)

            pending = []

            for call_id, (call_scope, future) in list(self._pending.items()):

                if call_scope in dropped:

                    self._pending.pop(call_id, None)
                    pending.append(future)

        for future in pending:

            if not future.done():

                future.cancel()

    def identify(self, info: dict, scope=None) -> None:

        key = _scope_of(scope)

        with self._lock:

            link = self._links.get(key)

            if link is not None:

                link["device"].update({
                    key: value for key, value in (info or {}).items()
                    if key in ("name", "platform")
                })

    def resolve(self, message: dict) -> None:
        """The agent answered a call: wake the waiting thread."""

        call_id = message.get("id")

        with self._lock:

            item = self._pending.pop(call_id, None)

        if item is not None:

            future = item[1]

            if not future.done():

                future.set_result(message)

    async def _request(self, websocket, call_id, frame, timeout, scope):

        loop = asyncio.get_running_loop()
        future = loop.create_future()

        with self._lock:

            self._pending[call_id] = (scope, future)

        try:

            await websocket.send_json(frame)

            return await asyncio.wait_for(future, timeout)

        finally:

            with self._lock:

                self._pending.pop(call_id, None)

    def call(self, op: str, timeout: float = 30, scope=None, **payload) -> dict:
        """Ask the user's PC to run one op. Safe to call from any worker thread.

        Returns {"ok": True, "result": ...} or
        {"ok": False, "error": "...", "offline": bool}.
        """

        key = _scope_of(scope)

        with self._lock:

            link = self._links.get(key)

            websocket = link["ws"] if link else None
            loop = link["loop"] if link else None

        if websocket is None or loop is None:

            return {"ok": False, "offline": True, "error": OFFLINE_ERROR}

        call_id = uuid.uuid4().hex

        frame = {"id": call_id, "op": op, **payload}

        try:

            waiting = asyncio.run_coroutine_threadsafe(

                self._request(websocket, call_id, frame, timeout, key), loop
            )

            reply = waiting.result(timeout + 5)

        except Exception as error:

            detail = str(error).strip() or "no reply from the agent"

            return {

                "ok": False,

                "offline": True,

                "error": f"The device agent did not answer ({detail}).",
            }

        if reply.get("ok"):

            return {"ok": True, "result": reply.get("result")}

        return {

            "ok": False,

            "error": reply.get("error") or "The device agent failed.",
        }


BRIDGE = DeviceBridge()


def call_on_device(op: str, timeout: float = 30, **payload) -> dict:
    """Run an op on the user's PC and return a normal {"success": ...} dict."""

    reply = BRIDGE.call(op, timeout=timeout, **payload)

    if reply.get("ok"):

        result = reply.get("result")

        if isinstance(result, dict):

            return result

        return {"success": True, "result": result}

    return {

        "success": False,

        "offline": bool(reply.get("offline")),

        "error": reply.get("error") or OFFLINE_ERROR,
    }
