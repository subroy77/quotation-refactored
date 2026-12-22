"""Anti-MIME-Poisoning Zero-Node SPA Static Mount (`Q-S1P-15` / `SEC-08`).

Serves the fingerprinted Vite + TypeScript + Preact bundle from /app/static_dist
(or local web/dist fallback) with:
- Strict HTTP 404 on missing /assets/* or /api/* paths (NEVER returning index.html as JS!)
- Immutable 1-year Cache-Control on hashed /assets/* chunks
- Strict Content-Security-Policy (omitting localhost/127.0.0.1 in cloud) + HSTS + no-store Cache-Control on SPA shell HTML
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from starlette.middleware.gzip import GZipMiddleware

from src.adapters.driving.web_api.auth_entra_oidc import is_cloud_environment
from src.core.shared_kernel.inbound_security_and_stream_contracts import (
    DEFAULT_DEMAND_STREAM_ROUTE_SPEC,
    should_bypass_http_gzip_for_path,
)

HSTS_HEADER_VALUE = "max-age=63072000; includeSubDomains; preload"


_SPA_RESERVED_FIRST_SEGMENTS: frozenset[str] = frozenset({"api", "assets", "healthz", "docs", "redoc"})
_SPA_RESERVED_EXACT_PATHS: frozenset[str] = frozenset({"openapi.json", "favicon.ico", "favicon.svg"})


def build_csp_header(*, is_cloud: bool = False) -> str:
    """Builds strict CSP, omitting loopback Azurite origins whenever running in cloud (`SEC-08` #47)."""
    local_azurite_origins = "" if is_cloud else " http://localhost:10000 http://127.0.0.1:10000"
    return (
        "default-src 'self'; "
        "script-src 'self'; "
        "worker-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        f"img-src 'self' data: blob: https://*.blob.core.windows.net{local_azurite_origins}; "
        f"connect-src 'self' https://*.blob.core.windows.net https://login.microsoftonline.com{local_azurite_origins}; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )


CSP_HEADER = build_csp_header(is_cloud=is_cloud_environment())


def resolve_spa_shell_html(dist_dir: Path, fallback_html: Path) -> Path | None:
    """Resolves compiled Vite entry HTML (index.html or spa.html) or falls back to local web/index.html."""
    for candidate_name in ("index.html", "spa.html"):
        candidate = (dist_dir / candidate_name).resolve()
        if candidate.is_file():
            return candidate
    if fallback_html.is_file():
        return fallback_html.resolve()
    return None


class SecurityHeadersAsgiMiddleware:
    """Pure ASGI outermost middleware injecting HSTS and X-Content-Type-Options on every HTTP response."""

    def __init__(self, app: Any) -> None:
        self._app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return

        async def _send_with_security_headers(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                raw_headers = list(message.get("headers") or [])
                existing_keys = {k.lower() for k, _v in raw_headers}
                if b"strict-transport-security" not in existing_keys:
                    raw_headers.append(
                        (b"strict-transport-security", HSTS_HEADER_VALUE.encode("ascii"))
                    )
                if b"x-content-type-options" not in existing_keys:
                    raw_headers.append((b"x-content-type-options", b"nosniff"))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self._app(scope, receive, _send_with_security_headers)


class _SelectiveTextAndJsonGZipMiddleware:
    """Applies Starlette `GZipMiddleware` to JSON/JS/CSS/HTML while bypassing suffix-less binary & stream paths."""

    def __init__(self, app: Any, minimum_size: int = 1024) -> None:
        self._raw_app = app
        self._gzip_app = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            path = str(scope.get("path") or "")
            if should_bypass_http_gzip_for_path(path, spec=DEFAULT_DEMAND_STREAM_ROUTE_SPEC):
                await self._raw_app(scope, receive, send)
                return
        await self._gzip_app(scope, receive, send)


def mount_zero_node_workbench_spa(
    app: FastAPI,
    dist_dir: Path,
    fallback_html: Path,
    *,
    branding_favicon_path: Path | None = None,
    install_gzip_middleware: bool = True,
) -> None:
    """Mounts hashed /assets/*, crisp favicon routes, and SPA shell routes onto FastAPI without MIME poisoning."""
    if install_gzip_middleware:
        app.add_middleware(_SelectiveTextAndJsonGZipMiddleware, minimum_size=1024)
    assets_dir = (dist_dir / "assets").resolve()

    def _resolve_favicon_png() -> Path | None:
        if branding_favicon_path is not None and branding_favicon_path.is_file():
            return branding_favicon_path.resolve()
        for name in ("favicon.png", "favicon.ico"):
            cand = (dist_dir / name).resolve()
            if cand.is_file():
                return cand
        return None

    @app.get("/favicon.ico", include_in_schema=False)
    async def serve_favicon_ico() -> Response:
        fav = _resolve_favicon_png()
        if fav is None:
            raise HTTPException(status_code=404, detail="Favicon not found.")
        media_t = "image/x-icon" if fav.suffix.lower() == ".ico" else "image/png"
        return FileResponse(
            fav,
            media_type=media_t,
            headers={
                "Cache-Control": "public, max-age=86400",
                "X-Content-Type-Options": "nosniff",
                "Strict-Transport-Security": HSTS_HEADER_VALUE,
            },
        )

    @app.get("/favicon.svg", include_in_schema=False)
    async def serve_favicon_svg() -> Response:
        svg_cand = (dist_dir / "favicon.svg").resolve()
        if svg_cand.is_file():
            return FileResponse(
                svg_cand,
                media_type="image/svg+xml",
                headers={
                    "Cache-Control": "public, max-age=86400",
                    "Content-Security-Policy": "sandbox",
                    "X-Content-Type-Options": "nosniff",
                    "Strict-Transport-Security": HSTS_HEADER_VALUE,
                },
            )
        fav = _resolve_favicon_png()
        if fav is None:
            raise HTTPException(status_code=404, detail="Favicon not found.")
        return FileResponse(
            fav,
            media_type="image/png",
            headers={
                "Cache-Control": "public, max-age=86400",
                "Content-Security-Policy": "sandbox",
                "X-Content-Type-Options": "nosniff",
                "Strict-Transport-Security": HSTS_HEADER_VALUE,
            },
        )

    @app.get("/assets/{asset_rel_path:path}", include_in_schema=False)
    async def serve_hashed_asset(asset_rel_path: str) -> Response:
        if not assets_dir.is_dir():
            raise HTTPException(status_code=404, detail="Static assets bundle not built.")
        candidate = (assets_dir / asset_rel_path).resolve()
        if not candidate.is_relative_to(assets_dir) or not candidate.is_file():
            raise HTTPException(status_code=404, detail="Static asset not found.")
        return FileResponse(
            candidate,
            headers={
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Content-Type-Options": "nosniff",
                "Strict-Transport-Security": HSTS_HEADER_VALUE,
            },
        )

    @app.get("/{spa_path:path}", include_in_schema=False)
    async def serve_spa_shell(spa_path: str, request: Request) -> Response:
        _ = request
        norm = spa_path.lstrip("/")
        # Reserved names are matched on the first path segment (or the whole path for files), so
        # a client route such as "/documents" or "/docs-archive" still gets the SPA shell.
        first_segment = norm.split("/", 1)[0]
        if first_segment in _SPA_RESERVED_FIRST_SEGMENTS or norm in _SPA_RESERVED_EXACT_PATHS:
            raise HTTPException(status_code=404, detail="Route not found.")
        shell_html = resolve_spa_shell_html(dist_dir, fallback_html)
        if shell_html is None:
            raise HTTPException(status_code=404, detail="Workbench UI bundle not found.")
        in_cloud = is_cloud_environment(os.getenv("APP_ENV", ""))
        headers = {
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "X-Content-Type-Options": "nosniff",
            "Strict-Transport-Security": HSTS_HEADER_VALUE,
        }
        if shell_html.parent == dist_dir.resolve():
            headers["Content-Security-Policy"] = build_csp_header(is_cloud=in_cloud)
        return FileResponse(shell_html, headers=headers)
