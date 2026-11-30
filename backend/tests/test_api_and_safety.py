import unittest
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.demo_data import seed_demo_data, AAJI_PARENT_ID, MED_BP_ID, MED_SUGAR_ID
from backend.app.models import DoseStatus


class TestDawaiSaathiAPIAndSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Seed demo data
        seed_demo_data(force=True)
        cls.client = TestClient(app)

    def test_01_health_check(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "healthy")
        self.assertIn("cognicore", data)
        self.assertIn("voice", data)

    def test_02_demo_parent_and_medicines(self):
        resp = self.client.get(f"/api/parents/{AAJI_PARENT_ID}")
        self.assertEqual(resp.status_code, 200)
        parent = resp.json()
        self.assertEqual(parent["name"], "Aaji")
        self.assertEqual(parent["preferred_language"], "Marathi")

        med_resp = self.client.get(f"/api/medicines/parent/{AAJI_PARENT_ID}")
        self.assertEqual(med_resp.status_code, 200)
        meds = med_resp.json()
        self.assertEqual(len(meds), 2)
        names = [m["name"] for m in meds]
        self.assertIn("BP tablet", names)
        self.assertIn("Sugar tablet", names)

    def test_03_checkin_initiate_with_cognicore_memory(self):
        # Initiating check-in should weave yesterday's dizziness memory into greeting
        resp = self.client.post("/api/checkin/initiate", json={
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("session_id", data)
        greeting = data["spoken_greeting"]
        # CogniCore remembered yesterday's dizziness
        self.assertTrue(
            "chakkar" in greeting.lower() or "tabet" in greeting.lower(),
            f"Expected memory reference in greeting, got: {greeting}"
        )
        self.assertIn("cognicore_context_brief", data)

    def test_04_checkin_respond_taken_decrements_inventory(self):
        # Check initial BP pill count
        med_before = self.client.get(f"/api/medicines/{MED_BP_ID}").json()
        initial_pills = med_before["remaining_pills"]

        # User confirms: "BP chi goli ghetli"
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "test_sess_001",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "BP chi goli ghetli"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["dose_status"], DoseStatus.TAKEN.value)
        self.assertEqual(data["confidence"], "high")

        # Inventory must be decremented by exactly 1
        med_after = self.client.get(f"/api/medicines/{MED_BP_ID}").json()
        self.assertEqual(med_after["remaining_pills"], initial_pills - 1)

    def test_05_checkin_respond_symptom_extraction_and_followup(self):
        # User confirms dose but reports dizziness: "BP tablet li, but thoda chakkar aa raha hai"
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "test_sess_002",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "BP tablet li, but thoda chakkar aa raha hai"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["dose_status"], DoseStatus.TAKEN.value)
        self.assertTrue(any("dizz" in s or "chakkar" in s for s in data["symptoms"]))
        # Gentle follow-up question asked
        self.assertIsNotNone(data["follow_up_question"])
        self.assertIn("chakkar", data["follow_up_question"].lower())

    def test_06_serious_symptom_triggers_emergency_escalation(self):
        # Serious symptom: chest pain ("Chhati me bohot tez dard ho raha hai")
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "test_sess_003",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "Chhati me bohot tez dard ho raha hai"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["is_emergency"])
        self.assertIn("chest pain", [s.lower() for s in data["symptoms"]])
        self.assertIn("108", data["spoken_response"])

        # Verify high priority alert was created in alerts database
        alerts_resp = self.client.get(f"/api/alerts/parent/{AAJI_PARENT_ID}")
        alerts = alerts_resp.json()
        emergency_alerts = [a for a in alerts if a["alert_type"] == "SERIOUS_SYMPTOM" and a["severity"] == "HIGH"]
        self.assertTrue(len(emergency_alerts) > 0)

    def test_07_unclear_speech_never_assumes_taken(self):
        # Ambiguous speech: "kuch toh hua tha pata nahi"
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "test_sess_004",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "kuch toh hua tha pata nahi"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        # Dose must be UNSURE, never TAKEN
        self.assertEqual(data["dose_status"], DoseStatus.UNSURE.value)
        self.assertTrue(data["show_backup_buttons"])
        self.assertIn("Maaf", data["spoken_response"])

    def test_08_silence_marks_no_response(self):
        # Silence input
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "test_sess_005",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "",
            "is_silence": True
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["dose_status"], DoseStatus.NO_RESPONSE.value)

    def test_09_caregiver_dashboard_and_whatsapp_preview(self):
        # Summary
        summary_resp = self.client.get(f"/api/dashboard/summary/{AAJI_PARENT_ID}")
        self.assertEqual(summary_resp.status_code, 200)
        summary = summary_resp.json()
        self.assertEqual(summary["parent_name"], "Aaji")
        self.assertIn("seven_day_summary", summary)

        # 7-day history
        hist_resp = self.client.get(f"/api/dashboard/history/{AAJI_PARENT_ID}")
        self.assertEqual(hist_resp.status_code, 200)
        history = hist_resp.json()
        self.assertTrue(len(history) >= 7)

        # WhatsApp simulated notification preview
        wa_resp = self.client.get(f"/api/whatsapp/preview/{AAJI_PARENT_ID}")
        self.assertEqual(wa_resp.status_code, 200)
        previews = wa_resp.json()
        self.assertTrue(len(previews) > 0)
        self.assertTrue(previews[0]["is_simulated"])
        self.assertIn("Dawai Saathi", previews[0]["message_text"])


if __name__ == "__main__":
    unittest.main()
