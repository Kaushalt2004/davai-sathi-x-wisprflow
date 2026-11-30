"""Copy every Dawai Saathi table from one Supabase Postgres database to another.

Used to move the data to a project in a closer region (e.g. Mumbai, ap-south-1).

    1. Put the new project's *session pooler* connection string in .env as SUPABASE_DB_URL_NEW
       (Supabase dashboard -> Connect -> Session pooler, port 5432). Keep SUPABASE_DB_URL as the old one.
    2. Run:  .venv\\Scripts\\python.exe scripts\\migrate_db.py
    3. When the counts match, replace SUPABASE_DB_URL with the new string and restart the backend.

The old database is only read, never changed. The new one must be empty (use --force to append anyway).
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dawai  # noqa: E402,F401  (loads .env)
from dawai import db  # noqa: E402

import psycopg  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402


def connect(url):
    conn = psycopg.connect(url, connect_timeout=15, row_factory=dict_row, prepare_threshold=None)
    conn.execute("SET search_path TO dawai_private, pg_catalog")
    return conn


def host(url):
    return re.sub(r"//[^@]*@", "//", url).split("?")[0]


def main():
    old_url = os.getenv("SUPABASE_DB_URL", "").strip()
    new_url = os.getenv("SUPABASE_DB_URL_NEW", "").strip()
    if not old_url or not new_url:
        sys.exit("Set SUPABASE_DB_URL (old) and SUPABASE_DB_URL_NEW (new) in .env first.")
    if old_url == new_url:
        sys.exit("SUPABASE_DB_URL_NEW is the same as SUPABASE_DB_URL.")
    print("from", host(old_url))
    print("to  ", host(new_url))

    # Create the schema and tables in the new database with the app's own setup code.
    os.environ["SUPABASE_DB_URL"] = new_url
    db.init()
    db.close_pool()

    tables = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", db.SCHEMA)  # already in foreign-key order
    with connect(old_url) as old, connect(new_url) as new:
        existing = new.execute("SELECT count(*) AS n FROM parents").fetchone()["n"]
        if existing and "--force" not in sys.argv:
            sys.exit(f"The new database already has {existing} household(s). Re-run with --force to append.")
        for table in tables:
            rows = old.execute(f"SELECT * FROM {table}").fetchall()
            if rows:
                columns = list(rows[0].keys())
                identity = {r["column_name"] for r in new.execute(
                    """SELECT column_name FROM information_schema.columns
                       WHERE table_schema='dawai_private' AND table_name=%s AND is_identity='YES'""", (table,))}
                override = " OVERRIDING SYSTEM VALUE" if identity else ""
                sql = (f"INSERT INTO {table} ({','.join(columns)}){override} VALUES "
                       f"({','.join(['%s'] * len(columns))}) ON CONFLICT DO NOTHING")
                with new.cursor() as cur:
                    cur.executemany(sql, [tuple(r[c] for c in columns) for r in rows])
                for column in identity:  # continue numbering after the copied ids
                    new.execute(f"SELECT setval(pg_get_serial_sequence('dawai_private.{table}', %s), "
                                f"GREATEST((SELECT max({column}) FROM {table}), 1))", (column,))
            copied = new.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
            print(f"  {table:<15} {len(rows):>6} -> {copied:>6}")
        new.commit()
    print("Done. Now set SUPABASE_DB_URL to the new connection string and restart the backend.")


if __name__ == "__main__":
    main()
