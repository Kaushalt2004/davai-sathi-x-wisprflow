"""Transactional storage on Supabase Postgres or local SQLite."""
import hashlib
import os
import secrets
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
# On Vercel only /tmp is writable (set SUPABASE_DB_URL there for real, lasting data).
_DEFAULT_DB = Path("/tmp/dawai.sqlite3") if os.getenv("VERCEL") else Path(__file__).resolve().parents[1] / "data" / "dawai.sqlite3"
DB_PATH = Path(os.getenv("DAWAI_DB", _DEFAULT_DB))
SCHEMA = """
CREATE TABLE IF NOT EXISTS parents (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, age INTEGER, language TEXT NOT NULL,
 phone TEXT NOT NULL DEFAULT '', caregiver_name TEXT NOT NULL, caregiver_phone TEXT NOT NULL DEFAULT '',
 demo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('parent','caregiver')), parent_id TEXT NOT NULL REFERENCES parents(id)
);
CREATE TABLE IF NOT EXISTS sessions (
 digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_limits (
 key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
 digest TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 role TEXT NOT NULL, expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS medicines (
 id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 name TEXT NOT NULL, dose TEXT NOT NULL, time TEXT NOT NULL, period TEXT NOT NULL,
 pills INTEGER NOT NULL, remaining INTEGER NOT NULL, threshold INTEGER NOT NULL,
 active INTEGER NOT NULL DEFAULT 1, revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS doses (
 id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 medicine_id TEXT NOT NULL REFERENCES medicines(id), day TEXT NOT NULL, time TEXT NOT NULL,
 name TEXT NOT NULL, dose TEXT NOT NULL, pills INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'PENDING', confirmed_at TEXT, symptoms TEXT NOT NULL DEFAULT '[]',
 notes TEXT NOT NULL DEFAULT '', inventory_applied INTEGER NOT NULL DEFAULT 0,
 UNIQUE(medicine_id, day, time)
);
CREATE TABLE IF NOT EXISTS schedules (
 medicine_id TEXT NOT NULL REFERENCES medicines(id), name TEXT NOT NULL, dose TEXT NOT NULL,
 time TEXT NOT NULL, pills INTEGER NOT NULL, start_day TEXT NOT NULL, end_day TEXT,
 PRIMARY KEY(medicine_id,start_day)
);
CREATE INDEX IF NOT EXISTS dose_parent_day ON doses(parent_id, day);
CREATE TABLE IF NOT EXISTS checkins (
 id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 dose_id TEXT REFERENCES doses(id), started_at TEXT NOT NULL,
 stage TEXT NOT NULL, silences INTEGER NOT NULL DEFAULT 0, unclear INTEGER NOT NULL DEFAULT 0,
 prompt TEXT NOT NULL, requested INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 0,
 language TEXT
);
CREATE INDEX IF NOT EXISTS checkin_parent ON checkins(parent_id, stage);
CREATE TABLE IF NOT EXISTS episodes (
 id INTEGER PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 checkin_id TEXT REFERENCES checkins(id), dose_id TEXT REFERENCES doses(id),
 created_at TEXT NOT NULL, kind TEXT NOT NULL, transcript TEXT NOT NULL,
 status TEXT, symptoms TEXT NOT NULL, certainty TEXT NOT NULL,
 reply TEXT NOT NULL, demo INTEGER NOT NULL DEFAULT 0, problems TEXT NOT NULL DEFAULT '[]',
 cognitive_metadata TEXT
);
CREATE INDEX IF NOT EXISTS episode_parent_time ON episodes(parent_id, created_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS turn_responses (
 checkin_id TEXT NOT NULL REFERENCES checkins(id), request_id TEXT NOT NULL,
 response TEXT NOT NULL, PRIMARY KEY(checkin_id, request_id)
);
CREATE TABLE IF NOT EXISTS alerts (
 id INTEGER PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id),
 kind TEXT NOT NULL, severity TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
 dedupe TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0, UNIQUE(parent_id, dedupe)
);
CREATE TABLE IF NOT EXISTS devices (
 token TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS spoken (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL, text TEXT NOT NULL, language TEXT NOT NULL, expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS voice_turns (
 id INTEGER PRIMARY KEY, parent_id TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS voice_turns_parent_time ON voice_turns(parent_id, created_at DESC);
CREATE TABLE IF NOT EXISTS deliveries (
 id INTEGER PRIMARY KEY, token TEXT NOT NULL REFERENCES devices(token) ON DELETE CASCADE,
 kind TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, next_at TEXT NOT NULL,
 ticket TEXT, state TEXT NOT NULL DEFAULT 'queued'
);
"""
UPDATES = (
    ("checkins", "revision", "INTEGER NOT NULL DEFAULT 0"),
    ("checkins", "language", "TEXT"),
    ("medicines", "revision", "INTEGER NOT NULL DEFAULT 0"),
    ("episodes", "problems", "TEXT NOT NULL DEFAULT '[]'"),
    ("episodes", "cognitive_metadata", "TEXT"),
)


class PostgresConnection:
    random_id_sql = "replace(gen_random_uuid()::text, '-', '')"

    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, parameters=()):
        if parameters:
            return self.connection.execute(sql.replace("?", "%s"), parameters)
        return self.connection.execute(sql)


def postgres_url():
    return os.getenv("SUPABASE_DB_URL", "").strip()


def provider():
    return "supabase-postgres" if postgres_url() else "sqlite"


def duplicate_key(exc):
    return getattr(exc, "sqlstate", None) == "23505" or getattr(exc, "sqlite_errorcode", None) in {
        sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY, sqlite3.SQLITE_CONSTRAINT_UNIQUE,
    }


_pool = None
_pool_lock = threading.Lock()


def postgres_pool():
    """Warm, reused connections. Opening a fresh TLS session to Supabase costs seconds per request
    (the database is in another region), so connections are kept open and checked before use."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                from psycopg.conninfo import conninfo_to_dict
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool

                url = postgres_url()
                sslmode = conninfo_to_dict(url).get("sslmode", "require")
                _pool = ConnectionPool(
                    url, min_size=int(os.getenv("DAWAI_DB_POOL_MIN", "2")), max_size=int(os.getenv("DAWAI_DB_POOL_MAX", "8")),
                    kwargs={"connect_timeout": 10, "sslmode": sslmode, "row_factory": dict_row, "prepare_threshold": None},
                    configure=_configure, check=ConnectionPool.check_connection, max_idle=240, max_lifetime=1800, timeout=20,
                    name="dawai", open=True)
    return _pool


def _configure(conn):
    # Session pooler (port 5432) keeps the session, so set the schema once per connection
    # instead of once per request: one fewer round trip to the database on every call.
    conn.autocommit = True
    conn.execute("SET search_path TO dawai_private, pg_catalog")
    conn.autocommit = False


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def postgres_transaction(write=False):
    with postgres_pool().connection() as raw:
        if write:
            # The SQLite backend serializes writes too. Keep check-in and inventory
            # updates atomic even when several API processes share the same database.
            raw.execute("SELECT pg_advisory_xact_lock(604992604)")
        yield PostgresConnection(raw)


def now():
    return datetime.now(timezone.utc)


def today():
    return now().astimezone(IST).date()


def stamp():
    return now().isoformat()


def identifier():
    return secrets.token_hex(16)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    encoded = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 * 1024**2)
    return salt + "$" + encoded.hex()


def check_password(password, stored):
    return secrets.compare_digest(password_hash(password, stored.split("$")[0]), stored)


@contextmanager
def transaction(write=False):
    if postgres_url():
        with postgres_transaction(write) as conn:
            yield conn
        return
    with closing(sqlite3.connect(DB_PATH, timeout=15)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn


def init():
    if postgres_url():
        with postgres_transaction(write=True) as conn:
            conn.execute("CREATE SCHEMA IF NOT EXISTS dawai_private")
            conn.execute("REVOKE ALL ON SCHEMA dawai_private FROM PUBLIC")
            roles = conn.execute("""SELECT rolname FROM pg_roles
                                    WHERE rolname IN ('anon','authenticated','service_role')""")
            for row in roles:
                conn.execute('REVOKE ALL ON SCHEMA dawai_private FROM "' + row["rolname"] + '"')
            schema = SCHEMA.replace("id INTEGER PRIMARY KEY,", "id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,")
            for statement in schema.split(";"):
                if statement.strip():
                    conn.execute(statement)
            for table, name, declaration in UPDATES:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {declaration}")
        return
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with transaction() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        for table, name, declaration in UPDATES:
            if name not in {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")


def session(conn, user_id):
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires<=?", (stamp(),))
    conn.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), user_id, (now() + timedelta(days=30)).isoformat()))
    return token


def queue(conn, parent_id, role, kind):
    conn.execute(
        """INSERT INTO deliveries(token,kind,next_at)
           SELECT d.token,?,? FROM devices d JOIN users u ON d.user_id=u.id
           WHERE u.parent_id=? AND u.role=?""", (kind, stamp(), parent_id, role),
    )


WHATSAPP_KINDS = {"message", "urgent", "missed", "symptom"}  # alerts worth a WhatsApp, not every info note


def alert(conn, parent_id, kind, severity, message, key):
    cursor = conn.execute(
        """INSERT INTO alerts (parent_id,kind,severity,message,created_at,dedupe)
           VALUES (?,?,?,?,?,?) ON CONFLICT(parent_id,dedupe) DO NOTHING""",
        (parent_id, kind, severity, message, stamp(), key),
    )
    if cursor.rowcount:
        queue(conn, parent_id, "caregiver", kind)
        if kind in WHATSAPP_KINDS or severity == "urgent":
            from . import whatsapp
            if whatsapp.enabled():
                row = conn.execute("SELECT caregiver_phone FROM parents WHERE id=?", (parent_id,)).fetchone()
                prefix = "🚨 URGENT — " if severity == "urgent" else ""
                whatsapp.send_later(row["caregiver_phone"] if row else "", f"{prefix}Dawai Saathi: {message}")
