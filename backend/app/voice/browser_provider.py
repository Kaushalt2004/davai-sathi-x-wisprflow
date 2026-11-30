"""
Browser & Mobile Native Speech Provider (Production Fallback)
Provides high-reliability Speech-to-Text via Web Speech API / Native mobile STT,
and gentle, elderly-tailored Text-to-Speech synthesis with slow rate and warm tone.
"""

from typing import List, Dict, Any
from .interface import VoiceProvider


class BrowserWebSpeechProvider(VoiceProvider):
    """
    Zero-latency, zero-cost, local voice provider supported across Chrome, Edge, Safari,
    and mobile browsers/webviews.
    """

    def get_provider_name(self) -> str:
        return "Web Speech API (High-Fidelity Fallback)"

    def is_available(self) -> bool:
        # Client-side supported natively in modern browsers
        return True

    def supported_languages(self) -> List[str]:
        return ["mr-IN", "hi-IN", "en-IN"]

    def get_client_config(self, preferred_language: str) -> Dict[str, Any]:
        lang_lower = (preferred_language or "marathi").lower()

        # Language BCP-47 mapping
        if "marathi" in lang_lower:
            stt_lang = "mr-IN"
            tts_lang = "mr-IN"
            fallback_lang = "hi-IN"
        elif "hindi" in lang_lower or "hinglish" in lang_lower:
            stt_lang = "hi-IN"
            tts_lang = "hi-IN"
            fallback_lang = "en-IN"
        else:
            stt_lang = "en-IN"
            tts_lang = "en-IN"
            fallback_lang = "en-US"

        return {
            "provider": self.get_provider_name(),
            "status": "ready",
            "stt_lang": stt_lang,
            "tts_lang": tts_lang,
            "fallback_lang": fallback_lang,
            "speech_rate": 0.82,     # 18% slower for elderly clarity
            "speech_pitch": 1.05,    # Gentle, friendly tone
            "max_silence_ms": 10000, # 10 seconds before prompting
            "continuous": False,
            "interimResults": True
        }
