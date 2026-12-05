"""Unit tests for SSRF and redirect validation in app.core.http_guard."""

from __future__ import annotations

import httpx
import pytest

from app.core.http_guard import SSRFError, is_blocked_ip, safe_get, validate_url


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.10",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
    ],
)
def test_blocks_private_loopback_metadata_and_mapped_ips(ip: str) -> None:
    assert is_blocked_ip(ip) is True


def test_allows_public_ips() -> None:
    assert is_blocked_ip("93.184.216.34") is False
    assert is_blocked_ip("2606:2800:220:1:248:1893:25c8:1946") is False


def test_validate_url_rejects_bad_scheme_credentials_and_blocked_dns(public_resolver) -> None:
    with pytest.raises(SSRFError):
        validate_url("file:///etc/passwd", resolver=public_resolver)
    with pytest.raises(SSRFError):
        validate_url("https://user:pass@example.com/jobs", resolver=public_resolver)
    with pytest.raises(SSRFError):
        validate_url("http://169.254.169.254/latest/meta-data/", resolver=public_resolver)
    with pytest.raises(SSRFError):
        validate_url("https://evil.internal/api", resolver=public_resolver)


def test_safe_get_revalidates_redirects_and_blocks_ssrf_hop(public_resolver) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://public.example/start":
            return httpx.Response(
                302, headers={"Location": "http://metadata.evil/latest/meta-data/"}
            )
        return httpx.Response(200, json={"secret": "should-never-reach"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(SSRFError, match="Blocked destination IP"):
        safe_get(client, "https://public.example/start", resolver=public_resolver)


def test_safe_get_follows_valid_public_redirect_and_enforces_limit(public_resolver) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://public.example/a":
            return httpx.Response(301, headers={"Location": "https://public.example/b"})
        if str(request.url) == "https://public.example/b":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    resp = safe_get(client, "https://public.example/a", max_redirects=2, resolver=public_resolver)
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    with pytest.raises(SSRFError, match="Exceeded max redirects"):
        safe_get(client, "https://public.example/a", max_redirects=0, resolver=public_resolver)
