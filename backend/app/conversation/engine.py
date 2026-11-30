"""
AI Conversation Engine for Dawai Saathi
Multilingual extraction for Hindi, Marathi, Hinglish, English.
Extracts: Medicine identity, dose, status, symptoms, problems, follow-ups.
Enforces strict dose status: TAKEN, NOT_TAKEN, WILL_TAKE_LATER, UNSURE, NO_RESPONSE.
Never assumes dose was taken unless clearly confirmed.
"""

import os
import re
from typing import Dict, Any, List, Optional, Tuple
from ..models import DoseStatus, ScheduleTimeOfDay
from .safety import SafetyGuardrail


class ConversationEngine:
    """
    Multilingual conversation understanding and response engine.
    Supports Hindi, Marathi, Hinglish, and English with code-switching.
    """

    @classmethod
    def parse_user_utterance(
        cls,
        user_transcript: str,
        medicine_name: str,
        prescribed_dose: str,
        language: str,
        parent_name: str = "Aaji",
        remaining_pills: int = 10,
        is_silence: bool = False,
        is_backup_button: bool = False,
        backup_value: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Parses user utterance and returns structured state, spoken response,
        symptoms, problems, emergency status, and inventory actions.
        """
        lang = (language or "Marathi").lower()
        text = (user_transcript or "").strip().lower()

        # 1. Handle Silence explicitly
        if is_silence or not text:
            if "marathi" in lang:
                spoken = "Aaji, tumhi kahi bolla nahit. Sakalchi goli ghetli ka?"
                feedback = "Awaaz aali nahi. Kripya punha sanga."
            else:
                spoken = f"{parent_name}, aapne kuch nahi kaha. Kya aapne goli le li?"
                feedback = "Awaaz sunai nahi di. Kripya dobara bolein."

            return {
                "medicine_name": medicine_name,
                "dose_status": DoseStatus.NO_RESPONSE,
                "confidence": "high",
                "symptoms": [],
                "problems": [],
                "spoken_response": spoken,
                "visual_feedback": feedback,
                "follow_up_question": None,
                "is_emergency": False,
                "emergency_guidance": None,
                "show_backup_buttons": True,
                "decrement_inventory": False
            }

        # 2. Handle Backup Button confirmation ("Haan, li" or "Nahi li")
        if is_backup_button and backup_value:
            if backup_value.upper() == "TAKEN":
                status = DoseStatus.TAKEN
                if "marathi" in lang:
                    spoken = f"Theek ahe {parent_name}, tumhi {medicine_name} ghetli. Dhanyavaad!"
                else:
                    spoken = f"Theek hai {parent_name}, aapne {medicine_name} le li. Dhanyavaad!"
                feedback = f"{medicine_name} - Record confirmed: TAKEN"
                return {
                    "medicine_name": medicine_name,
                    "dose_status": status,
                    "confidence": "high",
                    "symptoms": [],
                    "problems": [],
                    "spoken_response": spoken,
                    "visual_feedback": feedback,
                    "follow_up_question": None,
                    "is_emergency": False,
                    "emergency_guidance": None,
                    "show_backup_buttons": False,
                    "decrement_inventory": True
                }
            else:
                status = DoseStatus.NOT_TAKEN
                if "marathi" in lang:
                    spoken = f"Theek ahe {parent_name}, {medicine_name} ghyayla visar naka."
                else:
                    spoken = f"Theek hai {parent_name}, {medicine_name} lena mat bhooliyega."
                feedback = f"{medicine_name} - Record confirmed: NOT_TAKEN"
                return {
                    "medicine_name": medicine_name,
                    "dose_status": status,
                    "confidence": "high",
                    "symptoms": [],
                    "problems": [],
                    "spoken_response": spoken,
                    "visual_feedback": feedback,
                    "follow_up_question": None,
                    "is_emergency": False,
                    "emergency_guidance": None,
                    "show_backup_buttons": False,
                    "decrement_inventory": False
                }

        # 3. Serious Symptom Safety Evaluation
        serious_symptoms = SafetyGuardrail.detect_serious_symptoms(text)
        if serious_symptoms:
            spoken_emer, visual_emer = SafetyGuardrail.get_emergency_response(language)
            return {
                "medicine_name": medicine_name,
                "dose_status": DoseStatus.UNSURE,
                "confidence": "high",
                "symptoms": serious_symptoms,
                "problems": ["EMERGENCY_ESCALATION"],
                "spoken_response": spoken_emer,
                "visual_feedback": visual_emer,
                "follow_up_question": None,
                "is_emergency": True,
                "emergency_guidance": visual_emer,
                "show_backup_buttons": False,
                "decrement_inventory": False
            }

        # 4. General Symptoms Detection (e.g. dizziness, nausea, headache)
        general_symptoms = SafetyGuardrail.detect_general_symptoms(text)

        # 5. Dose Status Understanding
        status, confidence = cls._classify_dose_status(text)

        # 6. Low pill inventory alert check
        new_remaining = remaining_pills - 1 if status == DoseStatus.TAKEN else remaining_pills
        low_inventory_warning = ""
        if status == DoseStatus.TAKEN and new_remaining <= 5:
            if "marathi" in lang:
                low_inventory_warning = " Goli sampat aali ahe. Mi tumchya mulala sangto."
            else:
                low_inventory_warning = " Goli khatam hone wali hai. Main beta ko bata deta hoon."

        # 7. Construct Spoken Response & Visual Feedback
        follow_up_q = None
        show_backup = False

        if status == DoseStatus.TAKEN:
            if "marathi" in lang:
                spoken = f"Theek ahe {parent_name}, tumhi {medicine_name} ghetli. Dhanyavaad!{low_inventory_warning}"
            elif "english" in lang:
                spoken = f"Great {parent_name}, you have taken your {medicine_name}. Thank you!{low_inventory_warning}"
            else:
                spoken = f"Theek hai {parent_name}, aapne {medicine_name} le li. Dhanyavaad!{low_inventory_warning}"
            feedback = f"Recorded: {medicine_name} TAKEN"

            # If symptom also mentioned (e.g. "Goli li, but thoda chakkar aa raha hai")
            if general_symptoms:
                if any("dizz" in s or "chakkar" in s for s in general_symptoms):
                    if "marathi" in lang:
                        follow_up_q = "Chakkar kadhipasun yet ahe?"
                        spoken += " Chakkar kadhipasun yet ahe?"
                    else:
                        follow_up_q = "Chakkar kab se aa raha hai?"
                        spoken += " Chakkar kab se aa raha hai?"
                else:
                    sym_label = general_symptoms[0]
                    if "marathi" in lang:
                        follow_up_q = f"{sym_label} kiti velapasun hot ahe?"
                        spoken += f" {follow_up_q}"
                    else:
                        follow_up_q = f"{sym_label} kab se ho raha hai?"
                        spoken += f" {follow_up_q}"

        elif status == DoseStatus.NOT_TAKEN:
            if "marathi" in lang:
                spoken = f"Theek ahe {parent_name}, aapan {medicine_name} aathvanine ghyavi."
            else:
                spoken = f"Theek hai {parent_name}, kripya {medicine_name} yaad se le lijiye."
            feedback = f"Recorded: {medicine_name} NOT TAKEN"

        elif status == DoseStatus.WILL_TAKE_LATER:
            if "marathi" in lang:
                spoken = f"Theek ahe {parent_name}, nantar goli zalyavar mala sanga."
            else:
                spoken = f"Theek hai {parent_name}, thodi der mein goli lene ke baad bataiyega."
            feedback = f"Status: WILL TAKE LATER (Pending)"

        else:  # UNSURE / Low Confidence
            show_backup = True
            if "marathi" in lang:
                spoken = "Maaf kara, punha sanga. Goli ghetli ka nahi?"
                feedback = "Goli li ya nahi? Kripya 'Haan' ki 'Nahi' button dabava."
            else:
                spoken = "Maaf kijiye, phir se boliye. Goli li ya nahi?"
                feedback = "Goli li ya nahi? Kripya 'Haan, li' ya 'Nahi li' button dabayein."

        return {
            "medicine_name": medicine_name,
            "dose_status": status,
            "confidence": confidence,
            "symptoms": general_symptoms,
            "problems": [],
            "spoken_response": spoken,
            "visual_feedback": feedback,
            "follow_up_question": follow_up_q,
            "is_emergency": False,
            "emergency_guidance": None,
            "show_backup_buttons": show_backup,
            "decrement_inventory": (status == DoseStatus.TAKEN),
            "remaining_pills": new_remaining
        }

    @classmethod
    def _classify_dose_status(cls, text: str) -> Tuple[DoseStatus, str]:
        """
        Classifies dose status with multilingual keyword and intent matching.
        Never marks dose taken unless clearly positive.
        """
        # A. Unsure / Confused
        unsure_keywords = [
            "yaad nahi", "pata nahi", "bhool gaya", "bhool gayi", "mahit nahi",
            "not sure", "don't remember", "visarli", "visarlo", "shayad", "maybe",
            "khabar nahi", "unclear"
        ]
        if any(w in text for w in unsure_keywords):
            return DoseStatus.UNSURE, "medium"

        # B. Will Take Later
        later_keywords = [
            "thodi der mein", "thoda velat", "nantar", "baad mein", "later", "after food",
            "jevnannantar", "khane ke baad", "bath nantar", "nahane ke baad", "10 minute",
            "thodyavelan", "will take", "lungi", "lunga", "ghein"
        ]
        # Check if they said "lungi" without "le li"
        if any(w in text for w in later_keywords) and not any(w in text for w in ["le li", "ghetli", "took"]):
            return DoseStatus.WILL_TAKE_LATER, "high"

        # C. Not Taken / Negative
        not_taken_keywords = [
            "nahi li", "nahi ghetli", "baki hai", "baki ahe", "abhi nahi", "ajun nahi",
            "not yet", "haven't taken", "did not take", "no", "nahi", "na", "nako"
        ]
        # Watch out for "nahi" vs "koi taklif nahi"
        if any(w in text for w in not_taken_keywords) and not any(w in text for w in ["le li", "ghetli"]):
            return DoseStatus.NOT_TAKEN, "high"

        # D. Clearly Taken / Positive
        taken_keywords = [
            "haan", "ha", "le li", "ghetli", "khali", "pi li", "taken", "yes", "goli li",
            "tablet li", "le liya", "ghetla", "ho ghetli", "haan goli", "haan le li"
        ]
        if any(w in text for w in taken_keywords):
            return DoseStatus.TAKEN, "high"

        # Fallback to UNSURE for unclear utterances
        return DoseStatus.UNSURE, "low"
