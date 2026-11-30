"""
Voice Provider Interface
Defines modular contract for Speech-to-Text and Text-to-Speech engines
with strict support for Hindi, Marathi, Hinglish, English, and code-switching.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class VoiceProvider(ABC):
    """
    Abstract base class for all voice transcription and synthesis providers.
    """

    @abstractmethod
    def get_provider_name(self) -> str:
        """Returns the canonical provider name."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Checks if the provider is fully configured with credentials."""
        pass

    @abstractmethod
    def supported_languages(self) -> List[str]:
        """Returns list of supported language codes."""
        pass

    @abstractmethod
    def get_client_config(self, preferred_language: str) -> Dict[str, Any]:
        """Provides client-side STT and TTS parameters."""
        pass
