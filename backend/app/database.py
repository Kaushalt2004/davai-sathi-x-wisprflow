"""
SQLite Database Layer for Dawai Saathi
Provides atomic operations, exact prescription preservation,
and shared storage for both Web and Mobile platforms.
"""

import os
import sqlite3
import json
import datetime
from typing import List, Optional, Dict, Any

DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "davaisathi.db")


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initializes all persistent tables"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Parents
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parents (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                age INTEGER NOT NULL,
                preferred_language TEXT NOT NULL,
                contact_phone TEXT NOT NULL,
                caregiver_name TEXT NOT NULL,
                caregiver_phone TEXT NOT NULL,
                caregiver_relationship TEXT NOT NULL,
                emergency_phone TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL
            )
        """)

        # Medicines (Caregiver entered exact prescriptions)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS medicines (
                id TEXT PRIMARY KEY,
                parent_id TEXT NOT NULL,
                name TEXT NOT NULL,
                prescribed_dose TEXT NOT NULL,
                schedule_time_of_day TEXT NOT NULL,
                exact_scheduled_time TEXT NOT NULL,
                remaining_pills INTEGER NOT NULL,
                refill_threshold INTEGER DEFAULT 5,
                instructions TEXT,
                last_taken_timestamp TEXT,
                last_status TEXT,
                FOREIGN KEY (parent_id) REFERENCES parents(id)
            )
        """)

        # Adherence 7-Day History
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS adherence_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                parent_id TEXT NOT NULL,
                medicine_id TEXT NOT NULL,
                medicine_name TEXT NOT NULL,
                prescribed_dose TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                actual_confirmation_time TEXT,
                status TEXT NOT NULL,
                symptoms TEXT,
                notes TEXT
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_adherence_parent_date ON adherence_history(parent_id, date)")

        # Alerts
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id TEXT PRIMARY KEY,
                parent_id TEXT NOT NULL,
                parent_name TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                acknowledged INTEGER DEFAULT 0,
                emergency_contacted INTEGER DEFAULT 0
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_alerts_parent ON alerts(parent_id, timestamp)")

        # Check-in Sessions
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS checkin_sessions (
                session_id TEXT PRIMARY KEY,
                parent_id TEXT NOT NULL,
                medicine_id TEXT,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                user_transcript TEXT,
                agent_response TEXT,
                symptoms TEXT,
                confidence TEXT,
                is_emergency INTEGER DEFAULT 0
            )
        """)

        conn.commit()


# --- Database Access Methods ---

def get_parent_by_id(parent_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM parents WHERE id = ?", (parent_id,)).fetchone()
        return dict(row) if row else None


def get_all_parents() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM parents ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def get_medicines_for_parent(parent_id: str) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM medicines WHERE parent_id = ? ORDER BY exact_scheduled_time ASC",
            (parent_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_medicine_by_id(medicine_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
        return dict(row) if row else None


def update_medicine_inventory(medicine_id: str, decrement_by: int = 1) -> Optional[int]:
    """
    Safely decrements remaining pill count by exactly prescribed dose (usually 1).
    Ensures remaining pills does not drop below 0.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        med = cursor.execute("SELECT remaining_pills FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
        if not med:
            return None
        current = med["remaining_pills"]
        new_count = max(0, current - decrement_by)
        cursor.execute(
            "UPDATE medicines SET remaining_pills = ?, last_taken_timestamp = ? WHERE id = ?",
            (new_count, datetime.datetime.now().isoformat(), medicine_id)
        )
        conn.commit()
        return new_count


def record_adherence(
    date: str,
    parent_id: str,
    medicine_id: str,
    medicine_name: str,
    prescribed_dose: str,
    scheduled_time: str,
    actual_confirmation_time: Optional[str],
    status: str,
    symptoms: List[str],
    notes: Optional[str] = None
):
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO adherence_history (
                date, parent_id, medicine_id, medicine_name, prescribed_dose,
                scheduled_time, actual_confirmation_time, status, symptoms, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            date, parent_id, medicine_id, medicine_name, prescribed_dose,
            scheduled_time, actual_confirmation_time, status, json.dumps(symptoms), notes
        ))
        conn.commit()


def get_seven_day_adherence(parent_id: str) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM adherence_history
            WHERE parent_id = ?
            ORDER BY date DESC, scheduled_time ASC
            LIMIT 30
        """, (parent_id,)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["symptoms"] = json.loads(d["symptoms"] or "[]")
            result.append(d)
        return result


def create_alert(
    parent_id: str,
    parent_name: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    emergency_contacted: bool = False
) -> Dict[str, Any]:
    alert_id = f"alert_{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}_{os.urandom(2).hex()}"
    ts = datetime.datetime.now().isoformat()
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO alerts (
                id, parent_id, parent_name, alert_type, severity, title, message, timestamp, acknowledged, emergency_contacted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """, (
            alert_id, parent_id, parent_name, alert_type, severity, title, message, ts, 1 if emergency_contacted else 0
        ))
        conn.commit()
    return {
        "id": alert_id,
        "parent_id": parent_id,
        "parent_name": parent_name,
        "alert_type": alert_type,
        "severity": severity,
        "title": title,
        "message": message,
        "timestamp": ts,
        "acknowledged": False,
        "emergency_contacted": emergency_contacted
    }


def get_alerts_for_parent(parent_id: str, limit: int = 15) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM alerts
            WHERE parent_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (parent_id, limit)).fetchall()
        return [dict(r) for r in rows]


def acknowledge_alert(alert_id: str):
    with get_db_connection() as conn:
        conn.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ?", (alert_id,))
        conn.commit()
