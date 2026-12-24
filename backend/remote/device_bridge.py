"""Link a public JARVIS server to a device agent on the user's own PC.

The web page talks to the server (Render, VPS). PC-only work - opening apps,
volume, screenshots, the speaker, push-to-talk, Telegram calls - runs on the
user's computer through `device_agent.py`, which connects out to the server
over a WebSocket. Every request from the server is one JSON frame and the
agent answers with the same `id`.
"""

import asyncio
import threading
import time
import uuid


# These tools stay on the server: they need the server's keys, data or files.
# Every other tool runs on the user's PC while its agent is connected.
SERVER_TOOLS = {
    "search_web",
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
    "(python device_agent.py --server <this URL> --password <your password>)."
)


def device_tool(name: str) -> bool:
    """True when this tool must run on the user's PC, not on the server."""

    return name not in SERVER_TOOLS


class DeviceBridge:
    """One connected PC agent and the calls waiting for its answers."""

    def __init__(self):

        self._lock = threading.Lock()

        self._ws = None

        self._loop = None

        self._pending = {}

        self._device = {}

        self._connected_at = None

    def online(self) -> bool:

        with self._lock:

            return self._ws is not None

    def info(self) -> dict:

        with self._lock:

            return {
                "online": self._ws is not None,
                "device": dict(self._device),
                "connected_at": self._connected_at,
            }

    def attach(self, websocket, loop) -> None:

        with self._lock:

            self._ws = websocket

            self._loop = loop

            self._device = {}

            self._connected_at = time.time()

    def detach(self, websocket=None) -> None:
        """Drop the agent; calls waiting on it fail at once."""

        with self._lock:

            if websocket is not None and websocket is not self._ws:

                return

            self._ws = None

            self._loop = None

            pending = list(self._pending.values())

            self._pending.clear()

        for future in pending:

            if not future.done():

                future.cancel()

    def identify(self, info: dict) -> None:

        with self._lock:

            self._device.update({

                key: value for key, value in (info or {}).items()

                if key in ("name", "platform")

            })

    def resolve(self, message: dict) -> None:
        """The agent answered a call: wake the waiting thread."""

        call_id = message.get("id")

        with self._lock:

            future = self._pending.pop(call_id, None)

        if future is not None and not future.done():

            future.set_result(message)

    async def _request(self, websocket, call_id, frame, timeout):

        loop = asyncio.get_running_loop()

        future = loop.create_future()

        with self._lock:

            self._pending[call_id] = future

        try:

            await websocket.send_json(frame)

            return await asyncio.wait_for(future, timeout)

        finally:

            with self._lock:

                self._pending.pop(call_id, None)

    def call(self, op: str, timeout: float = 30, **payload) -> dict:
        """Ask the PC to run one op. Safe to call from any worker thread.

        Returns {"ok": True, "result": ...} or
        {"ok": False, "error": "...", "offline": bool}.
        """

        with self._lock:

            websocket = self._ws

            loop = self._loop

        if websocket is None or loop is None:

            return {"ok": False, "offline": True, "error": OFFLINE_ERROR}

        call_id = uuid.uuid4().hex

        frame = {"id": call_id, "op": op, **payload}

        try:

            waiting = asyncio.run_coroutine_threadsafe(

                self._request(websocket, call_id, frame, timeout), loop
            )

            reply = waiting.result(timeout + 5)

        except Exception as error:

            return {

                "ok": False,

                "offline": True,

                "error": f"The device agent did not answer ({error}).",
            }

        if reply.get("ok"):

            return {"ok": True, "result": reply.get("result")}

        return {

            "ok": False,

            "error": reply.get("error") or "The device agent failed.",
        }


BRIDGE = DeviceBridge()


def call_on_device(op: str, timeout: float = 30, **payload) -> dict:
    """Run an op on the PC and return a normal {"success": ...} dict."""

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
