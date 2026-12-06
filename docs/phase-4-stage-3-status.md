# Phase 4 Stage 3 — implementation status

Plan: `docs/phase-4-stage-3-plan.md` (v6, approved).
Evidence log: `docs/phase-4-stage-3-acceptance-evidence.md`.
No commit has been created.

**Current Stage 3 Status:** Implementation complete. Final verification passes
with **112 passed, 1 skipped** in `pytest -q` (live OpenAI test skipped unless
`RUN_LIVE_OPENAI=1` is set), clean `npm run typecheck`, and passing
`npm run build`. AC-14 is fully evidenced; AC-15 remains partial because the
historical pre-migration database backup is missing. The slice sections below
preserve historical checkpoint evidence in chronological order.

## Slice 1 — Schema, events, timeline, centralized status

Status: complete, checkpoint green.

### Delivered

- Migration `backend/alembic/versions/0006_phase4_stage3_interview_prep.py`:
  `application_events`, `interview_briefs`, `interview_sessions`, indexes,
  unique brief per application, and one `legacy_baseline` event per existing
  application (no `status_change`).
- Models in `backend/app/models/interview.py`, exported from
  `backend/app/models/__init__.py`.
- `backend/app/services/application_status_service.py`:
  `transition(...)` writes status and its event in the same unit of work, plus a
  `before_flush` guard that rejects any status change without a matching pending
  event. Installed in `create_session_factory`.
- All five transition writes in `tailoring_service.py` now call `transition`:
  package edit, approve, reject, prepare cascade, and the user PATCH.
- Timeline API in `backend/app/api/routes_interview.py`:
  `GET /api/v1/applications/{id}/timeline` and
  `POST /api/v1/applications/{id}/notes`.
- Tests: `backend/tests/test_application_timeline.py` (8 tests).

### Evidence

- `pytest -q`: 65 passed, 1 skipped.
- Migration round-trip on a temp database: `upgrade head`, `downgrade 0005`,
  `upgrade head`, all three tables present, exactly one `legacy_baseline` event
  for the seeded pre-existing application, zero briefs.
- Source scan: no assignment to `ApplicationRecordModel.status` outside
  `application_status_service.transition`; constructor initial state only.

### Not in this slice

Interview session CRUD and lifecycle (Slice 2), follow-ups and insights
(Slice 3), persistent brief generation and UI (Slices 4-5).

## Slice 2 — Interview session CRUD and lifecycle

Status (historical Slice 2 checkpoint): complete; superseded by final Stage 3
verification.

### Delivered

- `backend/app/schemas/interview.py`: `InterviewQuestion`,
  `InterviewSessionCreate`, `InterviewSessionUpdate`, `InterviewSessionOut`,
  plus `InterviewSessionStatus` (`scheduled`, `completed`, `cancelled`) and
  `InterviewMode` (`video`, `phone`, `onsite`, `other`). An update on
  `questions` replaces the whole array and fills any missing item `id`.
- `backend/app/services/interview_service.py`:
  - list sessions (cancelled and completed included by default, soft-deleted
    excluded), retrieve one, create, edit, soft delete;
  - scheduling events: one `interview_scheduled` on creation with a date,
    `backfilled=true` when that date is already past; `occurred_at` stays the
    recording time and `details.scheduled_for` holds the interview date;
  - reschedule and clear: `interview_rescheduled` with
    `previous_scheduled_for` and `scheduled_for` (null when cleared); a first
    date on a session that never had one uses `interview_scheduled`;
  - completion: `completed_at` defaults to now, exactly one
    `interview_completed`, repeats are idempotent, `completed_at` change and
    `completed -> scheduled` return 409;
  - cancellation: immutable `cancelled_at`, exactly one `interview_cancelled`
    with prior status, date, and optional reason; notes and date preserved;
    repeats idempotent; `completed -> cancelled` and
    `cancelled -> scheduled/completed` return 409;
  - soft delete sets `deleted_at` only, retains the row, notes, and every
    event, and never writes `interview_cancelled`.
- Routes in `backend/app/api/routes_interview.py`:
  `GET/POST /api/v1/applications/{id}/interviews` and
  `GET/PATCH/DELETE /api/v1/applications/{id}/interviews/{session_id}`, plus
  `GET /api/v1/applications/{id}/interviews/upcoming`.
  Unknown application or session = 404, lifecycle conflict = 409.
- `InterviewService.list_upcoming(...)` returns only future-dated `scheduled`
  sessions and excludes cancelled, completed, soft-deleted, dateless, and past
  rows. No HTTP metrics endpoint is added in this slice.
- `completed_at` and `cancelled_at` are accepted only together with their
  matching transition; sending either timestamp without that status is a 409.
  The database change and its event share one unit of work, so a failed event
  insert rolls the status change back with the caller's transaction.
- Session events are `ApplicationEventModel` rows with `source="user"` and
  `related_interview_id` set, appended in the same transaction. They are not
  application status changes and never touch `application_records.status` or
  `follow_up_date`.

### Evidence

- New tests: `backend/tests/test_interview_sessions.py` (20 tests) covering
  create with and without a date, backfill flag, reschedule, clearing and
  re-entering a date, first-date event type, completion and immutability,
  editing notes after completion, cancellation preservation, forbidden
  transitions, repeated completion/cancellation, timestamp guards, soft delete
  retention, retrieve-one, upcoming exclusion, rollback on event failure, list
  filtering/order, and an API round-trip that persists and reloads through a
  real SQLite file.
- `pytest -q`: 85 passed, 1 skipped (pre-existing live OpenAI test).
- No changes to Slice 1 behaviour; all earlier timeline and transition tests
  still pass.

### Not in this slice

Follow-ups, recruiter responses, derived metrics/insights (Slice 3),
persistent interview brief generation (Slice 4), and UI (Slice 5).

## Slice 3 — Follow-ups, recruiter responses, and insights

Status (historical Slice 3 checkpoint): backend complete;
pipeline/interviews/insights frontend subset delivered ahead of Slice 5.
Superseded by final Stage 3 verification.

### Delivered

- Schemas in `backend/app/schemas/interview.py`:
  `FollowUpCreate` (date-only input normalized to 09:00 UTC), `RecruiterResponseCreate`,
  `FollowUpQueueOut`, `ApplicationInsightsOut`, `RecruiterChannel`,
  `RecruiterResponseType`. `ApplicationRecordOut` gains `next_interview_at` and
  `latest_recruiter_response_at`.
- `backend/app/services/interview_service.py`:
  `record_follow_up` and `record_recruiter_response`. Follow-ups record a
  `follow_up` event, update or clear `follow_up_date`, reject a next date at or
  before `occurred_at`, and never change status. Recruiter responses record a
  `recruiter_response` event with channel, type, and notes, reject an identical
  app/type/channel repeat inside the same minute with 409, and never change
  status.
- Existing application PATCH now clears `follow_up_date` on an explicit null and
  emits the follow-up event; omitting the field leaves it unchanged.
- `backend/app/services/application_insights.py`:
  - queue buckets, UTC: Overdue `<= now`, This week `> now` and `<= now + 7d`,
    Later `> now + 7d`; terminal `offer`/`rejected`/`withdrawn` excluded;
  - progression and per-stage counts from non-legacy `status_change` events on
    or after `applied_at`, distinct applications, stage counts overlapping;
  - confirmed responses exclude pre-application contacts and legacy rows;
  - medians return `null` when there is no valid pair;
  - scheduled median uses the earliest `details.scheduled_for` on the earliest
    `interview_scheduled` event per qualifying session, never the current date;
  - cancelled, soft-deleted, and dateless sessions contribute no timing data.
- Routes in `backend/app/api/routes_interview.py`:
  `POST /api/v1/applications/{id}/follow-ups`,
  `POST /api/v1/applications/{id}/recruiter-responses`,
  `GET /api/v1/applications/follow-ups`,
  `GET /api/v1/applications/insights`. Session list accepts `deleted=true`.
- Frontend subset:
  - `frontend/types/interview.ts` and derived fields in
    `frontend/types/tailoring.ts`;
  - Stage 3 client functions in `frontend/lib/api.ts`, with `apiFetch` returning
    `undefined` for 204;
  - `ApplicationInsights.tsx`: progression, confirmed-response, stage reach
    (independent counts, explicit "not a funnel" caption), medians with em dash
    for unknown, cancelled count, and the follow-up queue with Overdue/This
    week/Later and UTC grouping hints;
  - `InterviewWorkspace.tsx` and `InterviewSessionEditor.tsx`: application
    selector, Upcoming/Active/Completed/Cancelled/Deleted filters, session list,
    full note editor, Save, Mark completed, Clear date, Cancel with reason,
    Delete with confirmation, and read-only deleted sessions;
  - `ApplicationsWorkspace.tsx`: keyboard-focusable Pipeline / Interviews /
    Insights tabs around the existing tracker.

### Evidence

- `pytest -q` from `backend` (historical Slice 3 checkpoint): **96 passed, 1 skipped**
  (pre-existing live OpenAI test; superseded by the final Stage 3 result of
  **112 passed, 1 skipped**). Includes `test_follow_ups.py` (4) and
  `test_application_insights.py` (7), plus the Slice 1 and 2 suites.
- `npm run typecheck`: clean.
- `npm run build`: succeeds. A first build with a stale `.next` cache and mixed
  path casing failed at `/404` prerender with duplicate-React `useContext` errors;
  clearing `.next` and rebuilding from the canonical workspace path passed.
- Live browser check at 1366x641: all three tabs render; Insights shows the
  zero-data cards, em dashes for unknown medians, and "not a funnel" caption;
  Interviews shows the no-applications empty state; Pipeline still shows the
  original tracker empty state.
- Dev database was at revision `0005`; `alembic upgrade head` applied `0006`
  (additive) and `GET /api/v1/applications/insights` then returned 200 with all
  zero/null fields.
- A Next.js dev issue badge appeared on `/applications` only. Its
  `TypeError: Cannot read properties of undefined (reading '0')` has an empty
  filename and anonymous `place`/`tick` frames, and it is absent on `/profile`;
  it is injected overlay code, not application code.

### Acceptance criteria status (historical Slice 3 checkpoint)

- AC-6, AC-7 (backend buckets), AC-8, AC-9, and AC-10: covered by the passing
  tests and live endpoint.
- At the Slice 3 checkpoint (superseded by Slice 5 final verification), AC-14
  was partial: the three delivered tabs rendered, but the persistent brief,
  timeline/Baseline badge, brief generation round-trip, and non-UTC browser
  matrix were not implemented yet.
- At the Slice 3 checkpoint (superseded by Slice 5 final verification), AC-15
  was partial: typecheck and build passed, but the README and
  `docs/phase-4-status.md` Stage 3 sections were not written yet.

### Not in this slice

Prepare tab and persistent interview briefs (Slice 4); application timeline
component, Baseline badges, full four-tab flow, and the remaining AC-14 browser
matrix (Slice 5). No follow-up email, calendar, notification, automatic
scheduling, or automatic status change.

## Slice 4 - Persistent interview briefs

Status: implementation complete; covered by passing automated tests.

- Migration `0006_phase4_stage3_interview_prep.py` adds `interview_briefs`
  with one row per application, profile version and job content hashes,
  generated content, private notes, checklist state, model telemetry, and
  created/updated timestamps. `interview_sessions` and `application_events` are
  part of the same additive Stage 3 migration; recruiter responses are recorded
  as application events rather than a separate table.
- `backend/app/services/interview_prep_service.py` owns generation:
  - eligible application statuses only: applied, assessment, interview, offer;
  - GET never generates; POST generates and persists;
  - deterministic fallback is always available when the provider fails or no
    key is configured;
  - a failed forced refresh leaves the existing brief untouched;
  - profile and job hashes produce `is_stale` and an explicit stale reason;
  - company and logistics notes are excluded from the prompt and never treated
    as evidence;
  - STAR stories carry evidence references and unsupported claims are removed
    or flagged by truthfulness checks;
  - duplicate concurrent generation returns 409, and the daily generation cap
    is enforced.
- API routes:
  - `GET /api/v1/applications/{id}/interview-brief`
  - `POST /api/v1/applications/{id}/interview-brief/generate`
  - `PATCH /api/v1/applications/{id}/interview-brief`
- `frontend/components/PrepareWorkspace.tsx` adds the Prepare tab: eligible
  application selector, explicit Generate/Refresh, stale warning, likely
  questions, STAR stories with evidence, questions to ask, persisted checklist,
  private notes, and inline loading/error/empty states.
- Coverage in `backend/tests/test_interview_prep.py`: fallback persistence and
  grounded stories, ineligible status rejection without a row, update rules,
  ownership isolation, profile and job stale detection, failed refresh
  preservation, notes rejected as evidence, API round-trip, and duplicate
  generation.

## Slice 5 - Timeline, four-tab flow, acceptance

Status: implementation complete. AC-14 is fully evidenced. AC-15 remains
partially evidenced because the historical pre-migration backup is missing.

- `frontend/components/ApplicationTimeline.tsx` renders every event with local
  date/time, source, status transition, notes, a muted `Baseline` badge for
  legacy rows, and both scheduled dates for reschedules. It has loading, error,
  empty, and manual refresh states.
- `ApplicationsWorkspace` now exposes Pipeline, Prepare, Interviews, and
  Insights as a roving-tabindex `tablist` with ArrowLeft/ArrowRight/Home/End
  support and labelled tab panels. The timeline sits under the selected
  application's tracker form and refreshes after tracker saves.
- AC-14 checks exercised on the production build at
  `http://127.0.0.1:3000/applications`:
  - generated a brief against the seeded application, reloaded, and confirmed
    identical generated content;
  - edited company and logistics notes, checked a checklist item, reloaded, and
    confirmed all three persisted;
  - created a session with notes, reloaded, and confirmed the date and notes;
  - rescheduled it, then cancelled it with a reason; it left the active list,
    appeared under Cancelled with notes intact, and the timeline showed both
    scheduled dates and the cancellation;
  - completed a session and confirmed completed timestamps are read-only and no
    Mark completed action remains;
  - cleared a scheduled date. The session remained under Active and its timeline
    history remained; the later controlled Upcoming check confirms dateless and
    past scheduled sessions are excluded from the new Upcoming filter;
  - confirmed the overdue follow-up badge. An initial Save attempt failed because
    the prefilled next date was already in the past; a later controlled check
    recorded a real follow-up contact and removed the badge;
  - recorded a recruiter response and confirmed response metrics changed while
    application progression did not;
  - confirmed the timeline Baseline badge and local rendering under
    `Africa/Lagos` (stored `00:00Z` displayed as `1:00 AM`);
  - confirmed keyboard tab navigation with ArrowRight: focus moved from
    `workspace-tab-pipeline` to `workspace-tab-prepare`, the Prepare tab became
    selected, and its labelled panel followed;
  - confirmed no horizontal scroll at 375 px on all four tabs
    (`scrollWidth == clientWidth == 375`).
- AC-14 controlled cancellation-versus-medians check, 2026-12-05:
  - the earliest scheduled session was entered as `2026-12-06T10:00` under
    `Africa/Lagos` and stored as `2026-12-06T09:00:00Z`;
  - before cancellation the API reported scheduled **5.375** days and completed
    **10.375** days, with 0 cancelled;
  - cancelling it through the Interviews UI with reason
    `AC14 controlled cancellation` produced `cancelled_at=2026-12-05T21:18:46Z`,
    moved it to the Cancelled list, and left the application at
    `applied_manually`;
  - after cancellation the API reported scheduled **9.375** days (next earliest
    schedule `2026-12-10T09:00:00Z`), completed **10.375** days, and 1 cancelled;
  - the reloaded Insights browser view displayed **9.4** and **10.4** days with
    1 cancelled interview.
- AC-14 controlled UTC follow-up bucket check, 2026-12-05:
  - anchored at `T0=2026-12-05T21:20:28.429934Z`, with
    `overdue=2026-12-05T21:18:28.429934Z`,
    `exact=T0+7 days=2026-12-12T21:20:28.429934Z`, and
    `beyond=T0+7 days+5 minutes=2026-12-12T21:25:28.429934Z`;
  - API and browser both reported **1 overdue, 1 this week, 1 later**;
  - under `Africa/Lagos` the rows displayed `10:18 PM`, `10:20 PM`, and
    `10:25 PM` respectively;
  - the seven-day row was observed 3 minutes 28 seconds after `T0` and remained
    in This week; the five-minute-beyond row remained Later. This verifies the
    anchored mappings and local display, while automated tests continue to cover
    the `<=` comparison at a frozen clock.
- AC-14 controlled follow-up contact and recruiter-response check,
  2026-12-05:
  - created one `applied_manually` fixture at
    `2026-12-05T21:33:06.187625Z` with an overdue follow-up at
    `2026-12-05T20:33:06.187625Z`; Insights showed Overdue 1 and 0 confirmed
    responses;
  - recorded a follow-up through the UI at `21:36:11.283Z` with next date
    `2026-12-08T09:00:00Z` (`Dec 8, 10:00 AM` Africa/Lagos) and notes
    `AC14 follow-up contact confirmed`; Overdue became 0 and This week 1, and
    the timeline showed `Next follow-up updated` with the previous and next
    dates;
  - recorded a recruiter response through the UI at `21:36:21.549Z` (email,
    interview invite, notes `AC14 recruiter response`). Insights then showed
    1 confirmed response, 100% confirmed-response rate, median **4.9** days,
    progression rate still 0%, and 1 cancelled interview. The UI stated
    `Recruiter response recorded. Status was not changed.`;
  - the Pipeline timeline showed both events and notes, both survived a full
    page reload, and the application status remained `applied_manually`;
  - a duplicate response with the same `occurred_at=2026-12-05T21:36:21.549Z`,
    channel, and type returned **409** with
    `An identical recruiter response is already recorded`; the recruiter-response
    event count stayed 1.
- AC-14 controlled Upcoming filter check, 2026-12-05:
  - created one application at `2026-12-05T21:33:06Z` with six sessions:
    future scheduled `2026-12-10T09:00:00Z`, past scheduled
    `2026-12-04T09:00:00Z`, completed `2026-12-03T09:00:00Z` (completed at
    `21:33:06.396078Z`), future cancelled `2026-12-11T09:00:00Z` (cancelled at
    `21:33:06.406999Z`), future soft-deleted `2026-12-12T09:00:00Z` (deleted at
    `21:33:06.419039Z`), and a dateless scheduled session;
  - the new `GET .../interviews/upcoming` route returned only the future
    scheduled session;
  - the new browser Upcoming filter showed only `Round 1` on
    `Dec 10, 2026, 10:00 AM`; after a full reload it still showed only that row;
  - Completed, Cancelled, and Deleted each showed their respective session, and
    Active retained the past and dateless sessions; the application remained
    `applied_manually`.
- AC-14 remaining browser checks before full acceptance: **none**.
- AC-15 checks completed:
  - frontend `npm run typecheck` passed;
  - frontend `npm run build` passed in 57 s, finishing `2026-12-05T21:41:41Z`;
  - backend `pytest -q` passed: **112 passed, 1 skipped** in 27.94 s,
    `21:39:47 - 21:40:20Z`;
  - README and `docs/phase-4-status.md` Stage 3 sections updated;
  - acceptance rows and their generated brief, sessions, events, follow-up, and
    recruiter response were removed from the dev database after capture.
  - the controlled median and bucket fixtures were removed at
    `2026-12-05T21:24:44Z`: 4 applications, 3 interview sessions, and 4 application
    events deleted; 0 applications, 0 tailored packages, 0 interview sessions,
    and 0 application events remained.
  - the closing follow-up/response and Upcoming fixtures were removed at
    `2026-12-05T21:39:30Z`: 1 application, 1 tailored package, 6 interview
    sessions, and 9 application events deleted; 0 applications, 0 tailored
    packages, 0 interview sessions, and 0 application events remained.
- AC-15 remaining before full acceptance:
  - no pre-migration database backup artifact was found. The migration is
    additive and reached head, but the required "backup before first migration"
    evidence is missing. This cannot be recreated retroactively.
- The API process had been started before the Stage 3 routes existed; it
  returned 404 for the first generate attempt. Restarting uvicorn exposed the
  routes and the same browser flow then passed.
- Scope guardrail audit: a search of the Stage 3 services, routes, and frontend
  components found no SMTP, SendGrid, email-send, Google Calendar, background
  task, timer, auto-submit, or automatic-status code. Brief generation and every
  mutation remain explicit user actions.
- No commit has been created.
