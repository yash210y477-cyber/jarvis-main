"""Look at a picture with z.ai's free vision model.

Screen reading runs on the user's own PC through the device agent, which uses
the PC's own key. The public server needs no vision key: when there is none it
says so plainly instead of asking for a key.
"""

import logging
import os

from providers.zai import ZaiProvider

logger = logging.getLogger(__name__)


def see(question: str, image_path: str) -> dict:
    """Ask about an image with the free z.ai vision model."""

    if not (os.getenv("ZAI_API_KEY") or "").strip():

        return {
            "success": False,
            "error": (
                "Screen reading is off on this server because it has no vision key. "
                "Connect the device agent on your own PC to read your screen there."
            ),
        }

    first = ZaiProvider().see(question, image_path)

    if first.get("success"):

        return first

    error = str(first.get("error") or "The vision model did not answer.")

    logger.info("z.ai vision failed: %s", error[:120])

    return {"success": False, "error": error}
