"""
End-to-End Comprehensive Demo Verification Script
Tests all 11 Definition of Done criteria for the Scaler x Wispr Flow Hackathon.
"""

import unittest
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.demo_data import seed_demo_data, AAJI_PARENT_ID, MED_BP_ID, MED_SUGAR_ID
from backend.app.models import DoseStatus


class TestEndToEndDemoVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_demo_data(force=True)
        cls.client = TestClient(app)

    def test_dod_01_voice_conversation_initiation(self):
        """1. The parent can start a voice conversation."""
        resp = self.client.post("/api/checkin/initiate", json={"parent_id": AAJI_PARENT_ID})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("session_id", data)
        self.assertIn("spoken_greeting", data)
        self.assertIn("Aaji", data["spoken_greeting"])

    def test_dod_02_multilingual_hindi_and_marathi(self):
        """2. Hindi and Marathi interactions work or a clearly documented provider limitation exists."""
        # Test Marathi
        resp_mr = self.client.post("/api/checkin/respond", json={
            "session_id": "sess_mr_01",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "BP chi goli ghetli"
        })
        self.assertEqual(resp_mr.status_code, 200)
        self.assertEqual(resp_mr.json()["dose_status"], DoseStatus.TAKEN.value)

        # Test Hindi
        resp_hi = self.client.post("/api/checkin/respond", json={
            "session_id": "sess_hi_01",
            "parent_id": AAJI_PARENT_ID,
            "medicine_id": MED_BP_ID,
            "user_transcript": "Haan, goli le li"
        })
        self.assertEqual(resp_hi.status_code, 200)
        self.assertEqual(resp_hi.json()["dose_status"], DoseStatus.TAKEN.value)

    def test_dod_03_dose_status_classification(self):
        """3. The application correctly identifies taken, not taken, later and unsure."""
        # TAKEN
        r1 = self.client.post("/api/checkin/respond", json={
            "session_id": "s1", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "le li"
        }).json()
        self.assertEqual(r1["dose_status"], DoseStatus.TAKEN.value)

        # NOT_TAKEN
        r2 = self.client.post("/api/checkin/respond", json={
            "session_id": "s2", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Nahi, abhi nahi li"
        }).json()
        self.assertEqual(r2["dose_status"], DoseStatus.NOT_TAKEN.value)

        # WILL_TAKE_LATER
        r3 = self.client.post("/api/checkin/respond", json={
            "session_id": "s3", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Thodi der mein lungi, nahane ke baad"
        }).json()
        self.assertEqual(r3["dose_status"], DoseStatus.WILL_TAKE_LATER.value)

        # UNSURE
        r4 = self.client.post("/api/checkin/respond", json={
            "session_id": "s4", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Pata nahi, yaad nahi aa raha"
        }).json()
        self.assertEqual(r4["dose_status"], DoseStatus.UNSURE.value)

    def test_dod_04_symptom_extraction_and_storage(self):
        """4. Symptoms are extracted and stored."""
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "s_sym", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "BP ki goli le li, but thoda chakkar aa raha hai"
        }).json()
        self.assertEqual(resp["dose_status"], DoseStatus.TAKEN.value)
        self.assertTrue(any("dizz" in s or "chakkar" in s for s in resp["symptoms"]))
        self.assertIsNotNone(resp["follow_up_question"])

    def test_dod_05_cognicore_retrieves_previous_experiences(self):
        """5. CogniCore retrieves previous conversational experiences."""
        init = self.client.post("/api/checkin/initiate", json={"parent_id": AAJI_PARENT_ID}).json()
        # CogniCore remembered yesterday's dizziness complaint and injected it into greeting
        greeting = init["spoken_greeting"]
        self.assertTrue(
            "chakkar" in greeting.lower() or "tabet" in greeting.lower(),
            f"Expected memory retrieval in greeting, got: {greeting}"
        )
        # Inspect CogniCore endpoint
        cc_inspect = self.client.get(f"/api/dashboard/cognicore/{AAJI_PARENT_ID}").json()
        self.assertIn("formatted_prompt_brief", cc_inspect)
        self.assertTrue(len(cc_inspect["recent_episodes"]) > 0)
        self.assertTrue(len(cc_inspect["semantic_facts"]) > 0)

    def test_dod_06_inventory_decrements_exactly_once(self):
        """6. Medicine inventory updates exactly once for a confirmed dose."""
        before = self.client.get(f"/api/medicines/{MED_BP_ID}").json()["remaining_pills"]

        import uuid
        sess_id = f"sess_test_{uuid.uuid4().hex[:8]}"
        # First confirmation
        r1 = self.client.post("/api/checkin/respond", json={
            "session_id": sess_id, "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Haan, le li"
        }).json()
        after = self.client.get(f"/api/medicines/{MED_BP_ID}").json()["remaining_pills"]
        self.assertEqual(after, before - 1)

        # Replay / Repeated confirmation with same session_id should NOT decrement again
        r2 = self.client.post("/api/checkin/respond", json={
            "session_id": sess_id, "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Haan, le li"
        }).json()
        after_replay = self.client.get(f"/api/medicines/{MED_BP_ID}").json()["remaining_pills"]
        self.assertEqual(after_replay, after, "Inventory must NOT decrement twice for replayed confirmation")

    def test_dod_07_caregiver_daily_summary_and_seven_day_history(self):
        """7. Caregivers can see daily summaries and seven-day history."""
        summary = self.client.get(f"/api/dashboard/summary/{AAJI_PARENT_ID}").json()
        self.assertIn("today_adherence_percent", summary)
        self.assertIn("seven_day_summary", summary)

        history = self.client.get(f"/api/dashboard/history/{AAJI_PARENT_ID}").json()
        self.assertTrue(len(history) >= 7)

    def test_dod_08_serious_symptoms_trigger_visible_alerts(self):
        """8. Serious symptoms trigger visible alerts."""
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "s_emer", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "Chhati me bohot tez dard ho raha hai"
        }).json()
        self.assertTrue(resp["is_emergency"])
        self.assertIn("108", resp["spoken_response"])

        alerts = self.client.get(f"/api/alerts/parent/{AAJI_PARENT_ID}").json()
        high_alerts = [a for a in alerts if a["alert_type"] == "SERIOUS_SYMPTOM" and a["severity"] == "HIGH"]
        self.assertTrue(len(high_alerts) > 0)

    def test_dod_09_unclear_speech_never_produces_false_confirmation(self):
        """9. Unclear speech never produces false dose confirmation."""
        resp = self.client.post("/api/checkin/respond", json={
            "session_id": "s_unclear", "parent_id": AAJI_PARENT_ID, "medicine_id": MED_BP_ID,
            "user_transcript": "pata nahi kuch toh bol rahe the"
        }).json()
        self.assertNotEqual(resp["dose_status"], DoseStatus.TAKEN.value)
        self.assertEqual(resp["dose_status"], DoseStatus.UNSURE.value)
        self.assertTrue(resp["show_backup_buttons"])

    def test_dod_10_demo_ready_aaji_profile(self):
        """10. The entire demo works using the supplied Aaji sample profile."""
        parent = self.client.get(f"/api/parents/{AAJI_PARENT_ID}").json()
        self.assertEqual(parent["name"], "Aaji")
        self.assertEqual(parent["preferred_language"], "Marathi")

        meds = self.client.get(f"/api/medicines/parent/{AAJI_PARENT_ID}").json()
        sugar_med = next(m for m in meds if m["name"] == "Sugar tablet")
        self.assertTrue(sugar_med["remaining_pills"] <= sugar_med["refill_threshold"])

        wa = self.client.get(f"/api/whatsapp/preview/{AAJI_PARENT_ID}").json()
        self.assertTrue(len(wa) > 0)
        self.assertTrue(wa[0]["is_simulated"])

    def test_dod_11_static_web_app_served(self):
        """11. Static web app is mounted and served at /."""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Dawai Saathi", resp.text)


if __name__ == "__main__":
    unittest.main()
