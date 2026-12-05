# Local Setup & Verification Guide

## Prerequisites (Verified on Windows)
- Python 3.13.3 (`py -3.13`)
- Node.js 24.9.0 / npm 11.6.1 (used in later frontend milestones)
- Git 2.51.0

## Backend Setup (Milestone 1)

```powershell
# 1. Create and activate the virtual environment
py -3.13 -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Copy environment template (never commit .env)
Copy-Item .env.example .env

# 4. Run Alembic database migrations (creates career_intelligence.db)
cd backend
..\backend\.venv\Scripts\python.exe -m alembic upgrade head
cd ..
```

## Running Tests

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

## Running the FastAPI Server

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Key Milestone 1 Endpoints:
- `GET /health` — Health & DB check
- `GET /api/v1/sources` — Configured job sources and board tokens
- `POST /api/v1/discovery/run` — Trigger multi-source discovery (`sources`, optional `keywords`, `locations`)
- `GET /api/v1/jobs` — Query normalized, deduplicated opportunities (with country eligibility & source attribution)
- `GET /api/v1/jobs/{job_id}` — Fetch single opportunity details
