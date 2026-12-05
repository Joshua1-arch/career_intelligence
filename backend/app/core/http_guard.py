"""SSRF & redirect validation for outbound HTTP requests.

Validates URL schemes, resolves DNS before connecting, blocks private/loopback/
link-local/reserved IPv4 & IPv6 destinations (including IPv4-mapped IPv6), and
revalidates every redirect hop manually with follow_redirects=False.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

_ALLOWED_SCHEMES = {"http", "https"}
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}

# Explicit IPv4 networks to block in addition to ipaddress flags (covers CGNAT,
# cloud metadata, loopback, RFC1918, benchmarking, multicast, reserved).
_BLOCKED_V4_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
)

_BLOCKED_V6_NETWORKS = (
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
)

ResolverFn = Callable[[str, int], list[str]]


class SSRFError(ValueError):
    """Raised when a URL or redirect resolves to a prohibited destination."""


def is_blocked_ip(ip_str: str) -> bool:
    """Return True if ``ip_str`` is private, loopback, link-local, or reserved."""
    raw = (ip_str or "").strip().split("%")[0]
    if not raw:
        return True
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return True

    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None:
            return is_blocked_ip(str(addr.ipv4_mapped))
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
            or any(addr in net for net in _BLOCKED_V6_NETWORKS)
        ):
            return True
        return False

    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or any(addr in net for net in _BLOCKED_V4_NETWORKS)
    ):
        return True
    return False


def default_dns_resolver(host: str, port: int) -> list[str]:
    """Resolve ``host:port`` via system DNS and return unique IP strings."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ips.append(sockaddr[0])
    return list(dict.fromkeys(ips))


def validate_url(url: str, *, resolver: ResolverFn | None = None) -> str:
    """Validate URL scheme, host, and every DNS-resolved IP address."""
    if not url or not isinstance(url, str):
        raise SSRFError("URL must be a non-empty string.")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise SSRFError(f"Disallowed URL scheme: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise SSRFError("URL credentials in authority are not permitted.")
    host = parsed.hostname
    if not host:
        raise SSRFError("URL is missing a hostname.")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    # Reject literal IPs directly before consulting DNS.
    try:
        ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        resolve = resolver or default_dns_resolver
        try:
            resolved_ips = resolve(host, port)
        except OSError as exc:
            raise SSRFError(f"DNS resolution failed for host {host!r}: {exc}") from exc
        if not resolved_ips:
            raise SSRFError(f"DNS resolution returned no addresses for {host!r}.")
        for ip in resolved_ips:
            if is_blocked_ip(ip):
                raise SSRFError(
                    f"Blocked destination IP {ip!r} resolved from host {host!r}."
                )
    else:
        if is_blocked_ip(host):
            raise SSRFError(f"Blocked literal destination IP {host!r}.")

    return url.strip()


def safe_get(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    max_redirects: int = 5,
    resolver: ResolverFn | None = None,
) -> httpx.Response:
    """Perform GET with DNS/IP validation on the initial URL and every redirect."""
    current_url = validate_url(url, resolver=resolver)
    current_params = params

    for hop in range(max_redirects + 1):
        response = client.get(
            current_url,
            params=current_params,
            headers=headers,
            follow_redirects=False,
        )
        if response.status_code not in _REDIRECT_STATUSES:
            return response

        location = response.headers.get("location")
        if not location:
            raise SSRFError(
                f"Redirect status {response.status_code} missing Location header."
            )
        if hop >= max_redirects:
            raise SSRFError(f"Exceeded max redirects ({max_redirects}).")

        next_url = urljoin(current_url, location)
        current_url = validate_url(next_url, resolver=resolver)
        # Query params apply only to the initial request; redirects specify their own URL.
        current_params = None

    raise SSRFError(f"Exceeded max redirects ({max_redirects}).")
