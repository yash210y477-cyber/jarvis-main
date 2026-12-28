"""Connect this computer to a public JARVIS server.

Run it on the PC that JARVIS should control (Windows for app, screen, sound and
microphone actions):

    python device_agent.py --server https://jarvis-oc13.onrender.com --username <your username> --password <your password>

The main account uses the server password (JARVIS_PASSWORD). A member account
uses its own login username and password, so each account controls its own PC.

Keep the window open. The agent connects out to the server over a WebSocket,
so no port has to be opened on the router. While it is connected, the web page
can open apps, change the volume, take screenshots, read the screen, speak
through the PC speakers, use push-to-talk (Ctrl+Alt) and answer Telegram calls.
"""

import argparse
import asyncio
import json
import os
import platform
import sys
import threading
from pathlib import Path
from urllib.parse import urlencode

# Run from the backend folder so config/.env and data/ match the local app.
BACKEND = Path(__file__).resolve().parent
os.chdir(BACKEND)
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import requests
import websockets

from config.settings import settings


SAMPLE = "Hello. I'm Jarvis, your personal assistant. This is how I sound."

SERVER_HTTP = ""
PASSWORD = ""
USERNAME = ""
TOKEN = ""

_brain = None


# -----------------------------
# Local actions
# -----------------------------


_voice = None


def _voice_engine():
    """The local speaker engine; imports only the voice code, not the web API."""

    global _voice

    if _voice is None:

        from voice.engine import VoiceEngine

        _voice = VoiceEngine()

    return _voice


def _tts():

    return _voice_engine().tts


def _tool(payload):

    from tools import builtin

    name = payload.get("tool")

    args = payload.get("args") or {}

    tool = builtin.REGISTRY.get(name)

    if tool is None:

        raise RuntimeError(f"Unknown tool: {name}")

    return tool["handler"](**args)


def _say(payload):

    text = (payload.get("text") or "").strip()

    if not text:

        return {"success": False, "error": "Nothing to say."}

    tts = _tts()

    # Speak in the background so the server gets its answer at once.
    threading.Thread(target=tts.speak, args=(text[:1500],), daemon=True).start()

    return {"success": True, "voice": tts.voice}


def _stop(payload):

    _tts().stop()

    return {"success": True}


def _set_voice(payload):

    wanted = (payload.get("voice") or "").strip()

    allowed = {"default"} | {item["id"] for item in settings.VOICE_OPTIONS}

    if wanted not in allowed:

        return {"success": False, "error": "That voice is not one of the six options."}

    return {"success": True, "current": _tts().set_voice(wanted)}


def _preview(payload):

    wanted = (payload.get("voice") or "").strip()

    allowed = {"default"} | {item["id"] for item in settings.VOICE_OPTIONS}

    if wanted not in allowed:

        return {"success": False, "error": "That voice is not one of the six options."}

    text = (payload.get("text") or SAMPLE).strip()

    tts = _tts()

    target = tts.default_voice if wanted == "default" else wanted

    def play():

        previous = tts.voice

        tts.voice = target

        try:
            tts.speak(text)
        finally:
            tts.voice = previous

    threading.Thread(target=play, daemon=True).start()

    return {"success": True, "voice": wanted, "text": text}


def _notify(payload):

    from notify.toast import notify

    return notify(
        payload.get("title") or "JARVIS",
        payload.get("message") or "",
        payload.get("app") or "JARVIS",
    )


def _card(payload):

    from tools import card

    return card.show_card(
        title=payload.get("title") or "JARVIS",
        text=payload.get("text") or "",
        seconds=int(payload.get("seconds") or 25),
    )


def _screen_area(payload):

    from tools import screen_area

    return screen_area.ask_area((payload.get("question") or "").strip())


def _cloud_chat(message):

    """Push-to-talk on this PC asks the public server, so memory is shared."""

    try:

        response = requests.post(
            f"{SERVER_HTTP}/chat",
            json={"message": message},
            auth=(USERNAME or "jarvis", PASSWORD),
            timeout=130,
        )

        return response.json()

    except Exception as error:

        return {"success": False, "response": f"Could not reach the server: {error}"}


def _companion_configure():

    from tools import companion

    companion.configure(handler=_cloud_chat, speaker=_voice_engine())


def _companion_start(payload):

    _companion_configure()

    from tools import companion

    return companion.start()


def _companion_stop(payload):

    from tools import companion

    return companion.stop()


def _companion_status(payload):

    from tools import companion

    return companion.status()


def _companion_events(payload):

    from tools import companion

    return companion.events()


def _screen_watch(payload):

    from tools import screen_watch

    action = payload.get("action")

    if action == "start":
        return screen_watch.start()

    if action == "stop":
        return screen_watch.stop()

    if action == "status":
        return screen_watch.status()

    if action == "events":
        return {
            "success": True,
            "events": screen_watch.events(int(payload.get("since") or 0)),
        }

    return {"success": False, "error": "Unknown screen watch action."}


_cpu_ready = False


def _stats(payload=None):

    global _cpu_ready

    import psutil

    # First call takes a short sample; later calls answer at once.
    if _cpu_ready:

        cpu = psutil.cpu_percent(interval=None)

    else:

        cpu = psutil.cpu_percent(interval=0.1)

        _cpu_ready = True

    memory = psutil.virtual_memory()

    try:
        disk = psutil.disk_usage("C:\\")
    except OSError:
        disk = psutil.disk_usage("/")

    return {
        "success": True,
        "cpu": round(cpu),
        "memory": round(memory.percent),
        "storage": round(disk.percent),
    }


def _system_info(payload=None):

    import socket

    hostname = socket.gethostname()

    try:
        ip = socket.gethostbyname(hostname)
    except Exception:
        ip = "127.0.0.1"

    stats = _stats()

    try:
        socket.create_connection(("8.8.8.8", 53), timeout=1)
        network = "Online"
    except Exception:
        network = "Offline"

    return {
        "success": True,
        "cpu": int(stats["cpu"]),
        "ram": int(stats["memory"]),
        "storage": int(stats["storage"]),
        "network": network,
        "os": platform.system(),
        "hostname": hostname,
        "ip": ip,
    }


def _brain_instance():

    global _brain

    if _brain is None:

        from brain.brain import Brain

        _brain = Brain()

    return _brain


def _telegram_call(op, payload):

    from remote.telegram_calls import CALL_BRIDGE

    if op == "telegram_call_login_start":

        from remote.telegram_user import start_login

        return asyncio.run(start_login((payload.get("phone") or "").strip()))

    if op == "telegram_call_login_verify":

        from remote.telegram_user import verify_login

        return asyncio.run(
            verify_login(
                str(payload.get("code") or "").strip(),
                (payload.get("password") or "").strip(),
            )
        )

    if op == "telegram_call_status":
        return CALL_BRIDGE.status()

    if op == "telegram_call_start":

        try:
            if not getattr(CALL_BRIDGE, "brain", None):

                CALL_BRIDGE.attach_brain(_brain_instance())
        except Exception:
            pass

        return CALL_BRIDGE.start()

    if op == "telegram_call_stop":
        return CALL_BRIDGE.stop()

    if op == "telegram_call_answer":

        return CALL_BRIDGE.answer(
            payload.get("chat_id"), int(payload.get("seconds") or 0)
        )

    if op == "telegram_call_say":

        return CALL_BRIDGE.say(
            (payload.get("text") or "").strip(), payload.get("chat_id")
        )

    if op == "telegram_call_hangup":
        return CALL_BRIDGE.hangup(payload.get("chat_id"))

    raise RuntimeError(f"Unknown Telegram call action: {op}")


OPS = {
    "tool": _tool,
    "say": _say,
    "stop": _stop,
    "set_voice": _set_voice,
    "preview": _preview,
    "notify": _notify,
    "card": _card,
    "screen_area": _screen_area,
    "companion_start": _companion_start,
    "companion_stop": _companion_stop,
    "companion_status": _companion_status,
    "companion_events": _companion_events,
    "screen_watch": _screen_watch,
    "stats": _stats,
    "system_info": _system_info,
}


def dispatch(op, payload):

    if op in OPS:
        return OPS[op](payload)

    if op.startswith("telegram_call_"):
        return _telegram_call(op, payload)

    raise RuntimeError(f"Unknown op: {op}")


# -----------------------------
# Connection
# -----------------------------


def _handle(ws, lock, loop, message):

    call_id = message.get("id")

    op = message.get("op")

    try:

        result = dispatch(op, message)

        reply = {"id": call_id, "ok": True, "result": result}

    except Exception as error:

        reply = {"id": call_id, "ok": False, "error": str(error)}

    async def send():

        async with lock:
            await ws.send(json.dumps(reply, default=str))

    try:

        asyncio.run_coroutine_threadsafe(send(), loop).result(30)

    except Exception as error:

        print(f"Could not answer the server: {error}")


async def run(server, password="", username="", token=""):

    global SERVER_HTTP, PASSWORD, USERNAME, TOKEN

    SERVER_HTTP = server.rstrip("/")

    if not SERVER_HTTP.startswith(("http://", "https://")):
        SERVER_HTTP = "https://" + SERVER_HTTP

    PASSWORD = password or ""

    USERNAME = (username or "").strip()

    TOKEN = (token or "").strip()

    query = {}

    if PASSWORD:

        query["password"] = PASSWORD

    if USERNAME:

        query["username"] = USERNAME

    if TOKEN:

        query["token"] = TOKEN

    socket_url = (
        SERVER_HTTP.replace("https://", "wss://").replace("http://", "ws://")
        + "/device/ws?"
        + urlencode(query)
    )

    backoff = 2

    while True:

        try:

            print(f"Connecting to {SERVER_HTTP} ...")

            async with websockets.connect(socket_url, ping_interval=20) as ws:

                loop = asyncio.get_running_loop()

                lock = asyncio.Lock()

                print(
                    "Connected. JARVIS can now control this PC. "
                    "Keep this window open (Ctrl+C to stop)."
                )

                backoff = 2

                await ws.send(json.dumps({
                    "type": "hello",
                    "name": platform.node(),
                    "platform": platform.platform(),
                }))

                async for raw in ws:

                    try:
                        message = json.loads(raw)
                    except ValueError:
                        continue

                    if "id" not in message or "op" not in message:
                        continue

                    # Actions can block (screen, speech, calls), so run each
                    # one in its own thread and keep the socket responsive.
                    threading.Thread(
                        target=_handle,
                        args=(ws, lock, loop, message),
                        daemon=True,
                    ).start()

        except KeyboardInterrupt:

            print("\nStopped.")

            return

        except Exception as error:

            print(f"Disconnected: {error}")

        await asyncio.sleep(backoff)

        backoff = min(backoff * 2, 30)


def main():

    parser = argparse.ArgumentParser(
        description="Let a public JARVIS server control this PC."
    )

    parser.add_argument(
        "--server",
        default=os.getenv("JARVIS_SERVER_URL", ""),
        help="Public JARVIS address, for example https://jarvis-oc13.onrender.com",
    )

    parser.add_argument(
        "--username",
        default=os.getenv("JARVIS_USERNAME", ""),
        help="Your JARVIS login name (needed for a member account)",
    )

    parser.add_argument(

        "--password",

        default=os.getenv("JARVIS_PASSWORD", ""),

        help="Your JARVIS login password (the server JARVIS_PASSWORD for the main account)",

    )

    parser.add_argument(

        "--token",

        default=os.getenv("JARVIS_DEVICE_TOKEN", ""),

        help="Device key from the one-click setup (used instead of a password)",

    )

    args = parser.parse_args()

    if not args.server or not (args.password or args.token):

        parser.error(
            "--server and --password (or --token) are required "
            "(or set JARVIS_SERVER_URL, JARVIS_PASSWORD / JARVIS_DEVICE_TOKEN)."
        )

    try:
        asyncio.run(run(args.server, args.password, args.username, args.token))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
