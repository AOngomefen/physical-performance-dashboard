-- ============================================================
-- Physical Performance Dashboard — Unified Schema
-- SQLite
-- ============================================================
-- Design notes:
--   * `sources` is a small lookup table, pre-seeded below.
--   * `activities` holds one row per workout/run, normalized fields
--     first, with `raw_json` preserving the untouched source payload
--     so nothing is ever lost to normalization.
--   * `body_metrics` holds one row per scale reading (Fitdays).
--     Kept separate from `activities` since it's a point-in-time
--     measurement, not a session with duration/effort.
--   * `skills` / `skill_ratings` / `playlist_videos` /
--     `workout_recommendations` support the coaching + workout
--     library side of the app (movement library, AI recs, etc).
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- sources: lookup table for where a row of data came from
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,     -- 'strava' | 'apple_health' | 'nike_run_club' | 'fitdays' | 'manual'
    kind        TEXT NOT NULL,            -- 'activity' | 'body_metrics' | 'both'
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO sources (name, kind) VALUES
    ('strava',        'activity'),
    ('apple_health',  'activity'),
    ('nike_run_club', 'activity'),
    ('fitdays',       'body_metrics'),
    ('manual',        'both');           -- gym check-ins, manual logs, etc.

-- ------------------------------------------------------------
-- activities: one row per workout / run / session
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS activities (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id           INTEGER NOT NULL REFERENCES sources(id),
    external_id         TEXT,                 -- source's native activity id (for upsert/dedupe)
    activity_type       TEXT NOT NULL,        -- 'run' | 'strength' | 'sprint_intervals' | 'gym_checkin' | ...
    name                TEXT,
    started_at          TEXT NOT NULL,        -- ISO 8601, local time
    duration_seconds    INTEGER,
    distance_meters     REAL,
    avg_pace_sec_per_km  REAL,
    avg_heart_rate      REAL,
    max_heart_rate      REAL,
    -- VO2 max / effort tracking (planned feature — populated where source provides it,
    -- e.g. Apple Health workout.vo2Max, Strava estimated_vo2max in some plans)
    vo2max_estimate     REAL,
    hr_zone_1_seconds   INTEGER,              -- time-in-zone breakdown, when available
    hr_zone_2_seconds   INTEGER,
    hr_zone_3_seconds   INTEGER,
    hr_zone_4_seconds   INTEGER,
    hr_zone_5_seconds   INTEGER,
    calories            REAL,
    elevation_gain_m    REAL,
    notes               TEXT,
    raw_json            TEXT,                 -- untouched source payload
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (source_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_activities_started_at ON activities(started_at);
CREATE INDEX IF NOT EXISTS idx_activities_source ON activities(source_id);
CREATE INDEX IF NOT EXISTS idx_activities_type ON activities(activity_type);

-- ------------------------------------------------------------
-- body_metrics: one row per Fitdays scale reading
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS body_metrics (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id           INTEGER NOT NULL REFERENCES sources(id),
    external_id         TEXT,                 -- Fitdays reading id, if the export/API provides one
    measured_at         TEXT NOT NULL,        -- ISO 8601
    weight_kg           REAL,
    body_fat_pct        REAL,
    muscle_mass_kg       REAL,
    bone_mass_kg         REAL,
    water_pct           REAL,
    visceral_fat_index  REAL,
    bmr_kcal            REAL,
    bmi                 REAL,
    protein_pct         REAL,
    raw_json            TEXT,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (source_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_body_metrics_measured_at ON body_metrics(measured_at);

-- ------------------------------------------------------------
-- skills: movement / exercise library
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS skills (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,   -- 'Bulgarian Split Squat', 'Kettlebell Swing', ...
    category      TEXT,                   -- 'strength' | 'sprint' | 'mobility' | 'vo2max'
    muscle_group  TEXT,
    equipment     TEXT,
    description   TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- skill_ratings: how a session/skill went (RPE, notes, progression)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS skill_ratings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id      INTEGER NOT NULL REFERENCES skills(id),
    activity_id   INTEGER REFERENCES activities(id),
    rated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    sets          INTEGER,
    reps          INTEGER,
    weight_kg     REAL,
    rpe           REAL,                   -- rate of perceived exertion, 1-10
    notes         TEXT
);

-- ------------------------------------------------------------
-- playlist_videos: reference videos tied to skills (form checks, etc.)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS playlist_videos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id    INTEGER REFERENCES skills(id),
    title       TEXT,
    url         TEXT,
    added_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- workout_recommendations: AI-generated or manually curated suggestions
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workout_recommendations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id        INTEGER REFERENCES skills(id),
    recommended_for TEXT,                 -- 'vo2max' | 'strength' | 'recovery' | 'favorite'
    rationale       TEXT,                 -- why the AI suggested it (recovery state, goal, streak, etc.)
    prescription    TEXT,                 -- e.g. '8x200m @ 95%, 3min rest'
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    dismissed       INTEGER NOT NULL DEFAULT 0
);
