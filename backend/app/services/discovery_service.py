"""Multi-source job discovery, normalization, deduplication, and persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

import app.integrations  # noqa: F401 — ensures adapters are registered
from app.core.config import Settings, get_settings, load_sources_config
from app.integrations.base import JobSourceAdapter, SourceFetchError, get_adapter_class
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter
from app.models.job import JobOpportunityModel
from app.repositories.job_repo import JobRepository
from app.schemas.job import DiscoveryRunOut, SearchQuery
from app.services.eligibility import parse_country_eligibility
from app.services.fingerprint import compute_simhash, normalize_jd_text
from app.services.url_normalizer import canonicalize_url


def build_configured_adapters(
    sources_cfg: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> dict[str, JobSourceAdapter]:
    """Instantiate enabled adapters from ``backend/config/sources.yaml``."""
    cfg = sources_cfg if sources_cfg is not None else load_sources_config()
    st = settings or get_settings()
    adapters: dict[str, JobSourceAdapter] = {}

    for name, section in cfg.items():
        if not isinstance(section, dict) or not section.get("enabled", True):
            continue
        if name == "remotive":
            adapters[name] = RemotiveAdapter(
                feed_url=str(section.get("feed_url") or "https://remotive.com/api/remote-jobs"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "remoteok":
            adapters[name] = RemoteOKAdapter(
                feed_url=str(section.get("feed_url") or "https://remoteok.com/api"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "greenhouse":
            adapters[name] = GreenhouseAdapter(
                boards=section.get("boards") or [],
                api_base_url=str(
                    section.get("api_base_url")
                    or "https://boards-api.greenhouse.io/v1/boards"
                ),
                attribution_required=bool(section.get("attribution_required", False)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        else:
            cls = get_adapter_class(name)
            adapters[name] = cls()

    return adapters


class DiscoveryService:
    """Orchestrates fetching, normalizing, deduplicating, and storing job postings."""

    def __init__(
        self,
        session: Session,
        *,
        adapters: dict[str, JobSourceAdapter] | None = None,
    ) -> None:
        self._repo = JobRepository(session)
        self._adapters = (
            adapters if adapters is not None else build_configured_adapters()
        )

    def run_discovery(
        self,
        *,
        sources: list[str],
        query: SearchQuery,
    ) -> DiscoveryRunOut:
        """Execute discovery across ``sources`` and store normalized opportunities."""
        run = self._repo.create_discovery_run(
            sources_requested=sources,
            query_params=query.model_dump(),
        )

        total_fetched = 0
        new_stored = 0
        exact_duplicates = 0
        near_duplicates_flagged = 0
        errors: list[str] = []

        for source_name in sources:
            adapter = self._adapters.get(source_name)
            if adapter is None:
                errors.append(f"Source {source_name!r} is not configured or enabled.")
                continue

            try:
                raw_postings = adapter.fetch(query)
            except SourceFetchError as exc:
                errors.append(f"{source_name}: {exc}")
                continue
            except Exception as exc:
                errors.append(f"{source_name}: unexpected error: {exc}")
                continue

            adapter_errors = getattr(adapter, "last_errors", None)
            if isinstance(adapter_errors, list):
                errors.extend(adapter_errors)

            total_fetched += len(raw_postings)

            for raw in raw_postings:
                canonical_url = canonicalize_url(raw.listing_url)
                if not canonical_url:
                    continue

                if self._repo.find_exact_duplicate(
                    source=raw.source,
                    source_id=raw.source_id,
                    canonical_url=canonical_url,
                ):
                    exact_duplicates += 1
                    continue

                desc_norm = normalize_jd_text(raw.description_raw)
                fingerprint = compute_simhash(raw.description_raw)
                eligibility = parse_country_eligibility(
                    raw.location_raw, raw.description_raw
                )

                # SimHash flags potential cross-listings without deleting distinct vacancies.
                near_match = self._repo.find_near_duplicate(fingerprint)
                possible_dup_id: str | None = None
                dup_sim: float | None = None
                if near_match is not None:
                    possible_dup_id, dup_sim = near_match
                    near_duplicates_flagged += 1

                company = self._repo.get_or_create_company(raw.company_name)
                model = JobOpportunityModel(
                    source=raw.source,
                    source_id=raw.source_id,
                    company_id=company.id,
                    company_name=company.name,
                    title=raw.title,
                    location_raw=raw.location_raw,
                    remote_scope=eligibility.remote_scope.value,
                    eligible_countries=eligibility.eligible_countries,
                    excluded_countries=eligibility.excluded_countries,
                    work_auth_requirements=eligibility.work_auth_requirements,
                    eligibility_status=eligibility.eligibility_status.value,
                    listing_url=raw.listing_url,
                    canonical_url=canonical_url,
                    application_url=raw.application_url,
                    attribution_required=raw.attribution_required,
                    attribution_text=raw.attribution_text,
                    description_raw=raw.description_raw,
                    description_normalized=desc_norm,
                    content_fingerprint=fingerprint,
                    possible_duplicate_of_id=possible_dup_id,
                    duplicate_similarity=dup_sim,
                    posted_at=raw.posted_at,
                    discovered_at=raw.fetched_at,
                    discovery_run_id=run.id,
                )
                self._repo.create_opportunity(model)
                new_stored += 1

        self._repo.complete_discovery_run(
            run,
            total_fetched=total_fetched,
            new_stored=new_stored,
            exact_duplicates=exact_duplicates,
            near_duplicates_flagged=near_duplicates_flagged,
            errors=errors,
        )

        return DiscoveryRunOut(
            run_id=run.id,
            sources_requested=run.sources_requested,
            total_fetched=run.total_fetched,
            new_stored=run.new_stored,
            exact_duplicates=run.exact_duplicates,
            near_duplicates_flagged=run.near_duplicates_flagged,
            errors=run.errors,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )
