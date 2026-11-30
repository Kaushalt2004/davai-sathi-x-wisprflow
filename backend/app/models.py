"""
Pydantic data models for Dawai Saathi API and Persistence.
"""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
import datetime


class Language(str, Enum):
    MARATHI = "Marathi"
    HINDI = "Hindi"
    HINGLISH = "Hinglish"
    ENGLISH = "English"


class ScheduleTimeOfDay(str, Enum):
    MORNING = "Morning"
    AFTERNOON = "Afternoon"
    NIGHT = "Night"


class DoseStatus(str, Enum):
    TAKEN = "TAKEN"
    NOT_TAKEN = "NOT_TAKEN"
    WILL_TAKE_LATER = "WILL_TAKE_LATER"
    UNSURE = "UNSURE"
    NO_RESPONSE = "NO_RESPONSE"


class AlertType(str, Enum):
    CONSECUTIVE_MISSED = "CONSECUTIVE_MISSED"
    SERIOUS_SYMPTOM = "SERIOUS_SYMPTOM"
    LOW_INVENTORY = "LOW_INVENTORY"
    NO_RESPONSE = "NO_RESPONSE"


class AlertSeverity(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


# --- Parent Models ---
class ParentProfile(BaseModel):
    id: str
    name: str
    age: int
    preferred_language: Language = Language.MARATHI
    contact_phone: str
    caregiver_name: str
    caregiver_phone: str
    caregiver_relationship: str = "Son"
    emergency_phone: str
    notes: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.datetime.now().isoformat())


# --- Medicine Models ---
class Medicine(BaseModel):
    id: str
    parent_id: str
    name: str  # Exact prescribed name
    prescribed_dose: str  # Exact dose e.g. "5mg"
    schedule_time_of_day: ScheduleTimeOfDay
    exact_scheduled_time: str  # e.g. "8:00 AM" or "20:00"
    remaining_pills: int
    refill_threshold: int = 5
    instructions: Optional[str] = "After breakfast"
    last_taken_timestamp: Optional[str] = None
    last_status: Optional[DoseStatus] = None


class MedicineCreate(BaseModel):
    name: str
    prescribed_dose: str
    schedule_time_of_day: ScheduleTimeOfDay
    exact_scheduled_time: str
    remaining_pills: int
    refill_threshold: int = 5
    instructions: Optional[str] = None


# --- Conversation & Check-in Models ---
class CheckInInitiateRequest(BaseModel):
    parent_id: str
    medicine_id: Optional[str] = None


class CheckInInitiateResponse(BaseModel):
    session_id: str
    parent_id: str
    parent_name: str
    language: str
    medicine: Optional[Medicine] = None
    spoken_greeting: str
    visual_question: str
    cognicore_context_brief: Dict[str, Any]
    low_inventory_warning: Optional[str] = None


class CheckInRespondRequest(BaseModel):
    session_id: str
    parent_id: str
    medicine_id: str
    user_transcript: str
    is_silence: bool = False
    is_backup_button: bool = False  # e.g. clicked "Haan, li" or "Nahi li"
    backup_button_value: Optional[str] = None  # "TAKEN" or "NOT_TAKEN"


class CheckInRespondResponse(BaseModel):
    session_id: str
    parent_id: str
    medicine_name: str
    dose_status: DoseStatus
    confidence: str
    symptoms: List[str] = Field(default_factory=list)
    problems: List[str] = Field(default_factory=list)
    spoken_response: str
    visual_feedback: str
    follow_up_question: Optional[str] = None
    is_emergency: bool = False
    emergency_guidance: Optional[str] = None
    show_backup_buttons: bool = False
    remaining_pills: int
    low_inventory_alert: bool = False
    cognicore_memory_saved: bool = True


# --- Adherence & History Models ---
class AdherenceDayRecord(BaseModel):
    date: str
    medicine_id: str
    medicine_name: str
    prescribed_dose: str
    scheduled_time: str
    actual_confirmation_time: Optional[str] = None
    status: DoseStatus
    symptoms: List[str] = Field(default_factory=list)
    notes: Optional[str] = None


class DashboardSummary(BaseModel):
    parent_id: str
    parent_name: str
    today_adherence_percent: int
    total_scheduled_today: int
    taken_today: int
    missed_today: int
    uncertain_today: int
    reported_symptoms_count: int
    low_stock_medicines_count: int
    next_scheduled_medicine: Optional[Medicine] = None
    recent_alerts: List[Dict[str, Any]] = Field(default_factory=list)
    seven_day_summary: Dict[str, Any] = Field(default_factory=dict)


# --- Alert & WhatsApp Models ---
class Alert(BaseModel):
    id: str
    parent_id: str
    parent_name: str
    alert_type: AlertType
    severity: AlertSeverity
    title: str
    message: str
    timestamp: str
    acknowledged: bool = False
    emergency_contacted: bool = False


class WhatsAppPreview(BaseModel):
    to_name: str
    to_phone: str
    parent_name: str
    alert_type: str
    message_text: str
    timestamp: str
    is_simulated: bool = True
