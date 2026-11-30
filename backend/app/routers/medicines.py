"""
Medicine Management API Router
Preserves exact prescribed names, doses, and schedules entered by caregivers.
Never modifies, renames, rounds, or reinterprets medicine details.
"""

from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any, Optional
import uuid
from ..database import (
    get_medicines_for_parent,
    get_medicine_by_id,
    get_db_connection,
    update_medicine_inventory
)
from ..models import Medicine, MedicineCreate

router = APIRouter(prefix="/api/medicines", tags=["Medicines"])


@router.get("/parent/{parent_id}", response_model=List[Dict[str, Any]])
def list_medicines_for_parent(parent_id: str):
    return get_medicines_for_parent(parent_id)


@router.get("/{medicine_id}", response_model=Dict[str, Any])
def get_medicine(medicine_id: str):
    med = get_medicine_by_id(medicine_id)
    if not med:
        raise HTTPException(status_code=404, detail="Medicine record not found")
    return med


@router.post("/parent/{parent_id}", response_model=Dict[str, Any])
def add_medicine(parent_id: str, med_in: MedicineCreate):
    med_id = f"med_{uuid.uuid4().hex[:8]}"
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO medicines (
                id, parent_id, name, prescribed_dose, schedule_time_of_day,
                exact_scheduled_time, remaining_pills, refill_threshold,
                instructions, last_taken_timestamp, last_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)
        """, (
            med_id, parent_id, med_in.name, med_in.prescribed_dose,
            med_in.schedule_time_of_day.value, med_in.exact_scheduled_time,
            med_in.remaining_pills, med_in.refill_threshold,
            med_in.instructions
        ))
        conn.commit()
    return get_medicine_by_id(med_id)


@router.put("/{medicine_id}/refill", response_model=Dict[str, Any])
def refill_medicine(medicine_id: str, added_pills: int = 30):
    """Refills medicine pill inventory"""
    with get_db_connection() as conn:
        med = conn.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
        if not med:
            raise HTTPException(status_code=404, detail="Medicine not found")
        new_count = med["remaining_pills"] + added_pills
        conn.execute("UPDATE medicines SET remaining_pills = ? WHERE id = ?", (new_count, medicine_id))
        conn.commit()
    return get_medicine_by_id(medicine_id)
