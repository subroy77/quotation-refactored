"""Ring 0 Single-Source NDA, PII & Secret Scrubber (`Wall 1`, `OWASP LLM02`, `INV-EP-06A`).

Pure Python 3.12 stdlib leaf (`0` floats, `0` `Any`, `0` SDKs, `0` tenant nouns).
Used uniformly across Flight Recorder span summaries, Supply Advisory prompts,
feedback notes, and diagnostic payloads.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib
import json
import re

from src.core.shared_kernel.wall1_commercial_scrubber import scrub_wall1_commercial_text

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", re.ASCII)
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+[0-9]{1,3}[\s\-]?[0-9]{4,5}[\s\-]?[0-9]{4,6}|(?:\+?[0-9]{1,3}[\s\-]?)?(?:\(?[0-9]{3,5}\)?[\s\-]?)[0-9]{3,5}[\s\-]?[0-9]{3,5})(?!\w)",
    re.ASCII,
)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b", re.ASCII)
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._\-~+/=]{12,}", re.IGNORECASE | re.ASCII)
_SECRET_VALUE = r"(?:\"[^\"]*\"|'[^']*'|[^&\s\"',;}]+)"
# `key=value` for every sensitive key, quoted or bare (URL queries, logs).
_SECRET_KV_RE = re.compile(
    r"(?i)\b(sig|se|sp|sv|sr|code|state|access_token|id_token|refresh_token|api_key|password|seed_hex|client_secret)\s*=\s*"
    + _SECRET_VALUE
)
# `key: value` and JSON `"key": "value"`, only for keys that are unambiguous secrets: short
# query keys such as `code`, `state` or `se` are ordinary words in prose ("error code: 404").
_SECRET_COLON_RE = re.compile(
    r"(?i)([\"']?)\b(access_token|id_token|refresh_token|api_key|password|seed_hex|client_secret)\b\1\s*:\s*"
    + _SECRET_VALUE
)

SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "password",
    "secret",
    "token",
    "seed_hex",
    "private_key",
    "signature",
    "sig_hex",
    "raw_bytes",
    "raw_ocr",
    "prompt_text",
    "completion_text",
)

SENSITIVE_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "sig",
        "code",
        "state",
        "access_token",
        "id_token",
        "refresh_token",
        "api-key",
        "api_key",
        "token",
        "client_secret",
    }
)


def _scrub_query_pairs(pairs_text: str) -> str:
    rebuilt: list[str] = []
    for pair in pairs_text.split("&"):
        if not pair:
            continue
        if "=" in pair:
            k, v = pair.split("=", 1)
            rebuilt.append(f"{k}=[REDACTED]" if k.strip().lower() in SENSITIVE_QUERY_KEYS else f"{k}={v}")
        else:
            rebuilt.append(pair)
    return "&".join(rebuilt)


def scrub_uri_query_secrets(raw_uri: str) -> str:
    """Strips SAS signatures and OAuth tokens (`?sig=`, `?code=`, `#access_token=`) from URIs (`0` `urllib`).

    The fragment is kept. OAuth can carry tokens there as `key=value` pairs, so those are
    redacted the same way as the query.
    """
    if not raw_uri or "?" not in raw_uri:
        return raw_uri
    base, query_and_frag = raw_uri.split("?", 1)
    query_part, has_frag, frag_part = query_and_frag.partition("#")
    scrubbed_query = _scrub_query_pairs(query_part)
    out = f"{base}?{scrubbed_query}" if scrubbed_query else base
    if has_frag:
        out += "#" + (_scrub_query_pairs(frag_part) if "=" in frag_part else frag_part)
    return out


_URI_SCHEME_RE = re.compile(r"\A[A-Za-z][A-Za-z0-9+.\-]*://")


def _looks_like_uri(text: str) -> bool:
    """True for a value with a scheme, or a bare path with a query; never for prose."""
    if _URI_SCHEME_RE.match(text):
        return True
    return "?" in text and not any(ch.isspace() for ch in text)


def _sanitize_key(key: object) -> str:
    """Keys go through the same scrubber as values and are length-capped."""
    scrubbed = scrub_nda_and_pii_text(str(key), scrub_wall1=False)
    return scrubbed if len(scrubbed) <= 128 else scrubbed[:128] + "...[TRUNCATED]"


def scrub_nda_and_pii_text(
    text: str,
    *,
    extra_redacted_terms: Sequence[str] = (),
    scrub_wall1: bool = True,
) -> str:
    """Deterministically strips JWTs, secrets, emails, phones, and optional NDA nouns."""
    if not text:
        return ""
    cleaned = _JWT_RE.sub("[JWT_REDACTED]", text)
    cleaned = _BEARER_RE.sub("Bearer [REDACTED]", cleaned)
    cleaned = _SECRET_KV_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", cleaned)
    cleaned = _SECRET_COLON_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(1)}: [REDACTED]", cleaned
    )
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    for term in extra_redacted_terms:
        tok = term.strip()
        if len(tok) >= 3:
            cleaned = re.sub(re.escape(tok), "[NDA_REDACTED]", cleaned, flags=re.IGNORECASE)
    if scrub_wall1:
        cleaned = scrub_wall1_commercial_text(cleaned)
    return cleaned


def _is_sensitive_key(key: str) -> bool:
    low = key.strip().lower()
    return any(tok in low for tok in SENSITIVE_KEY_TOKENS)


def _sanitize_value(val: object, *, depth: int = 0) -> object:
    if depth >= 4:
        return "[DEPTH_CAP]"
    if val is None or isinstance(val, (bool, int)):
        return val
    if isinstance(val, (bytes, bytearray, memoryview)):
        raw = bytes(val)
        return {
            "redacted": True,
            "kind": "bytes",
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    if isinstance(val, str):
        uri_scrubbed = scrub_uri_query_secrets(val) if _looks_like_uri(val) else val
        scrubbed = scrub_nda_and_pii_text(uri_scrubbed, scrub_wall1=False)
        if len(scrubbed) > 512:
            return scrubbed[:512] + "...[TRUNCATED]"
        return scrubbed
    if isinstance(val, Mapping):
        out: dict[str, object] = {}
        for idx, (k, v) in enumerate(val.items()):
            if idx >= 40:
                out["_truncated_keys"] = True
                break
            ks = _sanitize_key(k)
            if _is_sensitive_key(str(k)):
                # No length and no digest: for a short secret either one allows an offline
                # guess-and-compare.
                out[ks] = {"redacted": True}
            else:
                out[ks] = _sanitize_value(v, depth=depth + 1)
        return out
    if isinstance(val, (list, tuple, set, frozenset)):
        items = (
            # Sets have no stable order across processes; sort so the kept subset is always the same.
            sorted(val, key=lambda item: (type(item).__name__, str(item)))
            if isinstance(val, (set, frozenset))
            else list(val)
        )
        capped = [_sanitize_value(item, depth=depth + 1) for item in items[:25]]
        if len(items) > 25:
            capped.append(f"...+{len(items) - 25}_items")
        return capped
    return scrub_nda_and_pii_text(str(val), scrub_wall1=False)[:256]


def redact_structural_summary_json(
    payload: Mapping[str, object] | None,
    *,
    max_bytes: int = 8192,
) -> str:
    """Produces a bounded, secret-free canonical JSON string (`<= max_bytes`) for trace spans."""
    if not payload:
        return "{}"
    sanitized = _sanitize_value(payload, depth=0)
    encoded = json.dumps(sanitized, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    if len(encoded.encode("utf-8")) <= max_bytes:
        return encoded
    # Too large: fall back to a short description. It is shrunk by dropping whole keys, never by
    # cutting the encoded text, so the result is always valid JSON.
    keys_sample = sorted(_sanitize_key(k) for k in list(payload.keys())[:20])
    while True:
        fallback = json.dumps(
            {"_truncated": True, "_key_count": len(payload), "_keys": keys_sample},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )
        if len(fallback.encode("utf-8")) <= max_bytes:
            return fallback
        if not keys_sample:
            break
        keys_sample = keys_sample[:-1]
    minimal = '{"_truncated":true}'
    return minimal if len(minimal) <= max_bytes else "{}"


__all__: tuple[str, ...] = (
    "SENSITIVE_KEY_TOKENS",
    "SENSITIVE_QUERY_KEYS",
    "redact_structural_summary_json",
    "scrub_nda_and_pii_text",
    "scrub_uri_query_secrets",
)
