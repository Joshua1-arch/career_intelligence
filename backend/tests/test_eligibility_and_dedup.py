"""Tests for country eligibility separation, URL canonicalization, and 3-layer dedup."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.integrations.base import JobSourceAdapter
from app.repositories.job_repo import JobRepository
from app.schemas.job import EligibilityStatus, RawJobPosting, RemoteScope, SearchQuery
from app.services.discovery_service import DiscoveryService
from app.services.eligibility import parse_country_eligibility
from app.services.fingerprint import compute_simhash, simhash_similarity


def test_generic_remote_is_not_classified_nigeria_eligible() -> None:
    res = parse_country_eligibility("Remote", "Looking for a Python engineer.")
    assert res.remote_scope == RemoteScope.UNSPECIFIED
    assert res.eligibility_status == EligibilityStatus.NEEDS_REVIEW
    assert "Nigeria" not in res.eligible_countries


def test_us_only_remote_is_excluded_with_structured_fields() -> None:
    res = parse_country_eligibility(
        "Remote - US Only",
        "Must be legally authorized to work in the United States without sponsorship.",
    )
    assert res.remote_scope == RemoteScope.RESTRICTED
    assert res.eligibility_status == EligibilityStatus.EXCLUDED
    assert "United States" in res.eligible_countries
    assert res.work_auth_requirements is not None


def test_worldwide_and_nigeria_explicit_are_verified_eligible() -> None:
    global_res = parse_country_eligibility("Worldwide", "Work from anywhere.")
    assert global_res.remote_scope == RemoteScope.GLOBAL
    assert global_res.eligibility_status == EligibilityStatus.VERIFIED_ELIGIBLE

    ng_res = parse_country_eligibility("Lagos, Nigeria (Hybrid)", "")
    assert ng_res.eligibility_status == EligibilityStatus.VERIFIED_ELIGIBLE
    assert "Nigeria" in ng_res.eligible_countries


def test_explicit_nigeria_exclusion_marks_excluded() -> None:
    res = parse_country_eligibility(
        "Remote",
        "Remote role; not available in Nigeria due to entity restrictions.",
    )
    assert res.eligibility_status == EligibilityStatus.EXCLUDED
    assert any("nigeria" in c.lower() for c in res.excluded_countries)


def test_simhash_flags_crosslist_without_deleting_distinct_vacancies(
    db_session: Session,
) -> None:
    long_jd = (
        "We are seeking an experienced Python FastAPI Engineer to build distributed "
        "data pipelines, automated evaluation harnesses, SQLite and PostgreSQL storage "
        "layers, REST APIs, and comprehensive pytest test suites for AI data workflows. "
        "Responsibilities include designing modular source adapters and maintaining "
        "high reliability across production deployments. "
        "You will collaborate closely with product, research, and infrastructure teams "
        "to normalize job schemas, enforce strict SSRF and input-validation boundaries, "
        "write clean Alembic database migrations, optimize query performance on SQLite "
        "and PostgreSQL, and build deterministic automated regression suites using mock "
        "HTTP transports. Required qualifications include strong Python 3.12+ expertise, "
        "proficiency with Pydantic v2, SQLAlchemy 2.0, HTTPX, Git workflows, and clear "
        "technical documentation habits across distributed remote engineering teams."
    )
    fp1 = compute_simhash(long_jd)
    fp2 = compute_simhash(long_jd + " Apply today!")
    assert fp1 is not None and fp2 is not None
    assert simhash_similarity(fp1, fp2) >= 0.92

    now = datetime.now(UTC)

    class _FakeAdapter:
        name = "fake"

        def __init__(self, items: list[RawJobPosting]) -> None:
            self._items = items

        def fetch(self, _query: SearchQuery) -> list[RawJobPosting]:
            return self._items

    postings = [
        RawJobPosting(
            source="remotive",
            source_id="1",
            title="Python FastAPI Engineer",
            company_name="Acme",
            location_raw="Worldwide",
            listing_url="https://remotive.com/jobs/1?utm_source=feed",
            description_raw=long_jd,
            fetched_at=now,
        ),
        # Exact canonical URL duplicate (only utm_source differs) -> skipped
        RawJobPosting(
            source="remoteok",
            source_id="99",
            title="Python FastAPI Engineer",
            company_name="Acme",
            location_raw="Worldwide",
            listing_url="https://remotive.com/jobs/1?utm_source=other",
            description_raw=long_jd,
            fetched_at=now,
        ),
        # Distinct URL & source_id, near-identical JD -> KEPT and flagged!
        RawJobPosting(
            source="greenhouse",
            source_id="acme:42",
            title="Python FastAPI Engineer (Agency Repost)",
            company_name="Acme Staffing",
            location_raw="Remote",
            listing_url="https://boards.greenhouse.io/acme/jobs/42",
            description_raw=long_jd + " Apply today!",
            fetched_at=now,
        ),
    ]

    adapters: dict[str, JobSourceAdapter] = {
        "batch": _FakeAdapter(postings),
    }
    service = DiscoveryService(db_session, adapters=adapters)
    run = service.run_discovery(sources=["batch"], query=SearchQuery())

    assert run.total_fetched == 3
    assert run.exact_duplicates == 1
    assert run.new_stored == 2
    assert run.near_duplicates_flagged == 1

    stored = JobRepository(db_session).list_opportunities()
    assert len(stored) == 2
    flagged = [j for j in stored if j.possible_duplicate_of_id is not None]
    assert len(flagged) == 1
    assert (flagged[0].duplicate_similarity or 0.0) >= 0.92
