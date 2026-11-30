"""
Parent Profile API Router
"""

from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any
from ..database import get_all_parents, get_parent_by_id, get_db_connection
from ..models import ParentProfile
import datetime

router = APIRouter(prefix="/api/parents", tags=["Parents"])


@router.get("", response_model=List[Dict[str, Any]])
def list_parents():
    return get_all_parents()


@router.get("/{parent_id}", response_model=Dict[str, Any])
def get_parent(parent_id: str):
    parent = get_parent_by_id(parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent profile not found")
    return parent


@router.post("", response_model=Dict[str, Any])
def create_parent(profile: ParentProfile):
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO parents (
                id, name, age, preferred_language, contact_phone,
                caregiver_name, caregiver_phone, caregiver_relationship,
                emergency_phone, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            profile.id, profile.name, profile.age, profile.preferred_language.value,
            profile.contact_phone, profile.caregiver_name, profile.caregiver_phone,
            profile.caregiver_relationship, profile.emergency_phone, profile.notes,
            profile.created_at
        ))
        conn.commit()
    return get_parent_by_id(profile.id)
