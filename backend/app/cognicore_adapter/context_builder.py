"""
CogniCore Context Builder
Assembles parent memory into compact, high-relevance context briefs
ready for conversational LLM grounding without context pollution.
"""

from typing import List, Optional, Dict, Any
from .memory_models import (
    CogniCoreContextBrief,
    EpisodicMemoryRecord,
    SemanticFactRecord,
    FactType,
    DoseStatus
)


class CogniCoreContextBuilder:
    """
    Builds structured, safety-audited context summaries from CogniCore storage.
    """

    @staticmethod
    def build_brief(
        parent_id: str,
        parent_name: str,
        language: str,
        recent_episodes: List[EpisodicMemoryRecord],
        facts: List[SemanticFactRecord],
        next_medicine_info: Optional[Dict[str, Any]] = None
    ) -> CogniCoreContextBrief:
        # 1. Identify recent symptoms from last 3 episodes
        recent_symptom = None
        for ep in reversed(recent_episodes):
            if ep.symptoms:
                sym_str = ", ".join(ep.symptoms)
                recent_symptom = f"{sym_str} (reported during {ep.medicine_name} check-in)"
                break

        # 2. Identify recent missed dose
        recent_missed = None
        for ep in reversed(recent_episodes):
            if ep.dose_status in (DoseStatus.NOT_TAKEN, DoseStatus.NO_RESPONSE):
                recent_missed = f"{ep.medicine_name} at {ep.scheduled_time} ({ep.dose_status.value})"
                break

        # 3. Next medicine details
        next_med_str = None
        remaining_pills = None
        if next_medicine_info:
            next_med_str = f"{next_medicine_info.get('name')} {next_medicine_info.get('dose', '')} ({next_medicine_info.get('scheduled_time', '')})".strip()
            remaining_pills = next_medicine_info.get('remaining_pills')

        # 4. Categorize facts
        confirmed = [f.content for f in facts if f.fact_type == FactType.CONFIRMED_FACT]
        uncertain = [f.content for f in facts if f.fact_type == FactType.UNCERTAIN_STATEMENT]
        inferred = [f.content for f in facts if f.fact_type == FactType.INFERRED_INFO]

        # 5. Last 3 episode summaries
        last_three = []
        for ep in recent_episodes[-3:]:
            last_three.append({
                "episode_id": ep.episode_id,
                "timestamp": ep.timestamp,
                "medicine": ep.medicine_name,
                "status": ep.dose_status.value,
                "symptoms": ep.symptoms,
                "transcript": ep.raw_user_transcript,
                "response": ep.agent_spoken_response
            })

        return CogniCoreContextBrief(
            parent_id=parent_id,
            parent_name=parent_name,
            language=language,
            recent_symptom=recent_symptom,
            recent_missed_dose=recent_missed,
            next_medicine=next_med_str,
            remaining_pills=remaining_pills,
            confirmed_facts=confirmed,
            uncertain_statements=uncertain,
            inferred_information=inferred,
            last_three_episodes=last_three
        )
