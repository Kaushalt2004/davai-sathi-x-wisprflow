import unittest
import os
import shutil
import tempfile
import sys

# Ensure backend is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.app.cognicore_adapter import (
    CogniCoreMemoryAdapter,
    EpisodicMemoryRecord,
    DoseStatus,
    FactType
)


class TestCogniCoreMemory(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_cognicore.db")
        self.memory = CogniCoreMemoryAdapter(db_path=self.db_path)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_store_episode_and_facts_derivation(self):
        # Episode 1: Yesterday Aaji took BP tablet and mentioned dizziness
        ep1 = EpisodicMemoryRecord(
            episode_id="ep_001",
            parent_id="p_aaji",
            timestamp="2026-11-26T08:15:00",
            medicine_name="BP tablet",
            prescribed_dose="5mg",
            scheduled_time="8:00 AM",
            dose_status=DoseStatus.TAKEN,
            symptoms=["dizziness", "chakkar"],
            problems=[],
            raw_user_transcript="BP ki goli le li, but thoda chakkar aa raha hai.",
            agent_spoken_response="Theek hai Aaji, aapne BP ki goli le li. Dhanyavaad!",
            confidence="high"
        )
        self.memory.store_episode(ep1)

        # Verify retrieval of last n episodes
        episodes = self.memory.get_last_n_episodes("p_aaji", n=3)
        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0].episode_id, "ep_001")
        self.assertEqual(episodes[0].dose_status, DoseStatus.TAKEN)
        self.assertIn("dizziness", episodes[0].symptoms)

        # Verify derived semantic facts
        facts = self.memory.get_semantic_facts("p_aaji")
        self.assertTrue(any(f.fact_type == FactType.CONFIRMED_FACT for f in facts))
        self.assertTrue(any("BP tablet 5mg" in f.content for f in facts))
        self.assertTrue(any("chakkar" in f.content for f in facts))
        # Verify cognitive inference was derived
        self.assertTrue(any(f.fact_type == FactType.INFERRED_INFO for f in facts))

    def test_context_brief_and_greeting_generation(self):
        # Store dizziness episode
        ep1 = EpisodicMemoryRecord(
            episode_id="ep_001",
            parent_id="p_aaji",
            timestamp="2026-11-26T08:15:00",
            medicine_name="BP tablet",
            prescribed_dose="5mg",
            scheduled_time="8:00 AM",
            dose_status=DoseStatus.TAKEN,
            symptoms=["dizziness"],
            problems=[],
            raw_user_transcript="Goli li, chakkar aa raha hai",
            agent_spoken_response="Theek hai Aaji",
            confidence="high"
        )
        self.memory.store_episode(ep1)

        # Build context brief for today's check-in
        brief = self.memory.build_context_brief(
            parent_id="p_aaji",
            parent_name="Aaji",
            language="Marathi",
            next_medicine_info={"name": "BP tablet", "dose": "5mg", "scheduled_time": "8:00 AM", "remaining_pills": 12}
        )

        formatted = brief.to_formatted_prompt_brief()
        self.assertIn("PARENT: Aaji", formatted)
        self.assertIn("LANGUAGE: Marathi", formatted)
        self.assertIn("dizziness", formatted.lower())
        self.assertIn("BP tablet 5mg (8:00 AM)", formatted)
        self.assertIn("REMAINING PILLS: 12", formatted)

        # Verify personalized Marathi greeting references yesterday's dizziness
        greeting = self.memory.generate_memory_informed_greeting(
            parent_name="Aaji",
            language="Marathi",
            next_medicine="BP chi goli",
            recent_symptom=brief.recent_symptom
        )
        self.assertIn("chakkar", greeting.lower())
        self.assertIn("BP chi goli", greeting)

    def test_zero_cross_parent_leakage(self):
        # Record episode for Aaji
        self.memory.store_episode(EpisodicMemoryRecord(
            episode_id="ep_aaji",
            parent_id="p_aaji",
            timestamp="2026-11-26T08:00:00",
            medicine_name="BP tablet",
            prescribed_dose="5mg",
            scheduled_time="8:00 AM",
            dose_status=DoseStatus.TAKEN,
            symptoms=["dizziness"]
        ))

        # Record episode for another parent (Baba)
        self.memory.store_episode(EpisodicMemoryRecord(
            episode_id="ep_baba",
            parent_id="p_baba",
            timestamp="2026-11-26T09:00:00",
            medicine_name="Heart tablet",
            prescribed_dose="20mg",
            scheduled_time="9:00 AM",
            dose_status=DoseStatus.TAKEN,
            symptoms=["fatigue"]
        ))

        # Check Aaji's memories
        aaji_episodes = self.memory.get_last_n_episodes("p_aaji", n=5)
        self.assertEqual(len(aaji_episodes), 1)
        self.assertEqual(aaji_episodes[0].parent_id, "p_aaji")
        self.assertEqual(aaji_episodes[0].medicine_name, "BP tablet")

        # Check Baba's memories
        baba_episodes = self.memory.get_last_n_episodes("p_baba", n=5)
        self.assertEqual(len(baba_episodes), 1)
        self.assertEqual(baba_episodes[0].parent_id, "p_baba")
        self.assertEqual(baba_episodes[0].medicine_name, "Heart tablet")


if __name__ == "__main__":
    unittest.main()
