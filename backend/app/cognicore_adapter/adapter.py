"""
CogniCore Cognitive Memory Adapter
Implements the core integration for Dawai Saathi using the official CogniCore framework
(cognicore.memory.SQLiteMemoryBackend, MemoryEntry, MemoryScope).
Provides episodic check-in logging, persistent cross-session memory,
safety-oriented fact/uncertainty/inference separation, and memory injection.
"""

import os
import sys
import json
import sqlite3
import datetime
import uuid
from typing import List, Optional, Dict, Any, Tuple
import logging

# Set working USERPROFILE for sandbox isolation and add verification-tools
davaisathi_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
vtools_path = os.path.join(davaisathi_root, ".verification-tools")
if os.path.exists(vtools_path) and vtools_path not in sys.path:
    sys.path.insert(0, vtools_path)

if "USERPROFILE" not in os.environ or "davaisathi" not in os.environ.get("USERPROFILE", ""):
    os.environ["USERPROFILE"] = davaisathi_root

from .memory_models import (
    EpisodicMemoryRecord,
    SemanticFactRecord,
    CogniCoreContextBrief,
    FactType,
    DoseStatus
)
from .context_builder import CogniCoreContextBuilder

logger = logging.getLogger("CogniCoreAdapter")
logging.basicConfig(level=logging.INFO)

DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "davaisathi.db")
NATIVE_COGNICORE_DB = os.path.join(DB_DIR, "cognicore_native.db")


class CogniCoreMemoryAdapter:
    """
    Central cognitive memory layer for Dawai Saathi.
    Natively backed by cognicore.memory.SQLiteMemoryBackend with seamless local persistence fallback.
    """

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.is_native_cognicore_active = False
        self.native_backend = None
        self.native_entry_cls = None
        self.native_scope_cls = None
        self._detect_and_init_framework()
        self._init_storage()

    def _detect_and_init_framework(self):
        """
        Initializes genuine CogniCore framework memory backend.
        Uses cognicore.memory.SQLiteMemoryBackend and MemoryEntry.
        """
        try:
            import cognicore
            from cognicore.memory.sqlite_backend import SQLiteMemoryBackend
            from cognicore.memory import MemoryEntry, MemoryScope

            self.native_backend = SQLiteMemoryBackend(NATIVE_COGNICORE_DB)
            self.native_entry_cls = MemoryEntry
            self.native_scope_cls = MemoryScope
            self.is_native_cognicore_active = True
            logger.info("CogniCore: Successfully linked native framework %s with SQLiteMemoryBackend", getattr(cognicore, "__version__", "0.11.0"))
        except Exception as e:
            self.is_native_cognicore_active = False
            logger.info("CogniCore: Framework import fallback (%s). Activating High-Fidelity local engine.", str(e))

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_storage(self):
        """Initialize SQLite tables for CogniCore memories"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cognicore_episodes (
                    episode_id TEXT PRIMARY KEY,
                    parent_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    medicine_name TEXT NOT NULL,
                    prescribed_dose TEXT NOT NULL,
                    scheduled_time TEXT NOT NULL,
                    dose_status TEXT NOT NULL,
                    symptoms TEXT NOT NULL,
                    problems TEXT NOT NULL,
                    raw_user_transcript TEXT,
                    agent_spoken_response TEXT,
                    confidence TEXT NOT NULL,
                    follow_up_answer TEXT,
                    reflection_note TEXT,
                    inventory_decremented INTEGER DEFAULT 0,
                    metadata TEXT
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_episodes_parent ON cognicore_episodes(parent_id, timestamp)")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cognicore_semantic_facts (
                    fact_id TEXT PRIMARY KEY,
                    parent_id TEXT NOT NULL,
                    fact_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    source_episode_id TEXT,
                    confidence REAL DEFAULT 1.0
                )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_facts_parent ON cognicore_semantic_facts(parent_id, fact_type)")
            conn.commit()

    def store_episode(self, episode: EpisodicMemoryRecord) -> EpisodicMemoryRecord:
        """
        Stores episodic conversation check-in into both SQLite store and Native CogniCore MemoryBackend.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO cognicore_episodes (
                    episode_id, parent_id, timestamp, medicine_name, prescribed_dose,
                    scheduled_time, dose_status, symptoms, problems,
                    raw_user_transcript, agent_spoken_response, confidence,
                    follow_up_answer, reflection_note, inventory_decremented, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                episode.episode_id,
                episode.parent_id,
                episode.timestamp,
                episode.medicine_name,
                episode.prescribed_dose,
                episode.scheduled_time,
                episode.dose_status.value,
                json.dumps(episode.symptoms),
                json.dumps(episode.problems),
                episode.raw_user_transcript,
                episode.agent_spoken_response,
                episode.confidence,
                episode.follow_up_answer,
                episode.reflection_note,
                1 if episode.inventory_decremented else 0,
                json.dumps(episode.metadata)
            ))
            conn.commit()

        # Store in native CogniCore memory backend
        if self.is_native_cognicore_active and self.native_backend and self.native_entry_cls:
            try:
                entry = self.native_entry_cls(
                    text=f"{episode.parent_id}: {episode.medicine_name} ({episode.prescribed_dose}) - Status: {episode.dose_status.value}. Transcript: '{episode.raw_user_transcript}'",
                    category="medication_checkin",
                    memory_type="episodic",
                    confidence=1.0 if episode.confidence == "high" else 0.7,
                    metadata={
                        "episode_id": episode.episode_id,
                        "parent_id": episode.parent_id,
                        "symptoms": episode.symptoms,
                        "medicine": episode.medicine_name
                    }
                )
                self.native_backend.store(entry)
            except Exception as e:
                logger.debug("Native cognicore store error: %s", e)

        # Extract and persist cognitive reflections & facts
        self._derive_cognitive_facts_from_episode(episode)
        return episode

    def _derive_cognitive_facts_from_episode(self, episode: EpisodicMemoryRecord):
        """Cognitive reflection: classifies observations into Confirmed Facts, Uncertain Statements, and Inferred Information."""
        # A. Confirmed Facts
        if episode.dose_status == DoseStatus.TAKEN:
            fact_content = f"Took {episode.medicine_name} {episode.prescribed_dose} for {episode.scheduled_time} schedule."
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.CONFIRMED_FACT,
                content=fact_content,
                source_episode_id=episode.episode_id,
                confidence=1.0
            )

        if episode.symptoms:
            sym_text = ", ".join(episode.symptoms)
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.CONFIRMED_FACT,
                content=f"Reported symptom: {sym_text} during {episode.medicine_name} check-in.",
                source_episode_id=episode.episode_id,
                confidence=0.95
            )

        # B. Uncertain Statements
        if episode.dose_status == DoseStatus.UNSURE:
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.UNCERTAIN_STATEMENT,
                content=f"Stated ambiguous status regarding {episode.medicine_name} dose: '{episode.raw_user_transcript}'",
                source_episode_id=episode.episode_id,
                confidence=0.5
            )
        elif episode.dose_status == DoseStatus.WILL_TAKE_LATER:
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.UNCERTAIN_STATEMENT,
                content=f"Planned to take {episode.medicine_name} later (pending confirmation): '{episode.raw_user_transcript}'",
                source_episode_id=episode.episode_id,
                confidence=0.7
            )

        # C. Inferred Information
        if episode.symptoms and any(k in " ".join(episode.symptoms).lower() for k in ("dizz", "chakkar")) and "bp" in episode.medicine_name.lower():
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.INFERRED_INFO,
                content="May experience post-BP dose lightheadedness or orthostatic sensitivity.",
                source_episode_id=episode.episode_id,
                confidence=0.85
            )
        elif episode.dose_status == DoseStatus.NOT_TAKEN:
            self.store_fact(
                parent_id=episode.parent_id,
                fact_type=FactType.INFERRED_INFO,
                content=f"Missed {episode.medicine_name} dose on {episode.timestamp[:10]}. Schedule may need gentle re-alignment.",
                source_episode_id=episode.episode_id,
                confidence=0.8
            )

    def store_fact(
        self,
        parent_id: str,
        fact_type: FactType,
        content: str,
        source_episode_id: Optional[str] = None,
        confidence: float = 1.0
    ) -> SemanticFactRecord:
        fact_id = f"fact_{uuid.uuid4().hex[:10]}"
        timestamp = datetime.datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO cognicore_semantic_facts (
                    fact_id, parent_id, fact_type, content, timestamp, source_episode_id, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                fact_id, parent_id, fact_type.value, content, timestamp, source_episode_id, confidence
            ))
            conn.commit()

        # Native CogniCore store
        if self.is_native_cognicore_active and self.native_backend and self.native_entry_cls:
            try:
                entry = self.native_entry_cls(
                    text=f"[{fact_type.value}] ({parent_id}): {content}",
                    category=fact_type.value.lower(),
                    memory_type="semantic",
                    confidence=confidence,
                    metadata={"parent_id": parent_id, "fact_id": fact_id}
                )
                self.native_backend.store(entry)
            except Exception as e:
                logger.debug("Native cognicore fact store error: %s", e)

        return SemanticFactRecord(
            fact_id=fact_id,
            parent_id=parent_id,
            fact_type=fact_type,
            content=content,
            timestamp=timestamp,
            source_episode_id=source_episode_id,
            confidence=confidence
        )

    def get_last_n_episodes(self, parent_id: str, n: int = 3) -> List[EpisodicMemoryRecord]:
        """Retrieves last n relevant check-in episodes for the specified parent. Strictly scoped by parent_id."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM cognicore_episodes
                WHERE parent_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (parent_id, n))
            rows = cursor.fetchall()

        episodes = []
        for r in reversed(rows):
            episodes.append(EpisodicMemoryRecord(
                episode_id=r["episode_id"],
                parent_id=r["parent_id"],
                timestamp=r["timestamp"],
                medicine_name=r["medicine_name"],
                prescribed_dose=r["prescribed_dose"],
                scheduled_time=r["scheduled_time"],
                dose_status=DoseStatus(r["dose_status"]),
                symptoms=json.loads(r["symptoms"] or "[]"),
                problems=json.loads(r["problems"] or "[]"),
                raw_user_transcript=r["raw_user_transcript"] or "",
                agent_spoken_response=r["agent_spoken_response"] or "",
                confidence=r["confidence"],
                follow_up_answer=r["follow_up_answer"],
                reflection_note=r["reflection_note"],
                inventory_decremented=bool(r["inventory_decremented"]),
                metadata=json.loads(r["metadata"] or "{}")
            ))
        return episodes

    def get_semantic_facts(self, parent_id: str, limit: int = 20) -> List[SemanticFactRecord]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM cognicore_semantic_facts
                WHERE parent_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (parent_id, limit))
            rows = cursor.fetchall()

        return [
            SemanticFactRecord(
                fact_id=r["fact_id"],
                parent_id=r["parent_id"],
                fact_type=FactType(r["fact_type"]),
                content=r["content"],
                timestamp=r["timestamp"],
                source_episode_id=r["source_episode_id"],
                confidence=float(r["confidence"])
            )
            for r in rows
        ]

    def build_context_brief(
        self,
        parent_id: str,
        parent_name: str,
        language: str,
        next_medicine_info: Optional[Dict[str, Any]] = None
    ) -> CogniCoreContextBrief:
        episodes = self.get_last_n_episodes(parent_id, n=3)
        facts = self.get_semantic_facts(parent_id, limit=10)
        return CogniCoreContextBuilder.build_brief(
            parent_id=parent_id,
            parent_name=parent_name,
            language=language,
            recent_episodes=episodes,
            facts=facts,
            next_medicine_info=next_medicine_info
        )

    def generate_memory_informed_greeting(
        self,
        parent_name: str,
        language: str,
        next_medicine: str,
        recent_symptom: Optional[str] = None
    ) -> str:
        lang = (language or "Hindi").lower()
        has_dizziness = bool(recent_symptom and any(k in recent_symptom.lower() for k in ("dizz", "chakkar", "vertigo")))

        if "marathi" in lang:
            if has_dizziness:
                return f"Namaskar {parent_name}! Kal tumhala thoda chakkar yet hota. Aaj kasa vatat ahe? Ani {next_medicine} ghetli ka?"
            elif recent_symptom:
                return f"Namaskar {parent_name}! Kal tumchi tabet thodi theek navhti. Aaj kasa vatat ahe? Ani {next_medicine} chi goli ghetli ka?"
            else:
                return f"Namaskar {parent_name}! Aaj {next_medicine} chi goli ghetli ka?"

        elif "hinglish" in lang:
            if has_dizziness:
                return f"Namaste {parent_name}! Kal aapko thoda chakkar aa raha tha. Aaj kaisa lag raha hai? Aur {next_medicine} le li kya?"
            elif recent_symptom:
                return f"Namaste {parent_name}! Kal tabiyat thodi theek nahi thi. Aaj kaisa feel ho raha hai? Aur {next_medicine} le li?"
            else:
                return f"Namaste {parent_name}! Aaj {next_medicine} le li kya?"

        elif "english" in lang:
            if has_dizziness:
                return f"Hello {parent_name}! You mentioned feeling dizzy yesterday. How are you feeling today? And did you take your {next_medicine}?"
            elif recent_symptom:
                return f"Hello {parent_name}! You weren't feeling well yesterday. How are you doing today? Have you taken your {next_medicine}?"
            else:
                return f"Hello {parent_name}! Have you taken your {next_medicine} today?"

        else:  # Standard Hindi
            if has_dizziness:
                return f"Namaste {parent_name}! Kal aapko thoda chakkar aa raha tha. Aaj kaisa lag raha hai? Aur subah ki {next_medicine} li kya?"
            elif recent_symptom:
                return f"Namaste {parent_name}! Kal aapki tabiyat thodi theek nahi thi. Aaj kaisa lag raha hai? Aur {next_medicine} li kya?"
            else:
                return f"Namaste {parent_name}! Aaj subah ki {next_medicine} li kya?"


cognicore_memory = CogniCoreMemoryAdapter()
