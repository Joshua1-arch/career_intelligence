# Phase 4 Stage 3 - acceptance evidence

Captured 2026-12-05. Times are UTC from the tool execution log. The browser
reported `Africa/Lagos` (UTC+1). The tested app was the production build at
`http://127.0.0.1:3000/applications`, API at `http://127.0.0.1:8000`.

## Evidence inventory

- Browser DOM snapshots and text output, retained in the session tool log.
- One visual screenshot at 20:48:15.144 UTC: 375x812, Prepare tab, showing the
  application selector, brief fallback badges, and likely questions. It is in the
  conversation attachment, not saved as a repository file.
- API JSON responses captured through PowerShell.
- Test output: backend `pytest -q`; frontend `npm run typecheck` and
  `npm run build`.
- No per-scenario screenshot files were persisted. The DOM snapshots and API
  responses are the primary evidence.

## Browser scenarios and results

| Time (UTC) | Scenario | Result | Evidence |
| --- | --- | --- | --- |
| 20:40:38 | Open `/applications` at 1366x641 | Pass | Page loaded, title and four tabs present |
| 20:40:46 | Open Prepare tab | Pass | Empty-state brief prompt and Generate button rendered |
| 20:40:59 - 20:41:34 | First Generate brief attempt | Blocked then fixed | `API 404`; running uvicorn predated the brief routes. API restarted at 20:42:00, routes confirmed at 20:42:09 |
| 20:42:21 - 20:43:01 | Generate brief after API restart | Pass | Brief persisted. `analysis_mode=deterministic_fallback`, `ai_status=invalid_response`; likely questions, STAR prompts, questions to ask, checklist, notes rendered |
| 20:43:11 - 20:43:20 | Edit notes, check checklist item, Save, reload | Pass | Company notes, logistics notes, and checked item all survived reload; 93-character company note typed |
| 20:43:36 - 20:43:55 | Create interview session, set date, notes, Save | Pass | Session created with 2026-12-10 14:30 and reflection text |
| 20:43:55 - 20:44:19 | Reload and verify session persistence | Pass | Date and notes remained after reload |
| 20:44:04 - 20:44:12 | Reschedule to 2026-12-12 16:00 and Save | Pass | Reschedule persisted |
| 20:44:25 - 20:44:34 | Cancel session with reason | Pass | Left Active, appeared under Cancelled with notes intact |
| 20:44:42 - 20:49:04 | Inspect application timeline | Pass | Both scheduled dates and cancellation rendered. Exact rows: `Dec 12, 2026, 4:00 PM (was Dec 10, 2026, 2:30 PM)`; `Nov 30, 2026, 1:00 AM` with `BASELINE` badge |
| 20:45:21 | Open Insights | Pass | Overdue follow-up section rendered |
| 20:45:30 - 20:45:47 | Follow-up flow, initial attempt | Closed later | Save failed because the prefilled next date was in the past. "Clear follow-up" removed the overdue badge and logged `Next follow-up cleared`. The controlled check at 21:36:11 then recorded a real contact and moved Overdue 1 to 0 |
| 20:45:57 - 20:46:36 | Record recruiter response | Pass | `interview invite` submitted after restoring a future follow-up date |
| 20:49:15 | Verify response metrics | Pass | `confirmed_response_count=1`, `progression_rate=0.0`; response did not advance status |
| 20:47:20 | Complete a session and inspect Completed filter | Pass | Completed timestamp read-only, no Mark completed action remained |
| 20:47:49 | Clear a scheduled date, initial attempt | Closed later | Timeline history remained; session still appeared under Active. The controlled Upcoming check at 21:35:43 verified past and dateless sessions are excluded from the new filter |
| 20:47:56 - 20:48:15 | 375 px layout | Pass | Prepare screenshot captured. `scrollWidth == clientWidth == 375` |
| 20:47:59 / 20:48:10 / 20:52:21 / 20:52:32 | 375 px all four tabs | Pass | Interviews, Prepare, Pipeline, Insights all reported 375/375; no horizontal scroll |
| 20:48:38 - 20:49:04 | Legacy Baseline event | Pass | Inserted test event rendered with muted `BASELINE`, local `Nov 30, 2026, 1:00 AM` from stored `2026-11-30T00:00:00Z` |
| 20:56:18 - 20:56:37 | Keyboard tab navigation | Pass | Focus `workspace-tab-pipeline`; ArrowRight moved focus and selection to `workspace-tab-prepare`; panel `workspace-panel-prepare` labelled by `workspace-tab-prepare` |

## Controlled AC-14 checks

These fixtures were created only for this evidence run and removed afterwards.
The browser timezone was confirmed as `Africa/Lagos` (UTC+1) at
`2026-12-05T21:24:19.878Z`.

### Cancellation against both interview medians

Fixture: one `applied_manually` application with `applied_at=2026-12-01T00:00:00Z`;
one session scheduled for `2026-12-06T09:00:00Z`; one scheduled for
`2026-12-15T09:00:00Z`; and one completed session with
`scheduled_at=2026-12-10T09:00:00Z`, `completed_at=2026-12-11T09:00:00Z`.

| Time (UTC) | Check | Result | Evidence |
| --- | --- | --- | --- |
| 21:18:05 | Medians before cancellation | Pass | API: scheduled **5.375** days (Dec 1 to Dec 6 09:00), completed **10.375** days (Dec 1 to Dec 11 09:00), cancelled count **0** |
| 21:18:38 - 21:18:54 | Enter `2026-12-06T10:00` in Africa/Lagos and cancel the earliest session with reason `AC14 controlled cancellation` | Pass | Stored `scheduled_at=2026-12-06T09:00:00Z`; `cancelled_at=2026-12-05T21:18:46.505796Z`; session left Active and appeared under Cancelled with local schedule `Dec 6, 2026, 10:00 AM` and local cancellation `Dec 5, 2026, 10:18 PM` |
| 21:19:04 | Medians after cancellation | Pass | API: scheduled **9.375** days (next earliest is the completed session's Dec 10 schedule), completed **10.375** days, cancelled count **1** |
| 21:19:27 | Application status unchanged | Pass | `status=applied_manually`; timeline recorded `interview_cancelled` with `reason=AC14 controlled cancellation`, `scheduled_for=2026-12-06T09:00:00+00:00`, and `previous_status=scheduled` |
| 21:23:56 | Insights after reload and tab switch | Pass | Browser displayed **9.4** scheduled, **10.4** completed, **1** cancelled interview |

The completed median did not move because the cancelled session never had
`completed_at`. The cancelled session's `2026-12-06T09:00:00Z` schedule was
excluded from the scheduled median; the next earliest schedule,
`2026-12-10T09:00:00Z`, produced 9.375 days.

### UTC follow-up bucket boundaries

The bucket clock was anchored at `2026-12-05T21:20:28.429934Z` (`T0`).
`due <= now` is Overdue, `due <= now + 7 days` is This week, otherwise Later.

| Fixture | Stored follow-up (UTC) | Local display (Africa/Lagos) | Observed bucket |
| --- | --- | --- | --- |
| Overdue | `2026-12-05T21:18:28.429934Z` | Dec 5, 2026, 10:18 PM | Overdue |
| Exactly seven days from `T0` | `2026-12-12T21:20:28.429934Z` | Dec 12, 2026, 10:20 PM | This week |
| Five minutes beyond the boundary | `2026-12-12T21:25:28.429934Z` | Dec 12, 2026, 10:25 PM | Later |

- API at 21:20:37 UTC: `follow_up_overdue=1`, `follow_up_this_week=1`,
  `follow_up_later=1`.
- Browser Insights at 21:23:56 UTC: Overdue **1** (Accounts Payable Clerk,
  10:18 PM), This week **1** (Accounts Receivable Clerk, 10:20 PM), Later **1**
  (Alliances & Channels Leader, 10:25 PM).
- The exactly-seven-day row was anchored at `T0 + 7 days` and observed
  3 minutes 28 seconds after `T0`; it remained inside the seven-day window.
  The five-minute-beyond row remained Later. The browser check therefore proves
  the anchored mappings and local display, not the `<=` operator at a frozen
  clock; automated tests continue to cover the exact comparison logic.

### Follow-up contact and recruiter response

One `applied_manually` fixture was created at `2026-12-05T21:33:06.187625Z`
with `applied_at=2026-12-01T00:00:00Z` and an overdue
`follow_up_date=2026-12-05T20:33:06.187625Z` (9:33 PM Africa/Lagos).

| Time (UTC) | Check | Result | Evidence |
| --- | --- | --- | --- |
| 21:36:00 | Initial Insights state | Pass | Applications 1, confirmed responses 0, confirmed response rate 0%, Overdue 1 |
| 21:36:10 - 21:36:13 | Record a follow-up through the UI: next date `2026-12-08T10:00` Africa/Lagos (`2026-12-08T09:00:00Z`), notes `AC14 follow-up contact confirmed` | Pass | Overdue fell to 0 and This week became 1 with `Next follow-up: Dec 8, 2026, 10:00 AM`. Timeline event `follow_up` at `2026-12-05T21:36:11.283Z`, summary `Next follow-up updated`, previous `2026-12-05T20:33:06.187625+00:00`, next `2026-12-08T09:00:00+00:00` |
| 21:36:20 - 21:36:24 | Record recruiter response through the UI: email, interview invite, notes `AC14 recruiter response` | Pass | Confirmed responses 1, confirmed response rate 100%, median days to confirmed response 4.9, progression rate still 0%. UI message: `Recruiter response recorded. Status was not changed.` Timeline event at `2026-12-05T21:36:21.549Z` |
| 21:38:19 - 21:38:22 | Pipeline timeline after recording | Pass | Browser timeline displayed `Recruiter response: interview invite` with `AC14 recruiter response`, and `Next follow-up updated` with `AC14 follow-up contact confirmed` |
| 21:38:43 - 21:38:46 | Full page reload, reopen Pipeline timeline | Pass | Both events and notes persisted; application status select still read `applied_manually` |
| 21:38:52 - 21:39:01 | Duplicate response using the first event's exact `occurred_at`, channel, and type | Pass | HTTP **409** with `An identical recruiter response is already recorded` and `existing_event_id=51135fbf-4eaf-40b6-bf8f-2e695e01605d`; recruiter response event count stayed 1 before and after |
| 21:39:21 | Final metrics and status | Pass | API: applied 1, confirmed responses 1, confirmed response rate 1.0, median 4.900249 days, progression rate 0.0, overdue 0, this week 1, later 0, cancelled interviews 1; application status `applied_manually` |

### Upcoming interview exclusion

The Interviews UI now has an Upcoming filter backed by
`GET /api/v1/applications/{application_id}/interviews/upcoming`, which uses the
existing `InterviewService.list_upcoming`. Controlled sessions were created at
`2026-12-05T21:33:06Z`:

| Session | Status | Scheduled (UTC) | Other state |
| --- | --- | --- | --- |
| Future scheduled | scheduled | `2026-12-10T09:00:00Z` | qualifying |
| Past scheduled | scheduled | `2026-12-04T09:00:00Z` | in the past |
| Completed history | completed | `2026-12-03T09:00:00Z` | completed at `2026-12-05T21:33:06.396078Z` |
| Future cancelled | cancelled | `2026-12-11T09:00:00Z` | cancelled at `2026-12-05T21:33:06.406999Z` |
| Future soft deleted | scheduled | `2026-12-12T09:00:00Z` | `deleted_at=2026-12-05T21:33:06.419039Z` |
| Dateless scheduled | scheduled | none | no scheduled date |

- API immediately after seeding returned only `Future scheduled`.
- Browser Upcoming at 21:35:43 UTC showed only `Future scheduled`, with
  `Round 1 · Dec 10, 2026, 10:00 AM` under Africa/Lagos.
- The Completed, Cancelled, and Deleted filters each showed their respective
  session; Active still held the past and dateless scheduled sessions.
- After a full page reload at 21:39:10 UTC, Upcoming again showed only
  `Future scheduled`; past, completed, cancelled, soft-deleted, and dateless
  sessions were all absent.
- The application remained `applied_manually`, and the interview event history
  remained present in the Pipeline timeline.

## Automated verification

- `npm run typecheck`: passed in the final run beginning 21:40:24 UTC.
- `npm run build`: passed in 57 s, finishing 21:41:41 UTC; `/applications`,
  `/`, and `/profile` prerendered.
- `pytest -q`: **112 passed, 1 skipped** in 27.94 s, 21:39:47 - 21:40:20 UTC.
- Migrations: `0006_phase4_stage3_interview_prep (head)`.
- Acceptance cleanup at 20:54:35 UTC: deleted 14 application events, 1 brief,
  3 interview sessions, 1 application, 1 tailored package; 0 applications and
  0 packages remained.
- Controlled-check cleanup at 21:24:44 UTC: deleted 4 applications, 3 interview
  sessions, and 4 application events. 0 applications, 0 tailored packages,
  0 interview sessions, and 0 application events remained.
- Closing-check cleanup at 21:39:30 UTC: deleted 1 application, 1 tailored
  package, 6 interview sessions, and 9 application events. 0 applications,
  0 tailored packages, 0 interview sessions, and 0 application events remained.

## Remaining AC-14 gaps

None. Follow-up contact recording and upcoming exclusion are now browser-verified.

## Remaining AC-15 gap

1. No pre-migration database backup artifact exists. The migration is additive
   and reached head, but the required backup-before-first-migration evidence is
   missing and cannot be recreated retroactively.

## Git working tree

- Branch: `main`.
- HEAD: `21dba374413880382cea60263b381e18ade35976`.
- Last commit: `2026-12-05 18:45:43 +0100`,
  `feat: complete Phase 4 Stage 2 export and application tracking`.
- No commit or push was made for Stage 3. No changes are staged.
- `result.md` is present as untracked and was not created or modified in this
  work.
- Full working-tree list is in the session response and is reproducible with
  `git status --short`.
