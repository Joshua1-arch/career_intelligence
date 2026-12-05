"""Shared multi-board ATS HTTP fetch, normalization, and circuit-breaker orchestration."""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.http_guard import ResolverFn, safe_get
from app.integrations.base import SourceFetchError, call_with_retry, default_headers
from app.schemas.job import RawJobPosting, SearchQuery


def normalize_boards(
    boards: Sequence[str | dict[str, Any]],
) -> list[tuple[str, str]]:
    """Normalize board configs into ``(token, company_name)`` pairs."""
    normalized: list[tuple[str, str]] = []
    for entry in boards:
        if isinstance(entry, str) and entry.strip():
            token = entry.strip()
            normalized.append((token, token))
        elif isinstance(entry, dict) and str(entry.get("token") or entry.get("board_token") or "").strip():
            token = str(entry.get("token") or entry.get("board_token")).strip()
            company_name = str(entry.get("company_name") or token).strip()
            normalized.append((token, company_name))
    return normalized


def parse_iso_datetime(value: Any) -> datetime | None:
    """Parse ISO-8601 strings or millisecond/second timestamps into UTC datetime."""
    if isinstance(value, (int, float)) and value > 0:
        ts = float(value) / 1000.0 if value > 1e11 else float(value)
        try:
            return datetime.fromtimestamp(ts, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


class MultiBoardATSAdapter:
    """Shared base for per-company ATS adapters (Greenhouse, Ashby, Lever)."""

    name: str = ""

    def __init__(
        self,
        *,
        boards: Sequence[str | dict[str, Any]] = (),
        api_base_url: str,
        attribution_required: bool = False,
        attribution_text: str = "",
        timeout_s: float = 15.0,
        max_retries: int = 3,
        max_redirects: int = 5,
        circuit_breaker_threshold: int = 3,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        self._boards = normalize_boards(boards)
        self._api_base_url = api_base_url.rstrip("/")
        self._attribution_required = attribution_required
        self._attribution_text = attribution_text
        self._max_retries = max_retries
        self._max_redirects = max_redirects
        self._circuit_breaker_threshold = circuit_breaker_threshold
        self._resolver = resolver
        self._sleep = sleep
        self._rand = rand
        self._client = client or httpx.Client(timeout=timeout_s)
        self.last_errors: list[str] = []

    def _board_url(self, token: str) -> tuple[str, dict[str, Any] | None]:
        raise NotImplementedError

    def _parse_board_payload(
        self,
        payload: Any,
        token: str,
        company_name: str,
        query: SearchQuery,
        fetched_at: datetime,
    ) -> list[RawJobPosting]:
        raise NotImplementedError

    def fetch(self, query: SearchQuery) -> list[RawJobPosting]:
        """Poll all configured boards with per-board retry and circuit breaker."""
        self.last_errors = []
        if not self._boards:
            return []

        postings: list[RawJobPosting] = []
        consecutive_failures = 0

        for token, company_name in self._boards:
            try:
                board_postings = self._fetch_board(token, company_name, query)
                postings.extend(board_postings)
                consecutive_failures = 0
                if query.limit_per_source and len(postings) >= query.limit_per_source:
                    return postings[: query.limit_per_source]
            except SourceFetchError as exc:
                consecutive_failures += 1
                self.last_errors.append(str(exc))
                if consecutive_failures >= self._circuit_breaker_threshold:
                    break

        return postings

    def _fetch_board(
        self, token: str, company_name: str, query: SearchQuery
    ) -> list[RawJobPosting]:
        url, params = self._board_url(token)

        def _call() -> Any:
            resp = safe_get(
                self._client,
                url,
                params=params,
                headers=default_headers(),
                max_redirects=self._max_redirects,
                resolver=self._resolver,
            )
            resp.raise_for_status()
            return resp.json()

        try:
            payload = call_with_retry(
                _call,
                max_attempts=self._max_retries,
                sleep=self._sleep,
                rand=self._rand,
            )
        except Exception as exc:
            raise SourceFetchError(
                f"{self.name.capitalize()} board {token!r} fetch failed: {exc}"
            ) from exc

        return self._parse_board_payload(
            payload, token, company_name, query, datetime.now(UTC)
        )
