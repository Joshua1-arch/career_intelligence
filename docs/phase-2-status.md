# Phase 2 Implementation & Verification Status

**Status:** COMPLETE & VERIFIED (2026-12-05)
**Scope:** Discovery expansion, configurable source registry, separated country/work-auth eligibility, freshness vs. application availability tracking, cross-platform near-duplicate detection, job categorization & normalized skills, and searchable Next.js dashboard. (CV integration and application submission remain out of scope.)

---

## 1. Backend Deliverables & Verification
- **Expanded Permitted Sources:**
  - Added **Ashby** (`backend/app/integrations/ashby.py`) and **Lever** (`backend/app/integrations/lever.py`) sharing `MultiBoardATSAdapter` (`backend/app/integrations/ats_common.py`) with **Greenhouse** (`backend/app/integrations/greenhouse.py`).
  - Updated `backend/config/sources.yaml` with verified live boards: `scaleai` (Scale AI / Outlier), `labelbox` (Labelbox / Alignerr), `mercor` (Mercor on Ashby), `cohere` (Cohere on Ashby), alongside `gitlab`, `canonical`, and `wikimedia`.
  - Documented permitted vs. login-gated discovery paths for Mercor, Outlier, Alignerr, and micro1 in `docs/ai-training-sources.md`.
- **Configurable Source Registry (`source_boards` table):**
  - Preserves `provider`, `board_token`, `company_name`, `source_url`, `category_hint`, and `enabled` via `GET /api/v1/sources/boards`, `POST /api/v1/sources/boards`, and `PATCH /api/v1/sources/boards/{board_id}`.
- **Eligibility Accuracy Separation (`backend/app/services/eligibility.py`):**
  - Separates `source_claimed_eligibility`, `country_eligibility_status` (`explicitly_eligible`, `source_claimed_global`, `needs_verification`, `excluded`), `work_authorization_status`, and `eligibility_evidence`.
  - `source_claimed_global` (`eligibility_status="needs_review"`) is strictly distinct from `explicitly_eligible` (`eligibility_status="verified_eligible"`).
- **Freshness vs. Verified Application Availability (`backend/app/services/freshness.py`):**
  - Keeps feed-age `freshness_status` (`fresh`/`aging`/`stale`) separate from verified `application_availability` (`unverified`/`open_verified`/`closed_verified`/`check_inconclusive`), checked via SSRF-guarded `POST /api/v1/jobs/{job_id}/check-liveness`.
- **Backend Checks:**
  - `pytest`: `43 passed, 0 failed, 0 skipped` (`1` Starlette `TestClient` deprecation warning).
  - Clean-DB Alembic migration (`0001_initial` → `0002_phase2_intelligence`): passed.

## 2. Frontend Build & Live End-to-End Verification (`frontend/`)
- **Build & Type Checks:**
  - `npm ping` → `PONG 958ms`
  - `npm install` → `added 99 packages`, generated `frontend/package-lock.json`
  - `npm run typecheck` (`tsc --noEmit`) → passed with 0 errors
  - `npm run build` (`next build`) → compiled cleanly in `13.7s`
- **Live Browser Verification (`http://127.0.0.1:3000` against FastAPI `http://127.0.0.1:8000`):**
  - **Initial Load:** Page, 4 stats cards, and `ATS Boards (7)` drawer rendered with all 7 boards and `source_url` links; zero console/network errors.
  - **Live Discovery:** Clicking `Run Discovery` fetched and stored `75` live jobs (`Ashby: 20, Greenhouse: 20, RemoteOK: 20, Remotive: 15`, flagging `4` near-duplicates).
  - **Labels Verified:** All 4 country eligibility labels (`Explicitly accepts applicants from Nigeria`, `Source claims worldwide eligibility`, `Country eligibility requires verification`, `Explicitly excludes Nigeria`), separate `Feed: fresh/aging/stale` badges, separate `App availability: unverified` badges, and Remotive/RemoteOK attribution notices rendered cleanly.
  - **Interactive Filters & Liveness:** Source filter, Eligibility Status filter, and keyword search updated counts accurately; `Check Liveness` on a Cohere/Ashby listing returned HTTP 200 and updated the badge to `App availability: verified open`.
  - **Error Handling:** With the FastAPI backend stopped, reloading `http://127.0.0.1:3000/` caught the `ERR_CONNECTION_REFUSED` gracefully without an unhandled client crash and rendered the red error banner (`Failed to fetch`).
