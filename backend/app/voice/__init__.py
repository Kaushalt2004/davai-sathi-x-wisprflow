from .interface import VoiceProvider
from .wispr_provider import WisprFlowVoiceProvider
from .browser_provider import BrowserWebSpeechProvider

wispr_provider = WisprFlowVoiceProvider()
browser_provider = BrowserWebSpeechProvider()

def get_active_voice_provider() -> VoiceProvider:
    if wispr_provider.is_available():
        return wispr_provider
    return browser_provider

__all__ = [
    "VoiceProvider",
    "WisprFlowVoiceProvider",
    "BrowserWebSpeechProvider",
    "wispr_provider",
    "browser_provider",
    "get_active_voice_provider"
]
