"""
Demo Data Seeder for Dawai Saathi
Pre-populates the complete sample profile for Aaji (Marathi),
her exact prescribed medications, 7-day adherence history,
CogniCore memories (including yesterday's dizziness after BP pill),
and simulated WhatsApp notification alerts.
"""

import datetime
from .database import (
    get_db_connection,
    init_db,
    record_adherence,
    create_alert
)
from .cognicore_adapter import (
    CogniCoreMemoryAdapter,
    EpisodicMemoryRecord,
    DoseStatus,
    FactType,
    cognicore_memory
)

AAJI_PARENT_ID = "parent_aaji_001"
MED_BP_ID = "med_bp_001"
MED_SUGAR_ID = "med_sugar_002"


def seed_demo_data(force: bool = False):
    """Populates Aaji demo profile and 7-day history if not already present"""
    init_db()

    with get_db_connection() as conn:
        cursor = conn.cursor()
        existing = cursor.execute("SELECT id FROM parents WHERE id = ?", (AAJI_PARENT_ID,)).fetchone()
        if existing and not force:
            return

        # 1. Clean existing demo data if force=True
        if force:
            cursor.execute("DELETE FROM parents WHERE id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM medicines WHERE parent_id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM adherence_history WHERE parent_id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM alerts WHERE parent_id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM checkin_sessions WHERE parent_id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM cognicore_episodes WHERE parent_id = ?", (AAJI_PARENT_ID,))
            cursor.execute("DELETE FROM cognicore_semantic_facts WHERE parent_id = ?", (AAJI_PARENT_ID,))
            conn.commit()

        # 2. Insert Parent: Aaji
        cursor.execute("""
            INSERT INTO parents (
                id, name, age, preferred_language, contact_phone,
                caregiver_name, caregiver_phone, caregiver_relationship,
                emergency_phone, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            AAJI_PARENT_ID,
            "Aaji",
            68,
            "Marathi",
            "+91 98201 12345",
            "Rohan (Beta)",
            "+91 98201 99999",
            "beta",
            "+91 98201 99999",
            "Hypertension (BP) and Type 2 Diabetes. Lives in Pune; son Rohan lives in Mumbai.",
            datetime.datetime.now().isoformat()
        ))

        # 3. Insert Prescribed Medicines
        # Medicine 1: BP tablet 5mg, 8:00 AM, Remaining: 12 pills
        cursor.execute("""
            INSERT INTO medicines (
                id, parent_id, name, prescribed_dose, schedule_time_of_day,
                exact_scheduled_time, remaining_pills, refill_threshold,
                instructions, last_taken_timestamp, last_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            MED_BP_ID,
            AAJI_PARENT_ID,
            "BP tablet",
            "5mg",
            "Morning",
            "8:00 AM",
            12,
            5,
            "After morning tea/breakfast",
            (datetime.date.today() - datetime.timedelta(days=1)).isoformat() + "T08:15:00",
            DoseStatus.TAKEN.value
        ))

        # Medicine 2: Sugar tablet 500mg, 8:00 PM, Remaining: 4 pills (LOW INVENTORY <= 5!)
        cursor.execute("""
            INSERT INTO medicines (
                id, parent_id, name, prescribed_dose, schedule_time_of_day,
                exact_scheduled_time, remaining_pills, refill_threshold,
                instructions, last_taken_timestamp, last_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            MED_SUGAR_ID,
            AAJI_PARENT_ID,
            "Sugar tablet",
            "500mg",
            "Night",
            "8:00 PM",
            4,
            5,
            "After dinner",
            (datetime.date.today() - datetime.timedelta(days=1)).isoformat() + "T20:20:00",
            DoseStatus.TAKEN.value
        ))

        conn.commit()

    # 4. Populate 7-Day Adherence History
    today = datetime.date.today()

    # Day -6
    d6 = (today - datetime.timedelta(days=6)).isoformat()
    record_adherence(d6, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:10 AM", "TAKEN", [])
    record_adherence(d6, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", "08:15 PM", "TAKEN", [])

    # Day -5
    d5 = (today - datetime.timedelta(days=5)).isoformat()
    record_adherence(d5, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:05 AM", "TAKEN", [])
    record_adherence(d5, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", "08:20 PM", "TAKEN", [])

    # Day -4 (Missed dose demonstration)
    d4 = (today - datetime.timedelta(days=4)).isoformat()
    record_adherence(d4, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:12 AM", "TAKEN", [])
    record_adherence(d4, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", None, "NOT_TAKEN", [], "Aaji forgot dinner tablet; reminded caregiver")

    # Day -3
    d3 = (today - datetime.timedelta(days=3)).isoformat()
    record_adherence(d3, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:08 AM", "TAKEN", [])
    record_adherence(d3, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", "08:15 PM", "TAKEN", [])

    # Day -2
    d2 = (today - datetime.timedelta(days=2)).isoformat()
    record_adherence(d2, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:15 AM", "TAKEN", [])
    record_adherence(d2, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", "08:30 PM", "TAKEN", [])

    # Day -1 (Yesterday: BP taken, dizziness complaint)
    d1 = (today - datetime.timedelta(days=1)).isoformat()
    record_adherence(d1, AAJI_PARENT_ID, MED_BP_ID, "BP tablet", "5mg", "8:00 AM", "08:15 AM", "TAKEN", ["dizziness", "chakkar"], "Aaji mentioned feeling dizzy after taking tablet")
    record_adherence(d1, AAJI_PARENT_ID, MED_SUGAR_ID, "Sugar tablet", "500mg", "8:00 PM", "08:20 PM", "TAKEN", [], "4 pills remaining")

    # 5. Populate CogniCore Memories
    # Episode 1: 3 days ago Sugar tablet check-in
    cognicore_memory.store_episode(EpisodicMemoryRecord(
        episode_id="ep_demo_001",
        parent_id=AAJI_PARENT_ID,
        timestamp=(today - datetime.timedelta(days=3)).isoformat() + "T20:15:00",
        medicine_name="Sugar tablet",
        prescribed_dose="500mg",
        scheduled_time="8:00 PM",
        dose_status=DoseStatus.TAKEN,
        symptoms=[],
        raw_user_transcript="Ho, jevan zalyavar sakharachi goli ghetli.",
        agent_spoken_response="Theek ahe Aaji, tumhi Sugar tablet ghetli. Dhanyavaad!",
        confidence="high"
    ))

    # Episode 2: Yesterday Morning BP check-in (Aaji reports dizziness)
    cognicore_memory.store_episode(EpisodicMemoryRecord(
        episode_id="ep_demo_002",
        parent_id=AAJI_PARENT_ID,
        timestamp=(today - datetime.timedelta(days=1)).isoformat() + "T08:15:00",
        medicine_name="BP tablet",
        prescribed_dose="5mg",
        scheduled_time="8:00 AM",
        dose_status=DoseStatus.TAKEN,
        symptoms=["dizziness", "chakkar"],
        problems=[],
        raw_user_transcript="BP chi goli ghetli, pan thoda chakkar yet ahe.",
        agent_spoken_response="Theek ahe Aaji, tumhi BP tablet ghetli. Chakkar kadhipasun yet ahe?",
        confidence="high",
        follow_up_answer="Chaha ghetlyavar thoda velani shuru zala.",
        reflection_note="Aaji took BP tablet at 8:15 AM. Reported dizziness shortly after morning tea. Stored for contextual follow-up today."
    ))

    # 6. Populate Pre-configured Alerts
    # Alert A: Low inventory on Sugar tablet (4 remaining <= 5 threshold)
    create_alert(
        parent_id=AAJI_PARENT_ID,
        parent_name="Aaji",
        alert_type="LOW_INVENTORY",
        severity="MEDIUM",
        title="Low Medicine Inventory: Sugar tablet",
        message="Only 4 pills of Sugar tablet (500mg) remaining. Please arrange a refill for Aaji."
    )

    # Alert B: Dizziness symptom reported yesterday
    create_alert(
        parent_id=AAJI_PARENT_ID,
        parent_name="Aaji",
        alert_type="SERIOUS_SYMPTOM",
        severity="MEDIUM",
        title="Symptom Reported: Dizziness (Chakkar)",
        message="Aaji reported dizziness after taking BP tablet (5mg). CogniCore will check on her today."
    )
