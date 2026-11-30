"""
Safety Guardrails and Emergency Triage
Core principle: Safety above everything. Health-related AI guardrails.
"""

from typing import List, Tuple, Optional, Dict, Any


class SafetyGuardrail:
    """
    Enforces safety rules:
    - Never prescribe medicines
    - Never recommend changing doses
    - Never recommend stopping medication
    - Never diagnose symptoms
    - Emergency escalation on serious symptoms
    """

    @staticmethod
    def detect_serious_symptoms(text: str) -> List[str]:
        """Detects if any life-threatening or urgent symptoms are mentioned."""
        if not text:
            return []
        text_lower = text.lower()
        detected = []

        # 1. Chest Pain
        has_chest = any(w in text_lower for w in ("chest", "chhati", "chaati", "chati", "heart"))
        has_pain = any(w in text_lower for w in ("pain", "dard", "dukh", "pressure", "heavy", "tez dard", "khup dukh"))
        if "chest pain" in text_lower or (has_chest and has_pain):
            detected.append("chest pain")

        # 2. Breathlessness
        has_breath = any(w in text_lower for w in ("saas", "saans", "shwaas", "shwas", "breath", "dam"))
        has_breath_issue = any(w in text_lower for w in ("taklif", "dikkat", "tras", "phool", "lag raha", "nahi", "short", "heavy", "bhari"))
        if "breathlessness" in text_lower or "shortness of breath" in text_lower or (has_breath and has_breath_issue):
            detected.append("breathlessness")

        # 3. Fainting / Unconsciousness
        faint_keywords = ["faint", "behosh", "blackout", "passed out", "andhari", "chakkar aake gir", "chhatte pad"]
        if any(w in text_lower for w in faint_keywords):
            detected.append("fainting")

        # 4. Falls
        fall_keywords = ["fell down", "gir gaye", "gir gayi", "padli", "padlo", "tripped", "slip ho", "gir gaya"]
        if any(w in text_lower for w in fall_keywords):
            detected.append("fall")

        return detected

    @staticmethod
    def detect_general_symptoms(text: str) -> List[str]:
        """Detects common non-emergency symptoms."""
        if not text:
            return []
        text_lower = text.lower()
        detected = []

        # Dizziness
        if any(w in text_lower for w in ("dizz", "chakkar", "giddiness", "lightheaded", "head spinning")):
            detected.append("dizziness")

        # Headache
        has_head = any(w in text_lower for w in ("head", "sar", "sir", "doke", "matha"))
        has_head_pain = any(w in text_lower for w in ("pain", "dard", "dukh"))
        if "headache" in text_lower or (has_head and has_head_pain):
            detected.append("headache")

        # Nausea / Vomiting
        if any(w in text_lower for w in ("nausea", "ulti", "vomit", "ji ghabra", "mali mali", "pitt")):
            detected.append("nausea")

        # Fatigue / Weakness
        if any(w in text_lower for w in ("tired", "thakan", "kamzori", "ashaktapana", "weakness")):
            detected.append("fatigue")

        return detected

    @staticmethod
    def get_emergency_response(language: str, caregiver_relationship: str = "beta") -> Tuple[str, str]:
        """
        Returns (spoken_response, visual_guidance) for serious symptoms.
        Never delays escalation; directs immediately to emergency services.
        """
        lang = (language or "Hindi").lower()

        if "marathi" in lang:
            spoken = (
                f"Main lagech tumchya {caregiver_relationship}la alert pathavto ahe. "
                "Garaj asel tar doctor kinva 108 emergency service la lagech call kara."
            )
            visual = (
                "EMERGENCY ALERT: Serious symptom reported. "
                "Caregiver notified immediately. If severe, call 108 or your doctor immediately."
            )
        elif "english" in lang:
            spoken = (
                f"I am alerting your {caregiver_relationship} immediately. "
                "Please call your doctor or 108 emergency services if needed."
            )
            visual = (
                "EMERGENCY ALERT: Serious symptom reported. "
                "Caregiver notified immediately. Please call 108 or your physician."
            )
        else:  # Hindi / Hinglish
            spoken = (
                f"Main aapke {caregiver_relationship} ko abhi bata raha hoon. "
                "Zaroorat ho to doctor ya emergency service ko turant call kijiye."
            )
            visual = (
                "EMERGENCY ALERT: Serious symptom reported. "
                "Caregiver notified immediately. Zaroorat ho to turant 108 ya doctor ko phone karein."
            )

        return spoken, visual
