# Phase 2 Implementation & Verification Status

**Scope:** Discovery expansion, configurable source registry, separated country/work-auth eligibility, freshness vs. application availability tracking, cross-platform near-duplicate detection, job categorization & normalized skills, and searchable Next.js dashboard. (CV integration and application submission remain out of scope.)

---

## 1. Backend Deliverables & Refinements Applied
- **Expanded Permitted Sources:**
  - Added **Ashby** (`backend/app/integrations/ashby.py`) and **Lever** (`backend/app/integrations/lever.py`) sharing `MultiBoardATSAdapter` (`backend/app/integrations/ats_common.py`) with **Greenhouse** (`backend/app/integrations/greenhouse.py`).
  - Updated `backend/config/sources.yaml` with verified live boards: `scaleai` (Scale AI / Outlier), `labelbox` (Labelbox / Alignerr), `mercor` (Mercor on Ashby), `cohere` (Cohere on Ashby), alongside `gitlab`, `canonical`, and `wikimedia`.
  - Documented permitted vs. login-gated discovery paths for Mercor, Outlier, Alignerr, and micro1 in `docs/ai-training-sources.md`.
- **Configurable Source Registry (`source_boards` table):**
  - Preserves `provider`, `board_token`, `company_name`, `source_url`, `category_hint`, and `enabled` via `GET /api/v1/sources/boards`, `POST /api/v1/sources/boards`, and `PATCH /api/v1/sources/boards/{board_id}`. Adding boards requires configuration/API calls only—never editing Python adapters.
- **Eligibility Accuracy Separation (`backend/app/services/eligibility.py`):**
  - Separates `source_claimed_eligibility`, `country_eligibility_status` (`explicitly_eligible`, `source_claimed_global`, `needs_verification`, `excluded`), `work_authorization_status`, and `eligibility_evidence`.
  - `source_claimed_global` (`eligibility_status="needs_review"`) is strictly distinct from `explicitly_eligible` (`eligibility_status="verified_eligible"`).
- **Freshness vs. Verified Application Availability (`backend/app/services/freshness.py`):**
  - Keeps feed-age `freshness_status` (`fresh`/`aging`/`stale`) separate from verified `application_availability` (`unverified`/`open_verified`/`closed_verified`/`check_inconclusive`), checked via SSRF-guarded `POST /api/v1/jobs/{job_id}/check-liveness`.
- **Cross-Platform Near-Duplicate Detection (`backend/app/repositories/job_repo.py`):**
  - Combines 64-bit SimHash (`>= 0.92`) and cross-platform normalized `(company, title)` overlap (`>= 0.85`), flagging `possible_duplicate_of_id` + `duplicate_reason` without deleting distinct vacancies.
- **Categorization & Normalized Skills (`backend/app/services/categorizer.py`):**
  - Deterministic domain categorization and normalized skill tag extraction.
- **Database Migration:**
  - Verified Alembic migrations (`0001_initial` -> `0002_phase2_intelligence`) both from scratch on a clean SQLite DB and on the local `career_intelligence.db`.

## 2. Backend Verification Results
- **Automated `pytest` suite:** `43 passed, 0 failed, 0 skipped` (`1` Starlette `TestClient` deprecation warning).
- **Clean-DB Alembic migration:** `alembic upgrade head` verified against a fresh SQLite database (`test_alembic_upgrade_head_creates_phase2_schema` + clean CLI run).
- **Live 4-source discovery check (`remotive`, `remoteok`, `greenhouse`, `ashby`, `limit_per_source=5`):** `total_fetched=20`, `new_stored=10` (5 Canonical Greenhouse + 5 Cohere Ashby added to existing 15 rows), `exact_duplicates=10`, `errors=[]`, `25` total persisted opportunities.

## 3. Searchable Opportunity Dashboard (`frontend/`)
- **Implemented Files:** `frontend/package.json`, `frontend/next.config.ts`, `frontend/tsconfig.json`, `frontend/postcss.config.mjs`, `frontend/types/job.ts`, `frontend/lib/api.ts`, `frontend/app/layout.tsx`, `frontend/app/page.tsx`, `frontend/app/globals.css`, `frontend/components/OpportunityDashboard.tsx`.
- **Pending Verification (Network Blocked):** `npm install`, `npm run typecheck`, and `npm run build` have not completed due to npm registry timeouts (`ECONNRESET` / `curl: (28) Connection timed out`) on this network session. Frontend verification remains pending until `npm ping` succeeds.
