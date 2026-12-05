# Milestone 1 Acceptance Record

**Status:** ACCEPTED (2026-12-05)
**Scope:** Multi-source job discovery foundation (Remotive, RemoteOK, Greenhouse) on Python 3.13.3 + FastAPI + SQLAlchemy 2.0 + Alembic + SQLite. No AI matching, CV integration, or application automation.

---

## 1. Acceptance Criteria & Verification Results

| Acceptance Criterion | Result | Evidence |
| --- | --- | --- |
| Automated test suite (`pytest`) | **36 passed, 0 failed, 0 skipped** (2.96s) | `backend/.venv/Scripts/python.exe -m pytest tests -v` |
| Remotive discovery | **5 listings stored** | Live `POST /api/v1/discovery/run` (`limit_per_source=5`) |
| RemoteOK discovery | **5 listings stored** | Live `POST /api/v1/discovery/run` (`limit_per_source=5`) |
| Greenhouse discovery | **5 listings stored** | Live `POST /api/v1/discovery/run` (`limit_per_source=5`) |
| SQLite persistence | **15 jobs stored** | Verified directly in `career_intelligence.db` (`job_opportunities`) |
| Company records | **11 companies stored** | Verified directly in `career_intelligence.db` (`companies`) |
| Discovery run records | **4 runs logged** | Verified directly in `career_intelligence.db` (`discovery_runs`) |
| Exact duplicate detection | **15 / 15 detected on rerun** | Rerun returned `new_stored=0, exact_duplicates=15, errors=[]` |
| API health endpoint | **Passed** | `GET /health` → `{"status": "ok", "database": "ok"}` |
| API listing endpoint | **Passed** | `GET /api/v1/jobs` returned 15 records (`5` per source) |
| Individual job retrieval | **Passed** | `GET /api/v1/jobs/{id}` returned `200 OK` |
| Discovery errors | **None** | `errors: []` |

---

## 2. Recorded Technical Debt & Warnings

- **Starlette `TestClient` deprecation warning:**
  `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
  Recorded as technical debt; do not blindly upgrade `httpx`/`starlette` until checking compatibility with `fastapi` and our `httpx.MockTransport` test harness.

---

## 3. Required Improvements Entering Phase 2

1. **Eligibility classification precision:**
   - A source labeling a posting `"Worldwide"` must not imply independent employer/legal verification.
   - Separate into four distinct fields:
     - `source_claimed_eligibility`
     - `country_eligibility_status`
     - `work_authorization_status`
     - `eligibility_evidence`
2. **Configurable Greenhouse (and ATS) company registry:**
   - Milestone 1's 5 live Greenhouse jobs all came from `GitLab`.
   - Expand and manage company board tokens dynamically via configuration/API without modifying adapter code.
3. **Test warning tracking:**
   - Track the Starlette `TestClient` / `httpx` deprecation warning in technical debt and evaluate supported dependency versions before upgrading.
