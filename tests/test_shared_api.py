import os
os.environ.setdefault("DAWAI_LLM", "0")  # tests never call the live LLM
"""Regression coverage for the web cookie and native bearer-token clients."""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from dawai import api, db, push, sarvam
from dawai.conversation import analyze
from main import app


@pytest.fixture
def clients(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.sqlite3")
    local_postgres = os.getenv("DAWAI_TEST_POSTGRES_URL", "")
    if local_postgres and urlsplit(local_postgres).hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("Use a disposable local Postgres database for integration tests.")
    monkeypatch.setenv("SUPABASE_DB_URL", local_postgres)
    db.init()
    monkeypatch.setattr(api, "SECURE", False)
    monkeypatch.setenv("DAWAI_DEMO", "1")
    clock = [datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(db, "now", lambda: clock[0])
    with TestClient(app) as web, TestClient(app) as mobile:
        mobile.headers["X-Client"] = "mobile"
        yield web, mobile, clock


def native_login(client, email, password):
    result = client.post("/api/auth/login", json={"email": email, "password": password})
    assert result.status_code == 200, result.text
    client.headers["Authorization"] = "Bearer " + result.json()["token"]


def start(client, dose_id=None):
    result = client.post("/api/checkins", json={"dose_id": dose_id})
    assert result.status_code == 200, result.text
    return result.json()


def turn(client, check, req, kind, text="", confidence=None):
    return client.post("/api/checkins/" + check["id"] + "/turns", json={
        "request_id": req, "revision": check["revision"], "kind": kind, "text": text, "confidence": confidence,
    })


def test_web_and_mobile_share_records_and_cognicore(clients):
    web, mobile, _ = clients
    assert web.get("/api/dashboard").status_code == 401
    assert web.get("/").status_code == 200
    result = web.post("/api/auth/demo", json={"role":"caregiver"})
    assert result.status_code == 201 and "HttpOnly" in result.headers["set-cookie"]
    credentials = result.json()["demo_accounts"]
    native_login(mobile, credentials["parent"], credentials["password"])
    current = web.get("/api/dashboard").json()
    assert web.get("/api/parents/parent_aaji_001").status_code == 404
    bp = next(dose for dose in current["today"] if dose["name"] == "BP tablet")
    check = start(web, bp["id"])
    assert check["memory_provider"] == "cognicore"
    assert "चक्कर" in check["prompt"]
    assert mobile.get("/api/dashboard").json()["checkin"]["id"] == check["id"]
    assert turn(web, check, "caregiver-turn", "yes").status_code == 403
    response = turn(mobile, check, "same-turn", "speech", "BP ki tablet li, but thoda dizzy feel ho raha hai.", .92)
    assert response.status_code == 200, response.text
    recorded = response.json()
    assert (recorded["stage"], recorded["status"], recorded["symptoms"]) == ("followup", "TAKEN", ["dizziness"])
    replay = turn(mobile, check, "same-turn", "speech", "BP ki tablet li, but thoda dizzy feel ho raha hai.", .92)
    assert replay.json() == recorded
    stale = turn(mobile, check, "stale-turn", "speech", "yes", .99)
    assert stale.status_code == 409
    followup = turn(mobile, recorded, "next-turn", "text", "Since this morning")
    assert followup.json()["stage"] == "done"
    updated = web.get("/api/dashboard").json()
    assert next(med for med in updated["medicines"] if med["name"] == "BP tablet")["remaining"] == 11
    assert any(row["transcript"] == "Since this morning" for row in updated["conversations"])
    assert next(dose for dose in updated["history"] if dose["id"] == bp["id"])["notes"] == "Since this morning"
    with db.transaction() as conn:
        row = conn.execute("SELECT parent_id,cognitive_metadata FROM episodes WHERE checkin_id=? AND kind=?",
                           (check["id"], "followup")).fetchone()
        stored = json.loads(row["cognitive_metadata"])
        assert stored["scope_id"] == row["parent_id"]
        assert (stored["scope"], stored["memory_type"]) == ("user", "episodic")
    assert "चक्कर" in start(mobile)["prompt"]


def test_signup_invitation_isolation_and_prescription_revision(clients):
    web, mobile, clock = clients
    registration = {"email":"caregiver@example.com", "password":"independent-pass-451",
                    "profile":{"name":"Maya", "caregiver_name":"Leena", "language":"hi"}}
    result = web.post("/api/auth/register", json=registration)
    assert result.status_code == 201, result.text
    invite = web.post("/api/invites", json={"role":"parent"}).json()["code"]
    assert web.post("/api/auth/login", headers={"Origin":"https://other.invalid"}, json={}).status_code == 403
    join = {"email":"parent@example.com", "password":"another-pass-758", "invite":invite}
    result = mobile.post("/api/auth/register", json=join)
    assert result.status_code == 201, result.text
    mobile.headers["Authorization"] = "Bearer " + result.json()["token"]
    assert mobile.post("/api/auth/register", json={**join,"email":"reuse@example.com"}).status_code == 400
    prescription = {"name":"Example-10 XR","dose":" 5 mg XR ","time":"09:30","period":"morning",
                    "pills":2,"remaining":20,"threshold":5}
    assert web.post("/api/medicines", json=prescription).status_code == 422
    result = web.post("/api/medicines", json={**prescription,"confirm_prescription":True})
    assert result.status_code == 201, result.text
    med_id = result.json()["id"]
    assert mobile.put("/api/profile", json={}).status_code in (403, 422)
    dashboard = mobile.get("/api/dashboard").json()
    assert dashboard["today"][0]["dose"] == " 5 mg XR "
    assert "conversations" not in dashboard
    check = start(mobile)
    assert "चक्कर" not in check["prompt"]
    assert turn(mobile, check, "confirmed-21", "yes").json()["status"] == "TAKEN"
    updated = {**prescription,"name":"Example-12 XR","confirm_prescription":True}
    assert web.put("/api/medicines/"+med_id, json={**updated,"expected_remaining":20}).status_code == 409
    assert web.put("/api/medicines/"+med_id, json={**updated,"remaining":18,"expected_remaining":18}).status_code == 200
    assert mobile.get("/api/dashboard").json()["today"][0]["name"] == "Example-10 XR"
    clock[0] += timedelta(days=1)
    assert mobile.get("/api/dashboard").json()["today"][0]["name"] == "Example-12 XR"
    with TestClient(app) as foreign:
        foreign.post("/api/auth/demo", json={"role":"parent"})
        assert turn(foreign, check, "foreign-01", "yes").status_code == 404
        assert foreign.post("/api/checkins",json={"dose_id":dashboard["today"][0]["id"]}).status_code == 404


def test_silence_and_urgent_escalation(clients):
    web, mobile, _ = clients
    result = web.post("/api/auth/demo", json={"role":"caregiver"}).json()
    native_login(mobile, result["demo_accounts"]["parent"], result["demo_accounts"]["password"])
    check = start(mobile)
    first = turn(mobile, check, "silence-one", "silence").json()
    assert first["stage"] == "answer" and first["status"] is None
    second = turn(mobile, first, "silence-two", "silence").json()
    assert second["stage"] == "done" and second["status"] == "NO_RESPONSE"
    check = start(mobile)
    result = turn(mobile, check, "urgent-one", "speech", "Chhati me bohot tez dard ho raha hai", .88).json()
    assert result["urgent"] and result["stage"] == "done"
    assert "११२" in result["prompt"]
    dashboard = web.get("/api/dashboard").json()
    assert {alert["kind"] for alert in dashboard["alerts"]} >= {"urgent","no_response","refill"}
    assert all(dose["status"] != "TAKEN" for dose in dashboard["today"])
    assert sorted(med["remaining"] for med in dashboard["medicines"]) == [4,12]


def test_consecutive_missed_doses_and_archiving(clients):
    web, mobile, clock = clients
    accounts = web.post("/api/auth/demo", json={"role":"caregiver"}).json()["demo_accounts"]
    native_login(mobile, accounts["parent"], accounts["password"])
    dashboard = web.get("/api/dashboard").json()
    sugar = next(row for row in dashboard["today"] if row["name"] == "Sugar tablet")
    check = start(mobile, sugar["id"])
    assert turn(mobile, check, "sugar-missed", "no").json()["status"] == "NOT_TAKEN"
    assert any(row["kind"] == "missed" for row in web.get("/api/dashboard").json()["alerts"])
    assert web.post("/api/medicines/"+sugar["medicine_id"]+"/archive").status_code == 200
    assert any(row["id"] == sugar["id"] for row in mobile.get("/api/dashboard").json()["today"])
    clock[0] += timedelta(days=1)
    updated = web.get("/api/dashboard").json()
    assert all(row["id"] != sugar["medicine_id"] for row in updated["medicines"])
    assert all(row["medicine_id"] != sugar["medicine_id"] for row in updated["today"])
    assert any(row["id"] == sugar["id"] for row in updated["history"])


def test_push_queue_delivers_generic_messages_and_checks_receipts(clients, monkeypatch):
    web, mobile, clock = clients
    accounts = web.post("/api/auth/demo", json={"role":"caregiver"}).json()["demo_accounts"]
    native_login(mobile, accounts["parent"], accounts["password"])
    phone = "ExpoPushToken[parent-device]"
    dashboard_phone = "ExpoPushToken[caregiver-device]"
    assert mobile.post("/api/devices", json={"token": phone}).status_code == 200
    assert web.post("/api/devices", json={"token": dashboard_phone}).status_code == 200
    check = start(web)
    assert turn(mobile, check, "urgent-push", "text", "I feel chest pain").json()["urgent"]
    outbound = []

    def provider(path, payload):
        if path == "send":
            outbound.append(payload)
            return {"status":"ok","id":str(len(outbound))}
        return {id_: {"status":"ok"} for id_ in payload["ids"]}

    monkeypatch.setattr(push, "request", provider)
    push.process()
    assert {item["to"]: item["data"]["action"] for item in outbound} == {phone:"checkin",dashboard_phone:"alerts"}
    assert all("Aaji" not in item["body"] and "chest pain" not in item["body"] for item in outbound)
    clock[0] += timedelta(minutes=16)
    push.process()
    with db.transaction() as conn:
        assert [row["state"] for row in conn.execute("SELECT state FROM deliveries ORDER BY id")] == ["done","done"]


def test_sarvam_plays_only_the_current_parent_prompt(clients, monkeypatch):
    web, mobile, _ = clients
    monkeypatch.setenv("SARVAM_API_KEY", "fake-test-key")
    calls = []
    monkeypatch.setattr(sarvam, "synthesize", lambda text, lang: calls.append((text, lang)) or b"test-audio")
    accounts = web.post("/api/auth/demo", json={"role":"caregiver"}).json()["demo_accounts"]
    native_login(mobile, accounts["parent"], accounts["password"])
    check = start(mobile)
    base = "/api/checkins/" + check["id"] + "/speech/"
    assert web.get(base + "0").status_code == 403
    assert mobile.get(base + "1").status_code == 404
    with TestClient(app) as another:
        another.post("/api/auth/demo", json={"role":"parent"})
        assert another.get(base + "0").status_code == 404
    audio = mobile.get(base + "0")
    assert audio.content == b"test-audio"
    assert audio.headers["content-type"] == "audio/mpeg"
    assert audio.headers["cache-control"] == "no-store"
    assert calls == [(check["prompt"], "mr")]


@pytest.mark.parametrize(("phrase","confidence","status","symptoms"), [
    ("Haan, goli le li.", .95, "TAKEN", []),
    ("Nahi, abhi nahi li.", .95, "NOT_TAKEN", []),
    ("Thodi der mein lungi.", .95, "WILL_TAKE_LATER", []),
    ("BP chi goli ghetli.", .95, "TAKEN", []),
    ("BP ki tablet li, but thoda dizzy feel ho raha hai.", .95, "TAKEN", ["dizziness"]),
    ("हाँ, दवा ले ली है", .95, "TAKEN", []),
    ("गोळी घेतली नाही", .95, "NOT_TAKEN", []),
    ("Yes, I took it", .3, "UNSURE", []),
    ("maybe yes", .95, "UNSURE", []),
    ("I took Sugar tablet.", .95, "UNSURE", []),
    ("I have no chest pain", .95, "UNSURE", []),
    ("I can't breathe", .3, "UNSURE", ["breathlessness"]),
    ("Yes, I took it, but no I did not", .95, "UNSURE", []),
    ("No fever, I feel fine", .95, "UNSURE", []),
])
def test_conservative_multilingual_status(phrase, confidence, status, symptoms):
    assert analyze(phrase, confidence, "BP tablet", ["sugar tablet"]) == (status, symptoms)
