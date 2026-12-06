"""Unified opportunity extraction, job-vs-non-job classification, and quality checks.

Processes both structured job-board postings and unstructured social-media /
manual recruitment announcements without inventing missing fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from app.schemas.job import RawJobPosting

_FOR_HIRE_SEEKER_RE = re.compile(
    r"^\s*\[?\s*for\s+hire\s*\]?|\b(looking\s+for\s+(?:a\s+)?(?:job|work|role)|"
    r"hire\s+me|available\s+for\s+work|seeking\s+employment)\b",
    re.IGNORECASE,
)
_HIRING_SIGNAL_RE = re.compile(
    r"\b(hiring|we\s+are\s+looking\s+for|seeking\s+a|vacancy|vacancies|job\s+opening|"
    r"apply\s+(?:now|here|via|at)|send\s+(?:your\s+)?(?:cv|resume)|open\s+role|"
    r"contract\s+opportunity|ai\s+trainer|data\s+annotator|freelance\s+role|"
    r"research\s+assistant|full[- ]time|part[- ]time)\b",
    re.IGNORECASE,
)

_EMPLOYMENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("internship", re.compile(r"\b(intern|internship|nysc|siwes)\b", re.IGNORECASE)),
    ("freelance", re.compile(r"\b(freelance|freelancer|gig|task[- ]based)\b", re.IGNORECASE)),
    ("contract", re.compile(r"\b(contract|contractor|1099|fixed[- ]term|consulting)\b", re.IGNORECASE)),
    ("part_time", re.compile(r"\b(part[- ]time)\b", re.IGNORECASE)),
    ("full_time", re.compile(r"\b(full[- ]time|permanent)\b", re.IGNORECASE)),
]

_WORK_MODE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("hybrid", re.compile(r"\b(hybrid)\b", re.IGNORECASE)),
    ("onsite", re.compile(r"\b(on[- ]?site|in[- ]?office|in[- ]?person)\b", re.IGNORECASE)),
    ("remote", re.compile(r"\b(remote|work\s+from\s+home|wfh|distributed)\b", re.IGNORECASE)),
]

_EXPERIENCE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("lead", re.compile(r"\b(principal|staff|lead|head\s+of|director)\b", re.IGNORECASE)),
    ("senior", re.compile(r"\b(senior|sr\.?|5\+\s*years|6\+\s*years|7\+\s*years)\b", re.IGNORECASE)),
    ("mid", re.compile(r"\b(mid[- ]?level|intermediate|2\+\s*years|3\+\s*years|4\+\s*years)\b", re.IGNORECASE)),
    ("entry", re.compile(r"\b(entry[- ]?level|junior|jr\.?|graduate|associate|intern)\b", re.IGNORECASE)),
]

_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₦": "NGN"}
_COMP_RANGE_RE = re.compile(
    r"(?P<cur>USD|EUR|GBP|NGN|CAD|AUD|\$|€|£|₦)\s*"
    r"(?P<min>\d[\d,]*(?:\.\d+)?)\s*(?P<min_k>[kK])?"
    r"(?:\s*[-–to]+\s*(?:USD|EUR|GBP|NGN|CAD|AUD|\$|€|£|₦)?\s*"
    r"(?P<max>\d[\d,]*(?:\.\d+)?)\s*(?P<max_k>[kK])?)?"
    r"(?:\s*(?:per\s+|/\s*)?(?P<period>year|yr|annum|month|mo|hour|hr))?",
    re.IGNORECASE,
)

_EDUCATION_RE = re.compile(
    r"((?:bachelor'?s|master'?s|ph\.?d|b\.?sc|m\.?sc|mls|medical\s+laboratory|"
    r"degree\s+in|diploma\s+in)[^.\n;]{0,140})",
    re.IGNORECASE,
)
_DEADLINE_RE = re.compile(
    r"(?:deadline|closing\s+date|apply\s+by|expires?)\s*[:\-]?\s*"
    r"([A-Za-z0-9,/\- ]{6,32})",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_SCAM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "upfront_fee_or_payment_requested",
        re.compile(r"\b(registration\s+fee|processing\s+fee|pay\s+to\s+apply|training\s+fee)\b", re.IGNORECASE),
    ),
    (
        "messaging_only_application",
        re.compile(r"\b(dm\s+me\s+on\s+telegram|whatsapp\s+only|message\s+on\s+whatsapp)\b", re.IGNORECASE),
    ),
    (
        "unrealistic_guaranteed_pay",
        re.compile(r"\b(guaranteed\s+\$?\d{4,}\s+daily|no\s+experience\s+needed\s+make\s+\$\d+)\b", re.IGNORECASE),
    ),
]
_THIRD_PARTY_RE = re.compile(
    r"\b(on\s+behalf\s+of\s+our\s+client|recruiting\s+agency|staffing\s+firm|"
    r"our\s+client\s+is\s+hiring|reposted\s+from)\b",
    re.IGNORECASE,
)
_FIRST_PARTY_RE = re.compile(
    r"\b(we\s+are\s+hiring|join\s+our\s+team|at\s+our\s+company|we're\s+looking\s+for)\b",
    re.IGNORECASE,
)


@dataclass
class ExtractedOpportunityFields:
    """Normalized metadata extracted from a job posting or social announcement."""

    employment_type: str = "unknown"
    work_mode: str = "unknown"
    compensation_text: str | None = None
    compensation_min: float | None = None
    compensation_max: float | None = None
    compensation_currency: str | None = None
    experience_level: str = "unspecified"
    education_requirements: str | None = None
    responsibilities: list[str] = field(default_factory=list)
    application_deadline: datetime | None = None
    application_url: str | None = None
    is_direct_employer: bool | None = None
    is_incomplete: bool = False
    scam_risk_flags: list[str] = field(default_factory=list)
    source_reliability: str = "standard"


def is_valid_job_announcement(*, title: str, text: str, source: str = "") -> bool:
    """Reject job-seeker '[For Hire]' posts and non-vacancy chatter on social sources."""
    combined = f"{title}\n{text}".strip()
    if not title.strip() or len(combined) < 20:
        return False
    if _FOR_HIRE_SEEKER_RE.search(title):
        return False
    if source in {"reddit", "x", "facebook", "linkedin", "linkedin_manual"}:
        if _FOR_HIRE_SEEKER_RE.search(combined) and not _HIRING_SIGNAL_RE.search(combined):
            return False
        if not _HIRING_SIGNAL_RE.search(combined):
            return False
    return True


def _parse_number(num_str: str, k_suffix: str | None) -> float | None:
    try:
        val = float(num_str.replace(",", ""))
        if k_suffix:
            val *= 1000.0
        return val
    except ValueError:
        return None


def _extract_compensation(
    text: str,
    *,
    hint_text: str | None = None,
    hint_min: float | None = None,
    hint_max: float | None = None,
    hint_currency: str | None = None,
) -> tuple[str | None, float | None, float | None, str | None]:
    if hint_text or hint_min is not None or hint_max is not None:
        return hint_text, hint_min, hint_max, hint_currency
    match = _COMP_RANGE_RE.search(text or "")
    if not match:
        return None, None, None, None
    raw_cur = match.group("cur")
    currency = _CURRENCY_SYMBOLS.get(raw_cur, raw_cur.upper())
    min_val = _parse_number(match.group("min"), match.group("min_k"))
    max_val = (
        _parse_number(match.group("max"), match.group("max_k"))
        if match.group("max")
        else None
    )
    return match.group(0).strip(), min_val, max_val, currency


def _extract_responsibilities(text: str) -> list[str]:
    lines = [ln.strip(" •-*-\t") for ln in (text or "").splitlines()]
    capture = False
    items: list[str] = []
    for raw_ln in (text or "").splitlines():
        stripped = raw_ln.strip()
        if re.match(r"^(responsibilities|what\s+you(?:'ll|\s+will)\s+do|duties)\s*:?$", stripped, re.I):
            capture = True
            continue
        if capture:
            if not stripped:
                if items:
                    break
                continue
            if stripped.startswith(("-", "*", "•")) and len(stripped) > 8:
                items.append(stripped.lstrip("-*• ").strip())
                if len(items) >= 6:
                    break
            elif items:
                break
    if items:
        return items
    # Fallback: pick concise action bullets if present
    for ln in lines:
        if len(ln) >= 24 and any(
            ln.lower().startswith(v)
            for v in ("build ", "design ", "develop ", "analyze ", "evaluate ", "conduct ", "manage ")
        ):
            items.append(ln[:220])
            if len(items) >= 4:
                break
    return items


def _parse_deadline(text: str) -> datetime | None:
    match = _DEADLINE_RE.search(text or "")
    if not match:
        return None
    raw = match.group(1).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    try:
        dt = parsedate_to_datetime(raw)
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:
        return None


def _extract_application_url(
    *,
    listing_url: str,
    explicit_app_url: str | None,
    description: str,
) -> str | None:
    if explicit_app_url and explicit_app_url.strip():
        return explicit_app_url.strip()
    listing_host = urlparse(listing_url).netloc.lower()
    for candidate in _URL_RE.findall(description or ""):
        cand = candidate.rstrip(".,;:)")
        cand_host = urlparse(cand).netloc.lower()
        if cand_host and cand_host != listing_host:
            return cand
    return None


def extract_opportunity_fields(raw: RawJobPosting) -> ExtractedOpportunityFields:
    """Extract structured metadata and quality flags from a ``RawJobPosting``."""
    combined = f"{raw.title}\n{raw.location_raw}\n{raw.description_raw}"

    employment_type = raw.employment_type or "unknown"
    if employment_type == "unknown":
        for label, pat in _EMPLOYMENT_PATTERNS:
            if pat.search(combined):
                employment_type = label
                break

    work_mode = raw.work_mode or "unknown"
    if work_mode == "unknown":
        for label, pat in _WORK_MODE_PATTERNS:
            if pat.search(combined):
                work_mode = label
                break

    experience_level = raw.experience_level or "unspecified"
    if experience_level == "unspecified":
        for label, pat in _EXPERIENCE_PATTERNS:
            if pat.search(combined):
                experience_level = label
                break

    comp_text, comp_min, comp_max, comp_cur = _extract_compensation(
        raw.description_raw,
        hint_text=raw.compensation_text,
        hint_min=raw.compensation_min,
        hint_max=raw.compensation_max,
        hint_currency=raw.compensation_currency,
    )

    edu_match = _EDUCATION_RE.search(raw.description_raw or "")
    education_req = raw.education_requirements or (edu_match.group(1).strip() if edu_match else None)
    responsibilities = list(raw.responsibilities) if raw.responsibilities else _extract_responsibilities(raw.description_raw)
    deadline = raw.application_deadline or _parse_deadline(raw.description_raw)
    app_url = _extract_application_url(
        listing_url=raw.listing_url,
        explicit_app_url=raw.application_url,
        description=raw.description_raw,
    )

    is_direct = raw.is_direct_employer
    if is_direct is None:
        if raw.source in {"greenhouse", "ashby", "lever"}:
            is_direct = True
        elif _THIRD_PARTY_RE.search(raw.description_raw or ""):
            is_direct = False
        elif _FIRST_PARTY_RE.search(raw.description_raw or ""):
            is_direct = True

    scam_flags = [
        flag for flag, pat in _SCAM_PATTERNS if pat.search(combined)
    ]
    if not app_url:
        scam_flags.append("missing_application_link")
    if not raw.company_name or raw.company_name.strip().lower() in {"unknown", "a reputable company", "confidential"}:
        scam_flags.append("ambiguous_company")

    is_incomplete = bool(
        not raw.company_name.strip()
        or raw.company_name.strip().lower() == "unknown"
        or len((raw.description_raw or "").strip()) < 40
        or not app_url
    )

    reliability = raw.source_reliability or (
        "community_unverified"
        if raw.source in {"reddit", "x", "facebook", "linkedin_manual"}
        else "high"
        if raw.source in {"greenhouse", "ashby", "lever", "remotive", "remoteok", "myjobmag", "arbeitnow", "jobicy", "himalayas", "weworkremotely"}
        else "standard"
    )

    return ExtractedOpportunityFields(
        employment_type=employment_type,
        work_mode=work_mode,
        compensation_text=comp_text,
        compensation_min=comp_min,
        compensation_max=comp_max,
        compensation_currency=comp_cur,
        experience_level=experience_level,
        education_requirements=education_req,
        responsibilities=responsibilities,
        application_deadline=deadline,
        application_url=app_url,
        is_direct_employer=is_direct,
        is_incomplete=is_incomplete,
        scam_risk_flags=scam_flags,
        source_reliability=reliability,
    )


def build_raw_from_unstructured_post(
    *,
    source_platform: str,
    raw_text: str,
    post_url: str,
    application_url: str | None = None,
    source_author: str | None = None,
    company_name: str | None = None,
    title_hint: str | None = None,
    posted_at: datetime | None = None,
) -> RawJobPosting:
    """Convert a pasted/fetched social or recruitment announcement into ``RawJobPosting``."""
    cleaned = raw_text.strip()
    first_line = next((ln.strip() for ln in cleaned.splitlines() if ln.strip()), "")
    title = (title_hint or first_line or "Untitled Opportunity")[:240]
    company = (company_name or source_author or "Unknown").strip() or "Unknown"
    source_id = f"manual:{abs(hash(post_url))}"
    return RawJobPosting(
        source=source_platform.strip().lower(),
        source_id=source_id,
        title=title,
        company_name=company,
        location_raw="",
        listing_url=post_url.strip(),
        application_url=application_url.strip() if application_url else None,
        description_raw=cleaned,
        posted_at=posted_at,
        fetched_at=datetime.now(UTC),
        attribution_required=True,
        attribution_text=f"Sourced from {source_platform} post ({post_url.strip()}).",
        source_platform=source_platform.strip().lower(),
        source_author=source_author.strip() if source_author else None,
        source_reliability="community_unverified",
    )
