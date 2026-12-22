"""Decoding of percent-encoded text carried in HTTP headers (file names, relative paths).

HTTP header values are limited to Latin-1, so the web client percent-encodes UTF-8 text before
sending it (a file called `निविदा.pdf` could not be sent at all otherwise). A client that sends
the text unencoded still works: text without a valid `%XX` escape decodes to itself.
"""

from __future__ import annotations

import re
from urllib.parse import unquote

# One or more `/`-separated segments; no empty, `.` or `..` segment, no backslash, no line break.
RELATIVE_PATH_HEADER_PATTERN: str = (
    r"^[^\r\n/\\.]+(?:\.[^\r\n/\\.]+)*(?:/[^\r\n/\\.]+(?:\.[^\r\n/\\.]+)*)*$"
)
_RELATIVE_PATH_RE = re.compile(RELATIVE_PATH_HEADER_PATTERN)


def _has_control_chars(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def decode_header_text(raw_value: str | None, *, max_chars: int) -> str | None:
    """Percent-decodes a header value as UTF-8. Returns None for a missing or blank value.

    Raises `ValueError` when the decoded text is too long or holds control characters.
    """
    raw = (raw_value or "").strip()
    if not raw:
        return None
    try:
        decoded = unquote(raw, encoding="utf-8", errors="strict").strip()
    except UnicodeDecodeError:
        decoded = raw
    if not decoded:
        return None
    if len(decoded) > max_chars or _has_control_chars(decoded):
        raise ValueError("HEADER_TEXT_INVALID_AFTER_DECODING")
    return decoded


def decode_relative_path_header(raw_value: str, *, max_chars: int = 512) -> str:
    """Percent-decodes a relative path and validates the decoded form.

    The check must run on the decoded text: `%2E%2E%2F` passes a pattern applied to the raw
    header and only becomes `../` afterwards.
    """
    decoded = decode_header_text(raw_value, max_chars=max_chars)
    if decoded is None or not _RELATIVE_PATH_RE.fullmatch(decoded):
        raise ValueError("RELATIVE_PATH_INVALID_AFTER_DECODING")
    # A second decode must not change it, or a double-encoded traversal could survive.
    if "%" in decoded and unquote(decoded) != decoded and not _RELATIVE_PATH_RE.fullmatch(unquote(decoded)):
        raise ValueError("RELATIVE_PATH_INVALID_AFTER_DECODING")
    return decoded


__all__: tuple[str, ...] = (
    "RELATIVE_PATH_HEADER_PATTERN",
    "decode_header_text",
    "decode_relative_path_header",
)
