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
