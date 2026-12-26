"""Screen reading is off: this app uses no server AI key.

Only the browser chat works with an AI model: Local (Ollama on the user's own
PC) or Online (the user's own API key). The server has no vision model and no
server key, so no screenshot is sent anywhere.
"""

MESSAGE = (
    "Screen reading is off. This app uses no server AI key. "
    "Use Local (Ollama) or your own API key in Chat."
)


def see(question: str, image_path: str) -> dict:
    """Answer for a picture: always off, because no server key is used."""

    return {"success": False, "error": MESSAGE}
