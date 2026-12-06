# Career Intelligence

Modular, local-first career discovery and application intelligence platform built for low-memory environments (SQLite locally, PostgreSQL-ready via SQLAlchemy + Alembic) with a Python 3.13 + FastAPI backend and planned Next.js + TypeScript frontend.

## Current Status: Milestone 1 — Multi-Source Job Discovery

Implemented in Milestone 1:
- **FastAPI Backend + SQLite (WAL + FK pragmas)** with Alembic migrations
- **Shared `JobSourceAdapter` interface & registry** (`backend/app/integrations/`)
- **Three initial job sources:**
  - **Remotive** (`https://remotive.com/api/remote-jobs`, public API; 24h delay, attribution preserved)
  - **RemoteOK** (`https://remoteok.com/api`, public feed; attribution preserved)
  - **Greenhouse** (`https://boards-api.greenhouse.io/v1/boards/{token}/jobs`, configurable board registry in `backend/config/sources.yaml`)
- **SSRF & redirect protection** (`backend/app/core/http_guard.py`) validating resolved DNS IPs on every request and every redirect hop
- **Three-layer deduplication:** `(source, source_id)` + canonical URL + 64-bit SimHash content fingerprint (flags near-duplicates without deleting distinct vacancies)
- **Conservative country eligibility parsing:** separates `eligible_countries`, `excluded_countries`, `remote_scope`, and `work_auth_requirements` so generic `"Remote"` never auto-claims Nigeria eligibility
- **Automated `pytest` suite** covering mocked responses, malformed payloads, retries, SSRF guards, dedup, country eligibility, and FastAPI endpoints

## Quick Start

See [docs/setup.md](docs/setup.md) for setup, migration, server startup, and test commands.


## Phase 3 — Master Career Profile, Verification & Opportunity Matching

- **Master Career Profile (`/profile`)**: Persistent profile seeded from `Adekunle_Joshua_CV_Corrected.pdf` with evidence statuses (`cv_stated`, `user_confirmed`, `needs_confirmation`, `unverified`, `rejected`), pending confirmation prompts, completeness indicator (separate from job suitability), and version tracking.
- **Opportunity Matching & Skills-Gap Analysis (`/`)**: Transparent 0–100 scoring across 6 weighted dimensions (`required_skills: 30`, `relevant_experience: 25`, `responsibilities: 15`, `education_domain: 10`, `seniority_alignment: 10`, `preferred_qualifications: 10`), strict separation of skill fit from country/work-authorization eligibility, deterministic fallback when OpenAI is unconfigured, replaceable `OpenAIProvider` with strict JSON schema validation + `<untrusted_content>` prompt-injection delimiters, and per-opportunity Skills-Gap breakdown (`confirmed_strength`, `transferable_skill`, `partially_supported`, `missing_skill`, `needs_confirmation`).
- See [docs/phase-3-status.md](docs/phase-3-status.md) for verified Phase 3 deliverables and test results.

## Phase 4 — Job-Specific Tailoring, Approval, Export & Application Tracking

- **Applications & Tailoring (`/applications`)**: Job-specific tailored CV and cover letter grounded only in verified profile facts, a CV-vs-JD comparison with matched strengths and missing-requirement warnings, and a truthfulness audit on every claim.
- **Human approval gate**: Packages stay `pending_review` until explicitly approved or rejected; editing an approved package resets it for re-review. Automatic submission, account creation, and email sending are permanently disabled (`auto_submit_blocked`).
- **DOCX & PDF export**: Approved packages on eligible, open postings export to DOCX (`python-docx`) and PDF (`fpdf2`) from one shared section model under `data/generated/<package_id>/`, with path-traversal protection and authorization re-checked on every download.
- **Application tracking**: The full lifecycle `discovered -> preparing -> ready_for_review -> approved -> applied_manually -> assessment -> interview -> offer -> rejected -> withdrawn`, gated on package approval, confirmed Nigeria eligibility, and confirmed-open application pages, with submission channel, applied date, follow-up date, and notes.
- **Interview preparation**: A persistent, grounded brief per application with likely questions, STAR story prompts backed by evidence references, questions to ask, a saved prep checklist, and private notes that are never sent to the model. Briefs are generated only on request and warn when the profile or job listing changes.
- **Interview sessions, timeline & insights**: Scheduled, completed, and cancelled interview rounds with an upcoming-only filter, notes, and reflections; a full application timeline with muted Baseline rows and both dates for reschedules; and outcome metrics plus follow-up and recruiter-response queues. Recording a response never advances application status automatically.
- See [docs/phase-4-status.md](docs/phase-4-status.md) for verified Phase 4 deliverables and test results.
- See [docs/phase-4-stage-3-status.md](docs/phase-4-stage-3-status.md) for the Stage 3 slice log and AC-14 browser matrix.
