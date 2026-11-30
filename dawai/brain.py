"""Language understanding with Sarvam's LLM, used carefully.

The rule parser (intake.py, conversation.py) stays the source of truth for safety. This module only adds
understanding where rules are weak: what the person *meant* (adding a medicine vs. reporting a symptom vs.
answering a check-in), messy speech-to-text (Devanagari brand names, filler words), and our own question
echoed back by the microphone.

Guard rails:
- The model is asked for facts that were said, never guesses; every value is validated before use.
- Emergencies are detected by fixed rules too; the model can raise an alarm but never cancel one.
- Health questions are answered freely by the model (answer_health); emergencies still get the fixed 112 reply.
- Any failure, timeout or odd output returns None and the caller uses the rules alone.
"""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL = "https://api.sarvam.ai/v1/chat/completions"
MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")
TIMEOUT = float(os.getenv("SARVAM_LLM_TIMEOUT", "6"))
INTENTS = {"health_question", "medicine_details", "yes", "no", "took_dose", "not_taken", "take_later", "symptom", "emergency", "echo", "other", "tell_caregiver"}
SYMPTOMS = {"dizziness", "nausea", "headache", "fever", "chest pain", "breathlessness", "fainting", "fall",
            "stomach pain", "body pain", "weakness", "vomiting", "cough", "cold", "sleeplessness", "swelling"}
URGENT = {"chest pain", "breathlessness", "fainting", "fall"}

SYSTEM = """You are the understanding layer of Dawai Saathi, a voice medicine companion for elderly parents in India.
You receive one utterance produced by speech-to-text (Wispr Flow). It may be English, Hindi, Marathi or Hinglish,
in Devanagari or Latin script, and may accidentally include the assistant's own spoken question.

Return ONLY a JSON object, no prose:
{"intent": "...", "medicine": {"name": null, "strength": null, "times": [], "pills_per_dose": null, "stock": null}, "symptoms": []}

intent, choose exactly one:
- "medicine_details": the person is telling a medicine's name, strength, timing, tablets per dose or tablets left
- "yes" / "no": a plain confirmation or refusal (haan, ho, ji, save karo / nahi, galat, badlo)
- "took_dose": says they already took / swallowed a medicine (may name it and its strength). This wins over
  "medicine_details": "मैंने आज Dolo 500 mg की दवाई ले ली है", "Dolo le li", "subah wali goli kha li", "I took my BP tablet",
  "मी गोळी घेतली" are all took_dose. Put the named medicine (if any) in medicine.name and strength.
- "not_taken": says they did not take it
- "take_later": says they will take it later
- "tell_caregiver": asks you to tell, inform, message or call their caregiver/family member (by name or as beta,
  beti, son, daughter, bahu). E.g. "Kaushal ko bata do mujhe sir dard hai", "क्या आप कौशल को बता सकते हैं?",
  "beta ko bolo dawai khatam ho gayi", "tell my son". This wins over health_question and symptom (but not emergency);
  still list any symptoms mentioned.
- "health_question": ANY question or request directed at the assistant about health, medicines, their own schedule
  or stock, or what to do. Examples: "which medicine for headache?", "can I take Dolo with food?",
  "मेरी कौन सी दवाई बाकी है आज की?", "आज कौन सी गोली लेनी है?", "आप बताइए, कब लूँ मैं?", "kitni goli bachi hain?",
  "Dolo kab leni chahiye?". This wins over every other intent (except emergency), even in the middle of adding a
  medicine and even if it mentions a medicine name or symptom. If the person asks YOU something, it is a question.
- "symptom": describes feeling unwell (pain, dizziness, fever, nausea...) and is not an emergency
- "emergency": chest pain, trouble breathing, fainting, a fall, heavy bleeding, stroke signs, overdose
- "echo": the text repeats the assistant's own question word for word (in any script) and adds no answer.
  A short reply such as "raat ko", "रात को", "10", "Dolo", "subah 8 baje" is an ANSWER, never an echo.
- "other": anything else. Never use "echo" or "other" for something the person is asking.

medicine (for medicine_details, and name/strength for took_dose/not_taken; otherwise all null/empty). Copy ONLY what was actually said, never guess:
- name: the medicine brand or generic name in Latin letters (डोलो -> Dolo, क्रोसिन -> Crocin). Pronouns and
  filler words (I, my, me, mujhe, mera, mere, meri, मुझे, मेरे, मी, माझी) are never names. null if not said.
- strength: number + unit as said, e.g. "650 mg", "50 mcg", "5 ml". null if not said.
- times: 24-hour "HH:MM" list. morning/subah/sakali=08:00, afternoon/dopahar/dupari=14:00, night/raat/ratri=21:00,
  unless an exact clock time is said. "twice a day" without times = ["08:00","21:00"]. [] if not said.
- pills_per_dose: integer tablets per dose if said, else null.
- stock: integer tablets left / remaining if said, else null.

symptoms: short English names from this list when mentioned: dizziness, nausea, headache, fever, chest pain,
breathlessness, fainting, fall, stomach pain, body pain, weakness, vomiting, cough, cold, sleeplessness, swelling.
"सर में दर्द"/"sir dard"/"डोकं दुखतंय" = headache. A symptom that is denied ("no dizziness") is not listed.
"""

FILLER = {"i", "me", "my", "mujhe", "muje", "mera", "mere", "meri", "main", "mai", "मुझे", "मेरे", "मेरा", "मेरी", "मैं",
          "मी", "मला", "माझी", "माझा", "माझे", "medicine", "tablet", "dawai", "dawa", "goli", "दवा", "गोली", "औषध", "गोळी"}


def enabled():
    return bool(os.getenv("SARVAM_API_KEY", "").strip()) and os.getenv("DAWAI_LLM", "1") != "0"


def _call(messages, max_tokens=400, temperature=0, timeout=None):
    # reasoning_effort=None turns off hidden reasoning: ~0.6 s instead of ~5 s, and the JSON is never cut off.
    body = {"model": MODEL, "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "reasoning_effort": None}
    request = Request(URL, json.dumps(body).encode(), {
        "Content-Type": "application/json",
        "api-subscription-key": os.getenv("SARVAM_API_KEY", "").strip(),
    })
    with urlopen(request, timeout=timeout or TIMEOUT) as reply:
        return json.load(reply)["choices"][0]["message"]["content"] or ""


def _json(text):
    match = re.search(r"\{.*\}", text, re.S)
    return json.loads(match[0]) if match else None


def _int(value, low, high):
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def _clean(raw):
    """Validate the model's answer field by field; anything malformed is dropped, never repaired by guessing."""
    if not isinstance(raw, dict) or raw.get("intent") not in INTENTS:
        return None
    med = raw.get("medicine") if isinstance(raw.get("medicine"), dict) else {}
    name = med.get("name")
    if not isinstance(name, str) or not name.strip() or name.strip().casefold() in FILLER or len(name) > 60:
        name = None
    strength = med.get("strength")
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|gm|ml|iu|units?)\s*", strength or "", re.I) if isinstance(strength, str) else None
    strength = None
    if match:
        unit = match[2].lower().replace("µg", "mcg").replace("gm", "g")
        value = match[1][:-2] if match[1].endswith(".0") else match[1]
        strength = f"{value}{unit}" if unit in ("mg", "mcg", "g") else f"{value} {unit}"
    times = []
    for value in med.get("times") or []:
        if isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value.strip()) and value.strip() not in times:
            times.append(value.strip())
    symptoms = []
    for value in raw.get("symptoms") or []:
        if isinstance(value, str) and value.strip().lower() in SYMPTOMS and value.strip().lower() not in symptoms:
            symptoms.append(value.strip().lower())
    intent = raw["intent"]
    if intent == "symptom" and any(s in URGENT for s in symptoms):
        intent = "emergency"
    return {"intent": intent, "name": name, "strength": strength, "times": sorted(times)[:4],
            "pills": _int(med.get("pills_per_dose"), 1, 10), "stock": _int(med.get("stock"), 0, 5000), "symptoms": symptoms}


def understand(text, last_prompt="", asked=None, history="", people=""):
    """Classify one utterance and pull out what was said. Returns a validated dict, or None to use rules only."""
    if not enabled() or not text.strip():
        return None
    context = f"Assistant just asked: {last_prompt!r}" if last_prompt else "No question was asked yet."
    if asked:
        context += f" (it was asking for: {asked})"
    if people:
        context = people + "\n" + context
    if history:
        context = (f"Conversation so far (use it to resolve follow-ups like \"aur Telmisartan bhi?\", \"woh wali\", "
                   f"\"uska side effect?\" — a follow-up keeps the previous intent but about the newly named thing):\n"
                   f"{history}\n{context}")
    try:
        content = _call([{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"{context}\nUtterance: {text.strip()[:600]}"}])
        return _clean(_json(content))
    except (HTTPError, URLError, OSError, ValueError, KeyError, IndexError, TypeError):
        return None


ANSWER = """You are Dawai Saathi, a knowledgeable, warm medical assistant (like a well-read family doctor friend) for an
elderly person in India and their family. Answer ANY question about health, medicines, diseases, symptoms, tests and
reports, diet, exercise, side effects, interactions, generic vs brand names, prices and alternatives, fully and directly.
Reply in {language}, as natural spoken sentences (it will be read aloud): no lists, no markdown, up to about 4 sentences,
longer only if the question truly needs it.
- Actually answer. Give real, specific information: what a medicine is for, how it works, usual adult doses as printed on
  the label or standard references, common and serious side effects, what to avoid with it, home care that helps.
  Do not dodge with "ask your doctor" when you can answer; add a doctor or pharmacist suggestion only when it truly matters
  (prescription changes, children, pregnancy, kidney or liver disease, symptoms that last or get worse).
- You are speaking WITH {parent_name}, the patient. {caregiver} is their caregiver, not the person you are talking to.
- STAY ON THE QUESTION. Talk only about the medicine or topic they asked about. Do not mention, list or remind them
  about their other medicines, their schedule or stock unless the question asks for it.
- Background (use only when relevant): schedule today (time, medicine, status): {today}. Tablets left: {stock}.
  Current medicines: {medicines}. Use the schedule/stock only for questions like "which medicine is left today",
  "when do I take Dolo", "how many tablets are left". For "which medicine is left / pending today", name ONLY the
  doses whose status is not "taken", each with its time, in one or two sentences, and add nothing else. Mention another of their medicines only if it is the same drug
  as the one asked about (Dolo, Crocin, Calpol are all paracetamol) or has a real, important interaction with it.
- Never tell them to stop or change a prescribed medicine on their own; say to check with the doctor first.
- Danger signs (chest pain, breathing trouble, fainting, worst-ever headache, weakness on one side, heavy bleeding,
  overdose) -> first tell them to call 112 now.
- Earlier turns of this conversation come before the question. Resolve follow-ups from them ("aur Telmisartan bhi?"
  after a question about Dolo's side effects means "what are Telmisartan's side effects?"), and don't repeat yourself.
- If the question is not about health at all, answer briefly and kindly."""
LANG_NAMES = {"en": "simple English", "hi": "Hindi (Devanagari)", "hinglish": "Hinglish (Hindi in Latin letters)", "mr": "Marathi (Devanagari)"}


def answer_health(question, language, medicines, caregiver, today="", stock="", history=(), parent_name="the patient"):
    """A full answer to any health or medicine question, or None if the LLM is unavailable."""
    if not enabled():
        return None
    system = ANSWER.format(language=LANG_NAMES.get(language, "simple English"),
                           medicines=", ".join(medicines) or "none recorded", caregiver=caregiver,
                           today=today or "not known", stock=stock or "not known", parent_name=parent_name)
    try:
        past = [{"role": "user" if role == "person" else "assistant", "content": said} for role, said in history]
        while past and past[0]["role"] != "user":
            past.pop(0)  # the chat must start with the person
        merged = []
        for message in past:  # roles must alternate
            if merged and merged[-1]["role"] == message["role"]:
                merged[-1]["content"] += "\n" + message["content"]
            else:
                merged.append(message)
        if merged and merged[-1]["role"] == "user":
            merged.pop()
        text = _call([{"role": "system", "content": system}, *merged, {"role": "user", "content": question.strip()[:1500]}],
                     max_tokens=900, temperature=0.3, timeout=float(os.getenv("SARVAM_ANSWER_TIMEOUT", "15")))
    except (HTTPError, URLError, OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    text = re.sub(r"[*#_`]+", "", text or "").strip()
    return text[:2500] or None
