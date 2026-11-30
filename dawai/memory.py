"""Short-term conversation memory for the voice assistant: stored in the database, processed by CogniCore.

Each exchange (what the person said, what Davai answered) is saved per parent, so it survives restarts and
works on serverless hosts where every request may land on a different instance. On recall, the parent's own
recent turns are loaded into a fresh CogniCore CognitiveMemory (never shared between families) and its
working memory gives the turns that let a follow-up such as "aur Telmisartan bhi?" make sense.
A conversation is forgotten after 30 minutes of silence.
"""
from datetime import timedelta

from . import db
from .conversation import cognicore_enabled

try:
    from cognicore import CognitiveMemory
except (ImportError, OSError):
    CognitiveMemory = None

IDLE = timedelta(minutes=30)
KEEP = 8  # turns (person + Davai) handed to the model
CATEGORY = "voice-chat"


def remember(parent_id, said, replied):
    """Store one exchange: what the person said and what Davai answered."""
    rows = [(role, (text or "").strip()[:600]) for role, text in (("person", said), ("davai", replied))]
    rows = [(role, text) for role, text in rows if text]
    if not rows:
        return
    now = db.now()
    with db.transaction(write=True) as conn:
        for offset, (role, text) in enumerate(rows):
            conn.execute("INSERT INTO voice_turns (parent_id,role,text,created_at) VALUES (?,?,?,?)",
                         (parent_id, role, text, (now + timedelta(microseconds=offset)).isoformat()))
        conn.execute("DELETE FROM voice_turns WHERE parent_id=? AND created_at<?",
                     (parent_id, (now - timedelta(days=2)).isoformat()))


def recent(parent_id):
    """The last few turns of the current conversation as [(role, text)], oldest first."""
    with db.transaction() as conn:
        rows = conn.execute("SELECT role,text,created_at FROM voice_turns WHERE parent_id=? ORDER BY created_at DESC LIMIT 40",
                            (parent_id,)).fetchall()
    turns, last = [], db.now()
    for row in rows:  # newest first; stop at a silence longer than IDLE
        from datetime import datetime
        when = datetime.fromisoformat(row["created_at"])
        if last - when > IDLE:
            break
        turns.append((row["role"], row["text"]))
        last = when
    turns.reverse()
    if turns and cognicore_enabled() and CognitiveMemory:
        memory = CognitiveMemory()  # one instance per call, holding only this parent's turns
        for role, text in turns:
            memory.perceive(text, CATEGORY, True, action=role)
        result = memory.recall(query="", category=CATEGORY)
        # working memory holds only the last few items; episodic memory keeps the whole conversation in order
        items = result.get("episodic") or result.get("working_memory") or []
        recalled = [(item.get("action") or "person", item.get("text") or "") for item in items]
        if len(recalled) >= min(len(turns), KEEP):  # CogniCore's recall caps at its latest few items
            return recalled[-KEEP:]
    return turns[-KEEP:]


def transcript(parent_id):
    """Recent turns as plain lines for a prompt, or '' when there is no conversation yet."""
    return "\n".join(f'{"Person" if role == "person" else "Davai"}: {text}' for role, text in recent(parent_id))


def forget(parent_id):
    with db.transaction(write=True) as conn:
        conn.execute("DELETE FROM voice_turns WHERE parent_id=?", (parent_id,))
