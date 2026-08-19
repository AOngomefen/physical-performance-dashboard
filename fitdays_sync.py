"""
Fitdays ingestion scaffold.

Fitdays doesn't publish a public, documented API the way Strava does —
so this scaffold assumes a CSV export as the ingestion path (most scale
apps in this category, Fitdays included, offer some form of "export my
data" from within the app or a linked web portal). Confirm this before
building further:

    TODO: check the Fitdays app for a data export option (Settings ->
    Export, or similar). If one exists, point FITDAYS_EXPORT_PATH at it
    below and this script should work close to as-is.

    TODO: if no export exists and the only option is scraping the app's
    private API, that's worth a deliberate decision rather than
    reverse-engineering it here — undocumented endpoints can change
    without notice and may violate the app's terms of service. Flagging
    rather than assuming.

Until that's resolved, FITDAYS_EMAIL / FITDAYS_PASSWORD in .env.example
are placeholders — remove them if the export path is what you land on,
since credentials wouldn't be needed for a file-based import.

Expected CSV columns (adjust `COLUMN_MAP` below once you have a real
export to look at):
    date, weight_kg, body_fat_pct, muscle_mass_kg, bone_mass_kg,
    water_pct, visceral_fat, bmr, bmi, protein_pct
"""

import csv
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

FITDAYS_EXPORT_PATH = Path(
    os.getenv("FITDAYS_EXPORT_PATH", "./data/raw/fitdays_export.csv")
)
DB_PATH = Path(os.getenv("DB_PATH", "./data/performance.db"))

# Map source CSV column names -> our normalized field names.
# TODO: update once you have a real Fitdays export to inspect —
# these are best-guess placeholders.
COLUMN_MAP = {
    "date": "measured_at",
    "weight_kg": "weight_kg",
    "body_fat_pct": "body_fat_pct",
    "muscle_mass_kg": "muscle_mass_kg",
    "bone_mass_kg": "bone_mass_kg",
    "water_pct": "water_pct",
    "visceral_fat": "visceral_fat_index",
    "bmr": "bmr_kcal",
    "bmi": "bmi",
    "protein_pct": "protein_pct",
}

NUMERIC_FIELDS = {
    "weight_kg", "body_fat_pct", "muscle_mass_kg", "bone_mass_kg",
    "water_pct", "visceral_fat_index", "bmr_kcal", "bmi", "protein_pct",
}


def parse_csv(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for raw_row in reader:
            norm = {}
            for src_col, dest_field in COLUMN_MAP.items():
                if src_col not in raw_row:
                    continue
                value = raw_row[src_col].strip()
                if not value:
                    continue
                norm[dest_field] = float(value) if dest_field in NUMERIC_FIELDS else value

            # external_id: no natural id in a CSV export, so derive a
            # stable one from the timestamp — good enough for upsert
            # dedupe as long as Fitdays doesn't allow multiple readings
            # in the same minute.
            if "measured_at" in norm:
                norm["external_id"] = norm["measured_at"]
                rows.append(norm)

    return rows


def get_source_id(conn: sqlite3.Connection, name: str = "fitdays") -> int:
    row = conn.execute("SELECT id FROM sources WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise RuntimeError(f"Source '{name}' not found — run init_db first.")
    return row[0]


def upsert_body_metrics(conn: sqlite3.Connection, readings: list[dict]) -> None:
    source_id = get_source_id(conn)

    for r in readings:
        conn.execute(
            """
            INSERT INTO body_metrics (
                source_id, external_id, measured_at, weight_kg, body_fat_pct,
                muscle_mass_kg, bone_mass_kg, water_pct, visceral_fat_index,
                bmr_kcal, bmi, protein_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (source_id, external_id) DO UPDATE SET
                weight_kg = excluded.weight_kg,
                body_fat_pct = excluded.body_fat_pct,
                muscle_mass_kg = excluded.muscle_mass_kg,
                bone_mass_kg = excluded.bone_mass_kg,
                water_pct = excluded.water_pct,
                visceral_fat_index = excluded.visceral_fat_index,
                bmr_kcal = excluded.bmr_kcal,
                bmi = excluded.bmi,
                protein_pct = excluded.protein_pct
            """,
            (
                source_id, r["external_id"], r["measured_at"],
                r.get("weight_kg"), r.get("body_fat_pct"), r.get("muscle_mass_kg"),
                r.get("bone_mass_kg"), r.get("water_pct"), r.get("visceral_fat_index"),
                r.get("bmr_kcal"), r.get("bmi"), r.get("protein_pct"),
            ),
        )

    conn.commit()


def run_sync(path: Path = FITDAYS_EXPORT_PATH) -> None:
    if not path.exists():
        raise FileNotFoundError(
            f"No Fitdays export found at {path}. Export your data from the "
            f"Fitdays app and set FITDAYS_EXPORT_PATH in .env, or update "
            f"COLUMN_MAP above once you've seen the real export format."
        )

    readings = parse_csv(path)

    conn = sqlite3.connect(DB_PATH)
    try:
        upsert_body_metrics(conn, readings)
    finally:
        conn.close()

    print(f"Synced {len(readings)} body composition readings from Fitdays.")


if __name__ == "__main__":
    run_sync()
