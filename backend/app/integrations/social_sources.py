"""Official-API-only social and community opportunity adapters (Reddit, X, LinkedIn, Facebook)."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx

from app.core.http_guard import ResolverFn, safe_get
from app.integrations.ats_common import parse_iso_datetime
from app.integrations.base import (
    SourceFetchError,
    call_with_retry,
    default_headers,
    is_http_url,
    matches_query,
    register_adapter,
)
from app.schemas.job import RawJobPosting, SearchQuery
from app.services.opportunity_extractor import is_valid_job_announcement


class SourceCredentialError(SourceFetchError):
    """Raised when an official social/partner API requires unconfigured credentials or approval."""


def _parse_json_dict(resp: httpx.Response, source_label: str) -> dict[str, Any]:
    try:
        payload = resp.json()
    except Exception as exc:
        raise SourceFetchError(f"{source_label} returned invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise SourceFetchError(f"{source_label} returned malformed payload (expected JSON object).")
    return payload


@register_adapter("reddit")
class RedditAdapter:
    """Official Reddit OAuth2 API adapter (requires REDDIT_CLIENT_ID & REDDIT_CLIENT_SECRET)."""

    name: ClassVar[str] = "reddit"

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        user_agent: str = "CareerIntelligence/0.4 (job-discovery)",
        subreddits: list[str] | None = None,
        attribution_required: bool = True,
        attribution_text: str = "Discovered from public Reddit hiring post via official Reddit OAuth2 API.",
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._client_id = (client_id or "").strip()
        self._client_secret = (client_secret or "").strip()
        self._user_agent = user_agent
        self._subreddits = subreddits or ["forhire", "RemoteJobs", "hiring"]
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def _obtain_token(self) -> str:
        def _call() -> dict[str, Any]:
            resp = self._client.post(
                "https://www.reddit.com/api/v1/access_token",
                auth=(self._client_id, self._client_secret),
                data={"grant_type": "client_credentials"},
                headers={"User-Agent": self._user_agent},
            )
            resp.raise_for_status()
            return _parse_json_dict(resp, "Reddit OAuth")

        payload = call_with_retry(
            _call,
            max_attempts=self._max_retries,
            sleep=self._sleep,
            rand=self._rand,
        )
        token = payload.get("access_token")
        if not token:
            raise SourceFetchError("Reddit OAuth token response missing access_token.")
        return str(token)

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        if not self._client_id or not self._client_secret:
            raise SourceCredentialError(
                "Reddit OAuth2 credentials not configured (set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET)."
            )
        try:
            token = self._obtain_token()
        except SourceFetchError:
            raise
        except Exception as exc:
            raise SourceFetchError(f"Reddit OAuth2 authentication failed: {exc}") from exc

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        limit = query.limit_per_source or 25
        headers = {
            "Authorization": f"Bearer {token}",
            "User-Agent": self._user_agent,
        }

        for sub in self._subreddits:
            after: str | None = None
            while len(results) < limit:
                params: dict[str, Any] = {"limit": min(limit - len(results), 25)}
                if after:
                    params["after"] = after
                url = f"https://oauth.reddit.com/r/{sub}/new"
                try:
                    def _call() -> dict[str, Any]:
                        resp = safe_get(
                            self._client,
                            url,
                            params=params,
                            headers=headers,
                            max_redirects=self._max_redirects,
                            resolver=self._resolver,
                        )
                        resp.raise_for_status()
                        return _parse_json_dict(resp, f"Reddit r/{sub}")

                    payload = call_with_retry(
                        _call,
                        max_attempts=self._max_retries,
                        sleep=self._sleep,
                        rand=self._rand,
                    )
                except SourceFetchError:
                    raise
                except Exception as exc:
                    raise SourceFetchError(f"Reddit fetch failed for r/{sub}: {exc}") from exc

                data_obj = payload.get("data")
                if not isinstance(data_obj, dict) or not isinstance(data_obj.get("children"), list):
                    raise SourceFetchError(f"Malformed Reddit payload for r/{sub}: expected data.children list.")

                children = data_obj["children"]
                if not children:
                    break

                for child in children:
                    data = child.get("data") if isinstance(child, dict) else None
                    if not isinstance(data, dict):
                        continue
                    post_id = str(data.get("id") or "").strip()
                    title = str(data.get("title") or "").strip()
                    selftext = str(data.get("selftext") or "").strip()
                    permalink = str(data.get("permalink") or "").strip()
                    post_url = f"https://www.reddit.com{permalink}" if permalink else str(data.get("url") or "")
                    ext_url = str(data.get("url") or "").strip()
                    if not post_id or not title or not is_http_url(post_url):
                        continue
                    if not is_valid_job_announcement(title=title, text=selftext, source=self.name):
                        continue
                    if not matches_query(title=title, description=selftext, location="", query=query):
                        continue

                    results.append(
                        RawJobPosting(
                            source=self.name,
                            source_id=f"{sub}:{post_id}",
                            title=title,
                            company_name="Unknown",
                            location_raw="",
                            listing_url=post_url,
                            application_url=ext_url if is_http_url(ext_url) and "reddit.com" not in ext_url else None,
                            description_raw=selftext or title,
                            posted_at=parse_iso_datetime(data.get("created_utc")),
                            fetched_at=fetched_at,
                            attribution_required=self._attribution_required,
                            attribution_text=self._attribution_text,
                            source_platform=self.name,
                            source_author=str(data.get("author") or "").strip() or None,
                            source_reliability="community_unverified",
                        )
                    )
                    if len(results) >= limit:
                        return results

                after = data_obj.get("after")
                if not after:
                    break
        return results


@register_adapter("x")
class XAdapter:
    """Official X API v2 recent-search adapter (requires X_BEARER_TOKEN)."""

    name: ClassVar[str] = "x"

    def __init__(
        self,
        *,
        bearer_token: str | None = None,
        search_queries: list[str] | None = None,
        attribution_required: bool = True,
        attribution_text: str = "Discovered from public X post via official X API v2.",
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._bearer_token = (bearer_token or "").strip()
        self._search_queries = search_queries or [
            '(hiring OR "we are hiring" OR "AI trainer" OR "data annotator") -is:retweet lang:en'
        ]
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        if not self._bearer_token:
            raise SourceCredentialError(
                "X API v2 bearer token not configured (set X_BEARER_TOKEN)."
            )
        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        limit = query.limit_per_source or 20
        headers = {
            **default_headers(),
            "Authorization": f"Bearer {self._bearer_token}",
        }
        for q_str in self._search_queries:
            next_token: str | None = None
            while len(results) < limit:
                params: dict[str, Any] = {
                    "query": q_str,
                    "max_results": min(max(limit, 10), 50),
                    "tweet.fields": "created_at,author_id",
                    "expansions": "author_id",
                }
                if next_token:
                    params["next_token"] = next_token
                try:
                    def _call() -> dict[str, Any]:
                        resp = safe_get(
                            self._client,
                            "https://api.twitter.com/2/tweets/search/recent",
                            params=params,
                            headers=headers,
                            max_redirects=self._max_redirects,
                            resolver=self._resolver,
                        )
                        resp.raise_for_status()
                        return _parse_json_dict(resp, "X API v2")

                    payload = call_with_retry(
                        _call,
                        max_attempts=self._max_retries,
                        sleep=self._sleep,
                        rand=self._rand,
                    )
                except SourceFetchError:
                    raise
                except Exception as exc:
                    raise SourceFetchError(f"X API v2 fetch failed: {exc}") from exc

                tweets = payload.get("data")
                if tweets is None:
                    break
                if not isinstance(tweets, list):
                    raise SourceFetchError("Malformed X API v2 payload: expected 'data' list.")

                users = {
                    u["id"]: u.get("username")
                    for u in payload.get("includes", {}).get("users", [])
                    if isinstance(u, dict) and "id" in u
                }
                for tweet in tweets:
                    if not isinstance(tweet, dict):
                        continue
                    tid = str(tweet.get("id") or "").strip()
                    text = str(tweet.get("text") or "").strip()
                    author = users.get(tweet.get("author_id"), "unknown")
                    title = text.splitlines()[0][:120] if text else ""
                    if not tid or not is_valid_job_announcement(title=title, text=text, source=self.name):
                        continue
                    if not matches_query(title=title, description=text, location="", query=query):
                        continue
                    post_url = f"https://x.com/{author}/status/{tid}"
                    results.append(
                        RawJobPosting(
                            source=self.name,
                            source_id=tid,
                            title=title,
                            company_name=f"@{author}" if author != "unknown" else "Unknown",
                            location_raw="",
                            listing_url=post_url,
                            application_url=None,
                            description_raw=text,
                            posted_at=parse_iso_datetime(tweet.get("created_at")),
                            fetched_at=fetched_at,
                            attribution_required=self._attribution_required,
                            attribution_text=self._attribution_text,
                            source_platform=self.name,
                            source_author=f"@{author}",
                            source_reliability="community_unverified",
                        )
                    )
                    if len(results) >= limit:
                        return results

                meta = payload.get("meta")
                next_token = meta.get("next_token") if isinstance(meta, dict) else None
                if not next_token:
                    break
        return results


@register_adapter("linkedin")
class LinkedInAdapter:
    """Official LinkedIn Partner API boundary (general public scraping prohibited)."""

    name: ClassVar[str] = "linkedin"

    def __init__(
        self,
        *,
        access_token: str | None = None,
        attribution_required: bool = True,
        attribution_text: str = "Sourced from LinkedIn via approved Partner API.",
    ) -> None:
        self._access_token = (access_token or "").strip()
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        if not self._access_token:
            raise SourceCredentialError(
                "LinkedIn Partner API approval and LINKEDIN_ACCESS_TOKEN are required; use /api/v1/discovery/ingest for user-authorized LinkedIn posts."
            )
        raise SourceCredentialError(
            "LinkedIn automated job search requires approved Talent/Partner API endpoints; use /api/v1/discovery/ingest for user-authorized LinkedIn posts."
        )


@register_adapter("facebook")
class FacebookAdapter:
    """Official Meta Graph API adapter for public company pages (requires META_ACCESS_TOKEN)."""

    name: ClassVar[str] = "facebook"

    def __init__(
        self,
        *,
        access_token: str | None = None,
        page_ids: list[str] | None = None,
        attribution_required: bool = True,
        attribution_text: str = "Discovered from public Facebook Page announcement via Meta Graph API.",
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._access_token = (access_token or "").strip()
        self._page_ids = page_ids or []
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        if not self._access_token:
            raise SourceCredentialError(
                "Meta Graph API token not configured (set META_ACCESS_TOKEN with public page permissions)."
            )
        if not self._page_ids:
            return []

        fetched_at = datetime.now(UTC)
        results: list[RawJobPosting] = []
        limit = query.limit_per_source or 20
        for page_id in self._page_ids:
            next_url: str | None = f"https://graph.facebook.com/v21.0/{page_id}/posts"
            params: dict[str, Any] | None = {
                "fields": "id,message,created_time,permalink_url",
                "limit": min(limit, 25),
                "access_token": self._access_token,
            }
            while next_url and len(results) < limit:
                cur_url = next_url
                cur_params = params
                try:
                    def _call() -> dict[str, Any]:
                        resp = safe_get(
                            self._client,
                            cur_url,
                            params=cur_params,
                            headers=default_headers(),
                            max_redirects=self._max_redirects,
                            resolver=self._resolver,
                        )
                        resp.raise_for_status()
                        return _parse_json_dict(resp, f"Meta Graph API ({page_id})")

                    payload = call_with_retry(
                        _call,
                        max_attempts=self._max_retries,
                        sleep=self._sleep,
                        rand=self._rand,
                    )
                except SourceFetchError:
                    raise
                except Exception as exc:
                    raise SourceFetchError(f"Facebook Graph API fetch failed for {page_id}: {exc}") from exc

                posts = payload.get("data")
                if not isinstance(posts, list):
                    raise SourceFetchError(f"Malformed Meta Graph payload for {page_id}: expected 'data' list.")

                for post in posts:
                    if not isinstance(post, dict):
                        continue
                    pid = str(post.get("id") or "").strip()
                    msg = str(post.get("message") or "").strip()
                    purl = str(post.get("permalink_url") or "").strip()
                    title = msg.splitlines()[0][:120] if msg else ""
                    if not pid or not is_http_url(purl):
                        continue
                    if not is_valid_job_announcement(title=title, text=msg, source=self.name):
                        continue
                    if not matches_query(title=title, description=msg, location="", query=query):
                        continue
                    results.append(
                        RawJobPosting(
                            source=self.name,
                            source_id=pid,
                            title=title,
                            company_name=page_id,
                            location_raw="",
                            listing_url=purl,
                            application_url=None,
                            description_raw=msg,
                            posted_at=parse_iso_datetime(post.get("created_time")),
                            fetched_at=fetched_at,
                            attribution_required=self._attribution_required,
                            attribution_text=self._attribution_text,
                            source_platform=self.name,
                            source_author=page_id,
                            source_reliability="community_unverified",
                        )
                    )
                    if len(results) >= limit:
                        return results

                paging = payload.get("paging")
                next_url = paging.get("next") if isinstance(paging, dict) else None
                params = None
        return results
