import asyncio
import hashlib
import logging
import os
import time
import uuid
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

from config.caller import caller_name, is_owner
from config.settings import settings
from controllers.command_controller import CommandController
from remote.device_bridge import BRIDGE, call_on_device
from voice import preference, speech
from voice.engine import VoiceEngine

router = APIRouter()
logger = logging.getLogger(__name__)

voice = VoiceEngine()
command = CommandController()

SAMPLE = "Hello{who}. I'm Jarvis, your personal assistant. This is how I sound."


def sample_line() -> str:
    """Preview line that uses the name the user logged in with."""

    name = caller_name()

    return SAMPLE.format(who=f" {name}" if name else "")

DEFAULT = {
    "id": "default",
    "name": "Default",
    "gender": "",
    "accent": "system default voice",
}


# -----------------------------
# SPOKEN AUDIO FOR THE BROWSER
# -----------------------------

def _cache_folder() -> Path:
    """Where spoken clips wait, so a repeated line plays at once."""

    from memory.storage import data_dir

    folder = Path(data_dir()) / "tts_cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


async def _render_audio(path: Path, text: str, voice_name: str) -> None:
    """Make one MP3 with the neural voice; no sound card is needed."""

    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice_name)
    await communicate.save(str(path))


def _mp3_piece(text: str, voice_name: str) -> bytes:
    """The MP3 for one line in one voice, made once and kept."""

    key = hashlib.md5(f"{voice_name}:{text}".encode("utf-8")).hexdigest()
    path = _cache_folder() / f"{key}.mp3"

    if not path.is_file() or path.stat().st_size < 1024:

        failure = None

        # The speech service sometimes drops a request; retry with a short
        # pause so a busy moment does not fail the whole reply.
        for attempt in range(3):

            temp = path.with_name(f"{key}.{uuid.uuid4().hex}.tmp")

            try:

                asyncio.run(_render_audio(temp, text, voice_name))

                if temp.is_file() and temp.stat().st_size >= 1024:

                    os.replace(temp, path)
                    failure = None
                    break

                failure = RuntimeError("The speech service sent no audio.")

            except Exception as error:

                failure = error

            finally:

                temp.unlink(missing_ok=True)

            logger.info("Voice audio attempt %s failed: %s", attempt + 1, failure)

            if attempt < 2:
                time.sleep(0.4 * (attempt + 1))

        if failure is not None:
            raise failure

    return path.read_bytes()


@router.post("/voice")
def voice_command():
    """Record one utterance, transcribe it and run the command."""

    text = voice.transcribe(voice.listen())

    if not text:
        return {
            "heard": None,
            "response": "I couldn't hear anything. Please try again."
        }

    response = command.execute(text)

    response["heard"] = text

    return response


@router.get("/voice/options")
def voice_options():
    """The six voices Settings offers, plus the one this account picked."""

    return {
        "success": True,
        "current": preference.current(),
        "default": preference.DEFAULT,
        "voice": preference.resolve(),
        "voices": [DEFAULT] + list(settings.VOICE_OPTIONS),
    }


@router.post("/voice/voice")
def set_voice(data: dict):
    """Pick one of the offered voices for this account; used from the next sentence."""

    wanted = (data.get("voice") or "").strip()

    try:
        saved = preference.save(wanted)

    except ValueError:

        return {
            "success": False,
            "error": "That voice is not one of the six options.",
            "voices": [item["id"] for item in settings.VOICE_OPTIONS],
        }

    if BRIDGE.online():

        result = call_on_device("set_voice", timeout=15, voice=wanted)

        if not result.get("success"):

            return result

    if is_owner():

        voice.tts.set_voice(preference.resolve(saved))

    return {"success": True, "current": saved, "voice": preference.resolve(saved)}


@router.post("/voice/audio")
def voice_audio(data: dict):
    """A spoken line as MP3, so any browser plays the voice picked in Settings.

    This runs on the server, so a chosen voice works on a public deploy even
    when no PC agent is connected.
    """

    text = (data.get("text") or "").strip()[:1500]

    if not text:

        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Nothing to say."},
        )

    name = preference.resolve(data.get("voice") or "")
    pieces = speech.plan(text, name, speech.HINDI_MALE, speech.HINDI_FEMALE)

    if not pieces:

        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Nothing to say."},
        )

    # Long replies are made as short cached lines. One slow or dropped line
    # then means a short retry, not a failed 30-second request.
    short_pieces = [
        (voice_name, short)
        for voice_name, line in pieces
        for short in speech.chunks(line)
    ]

    try:

        audio = b"".join(
            _mp3_piece(chunk, voice_name) for voice_name, chunk in short_pieces
        )

    except Exception as error:

        return JSONResponse(
            status_code=502,
            content={
                "success": False,
                "error": f"Could not make the voice audio: {error}",
            },
        )

    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/voice/preview")
def preview_voice(data: dict):
    """Say a sample line in a voice, so the choice can be heard first."""

    wanted = (data.get("voice") or preference.current()).strip()
    allowed = {"default"} | {item["id"] for item in settings.VOICE_OPTIONS}

    if wanted not in allowed:
        return {"success": False, "error": "That voice is not one of the six options."}

    text = (data.get("text") or sample_line()).strip()

    if BRIDGE.online():
        return call_on_device("preview", timeout=30, voice=wanted, text=text)

    if settings.PASSWORD:
        return {
            "success": False,
            "error": "Your PC is not connected. Start the device agent on your PC.",
        }

    previous = voice.tts.voice

    try:
        voice.tts.set_voice(preference.resolve(wanted))
        voice.tts.speak(text)
    except Exception as error:
        return {"success": False, "error": str(error)}
    finally:
        voice.tts.set_voice(previous)

    return {"success": True, "voice": wanted, "text": text}


@router.post("/voice/say")
def say(data: dict):
    """Speak a line in the confirmed voice (this is how Mina talks)."""

    text = (data.get("text") or "").strip()

    if not text:
        return {"success": False, "error": "Nothing to say."}

    # On a public server the sound comes out of the user's own PC.
    if BRIDGE.online():
        return call_on_device("say", timeout=20, text=text[:1500])

    # A public server with no agent cannot speak; tell the page so it can play
    # the chosen voice in the browser instead.
    if settings.PASSWORD:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": "Your PC is not connected. Start the device agent on your PC.",
            },
        )

    try:
        voice.tts.set_voice(preference.resolve())
        voice.tts.speak(text[:1500])
    except Exception as error:
        return {"success": False, "error": str(error)}

    return {"success": True, "voice": voice.tts.voice}


@router.post("/voice/stop")
def stop_speaking():
    """Stop whatever is being said right now."""

    if BRIDGE.online():
        call_on_device("stop", timeout=10)

    try:
        voice.tts.stop()
    except Exception:
        pass

    return {"success": True}
