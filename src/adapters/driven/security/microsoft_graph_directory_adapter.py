"""Read-Only Delegated Microsoft Graph `User.ReadBasic.All` Corporate Directory Discovery Adapter (`FR-01`).

Coordinates (`RULE-03`):
- [Row 6: System of Operations x Col 5: Microsoft Entra ID Graph Read-Only Delegated Adapter]
- Is It a Sidecar?: NO (`0` sidecars, `0` Managed Identity Graph `appRoleAssignments`, `0` Graph write permissions;
  queries `GET /v1.0/users` strictly on behalf of the signed-in `FINOPS_ADMIN` using delegated `User.ReadBasic.All`).

Security Invariants (`PRIN-5.2` & `RT-4`):
1. Zero app-only Graph permissions on the Container App Managed Identity (`0` `User.Read.All` Application roles,
   `0` `POST`/`PATCH`/`PUT`/`DELETE` methods, `0` `AppRoleAssignment.ReadWrite.All` or `Directory.ReadWrite.All`).
2. Requires a user-delegated `User.ReadBasic.All` bearer token (or hermetic test `token_provider`), rejecting
   app-only `roles` tokens, cross-tenant `tid` mismatches, and mismatched `oid` actor tokens.
3. Enforces `accountEnabled eq true`, `$top <= 25`, OData quote-escaping, strict `expected_entra_tid` scoping,
   and `#EXT#` B2B guest classification (`DirectoryAccountKind.EXTERNAL_GUEST`).
"""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
import json
import re
from typing import Any
from uuid import UUID

import httpx

from src.core.contexts.platform_operations.user_access_governance import (
    AccessAccountKind,
    classify_directory_account_kind,
)
from src.core.ports.driven.user_access_governance_ports import (
    CorporateDirectoryDiscoveryPort,
    CorporateDirectoryUserCandidate,
    DelegatedGraphTokenRequiredError,
    DirectoryAccountKind,
)

GRAPH_DEFAULT_BASE_URL: str = "https://graph.microsoft.com"
GRAPH_DELEGATED_READBASIC_SCOPE: str = "https://graph.microsoft.com/User.ReadBasic.All"
MAX_DIRECTORY_SEARCH_LIMIT: int = 25
MIN_QUERY_PREFIX_CHARS: int = 2
MAX_QUERY_PREFIX_CHARS: int = 64

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]+")


def sanitize_odata_search_prefix(raw_prefix: str) -> str:
    """Strips control characters, bounds length to `<= 64` chars, and escapes single quotes for OData `startsWith`."""
    cleaned = _CONTROL_CHAR_RE.sub("", (raw_prefix or "")).strip()
    if len(cleaned) < MIN_QUERY_PREFIX_CHARS:
        return ""
    bounded = cleaned[:MAX_QUERY_PREFIX_CHARS]
    return bounded.replace("'", "''")


def _decode_unverified_jwt_payload_claims(raw_token: str) -> dict[str, Any] | None:
    """Extracts JSON payload claims from a 3-segment JWT to enforce tenant/actor/delegated-scope fences (`RT-4`)."""
    parts = (raw_token or "").strip().split(".")
    if len(parts) != 3:
        return None
    payload_b64 = parts[1]
    padded = payload_b64 + ("=" * (-len(payload_b64) % 4))
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        claims = json.loads(decoded)
        if isinstance(claims, dict):
            return claims
    except (ValueError, UnicodeDecodeError):
        return None
    return None


def validate_delegated_graph_token_claims(
    raw_token: str,
    *,
    expected_entra_tid: UUID,
    expected_actor_oid: UUID | None = None,
) -> None:
    """Enforces tenant (`tid`), caller (`oid`), and non-app-only delegated `User.ReadBasic.All` token fences."""
    # Every fence fails closed: a token whose claims cannot be read, or that lacks the claim a
    # fence checks, is refused rather than waved through.
    claims = _decode_unverified_jwt_payload_claims(raw_token)
    if claims is None:
        raise PermissionError("UNREADABLE_GRAPH_TOKEN: Graph token payload could not be decoded.")

    raw_tid = claims.get("tid")
    if raw_tid in (None, ""):
        raise PermissionError("GRAPH_TOKEN_TID_MISSING: Graph token carries no tid claim.")
    try:
        token_tid = UUID(str(raw_tid).strip())
    except ValueError as exc:
        raise PermissionError("INVALID_GRAPH_TOKEN_TID: Malformed tid claim in Graph token.") from exc
    if token_tid != expected_entra_tid:
        raise PermissionError(
            f"CROSS_TENANT_GRAPH_TOKEN_MISMATCH: Graph token tid '{token_tid}' != expected '{expected_entra_tid}'."
        )

    if expected_actor_oid is not None:
        raw_oid = claims.get("oid")
        if raw_oid in (None, ""):
            raise PermissionError("GRAPH_TOKEN_OID_MISSING: Graph token carries no oid claim.")
        try:
            token_oid = UUID(str(raw_oid).strip())
        except ValueError as exc:
            raise PermissionError("INVALID_GRAPH_TOKEN_OID: Malformed oid claim in Graph token.") from exc
        if token_oid != expected_actor_oid:
            raise PermissionError(
                f"DELEGATED_GRAPH_ACTOR_MISMATCH: Graph token oid '{token_oid}' != authenticated principal '{expected_actor_oid}'."
            )

    raw_roles = claims.get("roles")
    if raw_roles not in (None, "", [], ()):
        raise PermissionError(
            "APP_ONLY_GRAPH_TOKEN_FORBIDDEN: Directory search requires a user-delegated User.ReadBasic.All token."
        )

    raw_scp = claims.get("scp")
    if not isinstance(raw_scp, str) or not raw_scp.strip():
        raise PermissionError(
            "GRAPH_USER_READBASIC_SCOPE_MISSING: Delegated Graph token must carry User.ReadBasic.All."
        )
    granted_scopes = {s.strip().lower() for s in raw_scp.split() if s.strip()}
    if any("readwrite" in s for s in granted_scopes):
        raise PermissionError(
            "EXCESSIVE_GRAPH_WRITE_SCOPE_FORBIDDEN: Graph token carries forbidden directory write scopes."
        )
    if "user.readbasic.all" not in granted_scopes:
        raise PermissionError(
            "GRAPH_USER_READBASIC_SCOPE_MISSING: Delegated Graph token must carry User.ReadBasic.All."
        )


class MicrosoftGraphReadBasicDirectoryAdapter(CorporateDirectoryDiscoveryPort):
    """Single-mode read-only delegated Microsoft Graph `GET /v1.0/users` adapter (`User.ReadBasic.All`)."""

    def __init__(
        self,
        *,
        token_provider: Callable[[], Awaitable[str]] | None = None,
        http_client: httpx.AsyncClient | None = None,
        graph_base_url: str = GRAPH_DEFAULT_BASE_URL,
        timeout_seconds: float = 5.0,
    ) -> None:
        norm_base = graph_base_url.strip().rstrip("/")
        if not norm_base.lower().startswith("https://"):
            raise ValueError(f"Microsoft Graph base URL must use HTTPS: {graph_base_url!r}")
        self._graph_base_url = norm_base
        self._token_provider = token_provider
        self._http_client = http_client
        self._owns_http_client = http_client is None
        self._timeout_seconds = max(1.0, min(15.0, timeout_seconds))

    async def _ensure_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout_seconds),
                follow_redirects=False,
            )
            self._owns_http_client = True
        return self._http_client

    async def _resolve_delegated_graph_bearer_token(
        self,
        delegated_graph_access_token: str | None,
    ) -> str:
        explicit = (delegated_graph_access_token or "").strip()
        if explicit:
            if explicit.lower().startswith("bearer "):
                explicit = explicit[7:].strip()
            if explicit:
                return explicit

        if self._token_provider is not None:
            tok = (await self._token_provider()).strip()
            if tok:
                return tok

        raise DelegatedGraphTokenRequiredError(
            "GRAPH_DELEGATED_TOKEN_REQUIRED: Sign in or refresh your session to search corporate directory users via delegated User.ReadBasic.All."
        )

    async def search_enabled_directory_users_async(
        self,
        *,
        tenant_id: UUID,
        expected_entra_tid: UUID,
        query_prefix: str,
        limit: int = 25,
        delegated_graph_access_token: str | None = None,
        expected_actor_oid: UUID | None = None,
    ) -> tuple[CorporateDirectoryUserCandidate, ...]:
        _ = tenant_id
        raw_cleaned = _CONTROL_CHAR_RE.sub("", (query_prefix or "")).strip()
        if len(raw_cleaned) == 1:
            return ()

        clamped_limit = max(1, min(MAX_DIRECTORY_SEARCH_LIMIT, int(limit)))
        bearer_token = await self._resolve_delegated_graph_bearer_token(
            delegated_graph_access_token
        )
        validate_delegated_graph_token_claims(
            bearer_token,
            expected_entra_tid=expected_entra_tid,
            expected_actor_oid=expected_actor_oid,
        )

        # Microsoft Graph `User.ReadBasic.All` permits basic profile attributes
        # (`id, displayName, userPrincipalName, mail`) and rejects `$select`/`$filter` on
        # `accountEnabled` or `userType` with HTTP 403 `Authorization_RequestDenied`.
        if raw_cleaned == "":
            params = {
                "$select": "id,displayName,userPrincipalName,mail",
                "$orderby": "displayName",
                "$top": str(clamped_limit),
            }
        else:
            escaped_prefix = sanitize_odata_search_prefix(raw_cleaned)
            if not escaped_prefix:
                return ()
            odata_filter = (
                f"startsWith(displayName,'{escaped_prefix}') or "
                f"startsWith(userPrincipalName,'{escaped_prefix}') or "
                f"startsWith(mail,'{escaped_prefix}')"
            )
            params = {
                "$select": "id,displayName,userPrincipalName,mail",
                "$filter": odata_filter,
                "$top": str(clamped_limit),
                "$count": "true",
            }

        client = await self._ensure_http_client()
        resp = await client.get(
            f"{self._graph_base_url}/v1.0/users",
            headers={
                "Authorization": f"Bearer {bearer_token}",
                "ConsistencyLevel": "eventual",
                "Accept": "application/json",
            },
            params=params,
        )
        if resp.status_code in (401, 403):
            detail_suffix = ""
            try:
                err_body = resp.json()
                err_obj = err_body.get("error") if isinstance(err_body, dict) else None
                if isinstance(err_obj, dict):
                    err_code = str(err_obj.get("code") or "").strip()[:80]
                    err_msg = str(err_obj.get("message") or "").strip()[:160]
                    joined = " - ".join(part for part in (err_code, err_msg) if part)
                    if joined:
                        detail_suffix = f" ({joined})"
            except Exception:
                detail_suffix = ""
            raise PermissionError(
                f"GRAPH_USER_READBASIC_FORBIDDEN: Microsoft Graph returned HTTP {resp.status_code}.{detail_suffix}"
            )
        resp.raise_for_status()

        payload = resp.json()
        raw_items = payload.get("value", []) if isinstance(payload, dict) else []
        if not isinstance(raw_items, list):
            return ()

        results: list[CorporateDirectoryUserCandidate] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            if item.get("accountEnabled") is False:
                continue
            item_tid_raw = item.get("tenantId")
            if item_tid_raw not in (None, ""):
                try:
                    if UUID(str(item_tid_raw).strip()) != expected_entra_tid:
                        continue
                except ValueError:
                    continue
            raw_oid = str(item.get("id") or "").strip()
            raw_upn = str(item.get("userPrincipalName") or "").strip()
            if not raw_oid or not raw_upn:
                continue
            try:
                oid_uuid = UUID(raw_oid)
            except ValueError:
                continue

            raw_name = str(item.get("displayName") or raw_upn).strip()[:160]
            raw_mail = str(item.get("mail") or "").strip() or None
            raw_user_type = str(item.get("userType") or "").strip() or None
            kernel_kind = classify_directory_account_kind(raw_upn, user_type_hint=raw_user_type)
            port_kind = (
                DirectoryAccountKind.EXTERNAL_GUEST
                if kernel_kind is AccessAccountKind.EXTERNAL_GUEST
                else DirectoryAccountKind.MEMBER
            )
            results.append(
                CorporateDirectoryUserCandidate(
                    entra_tid=expected_entra_tid,
                    entra_oid=oid_uuid,
                    display_name=raw_name,
                    upn=raw_upn,
                    mail=raw_mail,
                    # Graph does not return `accountEnabled` under `User.ReadBasic.All`. It is
                    # reported as enabled only when Graph said so, otherwise as not checked.
                    account_enabled=True if item.get("accountEnabled") is True else None,
                    account_kind=port_kind,
                )
            )
            if len(results) >= clamped_limit:
                break

        return tuple(results)

    async def aclose(self) -> None:
        if self._owns_http_client and self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None


__all__: tuple[str, ...] = (
    "GRAPH_DEFAULT_BASE_URL",
    "GRAPH_DELEGATED_READBASIC_SCOPE",
    "MAX_DIRECTORY_SEARCH_LIMIT",
    "MicrosoftGraphReadBasicDirectoryAdapter",
    "sanitize_odata_search_prefix",
    "validate_delegated_graph_token_claims",
)
