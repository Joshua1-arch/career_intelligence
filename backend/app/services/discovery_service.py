"""Multi-source job discovery, normalization, deduplication, and persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

import app.integrations  # noqa: F401 — ensures adapters are registered
from app.core.config import Settings, get_settings, load_sources_config
from app.integrations.ashby import AshbyAdapter
from app.integrations.base import JobSourceAdapter, SourceFetchError, get_adapter_class
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.job_boards import (
    ArbeitnowAdapter,
    HimalayasAdapter,
    JobicyAdapter,
    WeWorkRemotelyAdapter,
)
from app.integrations.lever import LeverAdapter
from app.integrations.myjobmag import MyJobMagAdapter
from app.integrations.remoteok import RemoteOKAdapter
from app.integrations.remotive import RemotiveAdapter
from app.integrations.social_sources import (
    FacebookAdapter,
    LinkedInAdapter,
    RedditAdapter,
    SourceCredentialError,
    XAdapter,
)
from app.models.job import JobOpportunityModel, utcnow
from app.repositories.job_repo import JobRepository
from app.schemas.job import (
    DiscoveryRunOut,
    JobOpportunityOut,
    OpportunityIngestRequest,
    RawJobPosting,
    SearchQuery,
)
from app.services.categorizer import classify_job
from app.services.eligibility import parse_country_eligibility
from app.services.fingerprint import compute_simhash, normalize_jd_text
from app.services.freshness import compute_freshness
from app.services.opportunity_extractor import (
    build_raw_from_unstructured_post,
    extract_opportunity_fields,
    is_valid_job_announcement,
)
from app.services.url_normalizer import canonicalize_url


def build_configured_adapters(
    sources_cfg: dict[str, Any] | None = None,
    settings: Settings | None = None,
    repo: JobRepository | None = None,
) -> tuple[dict[str, JobSourceAdapter], dict[str, str]]:
    """Instantiate enabled adapters using DB-backed configs & boards seeded from YAML."""
    cfg = sources_cfg if sources_cfg is not None else load_sources_config()
    st = settings or get_settings()
    enabled_overrides: dict[str, bool] = {}
    if repo is not None:
        repo.seed_boards_from_config(cfg)
        repo.seed_source_configs_from_yaml(cfg, settings=st)
        for sc in repo.list_source_configs():
            enabled_overrides[sc.source_name] = sc.enabled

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
        if not isinstance(section, dict):
            continue
        is_enabled = enabled_overrides.get(name, bool(section.get("enabled", True)))
        if not is_enabled:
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
        elif name == "myjobmag":
            adapters[name] = MyJobMagAdapter(
                feed_url=str(section.get("feed_url") or "https://www.myjobmag.com/jobs"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "arbeitnow":
            adapters[name] = ArbeitnowAdapter(
                feed_url=str(section.get("feed_url") or "https://www.arbeitnow.com/api/job-board-api"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "jobicy":
            adapters[name] = JobicyAdapter(
                feed_url=str(section.get("feed_url") or "https://jobicy.com/api/v2/remote-jobs"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "himalayas":
            adapters[name] = HimalayasAdapter(
                feed_url=str(section.get("feed_url") or "https://himalayas.app/jobs/api"),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_retries=st.http_max_retries,
                max_redirects=st.http_max_redirects,
            )
        elif name == "weworkremotely":
            adapters[name] = WeWorkRemotelyAdapter(
                feed_url=str(section.get("feed_url") or "https://weworkremotely.com/remote-jobs.rss"),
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
        elif name == "reddit":
            adapters[name] = RedditAdapter(
                client_id=st.reddit_client_id,
                client_secret=st.reddit_client_secret,
                user_agent=st.reddit_user_agent,
                subreddits=list(section.get("subreddits") or []),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_redirects=st.http_max_redirects,
            )
        elif name == "x":
            adapters[name] = XAdapter(
                bearer_token=st.x_bearer_token,
                search_queries=list(section.get("search_queries") or []),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
                max_redirects=st.http_max_redirects,
            )
        elif name == "linkedin":
            adapters[name] = LinkedInAdapter(
                access_token=st.linkedin_access_token,
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
            )
        elif name == "facebook":
            adapters[name] = FacebookAdapter(
                access_token=st.meta_access_token,
                page_ids=list(section.get("page_ids") or []),
                attribution_required=bool(section.get("attribution_required", True)),
                attribution_text=str(section.get("attribution_text") or ""),
                timeout_s=st.http_timeout_seconds,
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

    def _persist_raw_posting(
        self,
        raw: RawJobPosting,
        *,
        run_id: str | None = None,
    ) -> tuple[str, JobOpportunityModel | None]:
        """Normalize, extract, deduplicate, and persist one ``RawJobPosting``.

        Returns ``("new", model)``, ``("exact_duplicate", existing)``, or
        ``("skipped", None)``.
        """
        canonical_url = canonicalize_url(raw.listing_url)
        if not canonical_url:
            return "skipped", None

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
            return "exact_duplicate", existing

        if not is_valid_job_announcement(
            title=raw.title, text=raw.description_raw, source=raw.source
        ):
            return "skipped", None

        extracted = extract_opportunity_fields(raw)
        desc_norm = normalize_jd_text(raw.description_raw)
        fingerprint = compute_simhash(raw.description_raw)
        eligibility = parse_country_eligibility(raw.location_raw, raw.description_raw)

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
            application_url=extracted.application_url,
        )
        possible_dup_id: str | None = None
        dup_sim: float | None = None
        dup_reason: str | None = None
        if near_match is not None:
            possible_dup_id, dup_sim, dup_reason = near_match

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
            application_url=extracted.application_url,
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
            discovery_run_id=run_id,
            employment_type=extracted.employment_type,
            work_mode=extracted.work_mode,
            compensation_text=extracted.compensation_text,
            compensation_min=extracted.compensation_min,
            compensation_max=extracted.compensation_max,
            compensation_currency=extracted.compensation_currency,
            experience_level=extracted.experience_level,
            education_requirements=extracted.education_requirements,
            responsibilities=extracted.responsibilities,
            application_deadline=extracted.application_deadline,
            source_platform=raw.source_platform or raw.source,
            source_author=raw.source_author,
            is_direct_employer=extracted.is_direct_employer,
            is_incomplete=extracted.is_incomplete,
            scam_risk_flags=extracted.scam_risk_flags,
            source_reliability=extracted.source_reliability,
        )
        self._repo.create_opportunity(model)
        return "new", model

    def ingest_unstructured_post(
        self, payload: OpportunityIngestRequest
    ) -> JobOpportunityOut:
        """Extract and store a user-authorized social or manual recruitment post."""
        raw = build_raw_from_unstructured_post(
            source_platform=payload.source_platform,
            raw_text=payload.raw_text,
            post_url=payload.post_url,
            application_url=payload.application_url,
            source_author=payload.source_author,
            company_name=payload.company_name,
            title_hint=payload.title_hint,
            posted_at=payload.posted_at,
        )
        outcome, model = self._persist_raw_posting(raw, run_id=None)
        if model is None:
            raise ValueError(
                "Post could not be ingested as a valid job vacancy (missing hiring signals or valid URL)."
            )
        return JobOpportunityOut.model_validate(model)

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
            except SourceCredentialError as exc:
                msg = f"{source_name}: {exc}"
                errors.append(msg)
                self._repo.record_source_sync_result(
                    source_name,
                    error=str(exc),
                    api_status="partner_approval_required"
                    if source_name == "linkedin"
                    else "credentials_required",
                )
                continue
            except SourceFetchError as exc:
                errors.append(f"{source_name}: {exc}")
                self._repo.record_source_sync_result(
                    source_name, error=str(exc), api_status="error"
                )
                continue
            except Exception as exc:
                errors.append(f"{source_name}: unexpected error: {exc}")
                self._repo.record_source_sync_result(
                    source_name, error=str(exc), api_status="error"
                )
                continue

            adapter_errors = getattr(adapter, "last_errors", None)
            if isinstance(adapter_errors, list) and adapter_errors:
                errors.extend(adapter_errors)

            total_fetched += len(raw_postings)
            src_new = 0
            src_dup = 0

            for raw in raw_postings:
                outcome, model = self._persist_raw_posting(raw, run_id=run.id)
                if outcome == "exact_duplicate":
                    exact_duplicates += 1
                    src_dup += 1
                elif outcome == "new" and model is not None:
                    new_stored += 1
                    src_new += 1
                    if model.possible_duplicate_of_id is not None:
                        near_duplicates_flagged += 1
                        src_dup += 1

            self._repo.record_source_sync_result(
                source_name,
                discovered=len(raw_postings),
                extracted=src_new,
                duplicates=src_dup,
                error=None,
                api_status="ready",
            )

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
