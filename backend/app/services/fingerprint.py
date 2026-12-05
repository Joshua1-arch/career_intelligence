"""64-bit SimHash job description fingerprinting (adapted from Career-Ops, MIT).

Used alongside exact (source, source_id) and canonical_url deduplication to flag
likely cross-listings without deleting potentially distinct vacancies.
"""

from __future__ import annotations

import hashlib
import re

FINGERPRINT_MIN_CHARS = 200
CROSSLIST_SIMILARITY_THRESHOLD = 0.92

_HTML_TAG_RE = re.compile(r"<[^>]*>")
_HTML_ENTITY_RE = re.compile(r"&[a-z#0-9]+;", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^\w]+", re.UNICODE)
_HEX16_RE = re.compile(r"^[0-9a-f]{16}$")


def normalize_jd_text(text: str) -> str:
    """Normalize job description text into a clean, lowercased token stream."""
    cleaned = (text or "").lower()
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _HTML_ENTITY_RE.sub(" ", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _NON_ALNUM_RE.sub(" ", cleaned).replace("_", " ")
    return " ".join(cleaned.split())


def compute_simhash(text: str) -> str | None:
    """Compute a 64-bit SimHash (16 lowercase hex chars) over 3-token shingles.

    Returns ``None`` when normalized text is shorter than ``FINGERPRINT_MIN_CHARS``
    or has fewer than 3 tokens.
    """
    normalized = normalize_jd_text(text)
    if len(normalized) < FINGERPRINT_MIN_CHARS:
        return None
    tokens = normalized.split(" ")
    if len(tokens) < 3:
        return None

    weights = [0] * 64
    for idx in range(len(tokens) - 2):
        shingle = f"{tokens[idx]} {tokens[idx + 1]} {tokens[idx + 2]}"
        digest = hashlib.sha1(shingle.encode("utf-8")).digest()[:8]
        val = int.from_bytes(digest, "big")
        for bit in range(64):
            if (val >> (63 - bit)) & 1:
                weights[bit] += 1
            else:
                weights[bit] -= 1

    fingerprint = 0
    for bit, weight in enumerate(weights):
        if weight > 0:
            fingerprint |= 1 << (63 - bit)
    return f"{fingerprint:016x}"


def simhash_similarity(fp_a: str | None, fp_b: str | None) -> float:
    """Return SimHash similarity in [0.0, 1.0]; returns 0.0 if invalid/missing."""
    if not fp_a or not fp_b:
        return 0.0
    if not _HEX16_RE.match(fp_a) or not _HEX16_RE.match(fp_b):
        return 0.0
    dist = (int(fp_a, 16) ^ int(fp_b, 16)).bit_count()
    return 1.0 - (dist / 64.0)
