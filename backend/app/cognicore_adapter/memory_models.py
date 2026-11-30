"""
CogniCore Memory Models
Defines episodic, semantic, and safety-classified memory structures
conforming to CogniCore cognitive framework specifications.
"""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
import datetime


class DoseStatus(str, Enum):
    TAKEN = "TAKEN"
    NOT_TAKEN = "NOT_TAKEN"
    WILL_TAKE_LATER = "WILL_TAKE_LATER"
    UNSURE = "UNSURE"
    NO_RESPONSE = "NO_RESPONSE"


class FactType(str, Enum):
    CONFIRMED_FACT = "CONFIRMED_FACT"      # Directly confirmed by parent or caregiver
    UNCERTAIN_STATEMENT = "UNCERTAIN"      # Unverified or ambiguous user statement
    INFERRED_INFO = "INFERRED"             # AI-inferred observation (e.g. pattern of delay)


class EpisodicMemoryRecord(BaseModel):
    """
    Episodic memory of an individual medicine check-in conversation.
    """
    episode_id: str
    parent_id: str
    timestamp: str = Field(default_factory=lambda: datetime.datetime.now().isoformat())
    medicine_name: str
    prescribed_dose: str
    scheduled_time: str
    dose_status: DoseStatus
    symptoms: List[str] = Field(default_factory=list)
    problems: List[str] = Field(default_factory=list)
    raw_user_transcript: str = ""
    agent_spoken_response: str = ""
    confidence: str = "high"  # high, medium, low
    follow_up_answer: Optional[str] = None
    reflection_note: Optional[str] = None
    inventory_decremented: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SemanticFactRecord(BaseModel):
    """
    CogniCore safety-oriented knowledge record.
    Strictly separates confirmed facts from uncertain statements and inferences.
    """
    fact_id: str
    parent_id: str
    fact_type: FactType
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.datetime.now().isoformat())
    source_episode_id: Optional[str] = None
    confidence: float = 1.0


class CogniCoreContextBrief(BaseModel):
    """
    Compact context brief for contextual injection into LLM prompts
    without bloated raw history.
    """
    parent_id: str
    parent_name: str
    language: str
    recent_symptom: Optional[str] = None
    recent_missed_dose: Optional[str] = None
    next_medicine: Optional[str] = None
    remaining_pills: Optional[int] = None
    confirmed_facts: List[str] = Field(default_factory=list)
    uncertain_statements: List[str] = Field(default_factory=list)
    inferred_information: List[str] = Field(default_factory=list)
    last_three_episodes: List[Dict[str, Any]] = Field(default_factory=list)

    def to_formatted_prompt_brief(self) -> str:
        lines = [
            f"PARENT: {self.parent_name}",
            f"LANGUAGE: {self.language}",
            f"RECENT SYMPTOM: {self.recent_symptom or 'None reported'}",
            f"RECENT MISSED DOSE: {self.recent_missed_dose or 'None'}",
            f"NEXT MEDICINE: {self.next_medicine or 'None scheduled'}",
            f"REMAINING PILLS: {self.remaining_pills if self.remaining_pills is not None else 'N/A'}",
        ]
        if self.confirmed_facts:
            lines.append("CONFIRMED FACTS:")
            for f in self.confirmed_facts[-3:]:
                lines.append(f"  - {f}")
        if self.uncertain_statements:
            lines.append("UNCERTAIN STATEMENTS (verify gently, never assume):")
            for u in self.uncertain_statements[-2:]:
                lines.append(f"  - {u}")
        if self.inferred_information:
            lines.append("INFERRED INFORMATION (use for gentle check-in context only):")
            for i in self.inferred_information[-2:]:
                lines.append(f"  - {i}")
        return "\n".join(lines)
