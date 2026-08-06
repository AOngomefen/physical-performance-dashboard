# Physical Performance Dashboard

A personal physical performance tracker that syncs running data (Strava, Apple Health, Nike Run Club) and body metrics (weight, body composition via Fitdays smart scale) into one unified, queryable SQLite database.

## Goals

- Aggregate activity and body composition data from multiple sources into a single schema
- Preserve source-specific raw data alongside normalized fields
- Support ad-hoc analysis and dashboarding on top of one local database
- Keep credentials and personal data out of version control

## Data Sources

| Source | Data Type | Status |
|---|---|---|
| Strava | Running activities | In progress |
| Apple Health | Running activities | Planned |
| Nike Run Club | Running activities | Planned |
| Fitdays | Weight / body composition | Planned |

## Project Structure

```
physical-performance-dashboard/
├── src/
│   ├── db/            # Schema definitions, migrations
│   ├── sync/           # Per-source ingestion scripts (Strava, Apple Health, Nike Run Club, Fitdays)
│   └── utils/           # Shared helpers (normalization, upsert logic, etc.)
├── docs/                # Notes, schema diagrams, API references
├── data/                # Local DB and raw exports (gitignored)
├── tests/               # Test suite
├── .env.example         # Template for required environment variables
├── requirements.txt
├── .gitignore
└── LICENSE
```

## Setup

```bash
git clone https://github.com/AOngomefen/physical-performance-dashboard.git
cd physical-performance-dashboard
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then fill in your credentials
```

## Status

Early scaffolding stage. Schema and Strava ingestion are the current focus (Phase 1). Apple Health, Nike Run Club, and Fitdays scale ingestion are planned as subsequent phases.

## License

MIT — see [LICENSE](LICENSE).
