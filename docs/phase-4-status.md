# Phase 4 Status — Job-Specific Tailoring, Approval, Export & Application Tracking

**Status:** Stage 1 and Stage 2 implemented and verified end to end.

## Implemented Components

### 1. Database Schema & Migrations

- `backend/alembic/versions/0004_phase4_tailoring_and_applications.py` adds:
  - `tailored_packages` — grounded tailored CV, cover letter, comparison diff, truthfulness audit, approval record, export paths, and AI telemetry.
  - `application_records` — human-supervised tracking record with approval, eligibility, and liveness gates.
- `backend/alembic/versions/0005_phase4_stage2_tracking.py` adds `application_records.follow_up_date`.
- Verified migration chain: `0001_initial -> 0002_phase2_intelligence -> 0003_phase3_profile_and_matching -> 0004_phase4_tailoring_and_applications -> 0005_phase4_stage2_tracking (head)`.

### 2. Grounded Tailoring & Truthfulness Guard

- `backend/app/agents/tailoring_agent.py` drafts a tailored headline, summary, skill highlights, experience bullets, and cover letter from verified profile facts only, with job text wrapped in `<untrusted_content>` delimiters.
- `backend/app/services/tailoring_truthfulness.py` audits every claim against the master profile, flags unsupported assertions, and records the result in `truthfulness_checks`.
- `backend/app/services/tailoring_service.py` produces a deterministic fallback when the LLM is unavailable, builds the CV-vs-JD comparison, and emits `missing_qualification_warnings` for blockers (skills, licences, languages, seniority, eligibility, liveness).

### 3. Human Approval Gate

- Packages start at `pending_review`; only explicit approve/reject actions move them to `approved` / `rejected`.
- Editing an approved package resets it to `pending_review` and clears existing export artifacts.
- Automatic submission, account creation, and email sending are permanently disabled: `auto_submit_blocked` is always `true`.

### 4. DOCX & PDF Export (Stage 2)

- `backend/app/services/document_exporter.py` renders the Tailored CV and Cover Letter to both DOCX (`python-docx`) and PDF (`fpdf2`) from one shared section model, so both formats carry equivalent verified content.
- Exports are gated on `approval_status == approved`, country eligibility not `excluded`, and the posting not being closed/expired.
- Files are written to `data/generated/<package_id>/`; `safe_package_dir` rejects unsafe identifiers and any path escaping the generated root.
- `GET /api/v1/tailoring/packages/{id}/download/{doc_type}/{fmt}` re-validates ownership, approval, eligibility, and path safety on every download.

### 5. Application Tracking (Stage 2)

- `backend/app/services/tailoring_service.py` supports the full lifecycle:
  `discovered -> preparing -> ready_for_review -> approved -> applied_manually -> assessment -> interview -> offer -> rejected -> withdrawn`.
- Advancing to `approved`, `applied_manually`, `assessment`, `interview`, or `offer` requires:
  - an explicitly approved tailored package,
  - confirmed Nigeria eligibility (blocked outright when the listing excludes Nigeria),
  - a confirmed-open application page on an active, non-closed posting.
- Records carry `submission_channel`, `applied_at`, `follow_up_date`, `external_application_url`, and free-text notes.

### 6. API Surface

- Tailoring: `POST /api/v1/tailoring/jobs/{job_id}/generate`, `GET /api/v1/tailoring/packages`, `GET /api/v1/tailoring/jobs/{job_id}`, `GET/PATCH /api/v1/tailoring/packages/{id}`, `POST .../approve`, `POST .../reject`, `POST .../export`, `GET .../download/{doc_type}/{fmt}`.
- Applications: `GET /api/v1/applications`, `POST /api/v1/applications`, `PATCH /api/v1/applications/{id}`.

### 7. Frontend Integration

- `frontend/app/applications/page.tsx` + `frontend/components/ApplicationsWorkspace.tsx`: package list, tailored CV vs original profile summary, matched strengths, missing-requirement warnings, truthfulness audit, editable draft with approval/reject controls, DOCX/PDF export panel with four downloads, and the manual progress tracker (status, channel, applied date, follow-up date, eligibility/liveness confirmations, notes).
- `frontend/components/AppNav.tsx` links to **Applications & Tailoring**.
- `frontend/types/tailoring.ts` and `frontend/lib/api.ts` cover all Phase 4 endpoints.

## Verification

- Backend: `pytest` — **55 passed, 1 skipped** (live-LLM test skipped when `OPENAI_API_KEY` is unconfigured).
- Migration: `alembic current` reports `0005_phase4_stage2_tracking (head)`.
- Frontend: `tsc --noEmit` clean; `next build` succeeds with `/`, `/applications`, `/profile` prerendered.
- Live end-to-end run against the running API:
  - Generated an AI-hybrid package for an eligible Canonical role, approved it, exported all four documents, and downloaded them — verified real DOCX (`PK` ZIP) and PDF (`%PDF`) signatures (CV 38 KB DOCX / 3 KB PDF, cover letter 37 KB DOCX / 2 KB PDF).
  - Confirmed the exclusion guard: the Cohere listing (`country_eligibility_status=excluded`) returns HTTP 400 on export.
  - Created an application record, confirmed the status-advance guard blocks `applied_manually` before liveness confirmation, then advanced through `applied_manually -> assessment -> interview -> offer -> withdrawn` with `follow_up_date` persisted.
  - Browser check of `/applications`: real data renders, Exports panel downloads a DOCX, tracker reflects the saved record, and "Auto-Submit: BLOCKED" is shown.

## Known Limitations

- AI tailoring needs `OPENAI_API_KEY`; without it the deterministic fallback produces a narrower but fully grounded draft (`analysis_mode=deterministic_fallback`).
- Jobs with `application_availability=unverified` require the user to confirm the posting is open before tracking can advance.
- Export intentionally refuses excluded, closed, or expired postings rather than producing documents the user cannot use.
