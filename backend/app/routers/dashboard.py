"""
Caregiver Dashboard API Router
Provides comprehensive statistics, 7-day adherence history,
and CogniCore cognitive memory inspection.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List
import datetime
from ..database import (
    get_parent_by_id,
    get_medicines_for_parent,
    get_seven_day_adherence,
    get_alerts_for_parent
)
from ..models import DashboardSummary, Medicine
from ..cognicore_adapter import cognicore_memory

router = APIRouter(prefix="/api/dashboard", tags=["Caregiver Dashboard"])


@router.get("/summary/{parent_id}", response_model=DashboardSummary)
def get_dashboard_summary(parent_id: str):
    parent = get_parent_by_id(parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    medicines = get_medicines_for_parent(parent_id)
    history = get_seven_day_adherence(parent_id)
    alerts = get_alerts_for_parent(parent_id, limit=5)

    today_str = datetime.date.today().isoformat()
    today_records = [h for h in history if h["date"] == today_str]

    taken_count = sum(1 for r in today_records if r["status"] == "TAKEN")
    missed_count = sum(1 for r in today_records if r["status"] in ("NOT_TAKEN", "NO_RESPONSE"))
    uncertain_count = sum(1 for r in today_records if r["status"] in ("UNSURE", "WILL_TAKE_LATER"))
    total_scheduled = len(medicines) if len(medicines) > 0 else 1

    adherence_pct = int((taken_count / total_scheduled) * 100) if total_scheduled > 0 else 0

    symptoms_count = sum(len(h.get("symptoms", [])) for h in history)
    low_stock_count = sum(1 for m in medicines if m["remaining_pills"] <= m["refill_threshold"])

    next_med = medicines[0] if medicines else None

    # Calculate 7-day adherence stats
    total_7d = len(history)
    taken_7d = sum(1 for h in history if h["status"] == "TAKEN")
    rate_7d = int((taken_7d / total_7d) * 100) if total_7d > 0 else 100

    return DashboardSummary(
        parent_id=parent_id,
        parent_name=parent["name"],
        today_adherence_percent=adherence_pct,
        total_scheduled_today=total_scheduled,
        taken_today=taken_count,
        missed_today=missed_count,
        uncertain_today=uncertain_count,
        reported_symptoms_count=symptoms_count,
        low_stock_medicines_count=low_stock_count,
        next_scheduled_medicine=Medicine(**next_med) if next_med else None,
        recent_alerts=alerts,
        seven_day_summary={
            "total_doses": total_7d,
            "taken_doses": taken_7d,
            "overall_rate_percent": rate_7d
        }
    )


@router.get("/history/{parent_id}", response_model=List[Dict[str, Any]])
def get_adherence_history(parent_id: str):
    return get_seven_day_adherence(parent_id)


@router.get("/cognicore/{parent_id}", response_model=Dict[str, Any])
def inspect_cognicore_memory(parent_id: str):
    """
    Caregiver inspection endpoint for CogniCore Cognitive Memory.
    Returns episodic memory log, confirmed facts, uncertain statements, and inferences.
    """
    parent = get_parent_by_id(parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    episodes = cognicore_memory.get_last_n_episodes(parent_id, n=10)
    facts = cognicore_memory.get_semantic_facts(parent_id, limit=20)
    brief = cognicore_memory.build_context_brief(
        parent_id=parent_id,
        parent_name=parent["name"],
        language=parent["preferred_language"]
    )

    return {
        "parent_id": parent_id,
        "parent_name": parent["name"],
        "is_native_cognicore_active": cognicore_memory.is_native_cognicore_active,
        "context_brief": brief.model_dump(),
        "formatted_prompt_brief": brief.to_formatted_prompt_brief(),
        "recent_episodes": [e.model_dump() for e in episodes],
        "semantic_facts": [f.model_dump() for f in facts]
    }
