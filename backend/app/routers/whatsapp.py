"""
WhatsApp Notification Preview Router
Generates realistic simulated WhatsApp messages for caregivers.
Clearly labelled as a simulated preview.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List
import datetime
from ..database import get_parent_by_id, get_medicines_for_parent, get_alerts_for_parent
from ..models import WhatsAppPreview

router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp Notification Preview"])


@router.get("/preview/{parent_id}", response_model=List[WhatsAppPreview])
def get_whatsapp_previews(parent_id: str):
    parent = get_parent_by_id(parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    caregiver_name = parent["caregiver_name"]
    caregiver_phone = parent["caregiver_phone"]
    parent_name = parent["name"]
    now_str = datetime.datetime.now().strftime("%I:%M %p")

    alerts = get_alerts_for_parent(parent_id, limit=5)
    medicines = get_medicines_for_parent(parent_id)

    previews = []

    # 1. Preview for Low Inventory if any
    low_stock_meds = [m for m in medicines if m["remaining_pills"] <= m["refill_threshold"]]
    if low_stock_meds:
        med = low_stock_meds[0]
        text = (
            f"⚠️ *Dawai Saathi Medicine Alert*\n\n"
            f"Namaste {caregiver_name},\n"
            f"{parent_name}'s *{med['name']} ({med['prescribed_dose']})* has only *{med['remaining_pills']} pills remaining* (refill threshold: {med['refill_threshold']}).\n\n"
            f"📦 *Action:* Please place a refill order today so {parent_name} does not miss doses.\n\n"
            f"🕒 _Sent today at {now_str}_\n"
            f"_Dawai Saathi Automated Caregiver Bot_"
        )
        previews.append(WhatsAppPreview(
            to_name=caregiver_name,
            to_phone=caregiver_phone,
            parent_name=parent_name,
            alert_type="LOW_INVENTORY",
            message_text=text,
            timestamp=now_str,
            is_simulated=True
        ))

    # 2. Previews for existing alerts
    for a in alerts[:2]:
        if a["alert_type"] == "SERIOUS_SYMPTOM":
            text = (
                f"🚨 *URGENT HEALTH ALERT — Dawai Saathi*\n\n"
                f"Namaste {caregiver_name},\n"
                f"{parent_name} just reported: *{a['title']}*.\n"
                f"Message: {a['message']}\n\n"
                f"⚡ *Action:* Please call {parent_name} immediately at {parent['contact_phone']}. Emergency guidance (108) has been provided via voice.\n\n"
                f"🕒 _Sent at {a['timestamp'][:16].replace('T', ' ')}_\n"
                f"_Dawai Saathi Safety Guardian_"
            )
            previews.append(WhatsAppPreview(
                to_name=caregiver_name,
                to_phone=caregiver_phone,
                parent_name=parent_name,
                alert_type="SERIOUS_SYMPTOM",
                message_text=text,
                timestamp=a["timestamp"][:16].replace("T", " "),
                is_simulated=True
            ))
        elif a["alert_type"] == "CONSECUTIVE_MISSED":
            text = (
                f"⏰ *Dawai Saathi Reminder*\n\n"
                f"Namaste {caregiver_name},\n"
                f"{parent_name} has not confirmed their scheduled medicine: *{a['title']}*.\n\n"
                f"📞 A gentle reminder call is recommended.\n\n"
                f"🕒 _Sent at {a['timestamp'][:16].replace('T', ' ')}_\n"
                f"_Dawai Saathi Caregiver Bot_"
            )
            previews.append(WhatsAppPreview(
                to_name=caregiver_name,
                to_phone=caregiver_phone,
                parent_name=parent_name,
                alert_type="MISSED_DOSE",
                message_text=text,
                timestamp=a["timestamp"][:16].replace("T", " "),
                is_simulated=True
            ))

    # 3. Default daily summary preview if no alerts
    if not previews:
        text = (
            f"✅ *Dawai Saathi Daily Care Update*\n\n"
            f"Namaste {caregiver_name},\n"
            f"All medications for {parent_name} are up to date today.\n"
            f"Today's Adherence: *100%*\n"
            f"Next scheduled check-in: Tomorrow at 8:00 AM.\n\n"
            f"🕒 _Sent today at {now_str}_\n"
            f"_Dawai Saathi Family Assistant_"
        )
        previews.append(WhatsAppPreview(
            to_name=caregiver_name,
            to_phone=caregiver_phone,
            parent_name=parent_name,
            alert_type="DAILY_UPDATE",
            message_text=text,
            timestamp=now_str,
            is_simulated=True
        ))

    return previews
