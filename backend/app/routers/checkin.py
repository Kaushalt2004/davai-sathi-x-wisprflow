"""
Voice Check-In and Conversational Flow Router
Integrates CogniCore episodic memory, Wispr/Speech fallbacks,
Safety Guardrails, and Medication Inventory Decrement.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional
import uuid
import datetime
from ..database import (
    get_parent_by_id,
    get_medicines_for_parent,
    get_medicine_by_id,
    update_medicine_inventory,
    record_adherence,
    create_alert,
    get_db_connection
)
from ..models import (
    CheckInInitiateRequest,
    CheckInInitiateResponse,
    CheckInRespondRequest,
    CheckInRespondResponse,
    DoseStatus,
    Medicine
)
from ..cognicore_adapter import (
    cognicore_memory,
    EpisodicMemoryRecord,
    FactType
)
from ..conversation.engine import ConversationEngine
from ..voice import get_active_voice_provider

router = APIRouter(prefix="/api/checkin", tags=["Voice Check-In"])


@router.post("/initiate", response_model=CheckInInitiateResponse)
def initiate_checkin(req: CheckInInitiateRequest):
    """
    Step 1: Initiates conversation check-in.
    Retrieves previous CogniCore experiences and generates memory-infused greeting.
    """
    parent = get_parent_by_id(req.parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    medicines = get_medicines_for_parent(req.parent_id)
    target_med = None
    if req.medicine_id:
        target_med = get_medicine_by_id(req.medicine_id)
    elif medicines:
        target_med = medicines[0]  # default to morning or next medicine

    session_id = f"sess_{uuid.uuid4().hex[:10]}"
    parent_name = parent["name"]
    language = parent["preferred_language"]

    # Retrieve CogniCore Memory
    next_med_info = None
    if target_med:
        next_med_info = {
            "name": target_med["name"],
            "dose": target_med["prescribed_dose"],
            "scheduled_time": target_med["exact_scheduled_time"],
            "remaining_pills": target_med["remaining_pills"]
        }

    cognicore_brief = cognicore_memory.build_context_brief(
        parent_id=req.parent_id,
        parent_name=parent_name,
        language=language,
        next_medicine_info=next_med_info
    )

    # Generate memory-informed greeting
    med_display = f"{target_med['name']} ({target_med['prescribed_dose']})" if target_med else "aajchi goli"
    greeting = cognicore_memory.generate_memory_informed_greeting(
        parent_name=parent_name,
        language=language,
        next_medicine=med_display,
        recent_symptom=cognicore_brief.recent_symptom
    )

    # Low inventory alert note
    low_stock_warning = None
    if target_med and target_med["remaining_pills"] <= target_med["refill_threshold"]:
        low_stock_warning = f"Warning: {target_med['name']} has only {target_med['remaining_pills']} pills left!"

    # Record active session
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO checkin_sessions (
                session_id, parent_id, medicine_id, timestamp, status, user_transcript, agent_response, symptoms, confidence, is_emergency
            ) VALUES (?, ?, ?, ?, ?, '', ?, '', 'high', 0)
        """, (
            session_id, req.parent_id, target_med["id"] if target_med else None,
            datetime.datetime.now().isoformat(), "INITIATED", greeting
        ))
        conn.commit()

    return CheckInInitiateResponse(
        session_id=session_id,
        parent_id=req.parent_id,
        parent_name=parent_name,
        language=language,
        medicine=Medicine(**target_med) if target_med else None,
        spoken_greeting=greeting,
        visual_question=greeting,
        cognicore_context_brief=cognicore_brief.model_dump(),
        low_inventory_warning=low_stock_warning
    )


@router.post("/respond", response_model=CheckInRespondResponse)
def respond_checkin(req: CheckInRespondRequest):
    """
    Step 2-8: Captures user utterance or backup button, extracts medication status & symptoms,
    updates inventory exactly once, creates CogniCore episodic memory, and fires alerts.
    """
    parent = get_parent_by_id(req.parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    target_med = get_medicine_by_id(req.medicine_id)
    if not target_med:
        raise HTTPException(status_code=404, detail="Medicine not found")

    parent_name = parent["name"]
    language = parent["preferred_language"]

    # Parse with Conversation Engine
    parsed = ConversationEngine.parse_user_utterance(
        user_transcript=req.user_transcript,
        medicine_name=target_med["name"],
        prescribed_dose=target_med["prescribed_dose"],
        language=language,
        parent_name=parent_name,
        remaining_pills=target_med["remaining_pills"],
        is_silence=req.is_silence,
        is_backup_button=req.is_backup_button,
        backup_value=req.backup_button_value
    )

    dose_status = parsed["dose_status"]
    symptoms = parsed["symptoms"]
    is_emergency = parsed["is_emergency"]
    updated_pills = target_med["remaining_pills"]
    low_inventory_flag = False

    # Check Idempotency for inventory decrement (session-based idempotency)
    with get_db_connection() as conn:
        session_row = conn.execute("SELECT * FROM checkin_sessions WHERE session_id = ?", (req.session_id,)).fetchone()
        already_decremented = (session_row["status"] == "COMPLETED_TAKEN") if session_row else False

    # Decrement inventory strictly on confirmed TAKEN, exactly once
    if dose_status == DoseStatus.TAKEN and parsed["decrement_inventory"] and not already_decremented:
        new_count = update_medicine_inventory(target_med["id"], decrement_by=1)
        if new_count is not None:
            updated_pills = new_count
            if updated_pills <= target_med["refill_threshold"]:
                low_inventory_flag = True
                create_alert(
                    parent_id=req.parent_id,
                    parent_name=parent_name,
                    alert_type="LOW_INVENTORY",
                    severity="MEDIUM",
                    title=f"Low Stock: {target_med['name']}",
                    message=f"Only {updated_pills} pills remaining of {target_med['name']} ({target_med['prescribed_dose']}). Refill required."
                )

        # Record in 7-day adherence history
        record_adherence(
            date=datetime.date.today().isoformat(),
            parent_id=req.parent_id,
            medicine_id=target_med["id"],
            medicine_name=target_med["name"],
            prescribed_dose=target_med["prescribed_dose"],
            scheduled_time=target_med["exact_scheduled_time"],
            actual_confirmation_time=datetime.datetime.now().strftime("%I:%M %p"),
            status=dose_status.value,
            symptoms=symptoms,
            notes="Confirmed via Dawai Saathi Voice Check-in"
        )

    # Handle Emergency Escalation for serious symptoms
    if is_emergency:
        create_alert(
            parent_id=req.parent_id,
            parent_name=parent_name,
            alert_type="SERIOUS_SYMPTOM",
            severity="HIGH",
            title=f"CRITICAL HEALTH ALERT: {', '.join(symptoms).upper()}",
            message=f"{parent_name} reported serious symptoms: {', '.join(symptoms)}. Spoken emergency guidance provided.",
            emergency_contacted=True
        )

    # Handle Missed Dose Alert
    elif dose_status == DoseStatus.NOT_TAKEN:
        record_adherence(
            date=datetime.date.today().isoformat(),
            parent_id=req.parent_id,
            medicine_id=target_med["id"],
            medicine_name=target_med["name"],
            prescribed_dose=target_med["prescribed_dose"],
            scheduled_time=target_med["exact_scheduled_time"],
            actual_confirmation_time=None,
            status=dose_status.value,
            symptoms=symptoms,
            notes="Parent reported dose NOT taken"
        )
        create_alert(
            parent_id=req.parent_id,
            parent_name=parent_name,
            alert_type="CONSECUTIVE_MISSED",
            severity="MEDIUM",
            title=f"Missed Dose: {target_med['name']}",
            message=f"{parent_name} indicated that {target_med['name']} was not taken for {target_med['exact_scheduled_time']} schedule."
        )

    # Handle No Response (Silence)
    elif dose_status == DoseStatus.NO_RESPONSE:
        create_alert(
            parent_id=req.parent_id,
            parent_name=parent_name,
            alert_type="NO_RESPONSE",
            severity="MEDIUM",
            title=f"No Voice Response from {parent_name}",
            message=f"No response received during {target_med['name']} voice check-in attempt."
        )

    # Persist structured episode into CogniCore Memory
    episode_record = EpisodicMemoryRecord(
        episode_id=f"ep_{uuid.uuid4().hex[:10]}",
        parent_id=req.parent_id,
        timestamp=datetime.datetime.now().isoformat(),
        medicine_name=target_med["name"],
        prescribed_dose=target_med["prescribed_dose"],
        scheduled_time=target_med["exact_scheduled_time"],
        dose_status=dose_status,
        symptoms=symptoms,
        problems=parsed["problems"],
        raw_user_transcript=req.user_transcript,
        agent_spoken_response=parsed["spoken_response"],
        confidence=parsed["confidence"],
        follow_up_answer=None,
        reflection_note=f"Dose status: {dose_status.value}. Symptoms: {symptoms}",
        inventory_decremented=(dose_status == DoseStatus.TAKEN)
    )
    cognicore_memory.store_episode(episode_record)

    # Update or insert session in DB
    with get_db_connection() as conn:
        new_sess_status = "COMPLETED_TAKEN" if dose_status == DoseStatus.TAKEN else "COMPLETED"
        conn.execute("""
            INSERT INTO checkin_sessions (
                session_id, parent_id, medicine_id, timestamp, status, user_transcript, agent_response, symptoms, confidence, is_emergency
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                status = excluded.status,
                user_transcript = excluded.user_transcript,
                agent_response = excluded.agent_response,
                symptoms = excluded.symptoms,
                confidence = excluded.confidence,
                is_emergency = excluded.is_emergency
        """, (
            req.session_id, req.parent_id, target_med["id"], datetime.datetime.now().isoformat(),
            new_sess_status, req.user_transcript, parsed["spoken_response"],
            ", ".join(symptoms), parsed["confidence"], 1 if is_emergency else 0
        ))
        conn.commit()

    return CheckInRespondResponse(
        session_id=req.session_id,
        parent_id=req.parent_id,
        medicine_name=target_med["name"],
        dose_status=dose_status,
        confidence=parsed["confidence"],
        symptoms=symptoms,
        problems=parsed["problems"],
        spoken_response=parsed["spoken_response"],
        visual_feedback=parsed["visual_feedback"],
        follow_up_question=parsed["follow_up_question"],
        is_emergency=is_emergency,
        emergency_guidance=parsed["emergency_guidance"],
        show_backup_buttons=parsed["show_backup_buttons"],
        remaining_pills=updated_pills,
        low_inventory_alert=low_inventory_flag,
        cognicore_memory_saved=True
    )
