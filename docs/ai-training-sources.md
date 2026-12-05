# Permitted Discovery Methods for AI Training, Evaluation & Research Platforms

**Principle:** Only use documented public APIs, RSS/JSON feeds, or explicit user-initiated imports. Never bypass authentication walls, rate limits, CAPTCHAs, or Terms-of-Service restrictions.

---

## 1. Platform Discovery Audit

| Platform | Public ATS / API Verified | Marketplace / Expert Portal Status | Permitted Discovery Strategy in `career_intelligence` |
| --- | --- | --- | --- |
| **Mercor** | **Yes (Ashby):** `https://api.ashbyhq.com/posting-api/job-board/mercor` (verified 102 live postings) | `work.mercor.com` contractor marketplace has no public developer REST API | Poll `mercor` via the **Ashby adapter** (`backend/config/sources.yaml`); treat `work.mercor.com` contract listings as manual-review / user-imported URLs only. |
| **Outlier / Scale AI** | **Yes (Scale AI on Greenhouse):** `https://boards-api.greenhouse.io/v1/boards/scaleai/jobs` (verified 160 live postings); `boards/outlier` returns 404 | `app.outlier.ai` task marketplace is login-gated | Poll `scaleai` via the **Greenhouse adapter**; do not scrape authenticated `app.outlier.ai` dashboards. |
| **Alignerr / Labelbox** | **Yes (Labelbox on Greenhouse):** `https://boards-api.greenhouse.io/v1/boards/labelbox/jobs` (verified 14 live postings) | `alignerr.com` expert onboarding portal has no public unauthenticated job JSON API | Poll `labelbox` via the **Greenhouse adapter**; support manual URL import / tracked portal link for Alignerr expert cohorts. |
| **micro1** | `api.ashbyhq.com/posting-api/job-board/micro1` returned 404 | Custom portal (`micro1.ai`) with AI-led vetting | Treat as a tracked manual-review portal link rather than automated scraping until a public feed/API is available. |
| **AI Research & Lab Boards** | **Ashby (`cohere`: 113, `openai`: 884), Greenhouse (`gitlab`, `canonical`, `wikimedia`), Lever (`api.lever.co/v0/postings/{slug}`)** | Standard public ATS APIs | Expand dynamically via the configurable `SourceRegistry` (`backend/config/sources.yaml` + API endpoints). |

---

## 2. Roadmap Safeguards
- **No automated submissions or account scraping:** Discovery stays strictly read-only on public feeds.
- **Explicit source attribution & domain tagging:** Every discovered opportunity preserves `source`, `listing_url`, `application_url`, `attribution_required`, and `attribution_text`.
- **Manual Import Fallback (Future Milestone):** For login-gated expert networks (Outlier, Alignerr, micro1), the user can paste or import a specific posting URL/JD manually without violating platform access rules.
