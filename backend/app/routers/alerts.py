"""
Alerts API Router
Manages caregiver alerts for:
- Two consecutive missed doses
- Serious symptoms
- Low medicine inventory
- No response after two attempts
"""

from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any
from ..database import get_alerts_for_parent, acknowledge_alert, get_parent_by_id

router = APIRouter(prefix="/api/alerts", tags=["Alerts"])


@router.get("/parent/{parent_id}", response_model=List[Dict[str, Any]])
def list_alerts(parent_id: str):
    parent = get_parent_by_id(parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")
    return get_alerts_for_parent(parent_id, limit=20)


@router.post("/{alert_id}/acknowledge", response_model=Dict[str, Any])
def ack_alert(alert_id: str):
    acknowledge_alert(alert_id)
    return {"status": "success", "alert_id": alert_id, "acknowledged": True}
