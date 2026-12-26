"""Draw a picture through a keyless image service and keep it in a throwaway cache.

No server API key is used: chat runs in the browser (Local Ollama or the
user's own Online key), and drawing calls a free keyless service.
"""

import logging
import os
import tempfile
import time
from pathlib import Path

import requests

log = logging.getLogger(__name__)

# Keyless drawing service. IMAGE_ENABLED=0 turns drawing off.
SERVICE_URL = "https://image.pollinations.ai/prompt"
SERVICE_MODEL = "flux"

CACHE_HOURS = 24


def images_dir() -> Path:
    """Where fresh pictures wait for the Download button.

    This is a throwaway cache in the temp folder, never the data folder: the
    only copy that stays on the machine is the one saved into Downloads/Jarvis.
    """

    folder = Path(tempfile.gettempdir()) / "jarvis-images"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _image_enabled() -> bool:
    return (os.getenv("IMAGE_ENABLED", "1") or "1").strip().lower() not in (
        "0",
        "off",
        "false",
        "no",
    )


def _draw(prompt: str, model: str = ""):
    """Draw with the keyless service; returns None when drawing is off."""

    if not _image_enabled():

        return None

    import urllib.parse

    base = (os.getenv("IMAGE_SERVICE_URL") or SERVICE_URL).rstrip("/")
    chosen = (model or os.getenv("IMAGE_SERVICE_MODEL") or SERVICE_MODEL).strip()

    url = (
        f"{base}/{urllib.parse.quote(prompt)}"
        f"?width=1024&height=1024&nologo=true&model={chosen}"
    )

    response = None

    for attempt in range(2):

        try:

            response = requests.get(url, timeout=240)

        except Exception as error:

            return {"success": False, "error": f"Image service unreachable: {error}"}

        # The free service can answer 402/429 when its shared network limit is busy.
        # It asks for a short retry, so try once more before giving up.
        if response.status_code in (402, 429) and attempt == 0:

            time.sleep(2)

            continue

        break

    if response.status_code != 200 or not (response.headers.get("content-type") or "").startswith("image"):

        detail = (response.text or "").strip().replace("\n", " ")[:200]

        return {
            "success": False,
            "error": f"Image service returned {response.status_code}: {detail}",
        }

    prune()

    path = images_dir() / f"{time.strftime('%Y%m%d-%H%M%S')}-1.png"

    try:

        import io

        from PIL import Image

        picture = Image.open(io.BytesIO(response.content))
        picture.convert("RGB").save(path, format="PNG")

    except Exception as error:

        return {"success": False, "error": f"Picture could not be saved: {error}"}

    return {
        "success": True,
        "action": "generate_image",
        "prompt": prompt,
        "path": str(path),
        "paths": [str(path)],
        "images": [f"/images/{path.name}"],
        "count": 1,
        "provider": f"pollinations/{chosen}",
        "message": f"Image ready: {path.name}",
    }


def prune(hours: int = CACHE_HOURS) -> None:
    """Drop pictures nobody downloaded, so the cache never grows forever."""

    cutoff = time.time() - hours * 3600

    for path in images_dir().glob("*.png"):

        try:

            if path.stat().st_mtime < cutoff:
                path.unlink()

        except OSError:

            pass


def generate_image(prompt: str, model: str = ""):
    """Generate one image from a text prompt. No key is used."""

    # Nothing is opened or copied anywhere: the picture waits in the temp
    # cache and goes back to the chat, where the user decides whether to
    # download it.

    prompt = (prompt or "").strip()

    if not prompt:

        return {"success": False, "error": "Tell me what to draw."}

    if not _image_enabled():

        return {
            "success": False,
            "error": "Drawing is switched off on this server (IMAGE_ENABLED=0).",
        }

    result = _draw(prompt, model)

    if result is None:

        return {"success": False, "error": "Drawing is switched off on this server."}

    return result


def download_dir() -> Path:
    """The user's Downloads/Jarvis folder, made on first use."""

    home = Path.home()
    folder = home / "Downloads" / "Jarvis"
    folder.mkdir(parents=True, exist_ok=True)

    return folder


def save_to_downloads(name: str) -> dict:
    """Copy one generated picture into Downloads/Jarvis (only when asked)."""

    source = images_dir() / Path(str(name)).name

    if not source.is_file():
        return {"success": False, "error": "No such image."}

    try:

        target = download_dir() / source.name
        target.write_bytes(source.read_bytes())

    except Exception as error:

        return {"success": False, "error": f"Could not save the image: {error}"}

    return {
        "success": True,
        "path": str(target),
        "message": f"Saved to {target}",
    }
