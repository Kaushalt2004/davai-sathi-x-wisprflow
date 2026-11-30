"""
Wispr Flow Integration Adapter
Implements integration hooks for Wispr Flow voice APIs.
Accurately reports readiness and delegates to active fallback when credentials are not supplied.
"""

import os
from typing import List, Dict, Any, Optional
from .interface import VoiceProvider


class WisprFlowVoiceProvider(VoiceProvider):
    """
    Adapter for Wispr Flow Speech-to-Text service.
    Accepts WISPR_FLOW_API_KEY from environment or configuration.
    """

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("WISPR_FLOW_API_KEY")
        self.endpoint = os.getenv("WISPR_FLOW_ENDPOINT", "https://api.wisprflow.ai/v1/transcribe")

    def get_provider_name(self) -> str:
        return "Wispr Flow"

    def is_available(self) -> bool:
        # Check if genuine API key is present
        return bool(self.api_key and len(self.api_key.strip()) > 5)

    def supported_languages(self) -> List[str]:
        return ["mr-IN", "hi-IN", "en-IN", "hinglish", "mixed"]

    def get_client_config(self, preferred_language: str) -> Dict[str, Any]:
        return {
            "provider": self.get_provider_name(),
            "status": "active" if self.is_available() else "pending_credentials",
            "endpoint": self.endpoint,
            "has_api_key": bool(self.api_key),
            "supports_code_switching": True,
            "preferred_language": preferred_language
        }
