"""Short-term conversation memory for the voice assistant, held in CogniCore working memory.

Each parent gets their own CognitiveMemory instance (never shared), so a follow-up such as
"aur Telmisartan bhi?" can be understood from the turns just before it. A conversation is forgotten
after 30 minutes of silence. Without CogniCore installed, a plain list per parent does the same job.
"""
import threading
import time

from .conversation import cognicore_enabled

try:
    from cognicore import CognitiveMemory
except (ImportError, OSError):
    CognitiveMemory = None

IDLE = 30 * 60
KEEP = 8  # turns (person + Davai) handed to the model
CATEGORY = "voice-chat"
_lock = threading.Lock()
_chats = {}  # parent_id -> {"memory": CognitiveMemory|None, "turns": [...], "seen": float}


def _chat(parent_id):
    now = time.time()
    chat = _chats.get(parent_id)
    if chat is None or now - chat["seen"] > IDLE:
        chat = {"memory": CognitiveMemory() if cognicore_enabled() and CognitiveMemory else None, "turns": [], "seen": now}
        _chats[parent_id] = chat
    chat["seen"] = now
    return chat


def remember(parent_id, said, replied):
    """Store one exchange: what the person said and what Davai answered."""
    with _lock:
        chat = _chat(parent_id)
        for role, text in (("person", said), ("davai", replied)):
            text = (text or "").strip()
            if not text:
                continue
            if chat["memory"] is not None:
                chat["memory"].perceive(text[:600], CATEGORY, True, action=role)
            chat["turns"] = (chat["turns"] + [(role, text[:600])])[-40:]


def recent(parent_id):
    """The last few turns as [(role, text)], oldest first. Read from CogniCore working memory when available."""
    with _lock:
        chat = _chats.get(parent_id)
        if not chat or time.time() - chat["seen"] > IDLE:
            return []
        if chat["memory"] is not None:
            items = chat["memory"].recall(query="", category=CATEGORY).get("working_memory") or []
            turns = [(item.get("action") or "person", item.get("text") or "") for item in items]
            if turns:
                return turns[-KEEP:]
        return chat["turns"][-KEEP:]


def transcript(parent_id):
    """Recent turns as plain lines for a prompt, or '' when there is no conversation yet."""
    return "\n".join(f'{"Person" if role == "person" else "Davai"}: {text}' for role, text in recent(parent_id))


def forget(parent_id):
    with _lock:
        _chats.pop(parent_id, None)
