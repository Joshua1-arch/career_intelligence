# Milestone 1 Testing & Acceptance Results

**Date:** 2026-12-05
**Environment:** Windows, Python 3.13.3 (`backend/.venv`), SQLite (WAL + FK pragmas)

## 1. Automated Test Suite (`pytest`)
Command: `.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v`

- **Result:** `36 passed` in `3.54s`
- **Coverage areas:**
  - `test_http_guard.py`: IPv4/IPv6 private, loopback, CGNAT, link-local/metadata (`169.254.169.254`), and IPv4-mapped IPv6 (`::ffff:127.0.0.1`) blocking; DNS validation; redirect-hop SSRF revalidation and max-redirect limit.
  - `test_remotive_adapter.py`: Mocked JSON parsing, HTML stripping, attribution metadata, malformed payload rejection, valid-ID filtering, 5xx retry + 404 short-circuit.
  - `test_remoteok_adapter.py`: Legal notice skip (index 0), listing/apply URL & attribution preservation, malformed payload rejection, 429 retry + 404 short-circuit.
  - `test_greenhouse_adapter.py`: Multi-board polling, malformed board isolation, 500 retry, 3-failure circuit breaker.
  - `test_eligibility_and_dedup.py`: Generic `"Remote"` -> `needs_review` (never auto-Nigeria), explicit US-only -> `excluded`, explicit Worldwide/Nigeria -> `verified_eligible`, explicit Nigeria exclusion -> `excluded`, canonical URL deduplication, and SimHash near-duplicate flagging without deleting distinct vacancies.
  - `test_api.py`: `alembic upgrade head` schema migration, `/health`, `/api/v1/sources`, `/api/v1/discovery/run`, duplicate prevention on re-run, `/api/v1/jobs` filtering, `/api/v1/jobs/{id}` lookup and 404 handling.

## 2. Live Acceptance Check (Real Public Sources + SQLite)
- `alembic upgrade head` created `career_intelligence.db` cleanly (`0001_initial`).
- `GET /health` returned `{"status": "ok", "database": "ok"}`.
- `POST /api/v1/discovery/run` (`sources=["remotive", "remoteok", "greenhouse"]`, `limit_per_source=5`):
  - **Run 1:** `total_fetched=15`, `new_stored=15`, `exact_duplicates=0`, `errors=[]`
  - **Run 2 (dedup check):** `total_fetched=15`, `new_stored=0`, `exact_duplicates=15`, `errors=[]`
- `GET /api/v1/jobs` returned all 15 normalized listings with separated `remote_scope`, `eligible_countries`, `excluded_countries`, `eligibility_status`, and `attribution_required` / `attribution_text` fields.
