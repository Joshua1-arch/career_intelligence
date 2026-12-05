# Repository Audit & Code Reuse Decisions

This document records the source-level audit of four reference repositories prior to initializing `career_intelligence/`.

## Final Verdicts Summary

| Repository | License | Audit Verdict | What We Used / Rejected |
| --- | --- | --- | --- |
| **JOB_HUNT** (`sougataphd/JOB_HUNT`) | MIT | **Primary Python Structural Reference (Reuse / Adapt)** | Adapted `JobSource` Protocol & registry (`sources/base.py`), `GreenhouseSource` retry/circuit-breaker pattern (`sources/greenhouse_source.py`), SQLite WAL/FK engine (`storage/db.py`), SQLAlchemy 2.0 repository separation (`storage/repositories/job_repo.py`), and `httpx.MockTransport` testing pattern. Rejected LaTeX/`.tex.jinja` & `pdftotext` external binaries. |
| **Career-Ops** (`mwcyu/career-ops`) | MIT | **Algorithm & Guard Reference (Adapt to Python)** | Ported 64-bit SimHash JD fingerprinting (`fingerprint-core.mjs`), SSRF IP blocking (`providers/_ip-guard.mjs`), redirect-blocking pattern (`providers/remoteok.mjs`, `providers/remotive.mjs`), and admission-gate concepts (`lib/admission-gate.mjs`). Rejected Node.js/Go stack and `postinstall` Chromium auto-download. |
| **ApplyPilot** (`ibarrajo/ApplyPilot`) | AGPL-3.0-only | **Reject Code** | Zero code copied due to AGPL-3.0 copyleft obligations, plaintext password storage & log scraping (`database.py`), CapSolver CAPTCHA bypass (`README.md`), and hardcoded Seattle/US exclusion of Nigeria (`scorer.py`). |
| **OrbitApply** (`Orbitumaiopensource/Orbitapply`) | Custom ("OrbitumAI Free License") | **Reject Code** | Zero code copied due to non-standard license, zero automated tests (`jest --passWithNoTests`), flat JSON storage, and Grok/Tavily lock-in. |

## Milestone 1 Refinements Applied
1. **Source Terms & Attribution:** Preserved `source`, `listing_url`, `application_url`, `attribution_text`, and `attribution_required` on every listing (Remotive 24h delay & attribution; RemoteOK link-back; Greenhouse configurable `backend/config/sources.yaml` board registry).
2. **Country Eligibility:** Separated `eligible_countries`, `excluded_countries`, `remote_scope`, and `work_auth_requirements`; generic `"Remote"` never defaults to Nigeria-eligible.
3. **Non-destructive SimHash:** Exact `(source, source_id)` and `canonical_url` prevent duplicates; SimHash flags `possible_duplicate_of_id` without auto-deleting distinct vacancies.
4. **Full SSRF + Redirect Revalidation:** Every initial URL and every redirect hop resolves DNS and rejects private/loopback/link-local/reserved IPs before connecting.
