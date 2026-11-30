"""Authenticated application API used by the browser and both native platforms."""
import os
import re
import secrets
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from . import db, memory, sarvam, service, whatsapp

router = APIRouter(prefix="/api")
Language = Literal["mr", "hi", "hinglish", "en"]
Role = Literal["parent", "caregiver"]
Name = Annotated[str, StringConstraints(min_length=1, max_length=100, pattern=r"\S")]
Phone = Annotated[str, StringConstraints(max_length=30, pattern=r"^[+0-9() -]*$")]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
CARE = "dawai_session"
SECURE = os.getenv("DAWAI_SECURE_COOKIE", "1") == "1"


class Login(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class Profile(BaseModel):
    name: Name
    age: int | None = Field(default=None, ge=1, le=125)
    language: Language = "hinglish"
    phone: Phone = ""
    caregiver_name: Name
    caregiver_phone: Phone = ""


class Register(BaseModel):
    email: EmailStr
    password: Password
    profile: Profile | None = None
    invite: str | None = Field(default=None, min_length=20, max_length=128)

    @model_validator(mode="after")
    def registration_mode(self):
        if bool(self.profile) == bool(self.invite):
            raise ValueError("Provide a household profile or an invitation code")
        return self


class ChangePassword(BaseModel):
    old: str = Field(min_length=1, max_length=128)
    new: Password


class Demo(BaseModel):
    role: Role = "caregiver"


class Invite(BaseModel):
    role: Role = "parent"


class Medicine(BaseModel):
    name: Name
    dose: Name
    time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    period: Literal["morning", "afternoon", "night"]
    pills: int = Field(ge=1, le=100)
    remaining: int = Field(ge=0, le=100000)
    threshold: int = Field(ge=0, le=100000)
    confirm_prescription: bool = False
    expected_remaining: int | None = Field(default=None, ge=0, le=100000)
    expected_revision: int | None = Field(default=None, ge=0)


class Start(BaseModel):
    dose_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class Turn(BaseModel):
    request_id: str = Field(min_length=8, max_length=64)
    revision: int = Field(ge=0)
    kind: Literal["speech", "text", "yes", "no", "silence"]
    text: str = Field(default="", max_length=1500)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_turn(self):
        if self.kind in ("speech", "text") and not self.text.strip():
            raise ValueError("An answer is required")
        if self.kind not in ("speech", "text") and self.text:
            raise ValueError("This answer type does not accept a transcript")
        return self


class Device(BaseModel):
    token: str = Field(pattern=r"^(?:ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_-]{5,100}\]$")


def token_from(request):
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:]
    return request.cookies.get(CARE, "")


def signed_in(request: Request):
    token = token_from(request)
    if not token or len(token) > 100:
        raise HTTPException(401, "Sign in to continue")
    with db.transaction() as conn:
        user = conn.execute(
            """SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id
               WHERE digest=? AND expires>?""", (db.digest(token), db.stamp()),
        ).fetchone()
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    return user


def caregiver(user=Depends(signed_in)):
    if user["role"] != "caregiver":
        raise HTTPException(403, "Caregiver access required")
    return user


def parent_account(user=Depends(signed_in)):
    if user["role"] != "parent":
        raise HTTPException(403, "Open the parent app to respond")
    return user


def issue(response, conn, user, client):
    token = db.session(conn, user["id"])
    result = {"role": user["role"]}
    if client == "mobile":
        result["token"] = token
    else:
        response.set_cookie(CARE, token, secure=SECURE, httponly=True, samesite="strict",
                            max_age=30 * 86400, path="/")
    return result


def limited(request, action, count, identity=""):
    address = request.client.host if request.client else "unknown"
    keys = [db.digest(action + ":ip:" + address)]
    if identity:
        keys.append(db.digest(action + ":account:" + identity))
    with db.transaction(write=True) as conn:
        current = db.stamp()
        expiry = (db.now() + timedelta(minutes=15)).isoformat()
        conn.execute("DELETE FROM login_limits WHERE expires<=?", (current,))
        for key in keys:
            row = conn.execute("SELECT attempts FROM login_limits WHERE key=?", (key,)).fetchone()
            if row and row["attempts"] >= count:
                raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
            conn.execute("""INSERT INTO login_limits VALUES(?,1,?) ON CONFLICT(key)
                            DO UPDATE SET attempts=login_limits.attempts+1""", (key, expiry))


def create_user(conn, email, password, role, parent_id):
    user_id = db.identifier()
    conn.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                 (user_id, email, db.password_hash(password), role, parent_id))
    return conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()


@router.get("/health")
def health():
    from .conversation import cognicore_enabled

    return {"status": "ok", "demo": os.getenv("DAWAI_DEMO", "0") == "1",
            "database": db.provider(), "dictation": "wispr-flow", "speech": "sarvam" if sarvam.enabled() else "system",
            "transcription": "sarvam" if sarvam.enabled() else None,
            "whatsapp": "cloud-api" if whatsapp.enabled() else "link",
            "memory": "cognicore" if cognicore_enabled() else (
                "postgres-fallback" if db.postgres_url() else "sqlite-fallback"
            )}


@router.post("/auth/login")
def login(form: Login, request: Request, response: Response, x_client: str = Header(default="web")):
    email = form.email.strip().casefold()
    limited(request, "login", 18, email)
    with db.transaction() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        db.password_hash(form.password)
    if not user or not db.check_password(form.password, user["password"]):
        raise HTTPException(401, "Email or password is incorrect")
    with db.transaction(write=True) as conn:
        current = conn.execute("SELECT * FROM users WHERE id=? AND password=?", (user["id"], user["password"])).fetchone()
        if not current:
            raise HTTPException(401, "Email or password is incorrect")
        return issue(response, conn, current, x_client)


@router.post("/auth/register", status_code=201)
def register(form: Register, request: Request, response: Response, x_client: str = Header(default="web")):
    limited(request, "register", 8)
    try:
        with db.transaction(write=True) as conn:
            if form.invite:
                invite = conn.execute("SELECT * FROM invites WHERE digest=? AND expires>?",
                                      (db.digest(form.invite), db.stamp())).fetchone()
                if not invite:
                    raise HTTPException(400, "Invitation is invalid or expired")
                parent_id, role = invite["parent_id"], invite["role"]
                conn.execute("DELETE FROM invites WHERE digest=?", (invite["digest"],))
            else:
                parent_id, role = db.identifier(), "caregiver"
                profile = form.profile
                conn.execute("INSERT INTO parents VALUES(?,?,?,?,?,?,?,0)",
                             (parent_id, profile.name, profile.age, profile.language, profile.phone,
                              profile.caregiver_name, profile.caregiver_phone))
            user = create_user(conn, str(form.email).casefold(), form.password, role, parent_id)
            return issue(response, conn, user, x_client)
    except Exception as exc:
        if db.duplicate_key(exc):
            raise HTTPException(409, "Email is already registered") from exc
        raise


@router.post("/auth/demo", status_code=201)
def demo(form: Demo, request: Request, response: Response, x_client: str = Header(default="web")):
    if os.getenv("DAWAI_DEMO", "0") != "1":
        raise HTTPException(404, "Demo is disabled")
    limited(request, "demo", 15)
    parent_id, password = db.identifier(), secrets.token_urlsafe(18)
    accounts, emails = {}, {}
    with db.transaction(write=True) as conn:
        conn.execute("INSERT INTO parents VALUES(?, 'Aaji', 68, 'mr', '', 'Ananya', '', 1)", (parent_id,))
        for role in ("caregiver", "parent"):
            email = f"{role}.{parent_id[:12]}@demo.dawaisaathi.invalid"
            accounts[role] = create_user(conn, email, password, role, parent_id)
            emails[role] = email
        service.demo_seed(conn, parent_id)
        result = issue(response, conn, accounts[form.role], x_client)
        return {**result, "demo_accounts": {**emails, "password": password}}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    token = token_from(request)
    if token:
        with db.transaction(write=True) as conn:
            conn.execute("DELETE FROM sessions WHERE digest=?", (db.digest(token),))
    response.delete_cookie(CARE, path="/", secure=SECURE, httponly=True, samesite="strict")
    return {"ok": True}


@router.post("/auth/password")
def change(form: ChangePassword, request: Request, user=Depends(signed_in)):
    limited(request, "password", 12, user["id"])
    if not db.check_password(form.old, user["password"]):
        raise HTTPException(401, "Current password is incorrect")
    updated = db.password_hash(form.new)
    with db.transaction(write=True) as conn:
        cursor = conn.execute("UPDATE users SET password=? WHERE id=? AND password=?",
                              (updated, user["id"], user["password"]))
        if not cursor.rowcount:
            raise HTTPException(409, "Password changed in another session")
        conn.execute("DELETE FROM sessions WHERE user_id=? AND digest<>?", (user["id"], db.digest(token_from(request))))
    return {"ok": True}


@router.get("/dashboard")
def dashboard(user=Depends(signed_in)):
    with db.transaction(write=True) as conn:
        return service.dashboard(conn, user)


@router.put("/profile")
def profile(form: Profile, user=Depends(caregiver)):
    with db.transaction(write=True) as conn:
        conn.execute("""UPDATE parents SET name=?,age=?,language=?,phone=?,caregiver_name=?,caregiver_phone=?
                        WHERE id=?""", (form.name, form.age, form.language, form.phone, form.caregiver_name,
                                       form.caregiver_phone, user["parent_id"]))
    return {"ok": True}


@router.put("/language")
def language(form: dict[str, Language], user=Depends(signed_in)):
    if "language" not in form:
        raise HTTPException(422, "Language is required")
    with db.transaction(write=True) as conn:
        conn.execute("UPDATE parents SET language=? WHERE id=?", (form["language"], user["parent_id"]))
    return {"ok": True}


@router.post("/invites")
def invite(form: Invite, user=Depends(caregiver)):
    code = secrets.token_urlsafe(24)
    expiry = (db.now() + timedelta(hours=24)).isoformat()
    with db.transaction(write=True) as conn:
        conn.execute("DELETE FROM invites WHERE expires<=? OR (parent_id=? AND role=?)",
                     (db.stamp(), user["parent_id"], form.role))
        conn.execute("INSERT INTO invites VALUES(?,?,?,?)", (db.digest(code), user["parent_id"], form.role, expiry))
    return {"code": code, "expires": expiry}


@router.post("/medicines", status_code=201)
def add_medicine(form: Medicine, user=Depends(caregiver)):
    if not form.confirm_prescription:
        raise HTTPException(422, "Verify the prescription before saving")
    with db.transaction(write=True) as conn:
        return {"id": service.medicine_save(conn, user["parent_id"], form)}


@router.put("/medicines/{key}")
def change_medicine(key: str, form: Medicine, user=Depends(caregiver)):
    with db.transaction(write=True) as conn:
        row = conn.execute("SELECT * FROM medicines WHERE id=? AND parent_id=? AND active=1",
                           (key, user["parent_id"])).fetchone()
        if not row:
            raise HTTPException(404, "Medicine unavailable")
        if not form.confirm_prescription:
            raise HTTPException(422, "Verify the prescription before saving")
        if form.expected_remaining != row["remaining"]:
            raise HTTPException(409, "Pill count changed while editing. Refresh and try again.")
        if form.expected_revision is not None and form.expected_revision != row["revision"]:
            raise HTTPException(409, "Medicine details changed while editing. Refresh and try again.")
        return {"id": service.medicine_save(conn, user["parent_id"], form, row)}


@router.post("/medicines/{key}/archive")
def archive_medicine(key: str, user=Depends(caregiver)):
    with db.transaction(write=True) as conn:
        cursor = conn.execute("UPDATE medicines SET active=0 WHERE parent_id=? AND id=? AND active=1",
                              (user["parent_id"], key))
        if not cursor.rowcount:
            raise HTTPException(404, "Medicine unavailable")
        tomorrow = str(db.today() + timedelta(days=1))
        conn.execute("DELETE FROM schedules WHERE medicine_id=? AND start_day>=?", (key, tomorrow))
        conn.execute("UPDATE schedules SET end_day=? WHERE medicine_id=? AND end_day IS NULL", (tomorrow, key))
        conn.execute("""UPDATE alerts SET acknowledged=1 WHERE parent_id=? AND kind='refill'
                        AND dedupe LIKE ?""", (user["parent_id"], f"refill:{key}:%"))
    return {"ok": True}


@router.post("/alerts/{key}/acknowledge")
def acknowledge(key: int, user=Depends(caregiver)):
    with db.transaction(write=True) as conn:
        row = conn.execute("UPDATE alerts SET acknowledged=1 WHERE id=? AND parent_id=?", (key, user["parent_id"]))
        if not row.rowcount:
            raise HTTPException(404, "Alert unavailable")
    return {"ok": True}


@router.post("/checkins")
def checkin(form: Start, user=Depends(signed_in)):
    with db.transaction(write=True) as conn:
        return service.start(conn, user, form.dose_id)


@router.post("/checkins/{key}/turns")
def turn(key: str, form: Turn, user=Depends(parent_account)):
    from . import brain
    # Understand the answer before taking the write lock: the LLM call must not hold up other writes.
    hints = brain.understand(form.text) if form.kind in ("speech", "text") and form.text.strip() else None
    with db.transaction(write=True) as conn:
        return service.turn(conn, user, key, form, hints)


@router.get("/checkins/{key}/speech/{revision}", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
def speech(key: str, revision: int, request: Request, user=Depends(parent_account)):
    if not sarvam.enabled():
        raise HTTPException(503, "Cloud speech is unavailable")
    with db.transaction() as conn:
        row = conn.execute(
            """SELECT c.prompt,COALESCE(c.language,p.language) AS language
               FROM checkins c JOIN parents p ON p.id=c.parent_id
               WHERE c.id=? AND c.parent_id=? AND c.revision=? AND c.started_at>=?""",
            (key, user["parent_id"], revision, (db.now() - timedelta(minutes=30)).isoformat()),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Check-in prompt unavailable")
    limited(request, "speech", 90, user["id"])
    try:
        audio = sarvam.synthesize(row["prompt"], row["language"])
    except sarvam.SarvamUnavailable as exc:
        raise HTTPException(502, "Cloud speech is unavailable") from exc
    return Response(content=audio, media_type="audio/mpeg")


@router.post("/devices")
def register_device(form: Device, user=Depends(signed_in)):
    with db.transaction(write=True) as conn:
        conn.execute("DELETE FROM devices WHERE token=? AND user_id<>?", (form.token, user["id"]))
        conn.execute("INSERT INTO devices VALUES(?,?) ON CONFLICT(token) DO NOTHING", (form.token, user["id"]))
    return {"ok": True}


@router.delete("/devices")
def remove_device(form: Device, user=Depends(signed_in)):
    with db.transaction(write=True) as conn:
        conn.execute("DELETE FROM devices WHERE token=? AND user_id=?", (form.token, user["id"]))
    return {"ok": True}


# ---------------------------------------------------------------------------
# Voice medicine intake: speak a medicine, hear it read back, say "yes" to save.
# ---------------------------------------------------------------------------
class VoiceSlot(BaseModel):
    time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    period: Literal["morning", "afternoon", "night"]


class VoiceDraft(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    dose: str | None = Field(default=None, max_length=100)
    slots: list[VoiceSlot] = Field(default_factory=list, max_length=4)
    pills: int | None = Field(default=None, ge=1, le=100)
    remaining: int | None = Field(default=None, ge=0, le=100000)
    threshold: int = Field(default=5, ge=0, le=100000)


class VoiceIntake(BaseModel):
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(default="", max_length=1500)
    draft: VoiceDraft | None = None
    asked: Literal["name", "dose", "slots", "remaining", "confirm", "all"] | None = None


def remember_speech(user, text, language):
    """Keep the reply text briefly in the database so the audio can be fetched by any server instance."""
    if not sarvam.enabled() or not text:
        return None
    key = secrets.token_hex(16)
    now = db.now()
    with db.transaction(write=True) as conn:
        if secrets.randbelow(20) == 0:
            conn.execute("DELETE FROM spoken WHERE expires<?", (now.isoformat(),))
        conn.execute("INSERT INTO spoken (id,user_id,text,language,expires) VALUES (?,?,?,?,?)",
                     (key, user["id"], text, language, (now + timedelta(minutes=10)).isoformat()))
    return key


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


def _care_context(conn, parent_id):
    """Today's doses and stock in plain words, so Davai can answer "which medicine is left today?"."""
    names = {"TAKEN": "taken", "NOT_TAKEN": "not taken", "PENDING": "not yet taken", "WILL_TAKE_LATER": "will take later",
             "UNSURE": "unclear", "NO_RESPONSE": "no reply"}
    doses = conn.execute("SELECT name, dose, time, status FROM doses WHERE parent_id=? AND day=? ORDER BY time",
                         (parent_id, str(db.today()))).fetchall()
    today = "; ".join(f'{r["time"]} {r["name"]} {r["dose"]} ({names.get(r["status"], r["status"])})' for r in doses)
    stock = "; ".join(f'{r["name"]} {r["dose"]}: {r["tabs_left"]}' for r in conn.execute(
        "SELECT name, dose, SUM(remaining) AS tabs_left FROM medicines WHERE parent_id=? AND active=1 GROUP BY name, dose", (parent_id,)))
    return today, stock


@router.post("/ask")
def ask(form: Ask, request: Request, user=Depends(signed_in)):
    """Any health or medicine question, in any mode ("this medicine or that one?"). Returns answered=False
    when the sentence is not a question, so the client continues its normal flow."""
    from . import brain
    limited(request, "ask", 120, user["id"])
    from .intake import is_question
    hints = brain.understand(form.text)
    asking = (hints and hints["intent"] in ("health_question", "symptom")) or (
        is_question(form.text) and not (hints and hints["intent"] == "emergency"))
    if not asking:
        return {"answered": False, "intent": hints["intent"] if hints else None}
    with db.transaction(write=True) as conn:
        parent = conn.execute("SELECT language, caregiver_name FROM parents WHERE id=?", (user["parent_id"],)).fetchone()
        meds = [f'{r["name"]} {r["dose"]}' for r in conn.execute(
            "SELECT DISTINCT name, dose FROM medicines WHERE parent_id=? AND active=1", (user["parent_id"],))]
        db.alert(conn, user["parent_id"], "question", "info", f'Health question asked: "{form.text[:160]}"',
                 f"ask:{db.digest(form.text)[:16]}:{db.today()}")
        today, stock = _care_context(conn, user["parent_id"])
    answer = brain.answer_health(form.text, parent["language"], meds, parent["caregiver_name"] or "your caregiver", today, stock)
    if not answer:
        return {"answered": False, "intent": "health_question"}
    return {"answered": True, "prompt": answer, "language": parent["language"],
            "speech": remember_speech(user, answer, parent["language"])}


TOLD_TEXT = {
    "en": "Done. I've told {caregiver}: \"{said}\". They'll get a notification.",
    "hinglish": "Ho gaya. Maine {caregiver} ko bata diya: \"{said}\". Unhe notification mil jayega.",
    "hi": "हो गया। मैंने {caregiver} को बता दिया: \"{said}\"। उन्हें सूचना मिल जाएगी।",
    "mr": "झालं. मी {caregiver} यांना कळवलं: \"{said}\". त्यांना सूचना मिळेल.",
}
CARE_TIP = {"en": " Meanwhile, rest and drink some water.", "hinglish": " Tab tak aaram kijiye aur paani pijiye.",
            "hi": " तब तक आराम कीजिए और पानी पीजिए।", "mr": " तोपर्यंत आराम करा आणि पाणी प्या."}


def parent_phone(parent_id):
    with db.transaction() as conn:
        row = conn.execute("SELECT caregiver_phone FROM parents WHERE id=?", (parent_id,)).fetchone()
    return whatsapp.number(row["caregiver_phone"]) if row else ""


def _tell_caregiver(user, parent, heard, hints, language, reply):
    """'Tell Kaushal I have a headache': alert the caregiver (push notification) and confirm in the person's language."""
    caregiver = parent["caregiver_name"] or "your caregiver"
    symptoms = (hints or {}).get("symptoms") or []
    severity = "warning" if symptoms else "info"
    message = f'{parent["name"]} asked Davai to tell you: "{heard[:200]}"' + (f' (reported: {", ".join(symptoms)})' if symptoms else "")
    with db.transaction(write=True) as conn:
        db.alert(conn, user["parent_id"], "message", severity, message, f"tell:{db.digest(heard)[:16]}:{db.stamp()[:16]}")
    text = TOLD_TEXT.get(language, TOLD_TEXT["en"]).format(caregiver=caregiver, said=heard.strip()[:120])
    if whatsapp.enabled() and parent_phone(user["parent_id"]):
        text += {"en": " I sent it on WhatsApp too.", "hinglish": " WhatsApp par bhi bhej diya.",
                 "hi": " व्हाट्सऐप पर भी भेज दिया।", "mr": " व्हॉट्सॲपवरही पाठवलं."}.get(language, " I sent it on WhatsApp too.")
    if symptoms:
        text += CARE_TIP.get(language, CARE_TIP["en"])
    return reply(text, draft=None, stage="ask", asked=None, answered=True, told=True, symptoms=symptoms)


HELLO = {
    "en": "Namaste, I'm Davai. Ask me anything about health or medicines, tell me if you took your medicine, or tell me a new medicine to add.",
    "hinglish": "Namaste, main Davai hoon. Dawai ya sehat ke baare mein kuch bhi poochiye, bataiye dawai li ya nahi, ya nayi dawai bataiye.",
    "hi": "नमस्ते, मैं दवाई साथी हूँ। सेहत या दवाई के बारे में कुछ भी पूछिए, बताइए दवाई ली या नहीं, या नई दवाई बताइए।",
    "mr": "नमस्कार, मी दवाई साथी. औषध किंवा तब्येतीबद्दल काहीही विचारा, औषध घेतलं का ते सांगा, किंवा नवीन औषध सांगा.",
}
SKIPPED_TEXT = {
    "en": ("Okay, I've noted that {name} at {time} was not taken. I've told {caregiver}.", "Okay, I'll remind you about {name} later."),
    "hinglish": ("Theek hai, {time} wali {name} nahi li, maine note kar liya aur {caregiver} ko bata diya.", "Theek hai, {name} ke liye baad mein yaad dilaungi."),
    "hi": ("ठीक है, {time} वाली {name} नहीं ली, मैंने नोट कर लिया और {caregiver} को बता दिया।", "ठीक है, {name} के लिए बाद में याद दिलाऊँगी।"),
    "mr": ("ठीक आहे, {time} ची {name} घेतली नाही, मी नोंद केली आणि {caregiver} यांना कळवलं.", "ठीक आहे, {name} साठी नंतर आठवण करून देईन."),
}
TAKEN_TEXT = {
    "en": ("Noted: {name} at {time} marked as taken.", "I couldn't find a dose of {name} still due today.", "Which medicine did you take?"),
    "hinglish": ("Theek hai, {time} wali {name} li gayi, maine note kar liya.", "Aaj {name} ki koi baaki dose nahi mili.", "Aapne kaunsi dawai li?"),
    "hi": ("ठीक है, {time} वाली {name} ले ली गई, मैंने नोट कर लिया।", "आज {name} की कोई बाकी खुराक नहीं मिली।", "आपने कौन सी दवाई ली?"),
    "mr": ("ठीक आहे, {time} ची {name} घेतली, मी नोंद केली.", "आज {name} चा कोणताही उरलेला डोस सापडला नाही.", "तुम्ही कोणतं औषध घेतलं?"),
}


def _mark_taken(user, heard, hints, language, draft, pending_question, words, reply, status="TAKEN", caregiver=""):
    """"I took my Dolo" while on any screen: mark today's matching dose as taken instead of starting a new medicine."""
    from . import intake
    done, missing, which = TAKEN_TEXT.get(language, TAKEN_TEXT["en"])
    said = intake.fold(heard)
    hinted = intake.fold((hints or {}).get("name") or "")
    # The reply (which writes speech + memory) is always sent after this transaction closes.
    problem = None
    with db.transaction(write=True) as conn:
        doses = conn.execute("SELECT * FROM doses WHERE parent_id=? AND day=? AND status<>'TAKEN' ORDER BY time",
                             (user["parent_id"], str(db.today()))).fetchall()
        everything = {d["name"] for d in conn.execute("SELECT DISTINCT name FROM medicines WHERE parent_id=? AND active=1",
                                                      (user["parent_id"],))}
        # Which of their own medicines did they name? (their list, not a guess from the sentence)
        named = {n for n in everything if (key := intake.fold(n).split()[0] if intake.fold(n).split() else "")
                 and (key in said or (hinted and key in hinted))}
        if named:
            doses = [d for d in doses if d["name"] in named]
        elif len({d["name"] for d in doses}) > 1:
            problem = which
        if not problem and not doses:
            problem = missing.format(name=", ".join(sorted(named)) or "medicine")
        if not problem:
            now = db.now().astimezone(db.IST).strftime("%H:%M")
            due = [d for d in doses if d["time"] <= now]
            dose = due[-1] if due else doses[0]  # the latest dose already due, else the next one
            service.save_dose(conn, dose, status, [])
            word = {"TAKEN": "taken", "NOT_TAKEN": "NOT taken", "WILL_TAKE_LATER": "will take later"}[status]
            db.alert(conn, user["parent_id"], "dose", "warning" if status == "NOT_TAKEN" else "info",
                     f'{dose["name"]} ({dose["time"]}) marked {word} by voice: "{heard[:120]}"', f'voice-{status}:{dose["id"]}')
    if problem:
        return reply(problem, draft=None, stage="ask", asked=None, answered=True)
    if status != "TAKEN":
        skipped, later = SKIPPED_TEXT.get(language, SKIPPED_TEXT["en"])
        text = (skipped if status == "NOT_TAKEN" else later).format(name=dose["name"], time=dose["time"], caregiver=caregiver or "your caregiver")
        return reply(text, draft=None, stage="ask", asked=None, answered=True, taken=dose["id"])
    return reply(done.format(name=dose["name"], time=dose["time"]), draft=None, stage="ask", asked=None, answered=True, taken=dose["id"])


@router.post("/medicines/voice")
def voice_medicine(form: VoiceIntake, request: Request, user=Depends(signed_in)):
    from . import brain, intake
    from . import conversation as talk
    limited(request, "voice-intake", 240, user["id"])
    with db.transaction() as conn:
        parent = conn.execute("SELECT name, language, caregiver_name FROM parents WHERE id=?", (user["parent_id"],)).fetchone()
    language = parent["language"]
    words = intake.TEXT.get(language, intake.TEXT["en"])
    if not form.text.strip():
        prompt = HELLO.get(language, HELLO["en"])
        return {"stage": "ask", "asked": "all", "draft": None, "prompt": prompt, "language": language,
                "speech": remember_speech(user, prompt, language)}
    draft = form.draft.model_dump() if form.draft else None
    pending_question = (words["unclear"] if form.asked == "confirm" and draft else
                        words.get(form.asked) if form.asked in intake.ORDER else words["intro"])

    def reply(prompt, **extra):
        memory.remember(user["parent_id"], form.text, prompt)  # CogniCore working memory: lets follow-ups make sense
        stage = "confirm" if form.asked == "confirm" and draft else "ask"
        return {"stage": stage, "asked": form.asked, "draft": draft, "prompt": prompt, "language": language,
                "speech": remember_speech(user, prompt, language), **extra}

    heard = intake.strip_echo(form.text)  # the mic may have caught our own question too
    if not heard:
        return reply(pending_question)
    # Understand first (Sarvam LLM, validated), then extract. Rules remain the fallback and the safety net.
    history = memory.recent(user["parent_id"])
    caregiver = parent["caregiver_name"] or "your caregiver"
    people = f'The person speaking is {parent["name"]} (the patient). Their caregiver is {caregiver}.'
    hints = brain.understand(heard, last_prompt=pending_question, asked=form.asked,
                             history=memory.transcript(user["parent_id"]), people=people)
    rules = intake.extract(heard)
    rules_found = bool(intake.lookup_medicine(intake.normal(heard)) or rules["dose"] or rules["slots"]
                       or rules["remaining"] is not None or re.fullmatch(r"\s*\d+(?:\.\d+)?\s*", heard))
    urgent_now = bool(hints and hints["intent"] == "emergency") or any(
        talk.SYMPTOMS.get(s, (False,))[0] for s in talk.analyze(heard, None, "", [])[1])
    if not urgent_now and ((hints and hints["intent"] == "tell_caregiver" and intake.TELL.search(heard)) or intake.wants_caregiver(heard, caregiver)):
        return _tell_caregiver(user, parent, heard, hints, language, reply)
    if (hints and hints["intent"] == "took_dose") or intake.says_taken(heard):
        return _mark_taken(user, heard, hints, language, draft, pending_question, words, reply)
    asks_us = intake.is_question(heard) and intake.fold(heard) not in intake.fold(pending_question)
    if hints and hints["intent"] == "echo" and not rules_found and not asks_us:
        return reply(pending_question)  # the LLM's "echo" is trusted only when the rules found no answer either
    _, rule_symptoms = talk.analyze(heard, None, "", [])
    symptoms = list(dict.fromkeys(rule_symptoms + (hints["symptoms"] if hints else [])))
    urgent = any(talk.SYMPTOMS.get(s, (False,))[0] for s in rule_symptoms) or bool(hints and hints["intent"] == "emergency")
    about_medicine = rules_found or bool(hints and hints["intent"] in ("medicine_details", "yes", "no"))
    asking = bool(hints and hints["intent"] in ("health_question", "symptom")) or (intake.is_question(heard) and not rules_found)
    if asking and not urgent and not (about_medicine and not intake.is_question(heard)):
        caregiver = parent["caregiver_name"] or "your caregiver"
        with db.transaction(write=True) as conn:
            meds = [f'{r["name"]} {r["dose"]}' for r in conn.execute(
                "SELECT DISTINCT name, dose FROM medicines WHERE parent_id=? AND active=1", (user["parent_id"],))]
            db.alert(conn, user["parent_id"], "question", "info",
                     f'Health question asked: "{heard[:160]}"', f"voice-question:{form.request_id}:{heard[:40]}")
            today, stock = _care_context(conn, user["parent_id"])
        answer = brain.answer_health(heard, language, meds, caregiver, today, stock, history, parent["name"])
        if answer:
            if draft:
                answer += " " + words["resume"].format(question=pending_question)
            return reply(answer, symptoms=symptoms, answered=True)
    if urgent or (symptoms and not about_medicine) or (hints and hints["intent"] in ("symptom", "emergency")):
        # Feeling unwell is never parsed as a medicine. Tell the caregiver, answer kindly, keep the draft.
        caregiver = parent["caregiver_name"] or "your caregiver"
        names = ", ".join(symptoms) or "feeling unwell"
        who = "Parent" if user["role"] == "parent" else "A caregiver"
        with db.transaction(write=True) as conn:
            if urgent:
                db.alert(conn, user["parent_id"], "urgent", "urgent",
                         f"Potentially urgent symptom reported: {names}. They said: \"{heard[:160]}\"",
                         f"voice-urgent:{form.request_id}:{names}")
            else:
                db.alert(conn, user["parent_id"], "symptom", "warning",
                         f"{who} reported {names} while adding medicines. They said: \"{heard[:160]}\"",
                         f"voice-symptom:{form.request_id}:{names}")
        prompt = words["emergency" if urgent else "symptom"].format(caregiver=caregiver)
        if draft and not urgent:
            prompt += " " + words["resume"].format(question=pending_question)
        return reply(prompt, urgent=urgent, symptoms=symptoms)
    if hints and hints["intent"] in ("not_taken", "take_later") and not intake.is_question(heard):
        return _mark_taken(user, heard, hints, language, draft, pending_question, words, reply,
                           "NOT_TAKEN" if hints["intent"] == "not_taken" else "WILL_TAKE_LATER", parent["caregiver_name"])
    if not draft and not about_medicine and not urgent:
        # Not about adding a medicine: just talk. One assistant for everything.
        with db.transaction() as conn:
            meds = [f'{r["name"]} {r["dose"]}' for r in conn.execute(
                "SELECT DISTINCT name, dose FROM medicines WHERE parent_id=? AND active=1", (user["parent_id"],))]
            today, stock = _care_context(conn, user["parent_id"])
        answer = brain.answer_health(heard, language, meds, parent["caregiver_name"] or "your caregiver", today, stock, history, parent["name"])
        if answer:
            return reply(answer, draft=None, stage="ask", asked=None, answered=True)
    draft, stage, prompt, asked = intake.respond(draft, heard, form.asked, language, hints)
    if stage != "save":
        return {"stage": stage, "asked": asked, "draft": draft, "prompt": prompt, "language": language,
                "speech": remember_speech(user, prompt, language)}

    slots = draft["slots"]
    shares = intake.split_stock(draft["remaining"], len(slots))
    records = [Medicine(name=draft["name"], dose=draft["dose"], time=slot["time"], period=slot["period"],
                        pills=draft.get("pills") or 1, remaining=share, threshold=draft.get("threshold", 5),
                        confirm_prescription=True) for slot, share in zip(slots, shares)]
    dedupe = f"voice-med:{form.request_id}"
    ids = []
    with db.transaction(write=True) as conn:
        seen = conn.execute("SELECT id FROM alerts WHERE parent_id=? AND dedupe=?", (user["parent_id"], dedupe)).fetchone()
        if not seen:
            ids = [service.medicine_save(conn, user["parent_id"], record) for record in records]
            who = "Parent" if user["role"] == "parent" else "A caregiver"
            times = ", ".join(slot["time"] for slot in slots)
            message = f'{who} added {draft["name"]} {draft["dose"]} by voice at {times}. Check the details in Medicines.'
            if user["role"] == "parent":
                db.alert(conn, user["parent_id"], "medicine", "info", message, dedupe)
            else:
                conn.execute(
                    """INSERT INTO alerts (parent_id,kind,severity,message,created_at,dedupe,acknowledged)
                       VALUES (?,?,?,?,?,?,1) ON CONFLICT(parent_id,dedupe) DO NOTHING""",
                    (user["parent_id"], "medicine", "info", message, db.stamp(), dedupe))
    prompt = intake.saved_line(draft, language)
    return {"stage": "saved", "asked": None, "draft": draft, "prompt": prompt, "language": language, "ids": ids,
            "speech": remember_speech(user, prompt, language)}


@router.get("/speech/{key}", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
def spoken_prompt(key: str, request: Request, user=Depends(signed_in)):
    with db.transaction() as conn:
        row = conn.execute("SELECT user_id,text,language,expires FROM spoken WHERE id=?", (key,)).fetchone()
    if not row or row["user_id"] != user["id"] or row["expires"] < db.now().isoformat():
        raise HTTPException(404, "Prompt unavailable")
    entry = (row["user_id"], row["text"], row["language"])
    limited(request, "speech", 90, user["id"])
    try:
        audio = sarvam.synthesize(entry[1], entry[2])
    except sarvam.SarvamUnavailable as exc:
        raise HTTPException(502, "Cloud speech is unavailable") from exc
    return Response(content=audio, media_type="audio/mpeg")


@router.post("/transcribe")
def transcribe(request: Request, file: UploadFile = File(...), language: str | None = Form(default=None),
               user=Depends(signed_in)):
    """Tap-and-talk: the app records a short clip and gets text back (used where no on-device recogniser exists)."""
    if not sarvam.enabled():
        raise HTTPException(503, "Voice transcription is unavailable")
    if not (file.content_type or "").startswith(("audio/", "video/mp4", "application/octet-stream")):
        raise HTTPException(415, "Send an audio recording")
    audio = file.file.read(8 * 1024 * 1024 + 1)
    if not audio or len(audio) > 8 * 1024 * 1024:
        raise HTTPException(413, "Recording is empty or too long")
    limited(request, "transcribe", 180, user["id"])
    if language not in sarvam.LANGUAGES:
        with db.transaction() as conn:
            language = conn.execute("SELECT language FROM parents WHERE id=?", (user["parent_id"],)).fetchone()["language"]
    try:
        text = sarvam.transcribe(audio, file.filename, file.content_type, language)
    except sarvam.SarvamUnavailable as exc:
        raise HTTPException(502, "Could not understand the recording. Please try again.") from exc
    return {"text": text}


class Clip(BaseModel):
    audio: str = Field(min_length=16, max_length=12_000_000)  # base64, about 8 MB of audio
    language: str | None = None
    format: Literal["m4a", "mp4", "aac", "wav", "mp3", "webm", "ogg"] = "m4a"


@router.post("/transcribe/clip")
def transcribe_clip(form: Clip, request: Request, user=Depends(signed_in)):
    """Same as /transcribe, for clients whose fetch cannot send multipart file parts (React Native)."""
    import base64
    import binascii
    if not sarvam.enabled():
        raise HTTPException(503, "Voice transcription is unavailable")
    try:
        audio = base64.b64decode(form.audio, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(422, "Recording could not be read") from exc
    if not audio or len(audio) > 8 * 1024 * 1024:
        raise HTTPException(413, "Recording is empty or too long")
    limited(request, "transcribe", 180, user["id"])
    language = form.language
    if language not in sarvam.LANGUAGES:
        with db.transaction() as conn:
            language = conn.execute("SELECT language FROM parents WHERE id=?", (user["parent_id"],)).fetchone()["language"]
    kinds = {"m4a": "audio/mp4", "mp4": "audio/mp4", "aac": "audio/aac", "wav": "audio/wav", "mp3": "audio/mpeg",
             "webm": "audio/webm", "ogg": "audio/ogg"}
    try:
        text = sarvam.transcribe(audio, "speech." + form.format, kinds[form.format], language)
    except sarvam.SarvamUnavailable as exc:
        raise HTTPException(502, "Could not understand the recording. Please try again.") from exc
    return {"text": text}
