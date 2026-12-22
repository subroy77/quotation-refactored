"""Fail-Closed SSRF, IMDS & Bounded PNG/JPEG Data-URI Guard for Document Rendering (`src/adapters/driven/security/weasyprint_ssrf_guard.py`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance & Security x Col 1: Deterministic In-Process URL & Binary Header Firewall]
- Is It a Sidecar?: NO (pure stdlib SSRF/pixel-bomb firewall invoked by isolated rendering subprocesses and HTML-to-PDF adapters).
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
import re
import struct
from typing import Any
from urllib.parse import urlparse

from src.adapters.driven.cartridge_store.catalog_cartridge_adapter import (
    discover_active_cartridge_dir,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
MAX_DATA_URI_IMAGE_BYTES: int = 2 * 1024 * 1024
MAX_DATA_URI_B64_CHARS: int = ((MAX_DATA_URI_IMAGE_BYTES + 2) // 3) * 4
MAX_DATA_URI_IMAGE_PIXELS: int = 40_000_000

_ALLOWED_DATA_IMAGE_PREFIXES: tuple[str, ...] = (
    "data:image/png;base64,",
    "data:image/jpeg;base64,",
)
_PNG_MAGIC_BYTES: bytes = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC_BYTES: bytes = b"\xff\xd8\xff"
# Every start-of-frame marker (baseline, progressive, lossless, differential, arithmetic).
# 0xC4 (DHT), 0xC8 (JPG) and 0xCC (DAC) share the range but are not frame headers.
_JPEG_SOF_MARKERS = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
_BUNDLE_BRANDING_ALLOWLIST: dict[str, str] = {
    "logo-full.png": "image/png",
    "logo-mark.png": "image/png",
    "favicon.png": "image/png",
}
_CARTRIDGE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class WeasyPrintSsrfBlockedError(ValueError):
    """Raised (`HTTP 422`) when HTML/CSS attempts external/IMDS fetch or disallowed/corrupt `data:` URI."""


def resolve_allowlisted_branding_bytes(filename: str) -> tuple[bytes, str] | None:
    mime = _BUNDLE_BRANDING_ALLOWLIST.get(filename)
    if mime is None:
        return None
    raw_slug = os.getenv("QUOTATION_CARTRIDGE_SLUG", "").strip().lower()
    if raw_slug and _CARTRIDGE_SLUG_RE.match(raw_slug):
        assets_root = (REPO_ROOT / "cartridges" / raw_slug / "assets").resolve()
    else:
        try:
            assets_root = (discover_active_cartridge_dir() / "assets").resolve()
        except (FileNotFoundError, LookupError):
            return None
    cand = (assets_root / filename).resolve()
    if not cand.is_relative_to(assets_root) or not cand.is_file():
        return None
    return cand.read_bytes(), mime


def deny_external_and_file_url_fetcher(
    url: str,
    timeout: int = 10,
    ssl_context: Any = None,
) -> dict[str, Any]:
    """Blocks `http/https/file/ftp/IMDS` & restricts `data:` strictly to PNG/JPEG `<= 2 MiB`."""
    del timeout, ssl_context
    raw_url = (url or "").strip()
    low_url = raw_url.lower()

    if "169.254.169.254" in low_url:
        raise WeasyPrintSsrfBlockedError(
            f"WEASYPRINT_SSRF_IMDS_BLOCKED: Cloud IMDS access forbidden ('{raw_url[:120]}')."
        )

    if low_url.startswith("data:"):
        if not low_url.startswith(_ALLOWED_DATA_IMAGE_PREFIXES):
            raise WeasyPrintSsrfBlockedError(
                "WEASYPRINT_DATA_URI_MIME_FORBIDDEN: Only base64 data:image/png and data:image/jpeg URIs are permitted "
                f"(svg/webp/other denied: '{raw_url[:64]}')."
            )
        header, _, b64_payload = raw_url.partition(",")
        mime = header[5:].split(";")[0].strip().lower()
        b64_compact = re.sub(r"\s+", "", b64_payload)
        if not b64_compact:
            raise WeasyPrintSsrfBlockedError("WEASYPRINT_DATA_URI_EMPTY: Empty base64 image payload.")
        if len(b64_compact) > MAX_DATA_URI_B64_CHARS:
            raise WeasyPrintSsrfBlockedError(
                f"WEASYPRINT_DATA_URI_TOO_LARGE_PREDECODE: base64 payload ({len(b64_compact)} chars) exceeds "
                f"2 MiB ceiling ({MAX_DATA_URI_B64_CHARS} chars)."
            )
        try:
            decoded = base64.b64decode(b64_compact, validate=True)
        except Exception as exc:
            raise WeasyPrintSsrfBlockedError(f"WEASYPRINT_INVALID_DATA_URI: {exc}") from exc
        if not decoded or len(decoded) > MAX_DATA_URI_IMAGE_BYTES:
            raise WeasyPrintSsrfBlockedError(
                f"WEASYPRINT_DATA_URI_TOO_LARGE_DECODED: decoded image ({len(decoded)} B) exceeds "
                f"2 MiB ({MAX_DATA_URI_IMAGE_BYTES} B) ceiling."
            )
        if mime == "image/png":
            if not decoded.startswith(_PNG_MAGIC_BYTES) or len(decoded) < 24 or decoded[12:16] != b"IHDR":
                raise WeasyPrintSsrfBlockedError(
                    "WEASYPRINT_DATA_URI_MAGIC_MISMATCH: data:image/png payload failed PNG IHDR verification."
                )
            img_w, img_h = struct.unpack(">II", decoded[16:24])
            if img_w <= 0 or img_h <= 0 or (img_w * img_h) > MAX_DATA_URI_IMAGE_PIXELS:
                raise WeasyPrintSsrfBlockedError(
                    f"WEASYPRINT_PNG_PIXEL_BOMB_BLOCKED: PNG IHDR {img_w}x{img_h} ({img_w * img_h} px) "
                    f"exceeds {MAX_DATA_URI_IMAGE_PIXELS} pixel ceiling."
                )
        if mime == "image/jpeg":
            if not decoded.startswith(_JPEG_MAGIC_BYTES):
                raise WeasyPrintSsrfBlockedError(
                    "WEASYPRINT_DATA_URI_MAGIC_MISMATCH: data:image/jpeg payload failed JPEG magic-byte verification."
                )
            sof_found = False
            idx = 2
            while idx + 9 <= len(decoded):
                if decoded[idx] != 0xFF:
                    idx += 1
                    continue
                marker = decoded[idx + 1]
                if marker == 0xFF:
                    idx += 1
                    continue
                if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                    idx += 2
                    continue
                if idx + 4 > len(decoded):
                    break
                seg_len = struct.unpack(">H", decoded[idx + 2 : idx + 4])[0]
                if seg_len < 2:
                    break
                if marker in _JPEG_SOF_MARKERS and idx + 9 <= len(decoded):
                    sof_found = True
                    jpg_h, jpg_w = struct.unpack(">HH", decoded[idx + 5 : idx + 9])
                    if jpg_w <= 0 or jpg_h <= 0 or (jpg_w * jpg_h) > MAX_DATA_URI_IMAGE_PIXELS:
                        raise WeasyPrintSsrfBlockedError(
                            f"WEASYPRINT_JPEG_PIXEL_BOMB_BLOCKED: JPEG SOF {jpg_w}x{jpg_h} ({jpg_w * jpg_h} px) "
                            f"exceeds {MAX_DATA_URI_IMAGE_PIXELS} pixel ceiling."
                        )
                    break
                idx += 2 + seg_len
            if not sof_found:
                # No frame header means the size is unknown, so the pixel ceiling cannot be checked.
                raise WeasyPrintSsrfBlockedError(
                    "WEASYPRINT_JPEG_DIMENSIONS_UNVERIFIABLE: data:image/jpeg payload has no SOF frame header."
                )
        return {
            "string": decoded,
            "mime_type": mime,
            "redirected_url": raw_url,
        }

    parsed = urlparse(raw_url)
    if parsed.scheme.lower() == "bundle" and parsed.netloc.lower() == "branding":
        asset_name = parsed.path.lstrip("/")
        resolved = resolve_allowlisted_branding_bytes(asset_name)
        if resolved is not None:
            raw_bytes, mime = resolved
            return {
                "string": raw_bytes,
                "mime_type": mime,
                "redirected_url": raw_url,
            }

    raise WeasyPrintSsrfBlockedError(
        f"WEASYPRINT_SSRF_URL_BLOCKED: External/filesystem fetch denied by deny_external_and_file_url_fetcher ('{raw_url[:120]}')."
    )


def build_weasyprint_url_fetcher() -> Any:
    """Wraps `deny_external_and_file_url_fetcher` for `WeasyPrint >= 68/70` (`URLFetcherResponse` + `FatalURLFetchingError`)."""
    from weasyprint.urls import FatalURLFetchingError, URLFetcherResponse  # noqa: PLC0415

    class _FatalSsrfBlocked(FatalURLFetchingError):
        def __init__(self, inner: WeasyPrintSsrfBlockedError) -> None:
            self.inner = inner
            super().__init__(str(inner))

    class _FailClosedWeasyPrintUrlFetcher:
        _fail_on_errors: bool = True

        def fetch(self, url: str, headers: Any = None) -> URLFetcherResponse:
            del headers
            try:
                res = deny_external_and_file_url_fetcher(url)
            except WeasyPrintSsrfBlockedError as ssrf_exc:
                raise _FatalSsrfBlocked(ssrf_exc) from ssrf_exc
            return URLFetcherResponse(
                url=str(res.get("redirected_url") or url),
                body=res["string"],
                headers={"Content-Type": str(res["mime_type"])},
                status=200,
            )

        def __call__(self, url: str) -> URLFetcherResponse:
            return self.fetch(url)

    return _FailClosedWeasyPrintUrlFetcher()
