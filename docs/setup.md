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


## Phase 3 Setup — OpenAI Configuration, Frontend & Matching Endpoints

### Environment Variables (`.env`)
Copy `.env.example` to `.env` and optionally configure OpenAI for live AI extraction and semantic matching (when omitted, deterministic rubric fallback is active):
- `OPENAI_API_KEY`
- `OPENAI_MODEL` (default `gpt-4o-mini`)
- `OPENAI_BASE_URL` (optional OpenAI-compatible endpoint)
- `OPENAI_TIMEOUT_SECONDS` (default `30`)
- `OPENAI_MAX_RETRIES` (default `2`)

### Frontend Setup (`frontend/`)
```powershell
cd frontend
npm install
npm run typecheck
npm run build
npm run start -- -p 3000 -H 127.0.0.1
```

### Phase 3 API Endpoints
- `GET /api/v1/profile`, `PATCH /api/v1/profile`, `GET /api/v1/profile/completeness`
- `POST /api/v1/profile/skills`, `DELETE /api/v1/profile/skills/{skill_id}`
- `PATCH /api/v1/profile/experiences/{exp_id}`, `PATCH /api/v1/profile/languages/{lang_id}`, `POST /api/v1/profile/certifications`
- `POST /api/v1/profile/claims/{claim_id}/confirm`, `POST /api/v1/profile/claims/{claim_id}/reject`
- `POST /api/v1/matching/run`, `POST /api/v1/matching/jobs/{job_id}`, `GET /api/v1/matching/results`, `GET /api/v1/matching/summary`
- `PATCH /api/v1/matching/jobs/{job_id}/review`, `GET /api/v1/matching/jobs/{job_id}/skills-gap`
