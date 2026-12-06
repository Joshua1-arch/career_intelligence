# Phase 4 Status — Job-Specific Tailoring, Approval, Export & Application Tracking

**Status:** Stages 1 and 2 implemented and verified end to end. Stage 3 is
implemented with automated tests passing and AC-14 fully evidenced. AC-15
remains partially evidenced because the historical pre-migration backup is
missing and cannot be recreated.

## Implemented Components

### 1. Database Schema & Migrations

- `backend/alembic/versions/0004_phase4_tailoring_and_applications.py` adds:
  - `tailored_packages` — grounded tailored CV, cover letter, comparison diff, truthfulness audit, approval record, export paths, and AI telemetry.
  - `application_records` — human-supervised tracking record with approval, eligibility, and liveness gates.
- `backend/alembic/versions/0005_phase4_stage2_tracking.py` adds `application_records.follow_up_date`.
- `backend/alembic/versions/0006_phase4_stage3_interview_prep.py` adds `application_events`, `interview_briefs`, and `interview_sessions` (additive).
- Verified migration chain: `0001_initial -> 0002_phase2_intelligence -> 0003_phase3_profile_and_matching -> 0004_phase4_tailoring_and_applications -> 0005_phase4_stage2_tracking -> 0006_phase4_stage3_interview_prep (head)`.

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

### 8. Stage 3 - Interview Preparation, Sessions, Timeline & Insights

- `backend/alembic/versions/0006_phase4_stage3_interview_prep.py` adds
  `application_events`, `interview_briefs`, and `interview_sessions`
  (additive). Recruiter responses are recorded as `recruiter_response` events in
  `application_events` rather than a separate table.
- `backend/app/services/interview_prep_service.py` generates and persists one
  grounded interview brief per application, with deterministic fallback,
  eligibility rules, profile/job stale detection, truthfulness checks,
  concurrent-generation protection, and a daily cap. Private notes are never
  used as model evidence.
- `backend/app/services/interview_service.py` owns interview session lifecycle
  (scheduled, completed, cancelled, soft delete), upcoming filtering, timeline
  event logging, and recruiter responses.
- API routes:
  - `GET|PATCH /api/v1/applications/{id}/interview-brief`;
  - `POST /api/v1/applications/{id}/interview-brief/generate`;
  - interview session CRUD and status actions under
    `/api/v1/applications/{id}/interviews`;
  - `POST /api/v1/applications/{id}/recruiter-responses`;
  - `GET /api/v1/applications/{id}/timeline`;
  - `GET /api/v1/applications/insights`.
- Frontend:
  - `PrepareWorkspace.tsx` renders the interview brief, stale warning, editable
    checklist, and private notes;
  - `InterviewWorkspace.tsx` renders scheduled/completed/cancelled sessions and
    the session editor;
  - `ApplicationTimeline.tsx` renders all events, muted Baseline rows, and both
    dates for reschedules;
  - `ApplicationInsights.tsx` renders the outcome metrics and follow-up queues;
  - `ApplicationsWorkspace.tsx` now exposes the four-tab workspace with full
    keyboard tab support.

## Verification

- Backend: `pytest` — **112 passed, 1 skipped** (live-LLM test in `backend/tests/test_openai_live_integration.py` is skipped unless `RUN_LIVE_OPENAI=1` is set and a valid `OPENAI_API_KEY` is configured).
- Migration: `alembic current` reports `0006_phase4_stage3_interview_prep (head)`.
- Frontend: `tsc --noEmit` clean; `next build` succeeds with `/`, `/applications`, `/profile` prerendered.
- Live end-to-end run against the running API:
  - Generated an AI-hybrid package for an eligible Canonical role, approved it, exported all four documents, and downloaded them — verified real DOCX (`PK` ZIP) and PDF (`%PDF`) signatures (CV 38 KB DOCX / 3 KB PDF, cover letter 37 KB DOCX / 2 KB PDF).
  - Confirmed the exclusion guard: the Cohere listing (`country_eligibility_status=excluded`) returns HTTP 400 on export.
  - Created an application record, confirmed the status-advance guard blocks `applied_manually` before liveness confirmation, then advanced through `applied_manually -> assessment -> interview -> offer -> withdrawn` with `follow_up_date` persisted.
  - Browser check of `/applications`: real data renders, Exports panel downloads a DOCX, tracker reflects the saved record, and "Auto-Submit: BLOCKED" is shown.

- Stage 3 production-build browser checks (AC-14): brief generation and reload
  persistence, notes and checklist persistence, scheduled session creation and
  reload, reschedule and cancellation, completed read-only state, cleared date
  retaining history, recorded follow-up contact clearing the overdue bucket,
  recruiter response recording without advancing progression, upcoming-only
  filtering that excludes past, completed, cancelled, soft-deleted, and dateless
  sessions, timeline Baseline badge, local timezone rendering under
  `Africa/Lagos`, keyboard tab navigation, and no horizontal scroll at 375 px on
  all four tabs.
- Controlled AC-14 follow-up/response check on 2026-12-05: recording a follow-up
  at `21:36:11.283Z` moved the queue from Overdue 1 to Overdue 0 / This week 1;
  recording an interview-invite response at `21:36:21.549Z` produced 1 confirmed
  response at 100% and a 4.9-day median while progression stayed 0% and status
  stayed `applied_manually`. Both timeline events survived a reload, and a
  duplicate response returned HTTP 409.
- Controlled AC-14 Upcoming check on 2026-12-05: with six controlled sessions,
  the new Upcoming filter showed only the future scheduled session
  (`2026-12-10T09:00:00Z`, `Dec 10, 2026, 10:00 AM` Africa/Lagos) before and
  after a full reload. Past, completed, cancelled, soft-deleted, and dateless
  sessions stayed out of Upcoming.
- Controlled AC-14 median check on 2026-12-05: before cancelling the earliest
  session (`2026-12-06T09:00:00Z`), scheduled/completed medians were 5.375/10.375
  days; after UI cancellation they were 9.375/10.375 days, with 1 cancelled, and
  the Insights view rendered 9.4/10.4. The application stayed
  `applied_manually`.
- Controlled AC-14 UTC bucket check on 2026-12-05: anchored at
  `2026-12-05T21:20:28.429934Z`, the overdue, exact seven-day, and five-minutes-
  beyond rows produced 1/1/1 in API and browser, displayed as 10:18 PM, 10:20 PM,
  and 10:25 PM under `Africa/Lagos`.
- Final verification on 2026-12-05: `pytest -q` 112 passed, 1 skipped in 27.94 s;
  `npm run typecheck` clean; `npm run build` passed in 57 s.
- AC-15 remains partial because no historical pre-migration backup exists.

## Known Limitations

- AI tailoring needs `OPENAI_API_KEY`; without it the deterministic fallback produces a narrower but fully grounded draft (`analysis_mode=deterministic_fallback`).
- Jobs with `application_availability=unverified` require the user to confirm the posting is open before tracking can advance.
- Export intentionally refuses excluded, closed, or expired postings rather than producing documents the user cannot use.
