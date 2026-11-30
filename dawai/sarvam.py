"""Server-side Sarvam synthesis for companion prompts."""
import base64
import binascii
import json
import os
from urllib.request import Request, urlopen

URL = "https://api.sarvam.ai/text-to-speech"
LANGUAGES = {"mr": "mr-IN", "hi": "hi-IN", "hinglish": "hi-IN", "en": "en-IN"}


def enabled():
    return bool(os.getenv("SARVAM_API_KEY", "").strip())


class SarvamUnavailable(Exception):
    """The caller can fall back to on-device playback."""


def synthesize(text, language):
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamUnavailable("Sarvam is not configured")
    payload = {
        "text": text,
        "language_code": LANGUAGES[language],
        "model": "bulbul:v3",
        "speaker": "ritu",
        "pace": 0.82,
        "output_audio_codec": "mp3",
    }
    request = Request(URL, json.dumps(payload).encode(), {
        "Content-Type": "application/json",
        "api-subscription-key": key,
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=20) as reply:
            encoded = json.load(reply)["audios"][0]
        audio = base64.b64decode(encoded, validate=True)
        if not audio:
            raise ValueError("Empty audio")
        return audio
    except (OSError, ValueError, TypeError, KeyError, IndexError, binascii.Error) as exc:
        raise SarvamUnavailable("Sarvam synthesis failed") from exc


STT_URL = "https://api.sarvam.ai/speech-to-text"


def transcribe(audio, filename, content_type, language=None):
    """Speech to text for tap-and-talk on clients without an on-device recogniser (e.g. Expo Go)."""
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if not key:
        raise SarvamUnavailable("Sarvam is not configured")
    boundary = "dawai" + base64.b16encode(os.urandom(12)).decode().lower()
    fields = {"model": os.getenv("SARVAM_STT_MODEL", "saarika:v2.5"),
              "language_code": LANGUAGES.get(language, "unknown")}
    body = b""
    for name, value in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode()
    safe_name = "".join(c for c in (filename or "speech.m4a") if c.isalnum() or c in "._-")[:60] or "speech.m4a"
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{safe_name}\"\r\n"
             f"Content-Type: {content_type or 'audio/mp4'}\r\n\r\n").encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    request = Request(STT_URL, body, {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "api-subscription-key": key,
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=25) as reply:
            result = json.load(reply)
        return (result.get("transcript") or "").strip()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise SarvamUnavailable("Sarvam transcription failed") from exc
