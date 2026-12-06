# Phase 4 Stage 3 — Interview Preparation, Follow-Up & Outcome Intelligence

**Status:** REVISED DRAFT v6 FOR REVIEW. No implementation authorized or started.

**Scope (approved):** application timeline, interview preparation and interview
records, follow-up queue, and pipeline insights. No email, calendar, external
outreach, or automatic status changes.

**Revision note:** v6 adds the three final pre-implementation requirements:
a verified audit of every existing status write path with one centralized
transition operation and a flush-time guard, an explicit statement that the
assessment/interview/offer counts overlap and are not funnel stages, and a
precise definition of `latest_recruiter_response_at`. v5 addressed the five
earlier review points: the `interview_cancelled` event and cancellation
behaviour, the scheduled and completed interview formulas, transition rules,
progression filtering, and consistency across migration checks, tests,
frontend requirements, security, and acceptance criteria.

## 1. Goal

Turn the Stage 2 tracker into a working post-application workspace:

1. An ordered, truthful timeline of what the user actually recorded.
2. A grounded interview brief for preparation.
3. A persistent record of each interview, including questions, answers,
   struggles, and improvement notes.
4. A follow-up queue with an explicit next action.
5. Honest metrics that distinguish progression from a confirmed recruiter
   response.

## 2. Non-goals

- No sending email, no Gmail/Outlook/LinkedIn actions, no calendar sync.
- No background scheduler or OS notifications.
- No automatic status transition, and no automatic interview date.
- No company web research or scraping.
- No offer negotiation or salary benchmarking.
- No changes to Phase 3 scoring, tailoring, export, or submission rules.

## 3. Key distinctions

| Concept | Meaning | Stored as |
| --- | --- | --- |
| Interview brief | Preparation material generated from the job and verified profile | `interview_briefs` |
| Interview session | A real interview the user schedules, attends, and reflects on | `interview_sessions` |
| Progression | The application reached assessment, interview, or offer, per recorded status changes | `application_events` with `event_type=status_change` |
| Recruiter response | The user confirms a real reply from the employer | `application_events` with `event_type=recruiter_response` |
| Legacy baseline | A marker for state imported from Stage 2 with unknown history | `application_events` with `event_type=legacy_baseline`, `source=legacy_baseline` |

Progression is not a recruiter response. The UI and API never label progression
as a response rate.

## 4. Data model (migration `0006_phase4_stage3_interview_prep.py`)

### 4.1 `application_events` (new)

| column | type | notes |
| --- | --- | --- |
| id | UUID PK | |
| application_id | FK `application_records.id` CASCADE, indexed | |
| event_type | String(40), indexed | `status_change`, `note`, `interview_scheduled`, `interview_rescheduled`, `interview_completed`, `interview_cancelled`, `follow_up_recorded`, `recruiter_response`, `legacy_baseline` |
| source | String(20), indexed | `user`, `system`, `legacy_baseline` |
| from_status | String(40), nullable | only for `status_change` |
| to_status | String(40), nullable | only for `status_change` |
| occurred_at | DateTime(timezone=True), indexed | when the event happened; for `interview_scheduled` this is when it was recorded |
| summary | String(255) | short human label |
| notes | Text, nullable | user text |
| details | JSON, default `{}` | event-specific payload, see below |
| related_interview_id | FK `interview_sessions.id` SET NULL, nullable | links interview events |
| created_at / updated_at | `TimestampMixin` | |

Index: `(application_id, occurred_at)`. `details` payloads:

- `interview_scheduled` / `interview_rescheduled`:
  `{session_id, scheduled_for, interviewer_name, previous_scheduled_for?, backfilled?}`.
  `scheduled_for=null` means the date was cleared. `backfilled=true` when the
  interview date is in the past at recording time; `occurred_at` remains the
  recording time and never claims an earlier scheduling moment.
- `interview_completed`:
  `{session_id, completed_at, scheduled_for?}`. `occurred_at` equals the
  completion time supplied or confirmed by the user.
- `interview_cancelled`:
  `{session_id, scheduled_for, cancelled_at, cancelled_from_status, reason?}`.
  `occurred_at` equals `cancelled_at`. Written once per transition into
  `cancelled`; never written by soft delete.
- `follow_up_recorded`:
  `{occurred_at, previous_follow_up_date, next_follow_up_date}`
- `recruiter_response`:
  `{channel, response_type, note}`
- `legacy_baseline`:
  `{imported_status, reason: "Stage 2 state imported; earlier history unknown"}`

### 4.2 `interview_briefs` (new)

Persistent preparation record. One row per application; regeneration updates the
row or replaces its generated payload only after a successful generation.

| column | type | notes |
| --- | --- | --- |
| id | UUID PK | |
| application_id | FK `application_records.id` CASCADE, **unique**, indexed | one brief per application |
| job_id | FK `job_opportunities.id` CASCADE, indexed | for traceability |
| profile_id | FK `career_profiles.id` CASCADE, indexed | source profile |
| profile_version | Integer | invalidates on profile change |
| job_content_hash | String(64) | invalidates on job text change |
| analysis_mode | String(32) | `ai_assisted` or `deterministic_fallback` |
| ai_status | String(32) | `ok`, `unavailable`, `invalid_response` |
| likely_questions | JSON list, default `[]` | `{question, category, why_asked, answer_outline}` |
| star_stories | JSON list, default `[]` | `{question, situation, task, action, result, evidence_refs[]}` |
| questions_to_ask | JSON list of strings, default `[]` | questions for the employer |
| prep_checklist | JSON list, default `[]` | `{id, item, done}` |
| truthfulness_checks | JSON dict, default `{}` | audit findings and removed claims |
| company_notes | Text, nullable | user-entered only |
| logistics_notes | Text, nullable | user-entered only |
| generated_at | DateTime(timezone=True), nullable | last successful generation |
| model_used | String(128), nullable | |
| tokens_in | Integer, default 0 | |
| tokens_out | Integer, default 0 | |
| estimated_cost_usd | Float, default 0.0 | |
| created_at / updated_at | `TimestampMixin` | |

Persistence rules:

- `POST .../interview-brief/generate` creates the row if absent, otherwise
  refreshes it. A failed generation leaves the previous row and payload intact.
- `GET .../interview-brief` reads the stored row; it never generates on read.
- `PATCH .../interview-brief` edits `company_notes`, `logistics_notes`, and the
  `done` state of checklist items in place.
- Refreshing is required when `profile_version` or `job_content_hash` differs
  from the stored row, or when `force_refresh=true`. The brief response carries
  read-only `is_stale: bool` and `stale_reason: "profile_changed" |
  "job_changed" | null`, computed from those two comparisons and never stored as
  columns. Staleness never blocks reading or editing the stored brief.
- Brief rows are removed only by the database cascade if an application row is
  deleted. Stage 3 adds no application deletion endpoint and no soft delete for
  applications.

### 4.3 `interview_sessions` (new)

| column | type | notes |
| --- | --- | --- |
| id | UUID PK | |
| application_id | FK `application_records.id` CASCADE, indexed | |
| label | String(120) | e.g. "Recruiter screen", "Technical round" |
| round_number | Integer, default 1 | user-editable order |
| scheduled_at | DateTime(timezone=True), nullable | **explicit user input only** |
| completed_at | DateTime(timezone=True), nullable | immutable once completed |
| cancelled_at | DateTime(timezone=True), nullable | immutable once cancelled |
| status | String(20), indexed | `scheduled`, `completed`, `cancelled` |
| interviewer_name | String(255), nullable | |
| interviewer_role | String(255), nullable | |
| mode | String(30), nullable | `video`, `phone`, `onsite`, `other` |
| questions | JSON list, default `[]` | see 4.3 |
| overall_reflection | Text, nullable | |
| struggled_areas | JSON list of strings, default `[]` | |
| improvement_notes | Text, nullable | |
| deleted_at | DateTime(timezone=True), nullable, indexed | soft delete; null means active |
| created_at / updated_at | `TimestampMixin` | |

### 4.4 `interview_sessions.questions` item shape

```json
{
  "id": "uuid",
  "question": "Tell me about a time you handled a production incident.",
  "my_answer": "I described the Nginx/CI pipeline incident...",
  "reflection": "I rambled before reaching the result.",
  "struggled": true,
  "improvement_note": "Use STAR and state the result in one sentence."
}
```

Every field is editable. PATCH replaces the whole `questions` array, which keeps
the API and UI predictable. Items without an `id` receive one on save.

### 4.5 `application_records` (no schema change)

No `interview_at` column is added. The next interview date is derived from
`interview_sessions.scheduled_at` where status is `scheduled` and
`deleted_at IS NULL`. This prevents an implicit date from ever being written.

`application_records.follow_up_date` remains the single authoritative next
follow-up date. Timeline events record changes to it but never override it.

`latest_recruiter_response_at` is a derived read-only field: the maximum
`occurred_at` over `recruiter_response` events for the application where
`source=user`, `occurred_at >= applied_at`, and `applied_at` is not null. Legacy
events and pre-application contacts are excluded. It is `null` when no
qualifying response exists. It never changes status and is display-only.

### 4.6 Migration and legacy baseline rules

- Upgrade creates all three tables: `application_events`, `interview_briefs`,
  and `interview_sessions`.
- For each existing application record, insert exactly one event:
  `event_type=legacy_baseline`, `source=legacy_baseline`, `to_status=<current
  status>`, `occurred_at=<application_created_at>`, summary
  `"Imported from Stage 2 state"`, details as in 4.1.
- The migration does **not** create `status_change` events. It does not claim to
  know when any transition happened.
- Legacy events are displayed in the timeline with a "Baseline" badge and are
  excluded from progression counts, response counts, and every timing metric.
- Downgrade drops all three tables. Existing Stage 2 data is untouched.
- Migration checks, run on a copy before touching the working database:
  1. Back up `career_intelligence.db`.
  2. `alembic current` reports `0005` before upgrade and `0006` after.
  3. From `0005`, `alembic upgrade head` succeeds on a copy; the three tables,
     their indexes, foreign keys, the unique `interview_briefs.application_id`,
     and the `cancelled_at` column all exist.
  4. Row counts before and after: `application_records` and
     `job_opportunities` are unchanged.
  5. `SELECT count(*) FROM application_events WHERE event_type='legacy_baseline'`
     equals the number of pre-existing applications.
  6. `SELECT count(*) FROM application_events WHERE event_type='status_change'`
     is zero immediately after migration.
  7. `alembic downgrade 0005` drops the three tables and leaves the Stage 2
     schema and row counts intact; upgrade again succeeds.
  8. `alembic check` (or autogenerate comparison) shows no pending model
     differences at head.

## 5. Backend design

### New files

- `backend/app/models/interview.py` — `ApplicationEventModel`,
  `InterviewBriefModel`, `InterviewSessionModel`.
- `backend/app/repositories/interview_repo.py` — briefs, sessions, events, due
  follow-ups, aggregation.
- `backend/app/schemas/interview.py` — request/response models.
- `backend/app/agents/interview_agent.py` — brief generation via `LLMProvider`.
- `backend/app/services/interview_prep_service.py` — persistent grounded brief,
  deterministic fallback, truthfulness audit, refresh rules.
- `backend/app/services/application_status_service.py` — the single
  `transition(...)` operation and the `before_flush` guard.
- `backend/app/services/interview_service.py` — session lifecycle, timeline
  events, follow-ups, recruiter responses.
- `backend/app/services/application_insights.py` — progression and response
  metrics.
- `backend/tests/test_interview_prep.py`, `backend/tests/test_application_insights.py`.

### Modified files

- `backend/app/services/tailoring_service.py` — replace the five transition
  writes (lines 479, 522, 524, 594, 640) with
  `application_status_service.transition`; line 582 stays insert initialisation.
  Never set an interview date. No remaining direct assignment to
  `ApplicationRecordModel.status` outside insert initialisation.
- `backend/app/schemas/tailoring.py` — `ApplicationRecordOut` gains derived
  `next_interview_at: datetime | null` and `latest_recruiter_response_at:
  datetime | null` (read-only, not columns).
- `backend/app/api/routes_tailoring.py` — include interview routes or add a
  separate `routes_interview.py`; prefer a separate router included in
  `routes.py`.
- `backend/alembic/versions/0006_phase4_stage3_interview_prep.py`.

### API contract

| method | path | purpose |
| --- | --- | --- |
| GET | `/api/v1/applications/{id}/timeline` | events newest first, legacy flagged |
| POST | `/api/v1/applications/{id}/notes` | add a free-text note |
| GET | `/api/v1/applications/{id}/interviews` | list sessions |
| POST | `/api/v1/applications/{id}/interviews` | create a session |
| PATCH | `/api/v1/applications/{id}/interviews/{session_id}` | edit all session fields and questions |
| DELETE | `/api/v1/applications/{id}/interviews/{session_id}` | soft delete a session; notes are retained, `deleted_at` is set, and the session is excluded from lists and metrics |
| POST | `/api/v1/applications/{id}/follow-ups` | record a follow-up and set or clear the next date |
| POST | `/api/v1/applications/{id}/recruiter-responses` | record a confirmed employer reply |
| GET | `/api/v1/applications/follow-ups` | overdue / this week / later |
| GET | `/api/v1/applications/insights` | progression, confirmed responses, timing |
| POST | `/api/v1/applications/{id}/interview-brief/generate` | create or refresh the persistent brief |
| GET | `/api/v1/applications/{id}/interview-brief` | read the stored brief; never generates |
| PATCH | `/api/v1/applications/{id}/interview-brief` | edit company/logistics notes and checklist completion |

Collection routes (`follow-ups`, `insights`) are declared before any
`/{application_id}` route.

### Brief eligibility and persistence

- Generation is allowed only when the application status is one of
  `applied_manually`, `assessment`, `interview`, `offer`.
- Every other status (`discovered`, `preparing`, `ready_for_review`, `approved`,
  `rejected`, `withdrawn`) returns HTTP 400 with the allowed statuses in the
  message.
- No status is changed by generation. Existing eligibility, liveness, package
  approval, and manual-submission gates remain in force and are not bypassed.
- Generation writes to `interview_briefs`; retrieval and editing read and update
  that row. There is no in-memory-only or response-only brief.
- `force_refresh=true` regenerates and updates the row. A provider failure keeps
  the prior row and payload and returns a clear error or fallback result
  according to the service rules.

## 6. How interview notes work

1. The user opens an application and adds an interview session: label, round,
   optional scheduled date/time, interviewer name and role, mode.
2. If `scheduled_at` is provided, the service creates the session and appends
   one `interview_scheduled` event:
   - `occurred_at` = now, meaning "this was recorded now";
   - `details.scheduled_for` = the user's date, meaning "the interview is then";
   - `details.backfilled=true` when that date is already in the past.
   The two dates are never conflated. Recording a past interview never rewrites
   the date it was actually scheduled.
3. Status changes to `interview` create only a `status_change` event. They do
   **not** create a session, set a date, or create an `interview_scheduled`
   event.
4. During or after the interview, the user edits the session and records each
   question with their answer/reflection, a struggled flag, and an improvement
   note. Session-level `struggled_areas`, `overall_reflection`, and
   `improvement_notes` are also editable.
5. **Completion.** `scheduled -> completed` requires `completed_at` (defaults to
   now), sets the status and immutable `completed_at`, and appends exactly one
   `interview_completed` event. Repeating `status=completed` on an already
   completed session returns 200 and appends nothing. Editing questions or
   notes on a completed session is allowed; changing `completed_at` or moving
   the session back to `scheduled` is rejected with 409.
6. **Rescheduling and clearing.** Editing `scheduled_at` while the session is
   `scheduled` appends `interview_rescheduled` with
   `details.previous_scheduled_for` and `details.scheduled_for`; the session
   row holds the current value. Clearing `scheduled_at` sets it to null and
   appends `interview_rescheduled` with `scheduled_for=null`. The session stays
   `scheduled` but contributes nothing to the scheduled-interview metric while
   it has no date. Re-entering a date appends another `interview_rescheduled`
   event. A first-ever date on a session that never had one appends
   `interview_scheduled`. No scheduling event is ever edited or deleted.
7. **Cancellation.** `scheduled -> cancelled` sets immutable `cancelled_at`
   (user-supplied or now) and appends exactly one `interview_cancelled` event
   with the prior status, the then-current scheduled date, and an optional
   reason. Cancellation preserves `scheduled_at`, every prior scheduling and
   rescheduling event, and all question and reflection notes. Repeating
   `status=cancelled` is idempotent and appends nothing. A cancelled session
   is excluded from upcoming interviews, the completed metric, and the
   scheduled metric, and is shown only under a "Cancelled" filter. Cancelling
   an interview never changes the application status or `follow_up_date`.
   `completed -> cancelled` and `cancelled -> scheduled/completed` are rejected
   with 409; create a new session for another round.
8. **Deleting.** Deleting a session is a soft delete: `deleted_at` is set, the
   row and every note remain in the database, and the session disappears from
   lists, upcoming interviews, and metrics. The timeline events are retained
   with their summaries and `related_interview_id`. Soft delete never writes
   `interview_cancelled` and never destroys notes.
9. **Historical integrity.** Every state transition is append-only. A PATCH may
   update current session fields, but it never removes or rewrites an
   application event or a question note. Repeated completion and cancellation
   requests are idempotent.

## 7. How recruiter-response recording works

1. The user clicks "Record recruiter response" on an application.
2. They enter the date it happened, the channel (`email`, `linkedin`, `phone`,
   `other`), the type (`screening_invite`, `interview_invite`,
   `assessment_invite`, `rejection`, `offer`, `information_request`, `other`),
   and optional notes.
3. The service appends a `recruiter_response` event with `source=user` and the
   explicit `occurred_at`. It does **not** change the application status.
4. A separate suggestion appears: "Update status?" with the matching status.
   The user must click it; the existing gates then apply normally.
5. Metrics count only these recorded events as confirmed responses. Progression
   from status changes remains a separate, clearly named number.
6. Duplicate submission protection: an identical second request (same
   application, type, channel, and `occurred_at` to the minute) returns HTTP 409
   with the existing event instead of creating a duplicate. Different responses
   on the same day are allowed.
7. A response dated before `applied_at` is stored and displayed as
   "pre-application contact", but it is excluded from the response rate and
   timing median so neither can exceed 100% or produce a negative interval.

## 8. Business rules

### Centralized status recording

Audit of the existing Stage 2 code at HEAD `21dba37` (verified by reading every
module that imports or writes `ApplicationRecordModel`; no other route, service,
repository, background job, or raw SQL updates the column):

| # | entry point | implementation | status write |
| --- | --- | --- | --- |
| 1 | `PATCH /api/v1/applications/{app_id}` | `TailoringService.update_application_record` | line 640, after the approval/eligibility/liveness gates |
| 2 | `POST /api/v1/applications` | `TailoringService.prepare_application_record` | line 582 on insert; line 594 cascades to `approved` when the package is approved |
| 3 | `POST /api/v1/tailoring/packages/{id}/approve` | `TailoringService.decide_approval` | line 522 sets `approved` |
| 4 | `POST /api/v1/tailoring/packages/{id}/reject` | `TailoringService.decide_approval` | line 524 reverts `approved` to `ready_for_review` |
| 5 | `PATCH /api/v1/tailoring/packages/{id}` | `TailoringService.update_package` | line 479 reverts `approved` to `ready_for_review` after a manual edit |

A fresh insert (row 2, line 582) is initial state, not a transition, and records
no `status_change`. Every other write is a transition and must record one.

**One operation.** New `backend/app/services/application_status_service.py`:

```text
transition(session, app_rec, *, new_status, source, occurred_at=None,
           summary=None, details=None) -> bool
```

- Validates the target against `ApplicationStatus`.
- Returns `False` with no write and no event when `new_status == app_rec.status`.
- Captures `from_status`, sets `app_rec.status`, and adds exactly one
  `ApplicationEventModel(event_type="status_change", source=..., from_status=...,
  to_status=..., occurred_at=occurred_at or now(UTC), ...)` to the **same
  session** before either is flushed.
- Never commits or rolls back. The caller owns the transaction, so a failed
  event insert rolls the status back with it. There is no code path that commits
  a status on its own.

All five entry points (six writes: one insert plus five transitions) call this
operation, and nothing assigns `ApplicationRecordModel.status` outside it.
`source` is `system` for the package cascade and `user` for the direct
application PATCH.

**Flush-time guard.** A SQLAlchemy `before_flush` listener registered on the
session factory inspects every dirty `ApplicationRecordModel`. If the `status`
attribute has history, the listener requires a pending `ApplicationEventModel`
in `session.new` for the same `application_id` with `event_type="status_change"`
and the matching `to_status`; otherwise it raises and the transaction rolls
back. A new row is exempt. This makes a future forgotten call site fail loudly
instead of silently writing history-less status.

Guard failures surface as HTTP 500 with a generic detail, the transaction is
rolled back, and no partial event or status remains. Tests assert this with a
forced event-insert failure.

### Status and timeline

- `status_change` is written only by the service when `old_status !=
  new_status`. No event on a no-op PATCH.
- Client requests cannot submit `status_change` or `legacy_baseline` events.
- `legacy_baseline` is written only by migration 0006.
- Timeline is append-only. Edits to sessions do not rewrite history.

### Follow-ups

- `POST /applications/{id}/follow-ups` body:
  `{occurred_at?: datetime, notes?: string, next_follow_up_date?: datetime | null}`.
- `application_records.follow_up_date` is the single source of truth for the
  next action date. Events are history only and never override it.
- The event records the previous and new `follow_up_date` in `details`.
- `follow_up_date` on the application becomes `next_follow_up_date`; `null`
  clears it.
- A status change never modifies, clears, or resets `follow_up_date`. Terminal
  statuses hide the item from the queue but keep the stored date.
- `next_follow_up_date` must be `null` or strictly after `occurred_at`.
- The application leaves the overdue queue when the date is cleared or moved
  into the future. One follow-up action cannot leave it overdue with the old
  date still stored.
- Queue membership uses these exact UTC boundaries, where `now` is the current
  UTC instant:
  - **Overdue:** `follow_up_date <= now`.
  - **This week:** `now < follow_up_date <= now + 7 days`.
  - **Later:** `follow_up_date > now + 7 days`.
- Each application appears in exactly one bucket, in this precedence: Overdue,
  then This week, then Later.
- A date-only value is stored as 09:00 UTC on that date. A full datetime is
  stored as supplied and normalized to UTC.
- Bucket membership is computed in UTC. The frontend formats every displayed
  date in the user's local timezone with `Intl.DateTimeFormat` and shows the
  bucket label with a "grouped in UTC" tooltip.
- Terminal statuses (`offer`, `rejected`, `withdrawn`) never appear in any
  bucket, but their stored `follow_up_date` is preserved.
- "Needs attention" = applied 10+ days ago, no event in 7 days, still active.
  Informational only; no automatic action.

### Insights terminology and math

Response payload:

```json
{
  "applied_count": 12,
  "progressed_count": 5,
  "progression_rate": 0.4167,
  "assessment_count": 3,
  "interview_count": 2,
  "offer_count": 1,
  "confirmed_response_count": 4,
  "confirmed_response_rate": 0.3333,
  "pre_application_contact_count": 1,
  "median_days_to_confirmed_response": 6.5,
  "median_days_to_first_scheduled_interview": 11.0,
  "median_days_to_first_completed_interview": 14.0,
  "follow_up_overdue": 2,
  "follow_up_this_week": 1,
  "follow_up_later": 3,
  "source_notes": "Rates use recorded events only; legacy baselines excluded."
}
```

Let `A` be the set of applications with a non-null `applied_at`. Let `E(a)` be
the events for application `a` whose `source` is not `legacy_baseline`.

- `progressed_count`: `|{a in A : progressed(a)}|`, where `progressed(a)` is true
  only if there is a `status_change` event `e` in `E(a)` with
  `e.occurred_at >= a.applied_at` and `e.to_status` in
  `{assessment, interview, offer}`. Pre-application status events, legacy
  baselines, and events with a missing `applied_at` never count.
- `assessment_count`, `interview_count`, `offer_count`: distinct applications in
  `A` with a qualifying `status_change` on or after `applied_at` to that exact
  status. If an application reaches the status more than once, it counts once.
  **These counts may overlap.** One application that reached assessment and then
  interview contributes to both. They are not mutually exclusive funnel stages,
  must not be summed, must not be converted into stage-to-stage percentages, and
  must not be drawn as a stacked funnel. Each is displayed as an independent
  count of applications that ever reached that status.
- `progression_rate`: `progressed_count / |A|`; `null` when `|A| = 0`.
- `eligible_responses(a)`: `recruiter_response` events in `E(a)` with
  `source=user` and `occurred_at >= a.applied_at`, where `a.applied_at` exists.
- `confirmed_response_count`: `|{a in A : eligible_responses(a) is non-empty}|`.
  An application counts once no matter how many responses it has.
- `confirmed_response_rate`: `confirmed_response_count / |A|`; `null` when
  `|A| = 0`.
- `latest_recruiter_response_at(a)`: the maximum `occurred_at` over
  `eligible_responses(a)`. It is `null` when that set is empty. Legacy events,
  pre-application contacts, and events whose `applied_at` is missing are
  excluded. It is display-only and never changes status.
- `pre_application_contact_count`: applications with at least one
  `recruiter_response` but no eligible response, meaning every recorded
  response predates `applied_at`. Excluded from the rate and median.
- `median_days_to_confirmed_response`: let
  `first_response_at(a) = min(e.occurred_at for e in eligible_responses(a))`.
  The metric is the median of `first_response_at(a) - a.applied_at` over
  applications where both values exist. Exclude legacy events, duplicates
  (count the first only), missing dates, pre-application responses, and
  negative intervals. Return `null` when no valid application exists.

Interview timing uses two distinct per-application values:

- `first_scheduled_at(a)`: over sessions `s` where `s.application_id = a`,
  `s.deleted_at is null`, `s.status != cancelled`, and `s.scheduled_at is not
  null`, take the `details.scheduled_for` of the earliest `interview_scheduled`
  event for `s` (earliest by `occurred_at`, then id). Then take the minimum of
  those values across sessions. This is the first calendar date the interview
  was ever scheduled for. It is not the current date after a reschedule.
- `current_scheduled_at(a)`: the minimum `s.scheduled_at` over the same
  non-cancelled, non-deleted sessions whose status is `scheduled`. This drives
  the "next interview" display only, never the median.
- `first_completed_at(a)`: the minimum `s.completed_at` over non-deleted
  sessions with `status = completed` and `completed_at >= a.applied_at`. This
  is the actual completion date, never a scheduled or invited date.

Formulas:

```text
median_days_to_first_scheduled_interview =
  median(first_scheduled_at(a) - a.applied_at)
  over a in A where first_scheduled_at(a) exists and >= a.applied_at

median_days_to_first_completed_interview =
  median(first_completed_at(a) - a.applied_at)
  over a in A where first_completed_at(a) exists and >= a.applied_at
```

- **Rescheduled session:** `first_scheduled_at` stays the original scheduled
  date; `current_scheduled_at` moves to the latest date. The scheduled metric
  uses the original; the completed metric uses the actual `completed_at`.
- **Cancelled session:** excluded entirely from both metrics and from
  `current_scheduled_at`. Its scheduling, rescheduling, and cancellation events
  remain in the timeline. If another round exists, that round supplies the
  values.
- **Cleared date:** while `scheduled_at` is null, the session is excluded from
  the scheduled metric and from upcoming interviews. Historical scheduling
  events remain visible.
- **Multiple rounds:** each qualifying session contributes a candidate;
  `first_scheduled_at` and `first_completed_at` take the earliest across all
  qualifying sessions. One application still counts once in each median.
- **Future date:** counts for the scheduled metric because it measures
  scheduling lead time. It never counts as completed.
- **Invitation:** a `recruiter_response` with `response_type=interview_invite`
  is never a session and never contributes to either interview metric.
- Both interview medians are `null` when no valid application exists. Sessions
  with no date, cancelled sessions, and soft-deleted sessions contribute
  nothing.
- No metric ever substitutes `0` for "unknown". Unknown is `null`.
- All progression is based on recorded events; pre-migration history is never
  inferred.

## 9. Grounding, safety, and security

1. STAR stories come only from verified profile facts: experiences, projects,
   skills, education, and non-rejected profile claims.
2. Every story carries `evidence_refs` (`experience:<id>`, `project:<id>`,
   `claim:<id>`, `skill:<name>`); stories with no resolving reference are
   dropped.
3. `tailoring_truthfulness.py` audits every story; unsupported claims are
   removed and recorded in `truthfulness_checks`.
4. Job text and pasted company text stay inside `<untrusted_content>` with the
   existing anti-injection guard.
5. No API keys, tokens, or credentials are sent to the model.
6. `auto_submit_blocked` remains `true` on every response and write path.
7. There is no send, calendar, or outreach endpoint in the Stage 3 diff.
8. Interview notes are user-authored and never fed back as verified profile
   evidence. They cannot promote a skill or claim.
9. The app remains local and single-user. No authentication, session, or
   authorization layer is added, and the API is not exposed beyond its current
   binding. If it is ever bound to a non-loopback interface, that is a separate
   decision with its own access control.
10. All user text, including interview notes, company notes, and question text,
    is rendered as text. The frontend does not use `dangerouslySetInnerHTML`
    or inject HTML from stored fields.
11. Provider credentials stay in environment configuration only; they are never
    stored in the database, returned by an endpoint, or written to logs.
12. Input validation: request schemas enforce status enums, event types, max
    lengths (label 120, names 255, question/answer 10,000 characters each,
    notes 20,000), and reject unknown fields. Invalid values return 422.
13. All database access goes through SQLAlchemy with bound parameters. No
    string-built SQL.
14. Brief generation is rate-limited to one in-flight request per application
    and a configurable daily generation cap to prevent accidental cost runaway.
    A failed or rejected generation records no charge and keeps the prior brief.
15. No PII beyond the verified profile facts already used by tailoring is sent
    to the model. Interview answers and notes are never sent to the model and
    are never used as evidence.

## 10. Frontend

`ApplicationsWorkspace.tsx` gains four tabs without changing the existing
tracker behavior.

- **Pipeline:** current tracker plus badges for next follow-up and next
  interview; detail drawer with timeline. Legacy events show a muted "Baseline"
  badge.
- **Prepare:** persistent interview briefs. The tab lists eligible applications
  (`applied_manually`, `assessment`, `interview`, `offer`) and displays the
  stored brief: likely questions with answer outlines, STAR stories with
  evidence chips, questions to ask, checklist with saved completion state,
  truthfulness result, company notes, and logistics notes. Generate, refresh,
  and edit all call the persistent endpoints; reloading shows the same brief.
- **Interviews:** session list with Active, Completed, Cancelled, and Deleted
  filters, plus an editor. Editor fields: label, round, scheduled date/time,
  interviewer name/role, mode, per-question rows (question, my
  answer/reflection, struggled toggle, improvement note), overall reflection,
  struggled areas, improvement notes. Controls: Mark completed, Reschedule,
  Clear date, Cancel interview, Delete. Completed and cancelled sessions show
  their timestamps read-only; the editor disables reopening and changing
  `completed_at`. Save persists and reload returns the same values.
- **Insights:** progression cards labelled "Progression rate", confirmed
  response cards labelled "Confirmed recruiter responses", medians labelled
  "Median days to first scheduled interview" and "Median days to first
  completed interview" and shown as "—" when unknown. Assessment, interview,
  and offer cards are independent counts that may overlap; they are rendered as
  separate cards with the caption "Applications that reached this stage; a
  single application can appear in more than one", never as a funnel, never
  summed, and never shown as stage-conversion percentages. Cancelled interviews
  are excluded from the interview cards; a separate small count shows cancelled
  sessions. The follow-up queue shows Overdue, This week, and Later with all
  dates formatted in the user's local timezone; bucket labels carry a "grouped
  in UTC" tooltip. The "Record follow-up" action offers "Set next date" or
  "Clear follow-up".

New files: `frontend/types/interview.ts`,
`frontend/components/ApplicationTimeline.tsx`,
`frontend/components/InterviewBriefPanel.tsx`,
`frontend/components/InterviewWorkspace.tsx`,
`frontend/components/InterviewSessionEditor.tsx`,
`frontend/components/ApplicationInsights.tsx`; additions to
`frontend/lib/api.ts`.

## 11. Test plan

1. Migration: empty DB `0001 -> head`, `downgrade 0005`, `upgrade head`.
   `application_events`, `interview_briefs`, and `interview_sessions` exist with
   the expected constraints, including `cancelled_at` and the unique brief per
   application. Existing applications get exactly one `legacy_baseline` event
   and no `status_change`. Row counts in Stage 2 tables are unchanged.
2. Timeline: every transition path records exactly one event in the same
   transaction: `PATCH /applications/{id}`, `POST /applications`,
   `POST /tailoring/packages/{id}/approve`, `POST .../reject`, and
   `PATCH /tailoring/packages/{id}`. No-op writes none. Initial insert writes no
   `status_change`. Manual endpoints reject `status_change`. A forced
   event-insert failure rolls the status back. A direct status assignment
   flushed without an event raises and rolls back.
3. Interview session CRUD: all fields and question items persist across reload;
   PATCH replaces the questions array exactly; soft delete retains the row and
   notes but removes the session from lists and metrics.
4. Scheduling: creating a session with a future `scheduled_at` writes
   `interview_scheduled` with `occurred_at` = now and `scheduled_for` = the
   user date; a past date sets `details.backfilled=true`; status change to
   `interview` writes no date and no scheduled event. A first-ever date on a
   dateless session writes `interview_scheduled`; later edits write
   `interview_rescheduled`.
5. Reschedule and clear: editing `scheduled_at` appends
   `interview_rescheduled` with the previous value and leaves the original
   event intact; clearing sets `scheduled_at=null`, appends a reschedule event
   with `scheduled_for=null`, and removes the session from upcoming and the
   scheduled metric while keeping all history.
6. Completion: marking completed sets `completed_at` and appends exactly one
   `interview_completed`. Repeating completion returns 200 and appends nothing.
   Editing notes afterwards is allowed; changing `completed_at` or moving back
   to `scheduled` returns 409.
7. Cancellation: `scheduled -> cancelled` sets `cancelled_at` and appends
   exactly one `interview_cancelled` with the prior status and scheduled date.
   Repeating cancellation appends nothing. The scheduled date, reschedule
   events, and all notes remain. Cancelled sessions are excluded from upcoming
   and both interview medians, and `completed -> cancelled` or
   `cancelled -> scheduled/completed` return 409. Cancelling does not change
   the application status or `follow_up_date`.
8. Transition integrity: no PATCH removes an application event or a question
   note; repeated transitions are idempotent; soft delete writes no
   cancellation event.
9. Brief persistence: generation creates an `interview_briefs` row; GET returns
   the same payload without calling the provider; PATCH notes and checklist
   state persist; `force_refresh` updates the row; a simulated provider failure
   leaves the previous row intact; a profile version or job hash change marks
   the brief stale and regeneration updates it.
10. Brief eligibility: generation succeeds for `applied_manually`, `assessment`,
    `interview`, `offer` and returns a clear 400 for every other status. It
    changes no application status and bypasses no gate.
11. Follow-up buckets: fixtures at one second before now, exactly now, now + 7
    days, and now + 7 days + one second land in Overdue, Overdue, This week, and
    Later respectively; date-only input stores 09:00 UTC; clearing removes the
    item; a status change leaves `follow_up_date` unchanged.
12. Recruiter responses: event stores channel/type/date; no automatic status
    change; duplicate identical request returns 409 and creates nothing; a
    pre-application response is stored but excluded from rate and median; status
    then advances only through the existing gated PATCH.
13. Progression metric: a `status_change` before `applied_at` is excluded from
    `progressed_count` and the per-status counts; a qualifying change after
    `applied_at` counts once per application; legacy events never count.
14. Interview timing: fixture covers a cancelled session, a rescheduled session,
    a cleared date, two rounds, and a future date. The scheduled median uses the
    earliest original scheduled date of qualifying sessions; the completed
    median uses actual `completed_at`; cancelled and dateless sessions
    contribute nothing; invitations never count.
15. Insights totals: a fixture with known progression and two eligible confirmed
    responses yields exact rates and medians. Legacy-only history yields
    `progressed_count=0` and `null` medians; zero applied yields `null` rates
    and HTTP 200.
16. Grounding: fake hallucinating provider produces no unsupported displayed
    STAR story; no-key run returns deterministic fallback with >=8 questions
    and >=2 stories.
17. Security and validation: over-length notes, unknown fields, unknown event
    types, and invalid status transitions return 422 or 409; API keys never
    appear in responses or logs; stored notes are rendered as text; a
    non-loopback bind is not introduced.
18. Regression: existing 55-passed/1-skipped suite unchanged and green.
19. Centralized status writes: a source scan finds no assignment to
    `ApplicationRecordModel.status` outside `application_status_service` and
    insert initialisation; all five routes produce an event; the guard rejects a
    bypassing assignment.
20. Overlapping stage counts: an application that reached assessment then
    interview increments both `assessment_count` and `interview_count` and
    `progressed_count` once; the response exposes no funnel or conversion field.
21. Latest recruiter response: the latest qualifying response wins; a
    pre-application contact and a legacy event are ignored; no response yields
    `null`.

## 12. Acceptance criteria

Each criterion is pass/fail and must be evidenced in the Stage 3 status doc.

**AC-1 — Migration and legacy baseline**
From an empty database, `alembic upgrade head` reaches `0006` with
`application_events`, `interview_briefs`, and `interview_sessions`, including
`cancelled_at`, the indexed foreign keys, and the unique brief per application.
`alembic downgrade 0005` then `upgrade head` succeeds. Stage 2 row counts are
unchanged. Every pre-existing application receives exactly one
`legacy_baseline` event with `source=legacy_baseline` and no `status_change`
event; legacy rows are excluded from all rate and timing queries. The eight
migration checks in section 4.6 pass on a database copy.

**AC-2 — Centralized timeline integrity**
Every status transition path records exactly one `status_change` event with the
correct `from_status`, `to_status`, and UTC timestamp in the same transaction:
`PATCH /api/v1/applications/{id}`, `POST /api/v1/applications`,
`POST /api/v1/tailoring/packages/{id}/approve`, `POST .../reject`, and
`PATCH /api/v1/tailoring/packages/{id}`. A no-op creates none. Initial insert
creates none. Client endpoints reject `status_change` and `legacy_baseline` with
a 4xx error. A forced event-insert failure leaves the status unchanged. A direct
status assignment flushed without an event raises and rolls back. A source scan
finds no status assignment outside the centralized operation and insert
initialisation.

**AC-3 — No implicit interview date**
Changing an application status to `interview` creates only a `status_change`
event. It writes no interview date, creates no session, and creates no
`interview_scheduled` event. `interview_at` does not exist as a column.

**AC-4 — Scheduling event semantics**
Creating a session with a future user-entered date writes one
`interview_scheduled` event where `occurred_at` is the recording time and
`details.scheduled_for` is the user date. A past date sets
`details.backfilled=true` and still uses the recording time as `occurred_at`.
Editing the date appends `interview_rescheduled` with the previous value. The
timeline displays both "recorded on" and "scheduled for", and never invents an
earlier scheduling moment.

**AC-5 — Interview lifecycle, persistence, and soft delete**
A session supports and round-trips: label, round, scheduled date,
interviewer name, interviewer role, mode, per-question
`{question, my_answer, reflection, struggled, improvement_note}`, overall
reflection, struggled areas, and improvement notes. Save, reload, and a second
GET return identical values. PATCH replaces the questions array exactly.
`scheduled -> completed` appends exactly one `interview_completed`;
`completed -> completed` is idempotent; changing `completed_at` or
`completed -> scheduled` returns 409. `scheduled -> cancelled` appends exactly
one `interview_cancelled`, preserves `scheduled_at` and every note, is
idempotent on repeat, and makes the session ineligible for upcoming and both
medians; `completed -> cancelled` and `cancelled -> scheduled/completed` return
409. Clearing `scheduled_at` keeps all history and removes the session from
upcoming and the scheduled metric. Soft delete sets `deleted_at`, keeps the row,
notes, and events, and never writes a cancellation event.

**AC-6 — Follow-up handling**
Recording a follow-up with a future next date updates `follow_up_date` and
leaves the item out of Overdue. Recording one with `next_follow_up_date=null`
clears the date and removes the item from the queue entirely. A next date at or
before `occurred_at` is rejected with a clear message. Previous and new dates
appear in the event `details`. A status change never alters `follow_up_date`.
Date-only input is stored as 09:00 UTC.

**AC-7 — Follow-up bucket correctness**
Using `now` as the current UTC instant, the API returns exactly:
Overdue for `follow_up_date <= now`, This week for
`now < follow_up_date <= now + 7 days`, and Later for
`follow_up_date > now + 7 days`. Each application appears in exactly one bucket.
Boundary fixtures one second before now, exactly now, exactly now + 7 days, and
one second after now + 7 days land in the specified buckets. Terminal statuses
never appear. The frontend formats dates in the user's local timezone and shows
the UTC grouping note; a browser check in a non-UTC timezone confirms the
displayed local date matches the stored UTC instant.

**AC-8 — Progression terminology and math**
The API and UI call the applied-to-assessment/interview/offer metric
"progression rate", never "response rate". `progressed_count` and the
per-status counts include only non-legacy `status_change` events whose
`occurred_at >= applied_at`. A pre-application status event is excluded and
cannot inflate the rate. Each application counts once per status. On a fixture
with known events the counts and rate match hand-computed values. With zero
applied applications the rate is `null`, not `0`, and the endpoint returns 200.
`assessment_count`, `interview_count`, and `offer_count` overlap: an application
that reached assessment then interview appears in both, is never summed into a
funnel, and is never rendered as stage-conversion percentages. The response and
UI expose no funnel total or conversion field.

**AC-9 — Confirmed recruiter response**
`POST /recruiter-responses` stores a user-dated event with channel, type, and
notes. It does not change status. An identical repeat request returns HTTP 409
and creates no duplicate. A response dated before `applied_at` is stored but
counted only as `pre_application_contact_count`. `confirmed_response_count` and
`confirmed_response_rate` include only eligible user-recorded events.
`latest_recruiter_response_at` is the latest such response on or after
`applied_at`, ignoring pre-application contacts and legacy events, and is `null`
when none qualifies. The UI exposes a separate "Record recruiter response" action
and labels the metric "Confirmed recruiter responses".

**AC-10 — Interview timing analytics**
The metrics are named `median_days_to_first_scheduled_interview` and
`median_days_to_first_completed_interview`, labelled "Median days to first
scheduled interview" and "Median days to first completed interview".
`first_scheduled_at` is the earliest `details.scheduled_for` of the earliest
`interview_scheduled` event for each qualifying session, then the minimum across
sessions. `current_scheduled_at` is not used in any median. `first_completed_at`
is the earliest actual `completed_at`. Cancelled, soft-deleted, and dateless
sessions contribute nothing. A reschedule keeps the original scheduled date for
the scheduled metric while the current date moves; clearing the date excludes the
session until a new date is set; multiple rounds take the earliest qualifying
session; future scheduled dates count; invitations never count. A fixture with
a cancelled round, a rescheduled round, a cleared date, a future date, and a
completed round produces the exact expected medians. When no valid application
exists each value is `null`.

`median_days_to_confirmed_response` uses only the first eligible response per
application, where `applied_at` and `recruiter_response.occurred_at` are both
present and the response is on or after the application date. Legacy baseline
events, duplicates, missing dates, pre-application responses, and negative
intervals are excluded. When no valid pair exists the value is `null`.

**AC-11 — Brief persistence and eligibility**
Generation creates or updates exactly one `interview_briefs` row per
application. The stored payload round-trips: likely questions and answer
outlines, STAR stories and evidence refs, questions to ask, checklist completion
state, truthfulness audit, profile version, job content hash, analysis mode,
model, token counts, estimated cost, company notes, and logistics notes. GET
returns the stored brief without invoking the provider. PATCH persists note and
checklist edits. `force_refresh` updates the row; a provider failure leaves the
previous row intact. A changed profile version or job hash returns
`is_stale=true` with the matching `stale_reason` without altering the stored
payload, and regeneration clears it. Generation succeeds only for
`applied_manually`, `assessment`, `interview`, and `offer`; every other status
returns a clear 400, changes no status, and bypasses no eligibility, liveness,
approval, or manual-submission safeguard.

**AC-12 — Brief grounding**
100% of displayed STAR stories resolve to a real profile entity. A fake
hallucinating provider yields zero displayed unsupported stories and a
truthfulness record. With no API key, generation returns HTTP 200,
`analysis_mode=deterministic_fallback`, at least 8 questions, at least 2 STAR
outlines, and a checklist. Interview notes are never treated as profile
evidence.

**AC-13 — Safeguards, security, and validation**
The existing eligibility gate, liveness gate, package-approval gate, manual
submission rule, and `auto_submit_blocked=true` are unchanged and still enforced
on every status advance and serialized response. A grep of the Stage 3 diff
shows no outbound email, calendar, or social API calls. No authentication layer
is added and no non-loopback bind is introduced. Provider keys are absent from
responses and logs. Stored notes render as text, never HTML. Over-length input,
unknown fields, unknown event types, and invalid transitions return 422 or 409.

**AC-14 — Frontend behavior**
Tabs are keyboard accessible; dates are stored in UTC and displayed with `Intl`
in the user's local timezone; no horizontal scroll at 375 px. Browser
verification: generate a brief, reload, and see the identical stored content;
edit company notes and checklist state, reload, and see them persisted; create
an interview session, save notes, reload and see the same values; cancel a
session and confirm it appears under Cancelled, disappears from upcoming, keeps
its notes and both scheduling dates in the timeline, and is excluded from both
medians; confirm a completed session shows read-only timestamps and no
"Mark completed" action; clear a scheduled date and confirm the session leaves
upcoming while history remains; record a follow-up and confirm the overdue badge
disappears; record a recruiter response and confirm progression numbers do not
change until the status is separately advanced; confirm the timeline shows a
muted Baseline badge and both dates on a rescheduled session; confirm bucket
boundaries display correctly in a non-UTC timezone.

**AC-15 — Regression, build, and docs**
Backend full `pytest` passes (existing 55 passed, 1 skipped plus new tests).
`tsc --noEmit` is clean and `next build` succeeds. `docs/phase-4-status.md` and
`README.md` gain a Stage 3 section. Test data is cleaned up and the database is
backed up before the first migration.

**AC-16 — Scope discipline**
No changes to Phase 3 scoring weights, the tailoring prompt or output, export
formats, or existing status transition gates beyond recording events and
derived read-only fields. No new outbound integration.

## 13. Implementation sequence

1. **Slice 1 — Schema, events, timeline.** Migration `0006` creating all three
   tables, with legacy backfill; models; the centralized
   `application_status_service.transition` and `before_flush` guard; rewrite all
   five transition sites; schemas; timeline and note endpoints; the five-route
   event matrix test and the rollback test. Checkpoint: pytest green,
   migration round-trip verified.
2. **Slice 2 — Interview sessions.** CRUD, scheduling/rescheduling/completion/
   cancellation events, backfilled past interviews, idempotent transitions,
   soft delete, persistence tests. Checkpoint: pytest green.
3. **Slice 3 — Follow-ups and insights.** Follow-up endpoint and UTC buckets;
   progression, confirmed-response, and scheduled/completed interview metrics;
   legacy exclusion tests. Checkpoint: pytest green and fixture numbers
   verified.
4. **Slice 4 — Persistent interview brief.** `interview_briefs` storage and
   eligibility, agent, deterministic fallback, grounding and truthfulness
   reuse; tests with fake provider. Checkpoint: pytest green with and without a
   key.
5. **Slice 5 — Frontend and docs.** Types, API client, four tabs, brief panel,
   editor, timeline, insights; typecheck/build; browser run; status docs.
   Checkpoint: AC-14 evidenced; AC-15 remains partial unless the historical
   pre-migration backup is produced.

No commit until the slice checkpoint passes. Nothing outside the listed files is
touched.

## 14. Decisions still open (defaults proposed)

1. **Multiple sessions per application:** supported, because screening,
   technical, and final rounds are normal. Default: yes.
2. **Question array replace vs merge:** full replace, predictable and simple.
   Default: replace.
3. **Unknown medians:** return `null` and render "—", never `0`. Default: null.
4. **Follow-up past date:** reject rather than silently create an overdue item.
   Default: reject.
5. **Recruiter response suggestion:** offer a status-update button but never
   apply it automatically. Default: suggestion only.

### Assumptions requiring confirmation

These are defaults I chose where the request left a gap. Say "change N" if any is
wrong; otherwise approval accepts them.

1. **One brief per application**, regenerated in place. No brief version history
   and no comparison between versions.
2. **`cancelled` and `completed` are terminal.** A further round is a new
   session, not a reopened one.
3. **`completed_at` and `cancelled_at` are user-supplied or confirmed at action
   time.** Nothing detects that an interview happened from status, calendar, or
   email.
4. **Interview notes are private user notes.** They are never sent to the LLM and
   are never treated as profile evidence or STAR support.
5. **All pre-Stage-3 applications get a legacy baseline**, because earlier
   history is unknown. Their current status is preserved but not backfilled into
   `status_change` events.
6. **The app stays single-user, loopback-only.** Stage 3 adds no authentication or
   authorization layer, and no non-loopback bind.
7. **Date-only follow-ups are stored at 09:00 UTC** unless the user supplies a
   full datetime.
8. **Session deletion is soft delete only.** No purge or hard-delete endpoint is
   added.
9. **Brief generation is manual.** A button triggers it; there is no background
   job or scheduled refresh.
10. **`progressed_count` is the union of assessment, interview, and offer**, so an
    application that reached two of them counts once.

## 15. Risks and mitigations

- **Legacy data polluting metrics:** source-tagged events and explicit query
  filters; tested by AC-1 and AC-10.
- **Double-counting interviews:** sessions are per round; metrics use the first
  scheduled event only.
- **Timeline rewriting:** append-only events; edits add reschedule/completion
  events instead of mutating history.
- **Accidental status change from a response:** recruiter response never
  touches status; the existing gated PATCH remains the only path.
- **Timezone drift:** store UTC, compare in UTC, format at the edge.
- **Route capture:** collection routes declared before parameterized routes.
- **Scope creep:** AC-16 checks the diff; no send/calendar code paths.

## 16. Review gate

Implementation starts only after this v6 plan is approved. Approval means
accepting sections 4 (data model), 5 (API), 6–8 (business rules and workflows),
and 12 (acceptance criteria). Any change to those sections requires a plan
update before code is written.

