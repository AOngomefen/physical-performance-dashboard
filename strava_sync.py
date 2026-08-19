"""
Strava ingestion scaffold.

Handles: OAuth2 (auth URL + code exchange + refresh), paginated activity
fetching, normalization into the `activities` table schema, and upsert
by (source_id, external_id).

This is scaffold code — the OAuth flow, pagination, and upsert logic are
wired up, but running it live requires your own Strava API app credentials
in .env (STRAVA_CLIENT_ID / STRAVA_CLIENT_SECRET / STRAVA_REFRESH_TOKEN).

TODOs are marked inline. Nothing here has been run against a live account.
"""

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

STRAVA_CLIENT_ID = os.getenv("STRAVA_CLIENT_ID")
STRAVA_CLIENT_SECRET = os.getenv("STRAVA_CLIENT_SECRET")
STRAVA_REFRESH_TOKEN = os.getenv("STRAVA_REFRESH_TOKEN")
DB_PATH = Path(os.getenv("DB_PATH", "./data/performance.db"))

AUTH_URL = "https://www.strava.com/oauth/authorize"
TOKEN_URL = "https://www.strava.com/oauth/token"
ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"

# TODO: narrow this down once you decide whether non-running activity types
# (e.g. WeightTraining, if you ever log strength on Strava) should also
# land in `activities`, or stay Apple-Health-only. Leaving both in for now.
RUNNING_TYPES = {"Run", "TrailRun", "VirtualRun"}


# ------------------------------------------------------------
# OAuth2
# ------------------------------------------------------------

def build_auth_url(redirect_uri: str, scope: str = "activity:read_all") -> str:
    """One-time step: visit this URL, authorize, and capture the `code`
    query param Strava redirects back with."""
    return (
        f"{AUTH_URL}?client_id={STRAVA_CLIENT_ID}"
        f"&redirect_uri={redirect_uri}"
        f"&response_type=code&approval_prompt=auto&scope={scope}"
    )


def exchange_code_for_tokens(code: str) -> dict:
    """One-time step: trade the authorization code for an initial
    access_token / refresh_token pair. Save the refresh_token to .env
    as STRAVA_REFRESH_TOKEN — you won't need this function again after."""
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
        },
    )
    resp.raise_for_status()
    return resp.json()


def refresh_access_token() -> str:
    """Every sync run: exchange the long-lived refresh_token for a fresh
    short-lived access_token (Strava access tokens expire in ~6 hours)."""
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": STRAVA_CLIENT_ID,
            "client_secret": STRAVA_CLIENT_SECRET,
            "refresh_token": STRAVA_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


# ------------------------------------------------------------
# Fetch
# ------------------------------------------------------------

def fetch_all_activities(access_token: str, after: int | None = None) -> list[dict]:
    """Paginated fetch of all activities, optionally filtered to after
    a given unix timestamp (for incremental syncs)."""
    headers = {"Authorization": f"Bearer {access_token}"}
    all_activities = []
    page = 1
    per_page = 100

    while True:
        params = {"page": page, "per_page": per_page}
        if after:
            params["after"] = after

        resp = requests.get(ACTIVITIES_URL, headers=headers, params=params)
        resp.raise_for_status()
        batch = resp.json()

        if not batch:
            break

        all_activities.extend(batch)
        page += 1
        time.sleep(0.2)  # stay well under Strava's rate limits

    return all_activities


# ------------------------------------------------------------
# Normalize
# ------------------------------------------------------------

def normalize(raw: dict) -> dict:
    """Map a raw Strava activity payload onto the `activities` schema."""
    distance_m = raw.get("distance")  # meters
    moving_time_s = raw.get("moving_time")

    avg_pace_sec_per_km = None
    if distance_m and moving_time_s and distance_m > 0:
        avg_pace_sec_per_km = moving_time_s / (distance_m / 1000)

    return {
        "external_id": str(raw["id"]),
        "activity_type": raw.get("type", "run").lower(),
        "name": raw.get("name"),
        "started_at": raw.get("start_date_local"),
        "duration_seconds": moving_time_s,
        "distance_meters": distance_m,
        "avg_pace_sec_per_km": avg_pace_sec_per_km,
        "avg_heart_rate": raw.get("average_heartrate"),
        "max_heart_rate": raw.get("max_heartrate"),
        # TODO: Strava only exposes VO2max/HR-zone breakdowns on some
        # subscription tiers via a separate /activities/{id}/zones call.
        # Left null here; fill in with a follow-up per-activity call if
        # your account has access.
        "vo2max_estimate": None,
        "calories": raw.get("calories"),
        "elevation_gain_m": raw.get("total_elevation_gain"),
        "raw_json": str(raw),
    }


# ------------------------------------------------------------
# Upsert
# ------------------------------------------------------------

def get_source_id(conn: sqlite3.Connection, name: str = "strava") -> int:
    row = conn.execute("SELECT id FROM sources WHERE name = ?", (name,)).fetchone()
    if row is None:
        raise RuntimeError(f"Source '{name}' not found — run init_db first.")
    return row[0]


def upsert_activities(conn: sqlite3.Connection, activities: list[dict]) -> None:
    source_id = get_source_id(conn)
    now = datetime.now(timezone.utc).isoformat()

    for act in activities:
        norm = normalize(act)

        # TODO: decide whether to keep all Strava activity types or
        # filter to RUNNING_TYPES only, per the original running-only
        # scope note before the project broadened. Currently keeping all.
        conn.execute(
            """
            INSERT INTO activities (
                source_id, external_id, activity_type, name, started_at,
                duration_seconds, distance_meters, avg_pace_sec_per_km,
                avg_heart_rate, max_heart_rate, vo2max_estimate,
                calories, elevation_gain_m, raw_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (source_id, external_id) DO UPDATE SET
                name = excluded.name,
                duration_seconds = excluded.duration_seconds,
                distance_meters = excluded.distance_meters,
                avg_pace_sec_per_km = excluded.avg_pace_sec_per_km,
                avg_heart_rate = excluded.avg_heart_rate,
                max_heart_rate = excluded.max_heart_rate,
                calories = excluded.calories,
                elevation_gain_m = excluded.elevation_gain_m,
                raw_json = excluded.raw_json,
                updated_at = excluded.updated_at
            """,
            (
                source_id, norm["external_id"], norm["activity_type"], norm["name"],
                norm["started_at"], norm["duration_seconds"], norm["distance_meters"],
                norm["avg_pace_sec_per_km"], norm["avg_heart_rate"], norm["max_heart_rate"],
                norm["vo2max_estimate"], norm["calories"], norm["elevation_gain_m"],
                norm["raw_json"], now, now,
            ),
        )

    conn.commit()


# ------------------------------------------------------------
# Entry point
# ------------------------------------------------------------

def run_sync(after: int | None = None) -> None:
    if not (STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET and STRAVA_REFRESH_TOKEN):
        raise RuntimeError(
            "Missing Strava credentials. Fill in STRAVA_CLIENT_ID, "
            "STRAVA_CLIENT_SECRET, and STRAVA_REFRESH_TOKEN in .env "
            "(see build_auth_url / exchange_code_for_tokens for the "
            "one-time setup flow)."
        )

    access_token = refresh_access_token()
    raw_activities = fetch_all_activities(access_token, after=after)

    conn = sqlite3.connect(DB_PATH)
    try:
        upsert_activities(conn, raw_activities)
    finally:
        conn.close()

    print(f"Synced {len(raw_activities)} activities from Strava.")


if __name__ == "__main__":
    # TODO: pass `after=<unix timestamp>` once you want incremental
    # syncs instead of a full history pull each run.
    run_sync()
