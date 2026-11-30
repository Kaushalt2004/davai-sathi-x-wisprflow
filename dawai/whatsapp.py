"""Send caregiver alerts straight to WhatsApp with Meta's WhatsApp Cloud API (no button to press).

Set WHATSAPP_TOKEN and WHATSAPP_PHONE_ID (from developers.facebook.com > your app > WhatsApp > API Setup).
With Meta's free test number the caregiver's number must be added as a recipient there, and free-form text is
delivered only within 24 hours of the caregiver last messaging the test number (send it "hi" once a day).
Without the settings nothing is sent and the in-app alert still works.
"""
import json
import logging
import os
import re
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

log = logging.getLogger("dawai.whatsapp")
VERSION = os.getenv("WHATSAPP_API_VERSION", "v21.0")


def enabled():
    return bool(os.getenv("WHATSAPP_TOKEN", "").strip() and os.getenv("WHATSAPP_PHONE_ID", "").strip())


def number(phone):
    """Indian numbers as WhatsApp wants them: country code + digits, no '+'."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    return digits if 11 <= len(digits) <= 15 else ""


def send(phone, text):
    """Send one text message. Returns True on success; never raises."""
    to = number(phone)
    if not enabled() or not to or not text:
        return False
    body = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:1000]}}
    request = Request(f"https://graph.facebook.com/{VERSION}/{os.getenv('WHATSAPP_PHONE_ID').strip()}/messages",
                      json.dumps(body).encode(), {"Content-Type": "application/json",
                                                  "Authorization": "Bearer " + os.getenv("WHATSAPP_TOKEN").strip()})
    try:
        with urlopen(request, timeout=10) as reply:
            reply.read()
        return True
    except HTTPError as exc:
        log.warning("WhatsApp send failed (%s): %s", exc.code, exc.read()[:300])
    except (URLError, OSError) as exc:
        log.warning("WhatsApp send failed: %s", exc)
    return False


def send_later(phone, text):
    """Fire and forget, so a slow WhatsApp call never delays the voice reply."""
    if not (enabled() and number(phone)):
        return
    if os.getenv("VERCEL"):
        send(phone, text)  # serverless: a background thread may be frozen once the response is sent
    else:
        threading.Thread(target=send, args=(phone, text), daemon=True).start()
