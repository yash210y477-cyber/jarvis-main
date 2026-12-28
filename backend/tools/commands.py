"""Run local app and website commands from the browser chat, without an AI model.

Every account can use these commands. Actions that touch the PC are sent to the
connected device agent; other local tools run on the server. Anything this
module does not understand returns {"handled": False}, so the chat can ask the
AI model as usual.
"""

import os

from tools import builtin, local_intents, nlu, web_commands

# Tools that act on the user's own computer, not on the server.
PC_TOOLS = {
    "open_app", "close_app", "open_site", "search_site", "open_website",
    "web_command", "browser_control", "type_here", "open_path", "open_special",
    "minimize_all", "minimize_window", "focus_window", "list_windows",
    "set_clipboard", "get_clipboard", "media_control", "set_volume",
    "get_volume", "lock_screen",
}

OFFLINE_PC = (
    "Your PC is not connected. Start the device agent on your PC "
    "(python device_agent.py --server <this URL> --username <your username> "
    "--password <your password>), then try again."
)


def _run_tool(tool: str, arguments: dict) -> dict:
    from config.settings import settings
    from remote.device_bridge import BRIDGE, call_on_device

    if BRIDGE.online():
        result = call_on_device(
            "tool", timeout=45, tool=tool, args=arguments or {}
        )
        if isinstance(result, dict):
            return result
        return {"success": True, "message": str(result)}

    # On a public server (or on Linux) PC actions must run on the user's own PC,
    # never on the server itself.
    if tool in PC_TOOLS and (settings.PASSWORD or os.name != "nt"):
        return {"success": False, "offline": True, "error": OFFLINE_PC}

    entry = builtin.REGISTRY.get(tool)
    if not entry:
        return {"success": False, "error": f"Unknown tool: {tool}"}

    try:
        return entry["handler"](**(arguments or {}))
    except Exception as error:
        return {"success": False, "error": str(error)}


def _reply(tool: str, result: dict) -> dict:
    ok = bool(result.get("success", True)) if isinstance(result, dict) else True
    message = local_intents.render(tool, result if isinstance(result, dict) else {})
    out = {"handled": True, "reply": message, "error": not ok}
    if not ok:
        out["errorText"] = (
            result.get("error") or result.get("message") or message
            if isinstance(result, dict)
            else message
        )
    return out


def _run_web_command(action: dict) -> dict:
    result = _run_tool("web_command", action)
    return _reply("web_command", result)


def _handle_single(text: str) -> dict:
    action = web_commands.parse(text)
    if action:
        return _run_web_command(action)

    intent = local_intents.detect(text)
    if not intent:
        loose = nlu.interpret(text)
        if loose and loose.get("tool") != "generate_image":
            intent = loose

    if not intent:
        return {"handled": False}

    tool = intent.get("tool") or ""
    arguments = intent.get("arguments") or {}
    entry = builtin.REGISTRY.get(tool)

    # Guarded tools (shell, power, send mail, screen control) still need the
    # chat approval flow, so this fast path leaves them to the normal chat.
    if not entry or entry.get("permission") == "confirm":
        return {"handled": False}

    result = _run_tool(tool, arguments)
    return _reply(tool, result)


def handle(message: str) -> dict:
    """Handle one chat message as commands. handled False means: use AI."""

    text = (message or "").strip()
    if not text:
        return {"handled": False}

    action = web_commands.parse(text)
    if action:
        return _run_web_command(action)

    from brain.multi import split_commands

    parts = split_commands(text)
    if len(parts) > 1:
        lines = []
        all_ok = True
        for part in parts:
            one = _handle_single(part)
            if not one.get("handled"):
                return {"handled": False}
            all_ok = all_ok and not one.get("error")
            lines.append(f"- {part}: {(one.get('reply') or '').strip()}")
        return {"handled": True, "reply": "\n".join(lines), "error": not all_ok}

    return _handle_single(text)
