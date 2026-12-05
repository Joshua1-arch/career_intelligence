# Architecture Decisions (Milestone 1)

## 1. Stack & Hardware Constraints (8GB RAM / 13.22 GB Free Disk)
- **Backend:** Python 3.13.3 + FastAPI + Uvicorn
- **ORM & Migrations:** SQLAlchemy 2.0 + Alembic
- **Database:** SQLite locally (with `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`), designed so PostgreSQL can be substituted via `DATABASE_URL` without rewriting models or repositories.
- **No heavy local runtime dependencies in Milestone 1:** No Docker, PostgreSQL server, Redis, Celery, LaTeX, `pdftotext`, or cloned third-party repositories.

## 2. Core Technical Specifications
1. **Shared `JobSourceAdapter` Protocol (`backend/app/integrations/base.py`):**
   - Pattern adapted from `sougataphd/JOB_HUNT` (MIT).
   - Every source adapter registers via `@register_adapter(name)` and implements `fetch(query, http_client) -> list[RawJobPosting]`, returning uniform DTOs regardless of upstream API shape.
2. **Initial Public Job Sources & Attribution Rules:**
   - **Remotive** (`https://remotive.com/api/remote-jobs`): Unauthenticated GET; listings carry a 24-hour delay; attribution (`source="remotive"`, `listing_url`, `attribution_text`, `attribution_required=True`) is preserved and third-party redistribution restrictions are respected (private discovery use + rate limiting).
   - **RemoteOK** (`https://remoteok.com/api`): Unauthenticated GET; skips index-0 legal/metadata object; preserves attribution and direct listing link-back metadata.
   - **Greenhouse** (`https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`): Unauthenticated GET per company board token configured in `backend/config/sources.yaml`; uses retry + per-run circuit breaker so one invalid token never aborts other boards.
3. **Country Eligibility Separation (`backend/app/services/eligibility.py`):**
   - Stores `eligible_countries`, `excluded_countries`, `remote_scope`, `work_auth_requirements`, and `eligibility_status` separately.
   - **Conservative rule:** A posting labeled `"Remote"` without explicit global/worldwide/Nigeria eligibility is recorded as `remote_scope="unspecified"` and `eligibility_status="needs_review"` — never assumed available in Nigeria.
4. **Three-Layer Deduplication (`backend/app/services/dedup.py` & `fingerprint.py`):**
   - Exact `(source, source_id)` unique constraint.
   - Exact normalized `canonical_url` unique constraint (tracking params `utm_*`, `ref`, `gh_src` stripped).
   - 64-bit SimHash `content_fingerprint` (adapted from `mwcyu/career-ops`, MIT) over normalized descriptions (`>= 200` chars, `>= 3` tokens). SimHash **never** auto-deletes distinct vacancies; it records `possible_duplicate_of_id` and `duplicate_similarity` for human/downstream review.
5. **SSRF & Redirect Protection (`backend/app/core/http_guard.py`):**
   - Validates `http`/`https` schemes and resolves DNS via `socket.getaddrinfo` before every outbound request and on **every** redirect hop (`follow_redirects=False` + manual hop loop up to `max_redirects`).
   - Blocks loopback (`127.0.0.0/8`, `::1`), RFC1918 private networks, link-local / cloud metadata (`169.254.0.0/16`, `fe80::/10`), CGNAT (`100.64.0.0/10`), multicast, reserved ranges, and IPv4-mapped IPv6 (`::ffff:127.0.0.1`).
6. **PII & Secret Guardrail Policy (Phase 2+ Readiness):**
   - Credentials (OpenAI keys, Gmail OAuth tokens, passwords) must never be sent to AI models or stored in plaintext in SQLite.
   - Legitimate application data (name, email, verified CV) remains usable only in explicitly authorized application workflows — never leaked in unauthenticated/unintended prompts.


## Phase 3 Architecture — Career Profile, AI Matching & Skills-Gap Analysis

4. **Master Career Profile & Verification (`backend/app/models/profile.py`, `profile_seed.py`, `profile_verification.py`, `routes_profile.py`)**
   - Normalized SQLite schema storing core identity/preferences, education, experiences, projects, skills, languages, certifications, and evidence-backed `profile_claims`.
   - Initial seed (`seed_initial_cv_profile`) preserves exact CV facts without fabricating employment dates, degree classifications, certifications, French proficiency level, or foreign work authorization; ambiguous items are flagged `needs_confirmation`.
   - Mutations bump `profile.version` so downstream matching caches invalidate cleanly.

5. **Replaceable AI Provider & Prompt-Injection Guardrails (`backend/app/integrations/llm_provider.py`, `openai_provider.py`, `agents/matching_agent.py`)**
   - `LLMProvider` protocol decouples the OpenAI implementation (`OpenAIProvider`) from extraction and semantic matching.
   - Untrusted external job text is isolated inside `<untrusted_content>` delimiters with explicit prompt-injection system guardrails and Pydantic strict JSON schema validation.
   - Deterministic rubric fallback ensures matching continues working cleanly when `OPENAI_API_KEY` is absent or unavailable.

6. **Transparent Scoring, Eligibility Separation & Skills-Gap Engine (`requirement_extractor.py`, `match_scoring.py`, `skills_gap.py`, `job_matching.py`)**
   - Requirement extractions cache per `(job_id, job_content_hash)` and match results cache per `(job_id, profile_id, profile_version, job_content_hash)`.
   - 6-component 100-point rubric produces `overall_score`, `match_category` (`excellent_match`, `strong_match`, `moderate_match`, `weak_match`, `poor_match`), `confidence` (`high`, `medium`, `low`), and explicit `eligibility_summary` kept separate from skill suitability.
   - Frontend (`/profile` and `/`) consumes `/api/v1/profile` and `/api/v1/matching` endpoints.
