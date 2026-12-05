"""Conservative country, remote-scope, and work-authorization eligibility parser.

Rule: A job described merely as "Remote" MUST NOT automatically be assumed
available in Nigeria; it defaults to ``remote_scope='unspecified'`` and
``eligibility_status='needs_review'`` unless explicit global/Nigeria eligibility
is stated.
"""

from __future__ import annotations

import re

from app.schemas.job import CountryEligibilityResult, EligibilityStatus, RemoteScope

_GLOBAL_PATTERNS = re.compile(
    r"\b(worldwide|global\s+remote|remote\s*[-—–(/]?\s*worldwide|anywhere\s+in\s+the\s+world|"
    r"work\s+from\s+anywhere|global\b)\b",
    re.IGNORECASE,
)

_NIGERIA_PATTERNS = re.compile(
    r"\b(nigeria|lagos|abuja|africa|emea)\b",
    re.IGNORECASE,
)

_RESTRICTED_COUNTRIES: list[tuple[str, re.Pattern[str]]] = [
    ("United States", re.compile(r"\b(u\.?s\.?a?\.?|united\s+states|us[- ]only|us\s+remote)\b", re.IGNORECASE)),
    ("Canada", re.compile(r"\b(canada|ontario|british\s+columbia|alberta|toronto|vancouver)\b", re.IGNORECASE)),
    ("United Kingdom", re.compile(r"\b(u\.?k\.?|united\s+kingdom|london|england|britain)\b", re.IGNORECASE)),
    ("European Union / Europe", re.compile(r"\b(european\s+union|eu[- ]only|europe[- ]only|europe|eea)\b", re.IGNORECASE)),
    ("Germany", re.compile(r"\b(germany|berlin|munich|deutschland)\b|\(m/[fw]/d\)", re.IGNORECASE)),
    ("Australia", re.compile(r"\b(australia|sydney|melbourne)\b", re.IGNORECASE)),
    ("India", re.compile(r"\b(india|bengaluru|bangalore|hyderabad|mumbai)\b", re.IGNORECASE)),
    ("LATAM", re.compile(r"\b(latam|latin\s+america|brazil|mexico|argentina|colombia)\b", re.IGNORECASE)),
    ("APAC", re.compile(r"\b(apac|asia[- ]pacific|singapore|japan)\b", re.IGNORECASE)),
]

_EXCLUDED_COUNTRY_RE = re.compile(
    r"(?:not\s+available\s+in|excluding|excluded\s*:?|cannot\s+hire\s+in|no\s+applicants\s+from)\s+([A-Za-z ,/]+)",
    re.IGNORECASE,
)

_WORK_AUTH_RE = re.compile(
    r"(must\s+be\s+(?:legally\s+)?authorized\s+to\s+work[^.\n;]*|"
    r"right\s+to\s+work\s+in\s+[^.\n;]*|"
    r"sponsorship\s+(?:is\s+)?not\s+available[^.\n;]*|"
    r"no\s+visa\s+sponsorship[^.\n;]*|"
    r"requires?\s+(?:us|uk|eu|canadian)\s+work\s+authorization[^.\n;]*)",
    re.IGNORECASE,
)

_REMOTE_MENTION_RE = re.compile(r"\bremote\b", re.IGNORECASE)
_HYBRID_ONSITE_RE = re.compile(r"\b(hybrid|on[- ]?site|in[- ]?office)\b", re.IGNORECASE)


def parse_country_eligibility(
    location_raw: str,
    description: str = "",
) -> CountryEligibilityResult:
    """Parse location and description into separate country/auth eligibility fields."""
    loc = (location_raw or "").strip()
    desc_head = (description or "")[:3000]
    combined = f"{loc}\n{desc_head}"

    work_auth_match = _WORK_AUTH_RE.search(combined)
    work_auth = work_auth_match.group(1).strip() if work_auth_match else None

    excluded_countries: list[str] = []
    if exc_match := _EXCLUDED_COUNTRY_RE.search(combined):
        raw_exc = exc_match.group(1).strip(" .,;")
        if raw_exc:
            excluded_countries.append(raw_exc)

    explicit_nigeria = bool(_NIGERIA_PATTERNS.search(loc)) or bool(
        re.search(r"\b(nigeria|lagos|abuja)\b", combined, re.IGNORECASE)
    )
    nigeria_explicitly_excluded = any(
        "nigeria" in item.lower() for item in excluded_countries
    )

    matched_regions: list[str] = []
    for label, pattern in _RESTRICTED_COUNTRIES:
        if pattern.search(loc):
            matched_regions.append(label)

    # Also check description for explicit non-Nigeria remote restrictions or work auth locks.
    desc_restricted_regions: list[str] = []
    for label, pattern in _RESTRICTED_COUNTRIES:
        if re.search(
            rf"(?:remote\s*(?:in|only|from|[-—–(/])\s*{pattern.pattern}|based\s+in\s+(?:the\s+)?{pattern.pattern}|"
            rf"right\s+to\s+work\s+in\s+(?:the\s+)?{pattern.pattern}|must\s+reside\s+in\s+{pattern.pattern})",
            combined,
            re.IGNORECASE,
        ):
            desc_restricted_regions.append(label)

    eligible_countries = list(dict.fromkeys(matched_regions + desc_restricted_regions))
    if explicit_nigeria and not nigeria_explicitly_excluded and "Nigeria" not in eligible_countries:
        eligible_countries.insert(0, "Nigeria")

    is_global = bool(_GLOBAL_PATTERNS.search(loc)) or bool(
        re.search(r"\b(worldwide|work\s+from\s+anywhere|global\s+remote)\b", desc_head, re.IGNORECASE)
    )
    mentions_remote = bool(_REMOTE_MENTION_RE.search(loc)) or (
        loc == "" and bool(_REMOTE_MENTION_RE.search(desc_head))
    )
    mentions_onsite_hybrid = bool(_HYBRID_ONSITE_RE.search(loc))

    if nigeria_explicitly_excluded:
        return CountryEligibilityResult(
            remote_scope=RemoteScope.RESTRICTED if mentions_remote else RemoteScope.ONSITE_OR_HYBRID,
            eligible_countries=eligible_countries,
            excluded_countries=excluded_countries,
            work_auth_requirements=work_auth,
            eligibility_status=EligibilityStatus.EXCLUDED,
        )

    if explicit_nigeria:
        scope = RemoteScope.GLOBAL if is_global else (
            RemoteScope.RESTRICTED if mentions_remote else RemoteScope.ONSITE_OR_HYBRID
        )
        return CountryEligibilityResult(
            remote_scope=scope,
            eligible_countries=eligible_countries,
            excluded_countries=excluded_countries,
            work_auth_requirements=work_auth,
            eligibility_status=EligibilityStatus.VERIFIED_ELIGIBLE,
        )

    if is_global and not eligible_countries and not work_auth:
        return CountryEligibilityResult(
            remote_scope=RemoteScope.GLOBAL,
            eligible_countries=["Worldwide"],
            excluded_countries=excluded_countries,
            work_auth_requirements=work_auth,
            eligibility_status=EligibilityStatus.VERIFIED_ELIGIBLE,
        )

    if eligible_countries:
        scope = RemoteScope.RESTRICTED if mentions_remote or not mentions_onsite_hybrid else RemoteScope.ONSITE_OR_HYBRID
        return CountryEligibilityResult(
            remote_scope=scope,
            eligible_countries=eligible_countries,
            excluded_countries=excluded_countries,
            work_auth_requirements=work_auth,
            eligibility_status=EligibilityStatus.EXCLUDED,
        )

    if work_auth:
        return CountryEligibilityResult(
            remote_scope=RemoteScope.RESTRICTED if mentions_remote else RemoteScope.UNKNOWN,
            eligible_countries=eligible_countries,
            excluded_countries=excluded_countries,
            work_auth_requirements=work_auth,
            eligibility_status=EligibilityStatus.NEEDS_REVIEW,
        )

    if mentions_remote:
        # Generic "Remote" without country details MUST NOT claim Nigeria eligibility.
        return CountryEligibilityResult(
            remote_scope=RemoteScope.UNSPECIFIED,
            eligible_countries=[],
            excluded_countries=excluded_countries,
            work_auth_requirements=None,
            eligibility_status=EligibilityStatus.NEEDS_REVIEW,
        )

    if mentions_onsite_hybrid:
        return CountryEligibilityResult(
            remote_scope=RemoteScope.ONSITE_OR_HYBRID,
            eligible_countries=[],
            excluded_countries=excluded_countries,
            work_auth_requirements=None,
            eligibility_status=EligibilityStatus.NEEDS_REVIEW,
        )

    return CountryEligibilityResult(
        remote_scope=RemoteScope.UNKNOWN,
        eligible_countries=[],
        excluded_countries=excluded_countries,
        work_auth_requirements=None,
        eligibility_status=EligibilityStatus.NEEDS_REVIEW,
    )
