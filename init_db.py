"""
Initialize (or re-apply) the SQLite schema for the performance dashboard.

Usage:
    python -m src.db.init_db

Reads DB_PATH from .env (defaults to ./data/performance.db).
Safe to run repeatedly — all statements in schema.sql use
CREATE TABLE IF NOT EXISTS / INSERT OR IGNORE.
"""

import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SCHEMA_PATH = Path(__file__).parent / "schema.sql"
DB_PATH = Path(os.getenv("DB_PATH", "./data/performance.db"))


def init_db(db_path: Path = DB_PATH, schema_path: Path = SCHEMA_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)

    schema_sql = schema_path.read_text()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()
        print(f"Schema applied to {db_path}")
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
