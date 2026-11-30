"""Conservative multilingual understanding and parent-scoped episodic recall."""
import json
import os
import re
import unicodedata
from datetime import datetime

from . import db

try:
    from cognicore import CognitiveMemory, MemoryEntry, MemoryScope
except (ImportError, OSError):
    CognitiveMemory = None
    MemoryEntry = None


def cognicore_enabled():
    return CognitiveMemory is not None and MemoryEntry is not None and os.getenv("DAWAI_DISABLE_COGNICORE") != "1"

LANG = {
    "mr": {
        "dose": "नमस्कार {name}! तुम्ही {medicine}, {dose}, {time} ची मात्रा घेतली का?",
        "general": "नमस्कार {name}! आज तुम्हाला कसं वाटतंय?",
        "recall": "मागच्या वेळी तुम्ही {symptom} सांगितलं होतं.",
        "missed": "मागच्या वेळी {medicine} घेतली नव्हती, असं तुम्ही सांगितलं.",
        "clarify": "कृपया पुन्हा सांगा. औषध घेतलं का? खाली हो किंवा नाही निवडू शकता.",
        "again": "मी परत विचारते. ",
        "taken": "ठीक आहे. {medicine} घेतल्याची नोंद झाली.",
        "recorded": "ठीक आहे. तुमचं उत्तर नोंदवलं आहे.",
        "unknown": "तुमचं उत्तर स्पष्ट नव्हतं. मात्रा घेतल्याची नोंद झालेली नाही.",
        "silent": "उत्तर मिळालं नाही. काळजीवाहकासाठी सूचना तयार केली आहे.",
        "follow": "{symptom} कधीपासून जाणवत आहे?",
        "end": "धन्यवाद. स्वतःची काळजी घ्या.",
        "low": "औषधांचा साठा कमी आहे. काळजीवाहकासाठी सूचना तयार केली आहे.",
        "urgent": "काळजीवाहकासाठी तातडीची सूचना तयार केली आहे. तातडीची मदत हवी असल्यास भारतात ११२ वर फोन करा.",
    },
    "hi": {
        "dose": "नमस्ते {name}! क्या आपने {medicine}, {dose}, {time} वाली खुराक ली?",
        "general": "नमस्ते {name}! आज आप कैसा महसूस कर रहे हैं?",
        "recall": "पिछली बार आपने {symptom} के बारे में बताया था।",
        "missed": "पिछली बार आपने बताया था कि {medicine} नहीं ली थी।",
        "clarify": "कृपया फिर से बताइए। क्या दवा ली? नीचे हाँ या नहीं भी चुन सकते हैं।",
        "again": "मैं फिर से पूछती हूँ। ",
        "taken": "ठीक है। {medicine} लेने की पुष्टि दर्ज हो गई।",
        "recorded": "ठीक है। आपका जवाब दर्ज हो गया।",
        "unknown": "जवाब स्पष्ट नहीं था। खुराक लेने की पुष्टि दर्ज नहीं हुई।",
        "silent": "जवाब नहीं मिला। देखभालकर्ता के लिए सूचना बनाई गई है।",
        "follow": "{symptom} कब से महसूस हो रहा है?",
        "end": "धन्यवाद। अपना ख़याल रखिए।",
        "low": "दवा कम बची है। देखभालकर्ता के लिए सूचना बनाई गई है।",
        "urgent": "देखभालकर्ता के लिए तुरंत अलर्ट बनाया गया है। आपातकालीन सहायता के लिए भारत में ११२ पर फ़ोन करें।",
    },
    "hinglish": {
        "dose": "Namaste {name}! Kya aapne {medicine}, {dose}, {time} wali dose li?",
        "general": "Namaste {name}! Aaj aap kaisa feel kar rahe hain?",
        "recall": "Pichli baar aapne {symptom} bataya tha.",
        "missed": "Pichli baar aapne bataya tha ki {medicine} nahi li thi.",
        "clarify": "Phir se batayein. Dawa li? Neeche Haan ya Nahi bhi chun sakte hain.",
        "again": "Main phir se poochti hoon. ",
        "taken": "Theek hai. {medicine} lene ki pushti darj ho gayi.",
        "recorded": "Theek hai. Aapka jawab darj ho gaya.",
        "unknown": "Jawab clear nahi tha. Dose lene ki pushti darj nahi hui.",
        "silent": "Jawab nahi mila. Caregiver ke liye alert bana diya hai.",
        "follow": "{symptom} kab se ho raha hai?",
        "end": "Dhanyavaad. Apna khayal rakhiye.",
        "low": "Dawa kam bachi hai. Caregiver ke liye alert bana diya hai.",
        "urgent": "Caregiver ke liye urgent alert bana diya hai. Emergency madad ke liye India mein 112 par phone karein.",
    },
    "en": {
        "dose": "Hello {name}! Did you take your {time} dose of {medicine}, {dose}?",
        "general": "Hello {name}! How are you feeling today?",
        "recall": "At a previous check-in, you mentioned {symptom}.",
        "missed": "At a previous check-in, you said you hadn't taken {medicine}.",
        "clarify": "Could you say that again? Did you take the medicine? You can also choose Yes or No.",
        "again": "Let me ask again. ",
        "taken": "Your {medicine} dose is recorded as taken.",
        "recorded": "Your answer has been recorded.",
        "unknown": "The answer was unclear. The dose hasn't been marked as taken.",
        "silent": "There was no response. An alert is available for your caregiver.",
        "follow": "When did you start feeling {symptom}?",
        "end": "Thank you. Take care.",
        "low": "Your medicine is running low. An alert is available for your caregiver.",
        "urgent": "An urgent alert is available for your caregiver. If you need emergency help, call 112 in India now.",
    },
}

SYMPTOMS = {
    "dizziness": (False, r"dizz(?:y|iness)|chakkar|गरगर|चक्कर", "चक्कर", "चक्कर", "chakkar"),
    "nausea": (False, r"nausea|nauseous|ulti|मळमळ|मितली|उलटी", "मळमळ", "मितली", "ulti jaisa"),
    "headache": (False, r"headache|head (?:is )?(?:hurting|paining|aching)|(?:sar|sir) (?:me |mein |main )?dard|(?:सिर|सर) (?:में )?दर्द|डोकेदुखी|डोकं दुख[ऀ-ॿ]*|डोके दुख[ऀ-ॿ]*", "डोकेदुखी", "सिर दर्द", "sar dard"),
    "fever": (False, r"fever|bukhar|बुखार|ताप", "ताप", "बुखार", "bukhar"),
    "chest pain": (True, r"chest (?:pain|pressure)|(?:seene|sine|chh?ati) (?:me|mein)(?: \w+){0,3} dard|सीने में दर्द|छाती में दर्द|छातीत दुख[\w\u0900-\u097f]*|छातीत वेदना", "छातीत दुखणे", "सीने में दर्द", "seene mein dard"),
    "breathlessness": (True, r"(?:can t|cannot|couldn t) breathe|breathless(?:ness)?|short(?:ness)? of breath|saans nahi (?:aa|le)\w*|saans (?:lene mein )?(?:ki )?(?:taklif|dikkat)|सांस लेने में (?:तकलीफ|दिक्कत)|साँस नहीं|सांस नहीं|श्वास घेण्यास त्रास|दम लाग\w*", "श्वास घेण्यास त्रास", "सांस लेने में तकलीफ", "saans ki taklif"),
    "fainting": (True, r"faint(?:ed|ing)?|passed out|behosh|बेहोश|बेशुद्ध|भोवळ", "बेशुद्ध पडणे", "बेहोशी", "behoshi"),
    "fall": (True, r"fell(?: down)?|gir (?:gaya|gayi)|गिर (?:गया|गई|पड़\w*)|पडलो|पडले|पडली", "पडणे", "गिरना", "girna"),
}
PROBLEMS = {
    "forgot dose": r"forgot (?:my |the )?(?:dose|medicine|tablet|pill|to take)|bhool gay[ai]|भूल गई|भूल गया|विसरलो|विसरले",
    "ran out of medicine": r"ran out (?:of (?:medicine|pills|tablets))?|no (?:pills|tablets) left|dawa khatam|दवा खत्म|गोळ्या संपल्या|औषध संपलं",
    "trouble swallowing": r"difficulty swallowing|trouble swallowing|nigalne mein (?:dikkat|taklif)|निगलने में (?:दिक्कत|तकलीफ)|गिळताना त्रास",
}

LATER = r"\b(?:later|will take|thodi der|baad me|l[ou][no]g[ai]|nantar|ghein)\b|बाद में|थोड़ी देर|नंतर|घेईन"
NEGATIVE = r"no|not yet|did not take|didn t take|not taken|nahi|nahin|naahi|नहीं|नाही|नहि"
UNSURE = r"\b(?:maybe|unsure|not sure|don t (?:know|remember)|doubt|shayad|pata nahi|yaad nahi|aadvat nahi)\b|शायद|पता नहीं|याद नहीं|आठवत नाही|माहित नाही|बहुतेक"
YES = r"(?:yes|yep|haan|han|ha|ji haan|ho|हाँ|हां|हो|होय)"
TAKEN = r"(?:i took(?: it| (?:my |the )?(?:dose|medicine|tablet|pill))?|i have taken(?: it| (?:my |the )?(?:dose|medicine|tablet|pill))?|taken|took it|(?:dawa |davai |goli |tablet )?(?:le li(?: hai)?|li hai|li|ghetli|ghetla|ghetle)|(?:गोळी |औषध |दवा |गोली |टैबलेट )?(?:ले ली(?: है)?|ली है|ली|घेतली|घेतलं|घेतले))"
NOT_TAKEN = (
    r"(?:no|no i (?:didn t|did not|haven t|have not)(?: take| taken)?(?: it)?|"
    r"i (?:didn t|did not|haven t|have not) (?:take|taken)(?: it| (?:my |the )?(?:dose|medicine|tablet|pill))?|"
    r"not yet|not taken|(?:abhi )?(?:nahi|nahin|naahi)(?: (?:abhi )?(?:nahi|nahin|naahi))?(?: (?:li|le li|ghetli))?|"
    r"(?:goli |tablet )?(?:li|ghetli) (?:nahi|nahin|naahi)|"
    r"(?:नहीं |नाही )?(?:अभी )?(?:नहीं|नाही)(?: (?:ली|ली है|घेतली))?|"
    r"(?:गोळी |औषध |दवा |गोली )?(?:घेतली|घेतलं|ली|ले ली) (?:नहीं|नाही))"
)


def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    # Retain Devanagari combining marks as well as Latin letters.
    return " ".join(re.sub(r"[^\w\u0900-\u097f]+", " ", text).split())


def contains(text, pattern):
    return bool(re.search(r"(?<![\w\u0900-\u097f])(?:" + pattern + r")(?![\w\u0900-\u097f])", text))


def medicine_pattern(name):
    generic = r"tablet|pill|goli|गोळी|गोली|टैबलेट"
    endings = r"(?:\s+(?:ki|chi|cha|ची|की))?"
    match = re.fullmatch(r"(.+) (?:tablet|pill|goli|गोळी|गोली|टैबलेट)", name)
    if match:
        return re.escape(match[1]) + endings + r"\s+(?:" + generic + r")"
    return re.escape(name) + endings


def analyze(text, confidence, medicine, other_names):
    full = normalized(text)
    symptoms = []
    for key, (_, pattern, *_) in SYMPTOMS.items():
        boundary = r"[\w\u0900-\u097f]"
        for match in re.finditer(r"(?<!" + boundary + r")(?:" + pattern + r")(?!" + boundary + r")", full):
            before, after = full[:match.start()], full[match.end():]
            if re.search(r"(?:no|without|not feeling|never had|no longer|not having)\s*$", before):
                continue
            if re.match(r"\s*(?:(?:feel )?nahi|nahin|नहीं|नाही)(?![\w\u0900-\u097f])", after):
                continue
            symptoms.append(key)
            break
    if confidence is not None and confidence < .65:
        return "UNSURE", symptoms
    if any(contains(full, medicine_pattern(name)) for name in other_names if name):
        return "UNSURE", symptoms
    if re.search(UNSURE, full) or contains(full, "mistake|accidentally|galti|गलती|चुकून"):
        return "UNSURE", symptoms
    parts = re.split(r"(?<![\w\u0900-\u097f])(?:but|lekin|par|pan|लेकिन|पर|पण)(?![\w\u0900-\u097f])", full, maxsplit=1)
    clause, tail = parts[0].strip(), parts[1].strip() if len(parts) == 2 else ""
    if symptoms and not tail and "," in text:
        first, second = text.split(",", 1)
        if any(contains(normalized(second), SYMPTOMS[symptom][1]) for symptom in symptoms):
            clause, tail = normalized(first), normalized(second)
    name = normalized(medicine)
    if name:
        # Keep the identity check tied to the scheduled medicine and explicit generic aliases.
        clause = re.sub(r"(?<![\w\u0900-\u097f])(?:(?:my|the)\s+)?" + medicine_pattern(name) +
                        r"(?![\w\u0900-\u097f])", " ", clause).strip()
        clause = " ".join(clause.split())
    if re.search(LATER, clause):
        return "WILL_TAKE_LATER", symptoms
    if re.fullmatch(NOT_TAKEN, clause):
        return "NOT_TAKEN", symptoms
    if re.fullmatch(YES + "|" + TAKEN, clause) or re.fullmatch(YES + r" " + TAKEN, clause):
        if not contains(tail, NEGATIVE) and not re.search(UNSURE, tail) and (not tail or symptoms):
            return "TAKEN", symptoms
    return "UNSURE", symptoms


def symptom_name(symptom, language):
    entry = SYMPTOMS.get(symptom)
    if not entry or language == "en":
        return symptom
    return entry[{"mr": 2, "hi": 3, "hinglish": 4}[language]]


def record(conn, parent_id, checkin_id, dose_id, kind, transcript, status, symptoms, certainty, reply, demo=0, created=None):
    text = normalized(transcript)
    problems = [name for name, pattern in PROBLEMS.items() if contains(text, pattern)]
    created = created or db.stamp()
    cognitive_metadata = None
    if cognicore_enabled():
        entry = MemoryEntry(
            text=transcript or reply, category="parent-checkin", scope=MemoryScope.USER,
            scope_id=parent_id, session_id=checkin_id or "historical", memory_type="episodic",
            entry_id=db.identifier(), timestamp=datetime.fromisoformat(created).timestamp(),
        )
        cognitive_metadata = json.dumps({
            "entry_id": entry.entry_id, "category": entry.category, "scope": entry.scope.value,
            "scope_id": entry.scope_id, "session_id": entry.session_id, "memory_type": entry.memory_type,
            "timestamp": entry.timestamp,
        })
    conn.execute(
        """INSERT INTO episodes(parent_id,checkin_id,dose_id,created_at,kind,transcript,status,symptoms,certainty,reply,demo,problems,cognitive_metadata)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (parent_id, checkin_id, dose_id, created, kind, transcript, status,
         json.dumps(symptoms), certainty, reply, demo, json.dumps(problems), cognitive_metadata),
    )


def recall(conn, parent_id, dose, excluded_checkin=None):
    # Only this parent's durable episodes can enter the CogniCore instance.
    candidates = [dict(row) for row in conn.execute(
        """SELECT e.id,e.checkin_id,e.dose_id,e.created_at,e.kind,e.transcript,e.status,e.symptoms,e.certainty,e.demo,
                  e.cognitive_metadata,d.name
           FROM episodes e LEFT JOIN doses d ON d.id=e.dose_id
           WHERE e.parent_id=? AND (e.checkin_id IS NULL OR e.checkin_id<>?)
           AND e.kind IN ('answer','followup') ORDER BY e.created_at DESC,e.id DESC LIMIT 80""",
        (parent_id, excluded_checkin or ""),
    )]
    groups = {}
    for row in candidates:
        row["symptoms"] = json.loads(row["symptoms"])
        key = row["checkin_id"] or row["dose_id"] or row["id"]
        previous = groups.get(key)
        if previous is None:
            groups[key] = row
        elif row["kind"] == "answer" and previous["kind"] == "followup":
            groups[key] = {**row, "symptoms": list(dict.fromkeys(row["symptoms"] + previous["symptoms"])),
                           "transcript": row["transcript"] + " " + previous["transcript"]}
    rows = [row for row in groups.values() if row["symptoms"] or not dose or row["name"] == dose["name"]]
    if not cognicore_enabled():
        return "postgres-fallback" if db.postgres_url() else "sqlite-fallback", rows[:3]
    memory = CognitiveMemory()
    category = "parent-checkin"
    for row in reversed(rows):
        fields = json.loads(row["cognitive_metadata"]) if row["cognitive_metadata"] else {}
        if fields and fields["scope_id"] != parent_id:
            continue
        fields.update(scope=MemoryScope.USER, scope_id=parent_id, category=category, memory_type="episodic")
        entry = MemoryEntry(
            text=row["transcript"], correct=row["certainty"] == "confirmed",
            action=row["status"] or row["kind"], **fields,
        )
        memory.perceive(entry.text, entry.category, entry.correct, action=entry.action, episode=row)
    result = memory.recall(query=dose["name"] if dose else "", category=category)
    return "cognicore", [entry["episode"] for entry in reversed(result["episodic"])]


def opening(parent, dose, remembered):
    language = parent["language"]
    messages = LANG[language]
    question = messages["general"].format(name=parent["name"])
    if dose:
        question = messages["dose"].format(name=parent["name"], medicine=dose["name"],
                                           dose=dose["dose"], time=dose["time"])
    for event in remembered:
        if event["symptoms"] and event["certainty"] != "uncertain":
            return messages["recall"].format(symptom=symptom_name(event["symptoms"][0], language)) + " " + question
        if event["status"] == "NOT_TAKEN" and event["certainty"] == "confirmed" and event["name"]:
            return messages["missed"].format(medicine=event["name"]) + " " + question
    return question
