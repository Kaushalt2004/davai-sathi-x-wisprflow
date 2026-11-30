"""Voice medicine intake: parsing in four languages and the speak → read back → "yes" flow."""
import pytest

from dawai import intake
from test_shared_api import clients  # noqa: F401  (pytest fixture)


@pytest.mark.parametrize("text,name,dose,times,pills,remaining", [
    ("Mi roj sakali 8 la Metformin 500 ghete, 30 golya ahet", "Metformin", "500mg", ["08:00"], None, 30),
    ("I take Amlodipine 5 mg one tablet every morning at 8 and I have 20 tablets left", "Amlodipine", "5mg", ["08:00"], 1, 20),
    ("Telma 40 raat ko 9 baje ek goli, 15 goliyan bachi hain", "Telma", "40mg", ["21:00"], 1, 15),
    ("मी रोज सकाळी आणि रात्री Glycomet 500 mg ची एक गोळी घेते, 60 गोळ्या शिल्लक आहेत", "Glycomet", "500mg", ["08:00", "21:00"], 1, 60),
    ("मैं सुबह 9 बजे एक गोली Ecosprin 75 लेती हूँ", "Ecosprin", "75mg", ["09:00"], 1, None),
    ("Crocin 650 twice a day", "Crocin", "650mg", ["08:00", "21:00"], None, None),
    ("Pan 40 at 7:30 am, 2 tablets", "Pan", "40mg", ["07:30"], 2, None),
    ("Shelcal 500 dopahar 2 baje", "Shelcal", "500mg", ["14:00"], None, None),
])
def test_extracts_medicine_from_natural_speech(text, name, dose, times, pills, remaining):
    found = intake.extract(text)
    assert found["name"] == name
    assert found["dose"] == dose
    assert [slot["time"] for slot in found["slots"]] == times
    assert found["pills"] == pills
    assert found["remaining"] == remaining


@pytest.mark.parametrize("text,name,dose", [
    ("Dolo", "Dolo", None),
    ("Mujhe Dolo leni hai", "Dolo", None),
    ("Dollo six fifty raat ko", "Dolo", "650mg"),
    ("डोलो 650 रात को", "Dolo", "650mg"),
    ("Crosin 500 at night", "Crocin", "500mg"),
    ("Metformin five hundred morning and night", "Metformin", "500mg"),
])
def test_known_medicines_and_spoken_strengths(text, name, dose):
    found = intake.extract(text)
    assert found["name"] == name and found["dose"] == dose


def test_echoed_prompt_is_removed_before_parsing():
    heard = intake.strip_echo(intake.TEXT["en"]["intro"] + " Dolo 650 at night")
    found = intake.extract(heard)
    assert heard == "Dolo 650 at night" and found["name"] == "Dolo"
    assert intake.strip_echo(intake.TEXT["en"]["remaining"]) == ""


def test_dont_is_not_a_number():
    found = intake.extract("I don't remember, Dolo 650 at night")
    assert found["pills"] is None and found["dose"] == "650mg" and found["slots"][0]["time"] == "21:00"


def test_follow_up_questions_fill_only_the_asked_field():
    draft, stage, _, asked = intake.respond(None, "Crocin twice a day", None, "en")
    assert (stage, asked) == ("ask", "dose")
    draft, stage, _, asked = intake.respond(draft, "650", asked, "en")
    assert draft["dose"] == "650mg" and asked == "remaining"
    draft, stage, prompt, asked = intake.respond(draft, "thirty", asked, "en")
    assert stage == "confirm" and draft["remaining"] == 30 and "Shall I save" in prompt
    assert intake.respond(draft, "haan sahi hai", "confirm", "en")[1] == "save"


def test_no_restarts_and_corrections_update_the_draft():
    draft = intake.merge(None, "Telma 40 raat ko 9 baje, 15 goliyan bachi hain")
    assert intake.respond(draft, "nahi", "confirm", "hinglish")[1] == "ask"
    fixed, stage, prompt, _ = intake.respond(draft, "no, raat 10 baje", "confirm", "hinglish")
    assert stage == "confirm" and fixed["slots"][0]["time"] == "22:00" and "raat 10" in prompt


def test_stock_is_split_across_daily_doses():
    assert intake.split_stock(31, 2) == [16, 15]


def test_parent_adds_medicine_by_voice_and_caregiver_is_told(clients):  # noqa: F811
    web, mobile, _ = clients
    demo = web.post("/api/auth/demo", json={"role": "parent"})
    assert demo.status_code == 201, demo.text
    accounts = demo.json()["demo_accounts"]
    start = web.post("/api/medicines/voice", json={"request_id": "voice-test-1"}).json()
    assert start["stage"] == "ask" and start["prompt"]

    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-test-1", "text": "Mi roj sakali 8 aani ratri 9 la Metformin 500 ghete, 30 golya ahet",
        "asked": "all"}).json()
    assert step["stage"] == "confirm", step
    assert "Metformin" in step["prompt"]

    saved = web.post("/api/medicines/voice", json={
        "request_id": "voice-test-1", "text": "हो, बरोबर", "draft": step["draft"], "asked": "confirm"}).json()
    assert saved["stage"] == "saved" and len(saved["ids"]) == 2
    # a retried "yes" must not add the medicine twice
    again = web.post("/api/medicines/voice", json={
        "request_id": "voice-test-1", "text": "yes", "draft": step["draft"], "asked": "confirm"}).json()
    assert again["stage"] == "saved" and again["ids"] == []

    result = mobile.post("/api/auth/login", json={"email": accounts["caregiver"], "password": accounts["password"]})
    mobile.headers["Authorization"] = "Bearer " + result.json()["token"]
    board = mobile.get("/api/dashboard").json()
    metformin = [m for m in board["medicines"] if m["name"] == "Metformin"]
    assert sorted(m["time"] for m in metformin) == ["08:00", "21:00"]
    assert sum(m["remaining"] for m in metformin) == 30
    assert any("by voice" in a["message"] and not a["acknowledged"] for a in board["alerts"])


def test_transcribe_endpoint_uses_parent_language(clients, monkeypatch):  # noqa: F811
    from dawai import sarvam
    web, _, _ = clients
    seen = {}
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvam, "transcribe", lambda audio, name, kind, language: seen.update(
        size=len(audio), language=language) or "Metformin 500 sakali 8 la")
    assert web.post("/api/transcribe", files={"file": ("a.m4a", b"x", "audio/mp4")}).status_code == 401
    web.post("/api/auth/demo", json={"role": "parent"})
    result = web.post("/api/transcribe", files={"file": ("speech.m4a", b"\0" * 2048, "audio/mp4")})
    assert result.status_code == 200, result.text
    assert result.json()["text"].startswith("Metformin") and seen == {"size": 2048, "language": "mr"}
    assert web.post("/api/transcribe", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415


def test_transcribe_clip_accepts_base64_json(clients, monkeypatch):  # noqa: F811
    import base64
    from dawai import sarvam
    web, _, _ = clients
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvam, "transcribe", lambda audio, name, kind, language: f"{len(audio)} {kind} {language}")
    web.post("/api/auth/demo", json={"role": "parent"})
    clip = base64.b64encode(b"\1" * 3000).decode()
    result = web.post("/api/transcribe/clip", json={"audio": clip, "format": "m4a"})
    assert result.status_code == 200, result.text
    assert result.json()["text"] == "3000 audio/mp4 mr"
    assert web.post("/api/transcribe/clip", json={"audio": "not base64 at all!!"}).status_code == 422


def test_hindi_full_stop_and_cross_spelling_echo():
    assert intake.extract("dolo। मुझे 650 mg रात को")["name"] == "Dolo"
    # Wispr may write our Hinglish question in Devanagari with a different nasal mark: still an echo.
    assert intake.strip_echo("कितनी गोलियां बची हैं?") == ""


def test_llm_output_is_validated_before_use():
    from dawai import brain
    clean = brain._clean({"intent": "medicine_details", "medicine": {
        "name": "मुझे", "strength": "six hundred", "times": ["21:00", "25:00"], "pills_per_dose": 40, "stock": "10"},
        "symptoms": ["headache", "made-up"]})
    assert clean["name"] is None and clean["strength"] is None and clean["times"] == ["21:00"]
    assert clean["pills"] is None and clean["stock"] == 10 and clean["symptoms"] == ["headache"]
    assert brain._clean({"intent": "prescribe_something"}) is None
    # a symptom the model calls mild but that is urgent is upgraded, never downgraded
    assert brain._clean({"intent": "symptom", "symptoms": ["chest pain"]})["intent"] == "emergency"


def test_symptom_during_medicine_entry_alerts_caregiver_and_keeps_draft(clients):  # noqa: F811
    web, _, _ = clients
    assert web.post("/api/auth/demo", json={"role": "parent"}).status_code == 201
    draft = {"name": "Dolo", "dose": None, "slots": [], "pills": None, "remaining": None, "threshold": 5}
    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-symptom-1", "text": "आज मेरे सर में दर्द हो रहा है।", "draft": draft, "asked": "dose"}).json()
    assert step["stage"] == "ask" and step["asked"] == "dose" and step["draft"]["name"] == "Dolo"
    assert step["symptoms"] == ["headache"] and not step["urgent"]
    assert "मेरे" not in str(step["draft"])
    urgent = web.post("/api/medicines/voice", json={
        "request_id": "voice-symptom-2", "text": "seene mein dard ho raha hai", "asked": "all"}).json()
    assert urgent["urgent"] and "112" in urgent["prompt"]


def test_llm_hints_fill_gaps_but_rules_stay_in_charge(clients, monkeypatch):  # noqa: F811
    from dawai import brain
    web, _, _ = clients
    assert web.post("/api/auth/demo", json={"role": "parent"}).status_code == 201
    monkeypatch.setattr(brain, "understand", lambda *a, **k: {
        "intent": "medicine_details", "name": "Dolo", "strength": "650mg", "times": ["21:00"], "pills": 1, "stock": 10, "symptoms": []})
    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-llm-1", "text": "मुझे डोलो छह सौ पचास रात को लेनी है, दस बची हैं", "asked": "all"}).json()
    assert step["stage"] == "confirm", step
    assert step["draft"]["name"] == "Dolo" and step["draft"]["dose"] == "650mg" and step["draft"]["remaining"] == 10
    monkeypatch.setattr(brain, "understand", lambda *a, **k: {
        "intent": "echo", "name": None, "strength": None, "times": [], "pills": None, "stock": None, "symptoms": []})
    echo = web.post("/api/medicines/voice", json={
        "request_id": "voice-llm-2", "text": "kitni goliyan", "draft": step["draft"] | {"remaining": None}, "asked": "remaining"}).json()
    assert echo["asked"] == "remaining" and echo["draft"]["remaining"] is None


def test_rules_win_when_llm_wrongly_says_echo(clients, monkeypatch):  # noqa: F811
    from dawai import brain
    web, _, _ = clients
    assert web.post("/api/auth/demo", json={"role": "parent"}).status_code == 201
    monkeypatch.setattr(brain, "understand", lambda *a, **k: {
        "intent": "echo", "name": None, "strength": None, "times": [], "pills": None, "stock": None, "symptoms": []})
    draft = {"name": "Dolo", "dose": "650mg", "slots": [], "pills": None, "remaining": None, "threshold": 5}
    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-echo-wrong", "text": "रात को", "draft": draft, "asked": "slots"}).json()
    assert step["draft"]["slots"] == [{"time": "21:00", "period": "night"}] and step["asked"] == "remaining"


def test_saying_i_took_it_marks_the_dose_instead_of_adding_a_medicine(clients):  # noqa: F811
    web, _, _ = clients
    assert web.post("/api/auth/demo", json={"role": "parent"}).status_code == 201
    board = web.get("/api/dashboard").json()
    due = next(d for d in board["today"] if d["status"] != "TAKEN")
    before = len(board["medicines"])
    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-took-1", "text": f"मैंने आज {due['name']} की दवाई ले ली है।", "asked": "slots",
        "draft": {"name": due["name"], "dose": None, "slots": [], "pills": None, "remaining": None, "threshold": 5}}).json()
    assert step.get("taken") and step["draft"] is None, step
    board = web.get("/api/dashboard").json()
    assert any(d["id"] == step["taken"] and d["status"] == "TAKEN" for d in board["today"])
    assert len(board["medicines"]) == before  # nothing new was added


def test_tell_my_caregiver_sends_an_alert(clients):  # noqa: F811
    web, mobile, _ = clients
    demo = web.post("/api/auth/demo", json={"role": "parent"})
    assert demo.status_code == 201
    accounts = demo.json()["demo_accounts"]
    caregiver = web.get("/api/dashboard").json()["parent"]["caregiver_name"]
    step = web.post("/api/medicines/voice", json={
        "request_id": "voice-tell-1", "text": f"क्या आप {caregiver} को बता सकते हैं? मुझे सर दर्द हो रहा है।", "asked": "all"}).json()
    assert step.get("told") and caregiver in step["prompt"], step
    token = mobile.post("/api/auth/login", json={"email": accounts["caregiver"], "password": accounts["password"]}).json()["token"]
    mobile.headers["Authorization"] = "Bearer " + token
    alerts = mobile.get("/api/dashboard").json()["alerts"]
    assert any(a["kind"] == "message" and "सर दर्द" in a["message"] for a in alerts)
