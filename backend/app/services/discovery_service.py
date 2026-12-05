"""Multi-source job discovery, normalization, deduplication, and persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

import app.integrations  # noqa: F401 — ensures adapters are registered
from app.core.config import Settings, get_settings, load_sources_config
from app.integrations.ashby import AshbyAdapter
from app.integrations.base import JobSourceAdapter, SourceFetchError, get_adapter_class
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.lever import LeverAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter
from app.models.job import JobOpportunityModel, utcnow
from app.repositories.job_repo import JobRepository
from app.schemas.job import DiscoveryRunOut, SearchQuery
from app.services.categorizer import classify_job
from app.services.eligibility import parse_country_eligibility
from app.services.fingerprint import compute_simhash, normalize_jd_text
from app.services.freshness import compute_freshness
from app.services.url_normalizer import canonicalize_url


def build_configured_adapters(
    sources_cfg: dict[str, Any] | None = None,
    settings: Settings | None = None,
    repo: JobRepository | None = None,
) -> tuple[dict[str, JobSourceAdapter], dict[str, str]]:
    """Instantiate enabled adapters using DB-backed boards seeded from YAML."""
    cfg = sources_cfg if sources_cfg is not None else load_sources_config()
    st = settings or get_settings()
    if repo is not None:
        repo.seed_boards_from_config(cfg)

    adapters: dict[str, JobSourceAdapter] = {}
    board_hints: dict[str, str] = {}

    def _boards_for(provider: str, section: dict[str, Any]) -> list[dict[str, Any]]:
        if repo is not None:
            db_boards = repo.list_boards(provider=provider, enabled_only=True)
            for b in db_boards:
                if b.category_hint:
                    board_hints[f"{provider}:{b.board_token}"] = b.category_hint
            return [
                {"token": b.board_token, "company_name": b.company_name}
                for b in db_boards
            ]
        return list(section.get("boards") or [])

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
                boards=_boards_for("greenhouse", section),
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
        elif name == "ashby":
            adapters[name] = AshbyAdapter(
                boards=_boards_for("ashby", section),
                api_base_url=str(
                    section.get("api_base_url")
                    or "https://api.ashbyhq.com/posting-api/job-board"
                ),
                attribution_required=bool(section.get("attribution_required", False)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "lever":
            adapters[name] = LeverAdapter(
                boards=_boards_for("lever", section),
                api_base_url=str(
                    section.get("api_base_url") or "https://api.lever.co/v0/postings"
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

    return adapters, board_hints


class DiscoveryService:
    """Orchestrates fetching, normalizing, deduplicating, and storing job postings."""

    def __init__(
        self,
        session: Session,
        *,
        adapters: dict[str, JobSourceAdapter] | None = None,
    ) -> None:
        self._repo = JobRepository(session)
        if adapters is not None:
            self._adapters = adapters
            self._board_hints: dict[str, str] = {}
        else:
            self._adapters, self._board_hints = build_configured_adapters(repo=self._repo)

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

                existing = self._repo.find_exact_duplicate(
                    source=raw.source,
                    source_id=raw.source_id,
                    canonical_url=canonical_url,
                )
                if existing is not None:
                    existing.last_seen_at = utcnow()
                    freshness, availability, is_active, exp_reason = compute_freshness(
                        posted_at=existing.posted_at,
                        last_seen_at=existing.last_seen_at,
                        text=f"{raw.title}\n{raw.description_raw}",
                    )
                    existing.freshness_status = freshness.value
                    if existing.application_availability != "closed_verified":
                        if availability.value == "closed_verified":
                            existing.application_availability = availability.value
                            existing.is_active = is_active
                            existing.expiration_reason = exp_reason
                    exact_duplicates += 1
                    continue

                desc_norm = normalize_jd_text(raw.description_raw)
                fingerprint = compute_simhash(raw.description_raw)
                eligibility = parse_country_eligibility(
                    raw.location_raw, raw.description_raw
                )

                token_prefix = raw.source_id.split(":")[0] if ":" in raw.source_id else ""
                hint = self._board_hints.get(f"{raw.source}:{token_prefix}")
                category, skills = classify_job(
                    raw.title, raw.description_raw, category_hint=hint
                )

                freshness, availability, is_active, exp_reason = compute_freshness(
                    posted_at=raw.posted_at,
                    last_seen_at=raw.fetched_at,
                    text=f"{raw.title}\n{raw.description_raw}",
                )

                near_match = self._repo.find_near_duplicate(
                    fingerprint,
                    title=raw.title,
                    company_name=raw.company_name,
                    source=raw.source,
                )
                possible_dup_id: str | None = None
                dup_sim: float | None = None
                dup_reason: str | None = None
                if near_match is not None:
                    possible_dup_id, dup_sim, dup_reason = near_match
                    near_duplicates_flagged += 1

                company = self._repo.get_or_create_company(raw.company_name)
                model = JobOpportunityModel(
                    source=raw.source,
                    source_id=raw.source_id,
                    company_id=company.id,
                    company_name=company.name,
                    title=raw.title,
                    location_raw=raw.location_raw,
                    category=category,
                    normalized_skills=skills,
                    remote_scope=eligibility.remote_scope.value,
                    eligible_countries=eligibility.eligible_countries,
                    excluded_countries=eligibility.excluded_countries,
                    work_auth_requirements=eligibility.work_auth_requirements,
                    eligibility_status=eligibility.eligibility_status.value,
                    source_claimed_eligibility=eligibility.source_claimed_eligibility,
                    country_eligibility_status=eligibility.country_eligibility_status.value,
                    work_authorization_status=eligibility.work_authorization_status.value,
                    eligibility_evidence=eligibility.eligibility_evidence,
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
                    duplicate_reason=dup_reason,
                    is_active=is_active,
                    freshness_status=freshness.value,
                    application_availability=availability.value,
                    expiration_reason=exp_reason,
                    last_seen_at=raw.fetched_at,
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
