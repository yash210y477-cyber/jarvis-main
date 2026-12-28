from config.settings import settings
from remote.device_bridge import BRIDGE, OFFLINE_ERROR, device_tool
from tools.registry import ToolRegistry


class ActionExecutor:

    def __init__(self, registry: ToolRegistry):

        self.registry = registry

    def execute(self, tool_name, **kwargs):

        tool = self.registry.get(tool_name)

        if tool is None:

            return {

                "success": False,

                "error": f"Tool '{tool_name}' not found."

            }

        # A public server has no desktop; run PC tools on the user's own
        # computer through its connected device agent.
        if device_tool(tool_name) and BRIDGE.online():

            reply = BRIDGE.call(
                "tool",
                timeout=150,
                tool=tool_name,
                args=kwargs,
            )

            if not reply.get("ok"):

                return {

                    "success": False,
                    "tool": tool_name,
                    "error": reply.get("error") or "The device agent failed."
                }

            return {

                "success": True,
                "tool": tool_name,
                "result": reply.get("result")
            }

        # A public server must not run PC-only tools on itself while the user's
        # PC is offline; the user gets a clear offline error instead.
        if device_tool(tool_name) and settings.PASSWORD:

            return {

                "success": False,

                "tool": tool_name,

                "offline": True,

                "error": OFFLINE_ERROR,
            }

        handler = tool["handler"]

        try:

            result = handler(**kwargs)

            return {

                "success": True,

                "tool": tool_name,

                "result": result

            }

        except Exception as e:

            return {

                "success": False,

                "tool": tool_name,

                "error": str(e)

            }