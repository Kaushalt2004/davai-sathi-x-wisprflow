"""Voice medicine intake: turn a dictated sentence into a medicine draft.

Wispr Flow (or the device recogniser) produces the transcript. This module runs on
our own server, so medicine details never leave it for parsing. It understands
English, Hindi, Hinglish and Marathi phrasing, asks for whatever is missing, and
reads the result back for a spoken "yes" before anything is saved.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .conversation import YES, NEGATIVE

W = r"[\wऀ-ॿ]"  # a word character, Devanagari included
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
NUMBERS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "half": 0.5,
    # Hindi / Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "saat": 7,
    "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "pandrah": 15, "bees": 20, "tees": 30, "chalis": 40,
    "pachas": 50, "saath": 60, "sau": 100, "aadhi": 0.5,
    # Marathi (Latin)
    "don": 2, "paach": 5, "saha": 6, "daha": 10, "akra": 11, "bara": 12, "pandhra": 15, "vees": 20, "tis": 30,
    "pannas": 50, "satth": 60, "shambhar": 100, "ardhi": 0.5,
    # Devanagari
    "एक": 1, "दो": 2, "दोन": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "पाच": 5, "छह": 6, "सहा": 6, "सात": 7,
    "आठ": 8, "नौ": 9, "नऊ": 9, "दस": 10, "दहा": 10, "ग्यारह": 11, "अकरा": 11, "बारह": 12, "बारा": 12, "पंद्रह": 15,
    "पंधरा": 15, "बीस": 20, "वीस": 20, "तीस": 30, "चालीस": 40, "चाळीस": 40, "पचास": 50, "पन्नास": 50, "साठ": 60,
    "सौ": 100, "शंभर": 100, "आधी": 0.5, "अर्धी": 0.5,
}
PERIODS = {
    "morning": r"morning|subah|subhe|sakali|sakal|savere|सुबह|सकाळी|सकाळ|सवेरे|breakfast|nashta|नाश्ता|नाश्त्या",
    "afternoon": r"afternoon|noon|dopahar|dopaher|dupari|lunch|दोपहर|दुपारी|जेवणानंतर",
    "night": r"night|evening|raat|rat|ratri|shaam|sham|sandhyakali|dinner|bedtime|रात|रात्री|शाम|संध्याकाळी|सोने से पहले|झोपताना",
}
DEFAULT_TIME = {"morning": "08:00", "afternoon": "14:00", "night": "21:00"}
UNIT = r"mg|mcg|µg|ml|g|gm|iu|units?|मिग्रा|मि\.?ग्रा\.?|एमजी|मिलीग्राम|मिलिग्रॅम"
PILL = r"tablets?|tabs?|pills?|capsules?|caps?|goli|goliyan|goliya|golya|goli|गोली|गोलियां|गोलियाँ|गोळी|गोळ्या|टैबलेट|टॅबलेट|कैप्सूल"
STOCK = (r"left|remaining|stock|in hand|bachi|baki|baaki|ahet|aahet|shillak|"
         r"बची|बाकी|आहेत|शिल्लक|पत्ता|strip|box|dabba|डब्बा")
UNSURE = r"don t know|not sure|pata nahi|maahit nahi|mahit nahi|माहित नाही|पता नहीं|as prescribed|jaisa doctor"
FREQ = {
    1: r"once(?: a day| daily)?|din me ek baar|din mein ek baar|divsatun ek da|दिन में एक बार|दिवसातून एकदा|एकदा",
    2: r"twice(?: a day| daily)?|two times|din me do baar|din mein do baar|divsatun don da|दिन में दो बार|दिवसातून दोनदा|दोनदा|दो बार",
    3: r"thrice|three times|din me teen baar|din mein teen baar|divsatun teen da|दिन में तीन बार|दिवसातून तीनदा|तीनदा|तीन बार",
}
STOP = set("""
i me my we our you take taking takes took have has had is am are was were the a an and or of for to at in on with by
daily day days every each one per times time also then my medicine medicines tablet tablets pill pills dose doses please
mi mee me mala maza mazi majhi roj rozz roz darroj ghete gheto ghetat ghetli ghya ani aani va la chi cha che chya ahe aahe
ahet aahet asto aste vajta vajata baje bajje vaje main mai mein mera meri hum leta leti lete lena li le hoon hu hun hai hain
aur ke ki ka ko se baar bar dawa dawai davai aushadh goli golya goliyan doctor ne diya diye sir please okay ok
food with before after empty stomach khali pet khane khana jevan jevna jevnanantar it dont don t not usually
mujhe muje mujhko meri mere leni lena lene chahiye naam name called its that this yeh ye wo voh haan
tell about your example like bhi sirf only just want add new save once twice thrice
""".split()) | set("मी मला माझी माझे रोज दररोज घेते घेतो घेतात आणि व ला ची चा चे आहे आहेत वाजता बजे मैं मेरी मेरा लेता लेती हूँ हूं है हैं और के की का को से बार दवा दवाई औषध गोळी गोली".split())


# Common medicines in Indian households: brand names people actually say, plus generics.
# Matching against this list fixes names the heuristic would miss ("Mujhe Dolo leni hai") and
# small speech-to-text slips ("Dollo", "Crosin", "डोलो").
MEDICINES = """
Dolo|Crocin|Calpol|Paracetamol|Combiflam|Disprin|Saridon|Meftal|Brufen|Ibuprofen|Zerodol|Aceclofenac|Ultracet|Nimesulide
Pan|Pan D|Pantocid|Pantoprazole|Omez|Omeprazole|Rabeprazole|Razo|Rantac|Ranitidine|Nexpro|Esomeprazole|Digene|Gelusil|Eno
Ecosprin|Aspirin|Clopilet|Clopidogrel|Deplatt|Atorva|Atorvastatin|Rosuvas|Rosuvastatin|Storvas|Lipvas
Telma|Telmisartan|Telma H|Amlong|Amlodipine|Stamlo|Losar|Losartan|Repace|Aten|Atenolol|Metoprolol|Metolar|Concor|Nebicard
Cardace|Ramipril|Lasix|Furosemide|Dytor|Torsemide|Aldactone|Sorbitrate|Nitroglycerin
Glycomet|Metformin|Glucophage|Gemer|Glimepiride|Amaryl|Glimisave|Januvia|Sitagliptin|Istamet|Galvus|Vildagliptin|Jalra|Volibo
Voglibose|Glipizide|Gliclazide|Diamicron|Insulin|Lantus|Huminsulin|Mixtard|Jardiance|Forxiga|Dapagliflozin
Thyronorm|Eltroxin|Thyrox|Levothyroxine|Shelcal|Calcium|Calcirol|Vitamin D|Uprise D3|Becosules|Neurobion|Limcee|Zincovit
Folic Acid|Livogen|Orofer|Autrin|Methylcobalamin|Supradyn|Revital
Azithral|Azithromycin|Augmentin|Amoxicillin|Mox|Ciplox|Ciprofloxacin|Norflox|Taxim|Cefixime|Doxycycline|Metrogyl|Metronidazole
Montair|Montek LC|Montelukast|Allegra|Fexofenadine|Cetzine|Cetirizine|Levocet|Levocetirizine|Avil|Atarax|Sinarest|Benadryl
Ascoril|Grilinctus|Asthalin|Salbutamol|Deriphyllin|Budecort|Foracort|Seroflo
Emeset|Ondansetron|Domstal|Domperidone|Cyclopam|Buscopan|Dulcolax|Cremaffin|Isabgol|Loperamide|Eldoper
Liv 52|Udiliv|Ursodiol|Allopurinol|Zyloric|Febuxostat|Colchicine|Prednisolone|Wysolone|Deflazacort|Hydroxychloroquine|HCQS
Donepezil|Levodopa|Syndopa|Pacitane|Clonazepam|Rivotril|Alprazolam|Restyl|Zolpidem|Sertraline|Escitalopram|Nexito|Amitriptyline
Pregabalin|Pregalin|Gabapentin|Duloxetine|Tamsulosin|Urimax|Finasteride|Warfarin|Acitrom|Rivaroxaban|Xarelto|Apixaban|Eliquis
""".replace("\n", "|").split("|")
MEDICINES = [m.strip() for m in MEDICINES if m.strip()]
DEVANAGARI_MEDICINES = {
    "डोलो": "Dolo", "क्रोसिन": "Crocin", "कैलपोल": "Calpol", "पैरासिटामोल": "Paracetamol", "पॅरासिटामॉल": "Paracetamol",
    "कॉम्बिफ्लेम": "Combiflam", "पैन": "Pan", "पॅन": "Pan", "मेटफॉर्मिन": "Metformin", "मेटफॉर्मीन": "Metformin",
    "ग्लाइकोमेट": "Glycomet", "थायरोनॉर्म": "Thyronorm", "थायरोनोर्म": "Thyronorm", "इकोस्प्रिन": "Ecosprin",
    "टेल्मा": "Telma", "अम्लोडिपिन": "Amlodipine", "अमलोंग": "Amlong", "शेलकल": "Shelcal", "एटोरवा": "Atorva",
    "एस्पिरिन": "Aspirin", "इन्सुलिन": "Insulin", "डिस्प्रिन": "Disprin", "सेरिडॉन": "Saridon", "डाइजीन": "Digene",
}
LEXICON = {m.casefold(): m for m in MEDICINES}


def lookup_medicine(text):
    """Find a known medicine in normalised text; returns its canonical name or None."""
    words = text.split()
    for word in words:
        if word in DEVANAGARI_MEDICINES:
            return DEVANAGARI_MEDICINES[word]
    best = (0.0, None)
    for size in (2, 1):
        for i in range(len(words) - size + 1):
            phrase = " ".join(words[i:i + size])
            if phrase in STOP or (size == 1 and re.search(r"\d", phrase)):
                continue
            if phrase in LEXICON:
                return LEXICON[phrase]
            if len(phrase) < 4 or not phrase.isascii():
                continue
            for key, name in LEXICON.items():
                if len(key) < 4 or abs(len(key) - len(phrase)) > 2:
                    continue
                score = SequenceMatcher(None, phrase, key).ratio()
                if score > best[0]:
                    best = (score, name)
    return best[1] if best[0] >= 0.8 else None


def fold(text):
    """Collapse Devanagari spelling variants (ँ/ं, nukta, danda) so echoes match across transcribers."""
    text = unicodedata.normalize("NFKC", text).replace("ँ", "ं").replace("़", "")
    return text.replace("।", ".").replace("॥", ".")


def strip_echo(text, prompts=()):
    """Remove our own spoken prompts when the microphone picked them up along with the answer."""
    text = fold(text)
    sentences = set()
    for words in TEXT.values():
        for key in ("intro", "name", "dose", "slots", "remaining", "again", "unclear"):
            sentences.update(s for s in re.split(r"(?<=[.?!:])\s+", fold(words[key])) if len(s) > 6)
    for prompt in prompts:
        if prompt:
            sentences.update(s for s in re.split(r"(?<=[.?!])\s+", fold(prompt)) if len(s) > 6)
    for sentence in sorted(sentences, key=len, reverse=True):
        parts = re.findall(r"[\wऀ-ॿ]+", sentence)
        if len(parts) < 2:
            continue
        pattern = r"[\W_]*".join(re.escape(p) for p in parts) + r"[\W_]*"
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    return " ".join(text.split())


def normal(text):
    text = unicodedata.normalize("NFKC", text).translate(DIGITS).casefold().replace("।", " ").replace("॥", " ")
    text = re.sub(r"(\d)\s*[:.]\s*(\d\d)", r"\1:\2", text)
    return " ".join(re.sub(r"[^\wऀ-ॿ:.]+", " ", text).replace(". ", " ").split())


def has(text, pattern):
    return bool(re.search(rf"(?<!{W})(?:{pattern})(?!{W})", text))


def number(token):
    token = token.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return float(token)
    return NUMBERS.get(token)


AMBIGUOUS = {"do", "don", "che", "das", "tis", "saath", "char", "teen", "sau", "bar", "bara"}
COUNTED = re.compile(rf"(?:{PILL}|{UNIT}|baje|bajje|vajta|vajata|वाजता|बजे|baar|bar|vela|vela|da|times|o)$")


def tokens_with_numbers(text):
    """Replace spoken number words with digits so one set of patterns covers every language.
    Words that are also ordinary words ("do", "don't", "saath") only count when a unit follows.
    Strengths said the Indian way are joined: "six fifty" -> 650, "five hundred" -> 500."""
    hundreds = r"one|two|three|four|five|six|seven|eight|nine"
    tens = r"ten|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
    text = re.sub(rf"(?<!\w)({hundreds})\s+hundred(?:\s+(?:and\s+)?({tens}))?(?!\w)",
                  lambda m: str(NUMBERS[m[1]] * 100 + NUMBERS.get(m[2] or "", 0)), text)
    text = re.sub(rf"(?<!\w)({hundreds})\s+({tens})(?!\w)(?!\s+(?:{PILL}|{STOCK}|baje|o clock|am|pm|times))",
                  lambda m: str(NUMBERS[m[1]] * 100 + NUMBERS[m[2]]), text)
    words = text.split()
    out = []
    for i, word in enumerate(words):
        value = NUMBERS.get(word)
        following = words[i + 1] if i + 1 < len(words) else ""
        if value and value >= 1 and (word not in AMBIGUOUS or COUNTED.match(following)):
            out.append(str(int(value)))
        else:
            out.append(word)
    return " ".join(out)


def clock(hour, minute, period, marker):
    if marker in ("pm", "p.m"):
        period = "night" if hour >= 5 and hour != 12 else "afternoon"
        hour = hour % 12 + 12
    elif marker in ("am", "a.m"):
        hour = 0 if hour == 12 else hour
    elif period == "night" and hour < 12:
        hour += 12 if hour >= 4 else 0
    elif period == "afternoon" and hour < 12:
        hour += 12 if hour <= 6 else 0
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    if period is None:
        period = "morning" if hour < 12 else "afternoon" if hour < 17 else "night"
    return f"{hour:02d}:{minute:02d}", period


def find_times(text, raw=""):
    """Return [(HH:MM, period)] sorted by clock time."""
    found = []
    period_at = []
    for name, pattern in PERIODS.items():
        for match in re.finditer(rf"(?<!{W})(?:{pattern})(?!{W})", text):
            period_at.append((match.start(), match.end(), name))
    period_at.sort()
    time_re = (rf"(?<!{W})(\d{{1,2}})(?::(\d\d))?\s*(am|pm|a\.m|p\.m|baje|bajje|vajta|vajata|वाजता|बजे|o clock|la|ला)?(?!{W})")
    for match in re.finditer(time_re, text):
        hour, minute, marker = int(match[1]), int(match[2] or 0), (match[3] or "")
        after = text[match.end():match.end() + 14]
        # skip strengths, pill counts and stock numbers
        if re.match(rf"\s*(?:{UNIT}|{PILL}|%)(?!{W})", after) or hour > 23:
            continue
        if not marker and not match[2]:
            near = [p for p in period_at if abs(p[0] - match.end()) < 16 or abs(match.start() - p[1]) < 16]
            if not near:
                continue
        nearest = min(period_at, key=lambda p: min(abs(p[0] - match.end()), abs(match.start() - p[1])), default=None)
        period = nearest[2] if nearest and min(abs(nearest[0] - match.end()), abs(match.start() - nearest[1])) < 16 else None
        slot = clock(hour, minute, period, marker.replace(".", "") if marker in ("a.m", "p.m") else marker)
        if slot and slot not in found:
            found.append(slot)
    used = {p for _, p in found}
    for _, _, name in period_at:
        if name not in used:
            found.append((DEFAULT_TIME[name], name))
            used.add(name)
    if not found:
        for count, pattern in FREQ.items():
            if (has(raw, pattern) or has(text, pattern)) and count > 1:
                plan = ["morning", "night"] if count == 2 else ["morning", "afternoon", "night"]
                found = [(DEFAULT_TIME[p], p) for p in plan]
                break
    found.sort()
    return found


def find_strength(text):
    match = re.search(rf"(?<!{W})(\d+(?:\.\d+)?)\s*({UNIT})(?!{W})", text)
    if not match:
        # "Metformin 500" — a 2-4 digit number right after a word is almost always the strength in mg
        bare = re.search(rf"(?<!{W})([a-zऀ-ॿ]{{3,}})\s+(\d{{2,4}})(?!{W}|\s*(?:{PILL}|:|baje|vajta|वाजता|बजे|am|pm|la|ला))", text)
        if bare and bare[1] not in STOP and not has(bare[1], "|".join(PERIODS.values()) + "|" + STOCK) and int(bare[2]) >= 5:
            return f"{bare[2]}mg", bare.span(2)
    if match:
        unit = match[2]
        unit = "mg" if re.fullmatch(r"मिग्रा|मि\.?ग्रा\.?|एमजी|मिलीग्राम|मिलिग्रॅम", unit) else unit
        value = match[1][:-2] if match[1].endswith(".0") else match[1]
        return f"{value} {unit}".replace(" mg", "mg").replace(" mcg", "mcg"), match.span()
    return None, None


def find_pills(text):
    """Pills per dose and pills in stock from '<n> tablets' phrases."""
    per_dose, stock = None, None
    for match in re.finditer(rf"(?<!{W})(\d+(?:\.\d+)?|half|aadhi|ardhi|आधी|अर्धी)\s*({PILL})(?!{W})", text):
        value = number(match[1])
        if value is None:
            continue
        after = re.split(r"\d", text[match.end():match.end() + 24])[0]
        before = re.split(r"\d", text[max(0, match.start() - 24):match.start()])[-1]
        if has(after, STOCK) or has(before, r"have|stock|bachi|baki|shillak|शिल्लक|बची|बाकी") or value >= 10:
            stock = int(value)
        elif per_dose is None:
            per_dose = max(1, int(round(value)))
    if stock is None:
        match = re.search(rf"(?<!{W})(\d+)\s*(?:{STOCK})(?!{W})", text)
        if match and int(match[1]) >= 5:
            stock = int(match[1])
    return per_dose, stock


def find_name(original, text, strength_span):
    """A known medicine first; otherwise the words just before the strength or 'tablet'."""
    known = lookup_medicine(text)
    if known:
        return known
    if strength_span:
        head = text[:strength_span[0]].split()
        picked = []
        for word in reversed(head):
            if word in STOP or re.fullmatch(r"\d+(?::\d\d)?", word) or has(word, "|".join(PERIODS.values())):
                if picked:
                    break
                continue
            picked.insert(0, word)
            if len(picked) == 3:
                break
        if picked:
            return pretty(original, " ".join(picked))
    match = re.search(rf"((?:{W}+\s+){{0,2}}{W}+)\s+(?:chi|ki|ka|ची|की)?\s*(?:{PILL})(?!{W})", text)
    if match:
        words = [w for w in match[1].split() if w not in STOP and not w.isdigit()]
        if words:
            return pretty(original, " ".join(words[-2:]) + " tablet")
    words = [w for w in text.split() if w not in STOP and not re.search(r"\d", w)
             and not has(w, "|".join(PERIODS.values()) + "|" + PILL + "|" + STOCK + "|" + UNIT)]
    if words:
        return pretty(original, max(words, key=len))
    return None


def pretty(original, guess):
    """Recover the speaker's capitalisation (Wispr Flow usually capitalises drug names)."""
    for word in re.findall(r"[\wऀ-ॿ-]+", original):
        if word.casefold() == guess.casefold():
            return word
    return " ".join(w[:1].upper() + w[1:] if w.isascii() else w for w in guess.split())


def extract(text):
    original = text
    raw = normal(text)
    text = tokens_with_numbers(raw)
    strength, span = find_strength(text)
    per_dose, stock = find_pills(text)
    return {
        "name": find_name(original, text, span),
        "dose": strength,
        "slots": [{"time": t, "period": p} for t, p in find_times(text, raw)],
        "pills": per_dose,
        "remaining": stock,
    }


ORDER = ("name", "dose", "slots", "remaining")


def missing(draft):
    return [field for field in ORDER if not draft.get(field)]


def from_hints(hints):
    """Turn brain.understand() output into draft fields (already validated there)."""
    if not hints or hints.get("intent") != "medicine_details":
        return {}
    out = {}
    if hints.get("name"):
        out["name"] = lookup_medicine(normal(hints["name"])) or hints["name"].strip()
    if hints.get("strength"):
        out["dose"] = hints["strength"]
    if hints.get("times"):
        slots = []
        for value in hints["times"]:
            hour, minute = map(int, value.split(":"))
            slots.append({"time": value, "period": "morning" if hour < 12 else "afternoon" if hour < 17 else "night"})
        out["slots"] = slots
    if hints.get("pills"):
        out["pills"] = hints["pills"]
    if hints.get("stock") is not None:
        out["remaining"] = hints["stock"]
    return out


QUESTION = re.compile(
    r"\?|(?<![\w])(kya|kyaa|kaun|kaunsi|kaun si|kon|konsi|kab|kitn[aie]|kaise|kaisa|kahan|kyun|kyon|batao|bataiye|bataye|bataiyе|"
    r"puchna|poochna|what|which|when|how|why|should|can i|kay|kadhi|kiti|kashi|kuthe|sanga)(?![\w])|"
    r"क्या|कौन|कब|कितन|कैसे|कहाँ|कहां|क्यों|बताइए|बताइये|बताओ|बताएं|पूछना|पूछ|काय|कधी|किती|कशी|सांगा",
    re.I)
NAME_JUNK = {"मुझे", "मेरी", "मेरा", "मेरे", "मैं", "है", "हैं", "का", "की", "के", "नाम", "दवाई", "दवा", "naam", "name", "hai"}


TOOK = re.compile(r"(?<![\w])(le li|le liya|le chuka|le chuki|kha li|kha liya|li hai|li thi|took|have taken|had my|ghetli|ghetla|ghetle)(?![\w])|"
                  r"ले ली|ले लिया|ले चुक|खा ली|खा लिया|ली है|ली थी|घेतली|घेतला|घेतले", re.I)


TELL = re.compile(r"(?<![\w])(bata do|bata dijiye|bata sakte|bata sakti|bata dena|bol do|bolo|bol dijiye|keh do|inform|tell|message|call kar|phone kar|sanga|kalva)(?![\w])|"
                  r"बता दो|बता दीजिए|बता सकते|बता सकती|बता देना|बोल दो|बोलो|कह दो|फ़ोन कर|फोन कर|सांगा|कळवा", re.I)
FAMILY = re.compile(r"(?<![\w])(beta|beti|bete|bahu|son|daughter|caregiver|मुलगा|मुलगी)(?![\w])|बेटा|बेटी|बेटे|बहू", re.I)


def wants_caregiver(text, caregiver=""):
    """'Tell Kaushal / beta ko bolo ...' — a request to pass a message to the caregiver."""
    text = unicodedata.normalize("NFKC", text or "")
    if not TELL.search(text):
        return False
    names = {caregiver.casefold()} if caregiver else set()
    names |= {part.casefold() for part in caregiver.split() if len(part) > 2}
    folded = text.casefold()
    return bool(FAMILY.search(text)) or any(n and n in folded for n in names)


def says_taken(text):
    """'I took it' in any of our languages, and not a question or a denial."""
    text = unicodedata.normalize("NFKC", text or "")
    return bool(TOOK.search(text)) and not is_question(text) and not re.search(r"nahi|nahin|नहीं|नाही|not|didn", text, re.I)


def is_question(text):
    """A question to the assistant (in any of our languages), not an answer to its question."""
    return bool(QUESTION.search(unicodedata.normalize("NFKC", text or "")))


def merge(draft, text, asked=None, hints=None):
    """Fold a new utterance into the draft. A bare answer fills the field that was asked."""
    draft = {**{"name": None, "dose": None, "slots": [], "pills": None, "remaining": None, "threshold": 5}, **(draft or {})}
    found = extract(text)
    plain = tokens_with_numbers(normal(text))
    bare = re.fullmatch(r"(\d+(?:\.\d+)?)", plain)
    if asked == "name" and plain and not found["dose"] and not is_question(text):
        words = [w for w in plain.split() if w not in STOP and w not in NAME_JUNK]
        if 0 < len(words) <= 3:
            found["name"] = lookup_medicine(plain) or pretty(text, " ".join(words))
    if asked == "dose" and not found["dose"]:
        if bare:
            found["dose"] = bare[1] + "mg"
        elif has(plain, UNSURE):
            found["dose"] = "as prescribed"
        elif plain and re.search(r"\d", plain) and len(plain.split()) <= 4 and not is_question(text):
            found["dose"] = text.strip()[:40]
    if asked == "remaining" and found["remaining"] is None and bare:
        found["remaining"] = int(float(bare[1]))
    if asked == "slots" and not found["slots"] and bare and 1 <= float(bare[1]) <= 23:
        found["slots"] = [{"time": t, "period": p} for t, p in [clock(int(float(bare[1])), 0, None, "")]]
    known = lookup_medicine(normal(text))
    for field, value in from_hints(hints).items():
        if field == "name" and known:
            continue  # a name from our medicine list beats any guess
        found[field] = value
    if asked in ("dose", "remaining", "slots") and found["name"] and draft.get("name") and not known:
        found["name"] = None  # an answer to another question is not a rename
    for field in ("name", "dose", "pills", "remaining"):
        if found[field] is not None:
            draft[field] = found[field]
    if found["slots"]:
        draft["slots"] = found["slots"]
    return draft


def is_yes(text):
    plain = normal(text)
    if not plain:
        return False
    if has(plain, NEGATIVE) or has(plain, r"wrong|galat|chuk|चूक|गलत|change|badlo|बदल"):
        return False
    return has(plain, YES + r"|correct|right|sahi|barobar|बरोबर|सही|theek|thik|ठीक|save|ok|okay|yes please|ji")


def is_no(text):
    plain = normal(text)
    return has(plain, NEGATIVE + r"|wrong|galat|chuk|चूक|गलत|cancel|radd|रद्द")


def split_stock(total, count):
    """Give each timed record its share so refill alerts are not delayed by double counting."""
    if not count:
        return []
    base, extra = divmod(int(total or 0), count)
    return [base + (1 if i < extra else 0) for i in range(count)]


TEXT = {
    "en": {
        "intro": "Tell me about your medicine: its name, strength, when you take it and how many tablets are left.",
        "name": "What is the name of the medicine?",
        "dose": "What is the strength, in mg?",
        "slots": "What time do you take it?",
        "remaining": "How many tablets do you have left?",
        "confirm": "{name} {dose}, {pills} at {times}, {remaining} tablets in stock. Shall I save it?",
        "saved": "Saved. I will remind you at {times}.",
        "again": "Okay, let's start again. Tell me about the medicine.",
        "unclear": "Sorry, please say yes to save or no to change it.",
        "symptom": "I'm sorry you're not feeling well. I've let {caregiver} know. If it gets worse, please call your doctor.","emergency": "This could be serious. Please call 112 now, or ask someone nearby for help. I've alerted {caregiver}.","resume": "When you're ready: {question}",
        "pill1": "one tablet", "pilln": "{n} tablets", "and": " and ", "slot": "{h} {p}",
        "morning": "in the morning", "afternoon": "in the afternoon", "night": "at night",
    },
    "hinglish": {
        "intro": "Apni dawai ke baare mein boliye: naam, kitne mg, kab lete hain aur kitni goliyan bachi hain.",
        "name": "Dawai ka naam kya hai?",
        "dose": "Dawai kitne mg ki hai?",
        "slots": "Aap yeh kab lete hain?",
        "remaining": "Kitni goliyan bachi hain?",
        "confirm": "{name} {dose}, {times} {pills}, {remaining} goliyan bachi hain. Kya main save kar doon?",
        "saved": "Save ho gaya. Main aapko {times} yaad dilaungi.",
        "again": "Theek hai, phir se shuru karte hain. Dawai ke baare mein boliye.",
        "unclear": "Maaf kijiye, save karne ke liye haan boliye, badalne ke liye nahi.",
        "symptom": "Sunkar dukh hua ki aapki tabiyat theek nahi hai. Maine {caregiver} ko bata diya hai. Zyada ho to doctor ko phone kijiye.","emergency": "Yeh gambhir ho sakta hai. Abhi 112 par call kijiye ya paas ke kisi ko bulaiye. Maine {caregiver} ko alert kar diya hai.","resume": "Jab aap taiyaar hon: {question}",
        "pill1": "ek goli", "pilln": "{n} goliyan", "and": " aur ",
        "morning": "subah", "afternoon": "dopahar", "night": "raat",
    },
    "hi": {
        "intro": "अपनी दवा के बारे में बताइए: नाम, कितने mg, कब लेते हैं और कितनी गोलियाँ बची हैं।",
        "name": "दवा का नाम क्या है?",
        "dose": "दवा कितने mg की है?",
        "slots": "आप यह कब लेते हैं?",
        "remaining": "कितनी गोलियाँ बची हैं?",
        "confirm": "{name} {dose}, {times} {pills}, {remaining} गोलियाँ बची हैं। क्या मैं सेव कर दूँ?",
        "saved": "सेव हो गया। मैं आपको {times} याद दिलाऊँगी।",
        "again": "ठीक है, फिर से शुरू करते हैं। दवा के बारे में बताइए।",
        "unclear": "माफ़ कीजिए, सेव करने के लिए हाँ कहिए, बदलने के लिए नहीं।",
        "symptom": "सुनकर दुख हुआ कि आपकी तबीयत ठीक नहीं है। मैंने {caregiver} को बता दिया है। ज़्यादा हो तो डॉक्टर को फ़ोन कीजिए।","emergency": "यह गंभीर हो सकता है। अभी 112 पर कॉल कीजिए या पास के किसी को बुलाइए। मैंने {caregiver} को अलर्ट कर दिया है।","resume": "जब आप तैयार हों: {question}",
        "pill1": "एक गोली", "pilln": "{n} गोलियाँ", "and": " और ",
        "morning": "सुबह", "afternoon": "दोपहर", "night": "रात",
    },
    "mr": {
        "intro": "तुमच्या औषधाबद्दल सांगा: नाव, किती mg, कधी घेता आणि किती गोळ्या शिल्लक आहेत.",
        "name": "औषधाचं नाव काय आहे?",
        "dose": "औषध किती mg चं आहे?",
        "slots": "तुम्ही हे कधी घेता?",
        "remaining": "किती गोळ्या शिल्लक आहेत?",
        "confirm": "{name} {dose}, {times} {pills}, {remaining} गोळ्या शिल्लक. मी सेव्ह करू का?",
        "saved": "सेव्ह झालं. मी तुम्हाला {times} आठवण करून देईन.",
        "again": "ठीक आहे, पुन्हा सुरू करूया. औषधाबद्दल सांगा.",
        "unclear": "माफ करा, सेव्ह करण्यासाठी हो म्हणा, बदलण्यासाठी नाही.",
        "symptom": "तुम्हाला बरं वाटत नाही हे ऐकून वाईट वाटलं. मी {caregiver} यांना कळवलं आहे. जास्त त्रास झाला तर डॉक्टरांना फोन करा.","emergency": "हे गंभीर असू शकतं. आत्ता 112 वर फोन करा किंवा जवळच्या कोणाला बोलवा. मी {caregiver} यांना कळवलं आहे.","resume": "तुम्ही तयार असाल तेव्हा: {question}",
        "pill1": "एक गोळी", "pilln": "{n} गोळ्या", "and": " आणि ",
        "morning": "सकाळी", "afternoon": "दुपारी", "night": "रात्री",
    },
}


def spoken_time(slot, words):
    hour, minute = map(int, slot["time"].split(":"))
    shown = hour % 12 or 12
    h = f"{shown}:{minute:02d}" if minute else str(shown)
    return words.get("slot", "{p} {h}").format(h=h, p=words[slot["period"]])


def readback(draft, language):
    words = TEXT.get(language, TEXT["en"])
    times = words["and"].join(spoken_time(slot, words) for slot in draft["slots"])
    pills = draft.get("pills") or 1
    return words["confirm"].format(name=draft["name"], dose=draft["dose"], times=times,
                                   pills=words["pill1"] if pills == 1 else words["pilln"].format(n=pills),
                                   remaining=draft["remaining"])


def saved_line(draft, language):
    words = TEXT.get(language, TEXT["en"])
    return words["saved"].format(times=words["and"].join(spoken_time(slot, words) for slot in draft["slots"]))


def respond(draft, text, asked, language, hints=None):
    """One conversational step. Returns (draft, stage, prompt, asked_next)."""
    words = TEXT.get(language, TEXT["en"])
    intent = (hints or {}).get("intent")
    if asked == "confirm" and draft:
        if is_yes(text) or (intent == "yes" and not is_no(text)):
            return draft, "save", None, None
        found = extract(text)
        fixes = from_hints(hints)
        if (is_no(text) or intent == "no") and not found["dose"] and found["remaining"] is None and not found["slots"] and not fixes:
            return None, "ask", words["again"], "all"
        draft = merge(draft, text, hints=hints)  # "no, the time is 9" style corrections
    else:
        draft = merge(draft, text, asked if asked != "all" else None, hints)
    gaps = missing(draft)
    if gaps:
        return draft, "ask", words[gaps[0]], gaps[0]
    return draft, "confirm", readback(draft, language), "confirm"
