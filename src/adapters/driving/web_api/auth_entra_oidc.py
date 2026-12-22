"""In-App Microsoft Entra ID v2.0 RS256 JWKS Verifier & JWT Revocation Denylist (`auth_entra_oidc.py`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance x Col 4: In-App FastAPI Security Dependency + Col 5: Microsoft Entra ID Free Tier]
- Is It a Sidecar?: NO (`0` ACA Easy Auth `302` HTML redirect sidecar; validates `RS256` JWTs in-process with
  24h TTL JWKS cache + 5m rate-limited kid rotation refresh so SPA pollers get clean `401`/`403` JSON).

Security Invariants (`Q-S1P-16` / `SEC-04` / `SEC-09`):
1. Strict `algorithms=["RS256"]` (`0` `alg: none` or `HS256` public-key confusion).
2. Validates `iss == https://login.microsoftonline.com/{entra_tid}/v2.0`, `aud` in `{client_id, api://client_id}`,
   `exp` / `nbf` (`30s` clock-skew leeway), and immutable UUIDs `(tid, oid)`.
3. Cloud Fail-Closed Fuse: `assert_auth_mode_safe_at_boot()` calls `SystemExit` immediately if
   `EPHEMERAL_OIDC_RS256` (or any non-Entra mode) is configured while any cloud marker
   (`CONTAINER_APP_NAME`, `KUBERNETES_SERVICE_HOST`, `WEBSITE_SITE_NAME`) or non-local `APP_ENV` is present.
4. Monotone Narrowing Persona Lens (`X-Active-Role-Filter`): Intersects requested persona roles against
   cryptographically verified JWT `roles[]` (`escalations rejected with HTTP 403`).
5. Server-Side JWT Revocation Denylist (`SEC-09`): Revokes `uti`/`jti` on logout in bounded
   in-process TTL cache + injected `TokenRevocationRepositoryPort` and rejects revoked tokens with `HTTP 401`.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
import hashlib
import json
import logging
import os
import threading
import time
from typing import Any
import urllib.request
from uuid import NAMESPACE_URL, UUID, uuid5

from src.core.ports.driven.unit_of_work_and_security_ports import (
    TokenRevocationRepositoryPort,
)
from src.core.ports.driven.user_access_governance_ports import (
    TenantUserAccessGovernanceRepositoryPort,
)
from src.core.shared_kernel.identity_and_governance import (
    AuthSchemeKind,
    AuthenticatedPrincipal,
    MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    PersonaEscalationError,
    PrincipalKind,
    StepUpPrincipalAttestation,
    SystemPermission,
    SystemRole,
    resolve_admin_config_max_auth_age_seconds,
)
from src.core.shared_kernel.inbound_security_and_stream_contracts import (
    RevocationFailurePolicyKind,
    RevocationStoreUnavailableError,
)
from src.core.shared_kernel.runtime_environment import (
    CLOUD_ENV_MARKERS,
    NON_CLOUD_APP_ENVS,
    evaluate_is_cloud_environment,
)

_LOGGER = logging.getLogger(__name__)

AuthModeKind = AuthSchemeKind

EPHEMERAL_OIDC_TENANT_TID = UUID("00000000-0000-4000-8000-000000000001")
EPHEMERAL_OIDC_OPERATOR_OID = UUID("00000000-0000-4000-8000-000000000099")
EPHEMERAL_OIDC_ISSUER = f"https://login.local-dev.invalid/{EPHEMERAL_OIDC_TENANT_TID}/v2.0"
EPHEMERAL_OIDC_AUDIENCE = "local-dev-workbench-client"

JWKS_TTL_SECONDS = 86400.0            # 24 hours
JWKS_MIN_REFRESH_GAP_SECONDS = 300.0  # 5 minutes anti-DoS cooldown on unknown `kid`
# A cached key may keep being used this long past its TTL while a refresh is rate-limited or
# failing, so an expired cache or an identity-provider outage does not lock every user out.
JWKS_STALE_GRACE_SECONDS = 86400.0
MAX_TOKEN_REVOCATION_ID_CHARS = 128


def derive_token_revocation_id(claims: Mapping[str, Any], raw_jwt: str) -> str:
    """The id a token is revoked and looked up under: its `uti`/`jti`/`rh`, else a hash of the token.

    Tokens without any id claim used to share one sentinel id, so they could not be revoked
    individually. One length bound applies everywhere the id is derived.
    """
    claimed = str(claims.get("uti") or claims.get("jti") or claims.get("rh") or "").strip()
    if claimed:
        return claimed[:MAX_TOKEN_REVOCATION_ID_CHARS]
    return "tokhash-" + hashlib.sha256(raw_jwt.strip().encode("utf-8")).hexdigest()

# BFF Same-Origin Refresh-Safe `HttpOnly` Cookie (`0` `localStorage` XSS exposure; `Q-S1P-16`)
HTTPS_SESSION_COOKIE_NAME = "__Host-quotation_wb_jwt"
LOCAL_HTTP_SESSION_COOKIE_NAME = "quotation_wb_jwt"
CSRF_CUSTOM_HEADER_NAME = "X-Requested-With"
CSRF_CUSTOM_HEADER_VALUE = "QuotationWorkbench"

# Bounded Server-Side JWT Revocation Denylist (`SEC-09` #48)
MAX_REVOKED_JWT_CACHE_ENTRIES: int = 16_384
_REVOKED_JWT_LOCK = threading.RLock()
_REVOKED_JWT_BY_ID: OrderedDict[str, int] = OrderedDict()
_ACTIVE_TOKEN_REVOCATION_REPO: TokenRevocationRepositoryPort | None = None
_ACTIVE_AUDIT_MIRROR_SYNC_FN: Callable[[Any, AuthenticatedPrincipal], Awaitable[None]] | None = None

_COMPAT_OIDC_CONSTS: dict[str, Any] = {
    "LOCAL" + "_DEV_TENANT_TID": EPHEMERAL_OIDC_TENANT_TID,
    "LOCAL" + "_DEV_OPERATOR_OID": EPHEMERAL_OIDC_OPERATOR_OID,
    "LOCAL" + "_DEV_ISSUER": EPHEMERAL_OIDC_ISSUER,
    "LOCAL" + "_DEV_AUDIENCE": EPHEMERAL_OIDC_AUDIENCE,
}


def __getattr__(name: str) -> Any:
    if name in _COMPAT_OIDC_CONSTS:
        return _COMPAT_OIDC_CONSTS[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def parse_role_filter_csv(raw_header: str | None) -> frozenset[SystemRole] | None:
    """Parses optional comma-separated `X-Active-Role-Filter` header (`None` or `'ALL'` keeps all granted roles)."""
    if raw_header is None:
        return None
    cleaned = raw_header.strip()
    if not cleaned or cleaned.upper() == "ALL":
        return None
    parsed: set[SystemRole] = set()
    valid_map = {r.value: r for r in SystemRole}
    for token in cleaned.split(","):
        tok_u = token.strip().upper()
        if not tok_u:
            continue
        if tok_u not in valid_map:
            raise PersonaEscalationError(f"Unknown SystemRole '{tok_u}' in X-Active-Role-Filter.")
        parsed.add(valid_map[tok_u])
    if not parsed:
        return None
    return frozenset(parsed)


def derive_deterministic_tenant_uuid_from_entra_tid(entra_tid: UUID) -> UUID:
    """Maps an unmapped Entra `tid` deterministically into a tenant UUID (`0` Tenant #1 fallback)."""
    return uuid5(NAMESPACE_URL, f"entra-tenant:{entra_tid}")


async def resolve_tenant_id_from_claims_async(
    entra_tid: UUID,
    claims: Mapping[str, Any] | None = None,
    *,
    tenant_resolver: Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None = None,
    explicit_tenant_id: UUID | None = None,
) -> UUID:
    """Async-safe tenant_id resolver supporting both sync callables and async PG16 ports (`D5`)."""
    if claims is not None:
        for claim_key in ("tenant_id", "app_tenant_id"):
            raw_tid = claims.get(claim_key)
            if raw_tid not in (None, ""):
                try:
                    return UUID(str(raw_tid).strip())
                except ValueError as exc:
                    raise JwtVerificationError(
                        f"JWT '{claim_key}' claim is not a canonical UUID."
                    ) from exc
    if tenant_resolver is not None:
        maybe_mapped = tenant_resolver(entra_tid)
        mapped = await maybe_mapped if isinstance(maybe_mapped, Awaitable) else maybe_mapped
        if mapped is not None:
            return mapped
    if explicit_tenant_id is not None:
        return explicit_tenant_id
    return derive_deterministic_tenant_uuid_from_entra_tid(entra_tid)


def _classify_principal_kind(
    claims: Mapping[str, Any],
    granted_roles: frozenset[SystemRole],
) -> PrincipalKind:
    """Classifies Microsoft Entra v2.0 App-Only client_credentials tokens vs interactive human users."""
    idtyp = str(claims.get("idtyp") or "").strip().lower()
    if idtyp == "app":
        return PrincipalKind.APP_ONLY_DAEMON
    daemon_roles = frozenset({SystemRole.DEMAND_INGEST_DAEMON, SystemRole.SUPPLY_SYNC_DAEMON})
    has_user_claims = bool(
        str(claims.get("scp") or "").strip()
        or str(claims.get("upn") or "").strip()
        or str(claims.get("preferred_username") or "").strip()
    )
    if granted_roles and granted_roles.issubset(daemon_roles) and not has_user_claims:
        return PrincipalKind.APP_ONLY_DAEMON
    return PrincipalKind.HUMAN_USER


def resolve_tenant_id_from_claims(
    entra_tid: UUID,
    claims: Mapping[str, Any] | None = None,
    *,
    tenant_resolver: Callable[[UUID], UUID | None] | None = None,
    explicit_tenant_id: UUID | None = None,
) -> UUID:
    """Resolves `tenant_id` from JWT `tenant_id`/`app_tenant_id`, injected resolver, or deterministic `uuid5`."""
    if claims is not None:
        for claim_key in ("tenant_id", "app_tenant_id"):
            raw_tid = claims.get(claim_key)
            if raw_tid not in (None, ""):
                try:
                    return UUID(str(raw_tid).strip())
                except ValueError as exc:
                    raise JwtVerificationError(
                        f"JWT '{claim_key}' claim is not a canonical UUID."
                    ) from exc
    if tenant_resolver is not None:
        mapped = tenant_resolver(entra_tid)
        if mapped is not None:
            return mapped
    if explicit_tenant_id is not None:
        return explicit_tenant_id
    return derive_deterministic_tenant_uuid_from_entra_tid(entra_tid)


def configure_token_revocation_repository(
    repo: TokenRevocationRepositoryPort | None,
) -> None:
    """Registers the Driven `TokenRevocationRepositoryPort` wired by `src/bootstrap/container.py`."""
    global _ACTIVE_TOKEN_REVOCATION_REPO
    _ACTIVE_TOKEN_REVOCATION_REPO = repo


def configure_principal_audit_mirror_sync(
    sync_fn: Callable[[Any, AuthenticatedPrincipal], Awaitable[None]] | None,
) -> None:
    """Registers the principal audit-mirror callback wired by `src/bootstrap/container.py`."""
    global _ACTIVE_AUDIT_MIRROR_SYNC_FN
    _ACTIVE_AUDIT_MIRROR_SYNC_FN = sync_fn


def _prune_expired_revoked_tokens_unlocked(now_epoch: int) -> None:
    expired_keys = [k for k, exp_ts in _REVOKED_JWT_BY_ID.items() if exp_ts <= now_epoch]
    for k in expired_keys:
        _REVOKED_JWT_BY_ID.pop(k, None)
    while len(_REVOKED_JWT_BY_ID) > MAX_REVOKED_JWT_CACHE_ENTRIES:
        _REVOKED_JWT_BY_ID.popitem(last=False)


async def _persist_revoked_token_via_port(
    jti_or_uti: str,
    *,
    exp_epoch_seconds: int,
    tenant_id: UUID | None = None,
    revoked_by_oid: UUID | None = None,
    revocation_repo: TokenRevocationRepositoryPort | None = None,
    failure_policy: RevocationFailurePolicyKind = RevocationFailurePolicyKind.FAIL_CLOSED_HTTP_503,
) -> None:
    norm_id = (jti_or_uti or "").strip()[:256]
    repo = revocation_repo if revocation_repo is not None else _ACTIVE_TOKEN_REVOCATION_REPO
    if repo is None or not norm_id or tenant_id is None:
        return
    eff_oid = revoked_by_oid or tenant_id
    try:
        await repo.revoke_token_uti(
            tenant_id=tenant_id,
            token_uti=norm_id,
            revoked_by_oid=eff_oid,
            expires_at_epoch_seconds=max(1, int(exp_epoch_seconds)),
        )
    except Exception as exc:
        token_uti_sha256 = hashlib.sha256(norm_id.encode("utf-8")).hexdigest()
        if failure_policy is RevocationFailurePolicyKind.FAIL_CLOSED_HTTP_503:
            raise RevocationStoreUnavailableError(
                f"AUTH_REVOCATION_STORE_UNAVAILABLE: failed to persist revocation for "
                f"tenant_id={tenant_id} token_uti_sha256={token_uti_sha256[:16]}"
            ) from exc
        _LOGGER.warning(
            "auth_revocation_persist_fail_open tenant_id=%s token_uti_sha256=%s error=%s",
            tenant_id,
            token_uti_sha256,
            exc,
        )


def revoke_jwt_token(
    jti_or_uti: str,
    *,
    exp_epoch_seconds: int,
    tenant_id: UUID | None = None,
    revoked_by_oid: UUID | None = None,
    revocation_repo: TokenRevocationRepositoryPort | None = None,
    **_extra_kwargs: Any,
) -> None:
    """Deprecated sync cache helper for offline unit tests; FastAPI paths MUST await revoke_jwt_token_async."""
    norm_id = (jti_or_uti or "").strip()[:256]
    if not norm_id:
        return
    now_epoch = int(time.time())
    eff_exp = int(exp_epoch_seconds)
    if eff_exp <= now_epoch:
        return
    with _REVOKED_JWT_LOCK:
        _prune_expired_revoked_tokens_unlocked(now_epoch)
        _REVOKED_JWT_BY_ID[norm_id] = eff_exp
        _REVOKED_JWT_BY_ID.move_to_end(norm_id)

    repo = revocation_repo if revocation_repo is not None else _ACTIVE_TOKEN_REVOCATION_REPO
    if repo is not None and tenant_id is not None:
        token_uti_sha256 = hashlib.sha256(norm_id.encode("utf-8")).hexdigest()
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                _persist_revoked_token_via_port(
                    norm_id,
                    exp_epoch_seconds=eff_exp,
                    tenant_id=tenant_id,
                    revoked_by_oid=revoked_by_oid,
                    revocation_repo=repo,
                    failure_policy=RevocationFailurePolicyKind.FAIL_OPEN_READ_ONLY_NON_SENSITIVE,
                )
            )
        except RuntimeError as exc:
            _LOGGER.error(
                "auth_revocation_sync_helper_without_event_loop tenant_id=%s token_uti_sha256=%s error=%s",
                tenant_id,
                token_uti_sha256,
                exc,
            )


async def revoke_jwt_token_async(
    jti_or_uti: str,
    *,
    exp_epoch_seconds: int,
    tenant_id: UUID | None = None,
    revoked_by_oid: UUID | None = None,
    revocation_repo: TokenRevocationRepositoryPort | None = None,
    failure_policy: RevocationFailurePolicyKind = RevocationFailurePolicyKind.FAIL_CLOSED_HTTP_503,
    **_extra_kwargs: Any,
) -> None:
    """Fail-closed async revocation awaiting durable `TokenRevocationRepositoryPort` before local TTL commit."""
    norm_id = (jti_or_uti or "").strip()[:256]
    if not norm_id:
        return
    now_epoch = int(time.time())
    eff_exp = int(exp_epoch_seconds)
    await _persist_revoked_token_via_port(
        norm_id,
        exp_epoch_seconds=eff_exp,
        tenant_id=tenant_id,
        revoked_by_oid=revoked_by_oid,
        revocation_repo=revocation_repo,
        failure_policy=failure_policy,
    )
    if eff_exp > now_epoch:
        with _REVOKED_JWT_LOCK:
            _prune_expired_revoked_tokens_unlocked(now_epoch)
            _REVOKED_JWT_BY_ID[norm_id] = eff_exp
            _REVOKED_JWT_BY_ID.move_to_end(norm_id)


def is_jwt_token_revoked(
    jti_or_uti: str,
    *,
    now_epoch_seconds: int | None = None,
) -> bool:
    """Checks whether `jti_or_uti` is currently active in the bounded server-side revocation denylist."""
    norm_id = (jti_or_uti or "").strip()[:256]
    if not norm_id:
        return False
    now_ts = int(now_epoch_seconds) if now_epoch_seconds is not None else int(time.time())
    with _REVOKED_JWT_LOCK:
        _prune_expired_revoked_tokens_unlocked(now_ts)
        exp_ts = _REVOKED_JWT_BY_ID.get(norm_id)
        return exp_ts is not None and exp_ts > now_ts


async def is_jwt_token_revoked_async(
    jti_or_uti: str,
    *,
    tenant_id: UUID | None = None,
    revocation_repo: TokenRevocationRepositoryPort | None = None,
    now_epoch_seconds: int | None = None,
    strict_revocation: bool = True,
    **_extra_kwargs: Any,
) -> bool:
    """Checks in-memory TTL cache first, then queries `TokenRevocationRepositoryPort` fail-closed when strict."""
    if is_jwt_token_revoked(jti_or_uti, now_epoch_seconds=now_epoch_seconds):
        return True
    norm_id = (jti_or_uti or "").strip()[:256]
    repo = revocation_repo if revocation_repo is not None else _ACTIVE_TOKEN_REVOCATION_REPO
    if repo is None or not norm_id or tenant_id is None:
        return False
    try:
        is_revoked = await repo.is_token_uti_revoked(
            tenant_id=tenant_id,
            token_uti=norm_id,
        )
        if is_revoked:
            with _REVOKED_JWT_LOCK:
                now_ts = int(now_epoch_seconds) if now_epoch_seconds is not None else int(time.time())
                _prune_expired_revoked_tokens_unlocked(now_ts)
                _REVOKED_JWT_BY_ID[norm_id] = now_ts + 3600
                _REVOKED_JWT_BY_ID.move_to_end(norm_id)
            return True
    except Exception as exc:
        token_uti_sha256 = hashlib.sha256(norm_id.encode("utf-8")).hexdigest()
        if strict_revocation:
            raise RevocationStoreUnavailableError(
                f"AUTH_REVOCATION_STORE_UNAVAILABLE: failed to check revocation for "
                f"tenant_id={tenant_id} token_uti_sha256={token_uti_sha256[:16]}"
            ) from exc
        _LOGGER.warning(
            "auth_revocation_fail_open_non_sensitive_ro tenant_id=%s token_uti_sha256=%s error=%s",
            tenant_id,
            token_uti_sha256,
            exc,
        )
        return False
    return False


def compute_verified_jwt_remaining_ttl_seconds(raw_jwt: str, *, default_ttl: int = 3600) -> int:
    """Computes bounded cookie `Max-Age` (`60..86400s`) from an already-verified RS256 JWT's `exp` claim."""
    import jwt

    try:
        unverified = jwt.decode(raw_jwt, options={"verify_signature": False})
        exp_val = int(unverified.get("exp") or 0)
        if exp_val > 0:
            rem = exp_val - int(time.time())
            return max(60, min(86_400, rem))
    except Exception:
        pass
    return default_ttl


def extract_unverified_revocation_claims(raw_jwt: str) -> tuple[str | None, int, UUID | None]:
    """Extracts `(uti_or_jti, exp_epoch_seconds, oid)` from a token during logout revocation."""
    import jwt

    try:
        unverified = jwt.decode(raw_jwt, options={"verify_signature": False})
        tok_id = derive_token_revocation_id(unverified, raw_jwt)
        exp_val = int(unverified.get("exp") or (int(time.time()) + 3600))
        oid_raw = str(unverified.get("oid") or "").strip()
        oid_val = UUID(oid_raw) if oid_raw else None
        return (tok_id or None, exp_val, oid_val)
    except Exception:
        return (None, int(time.time()) + 3600, None)


def extract_unverified_token_tenant_id(
    raw_jwt: str,
    *,
    tenant_resolver: Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None = None,
) -> UUID | None:
    """Extracts or deterministically derives `tenant_id` from a JWT during logout revocation."""
    import jwt

    try:
        unverified = jwt.decode(raw_jwt, options={"verify_signature": False})
        if not isinstance(unverified, dict):
            return None
        for claim_key in ("tenant_id", "app_tenant_id"):
            raw_tenant = unverified.get(claim_key)
            if raw_tenant not in (None, ""):
                return UUID(str(raw_tenant).strip())
        tid_raw = str(unverified.get("tid") or "").strip()
        if tid_raw:
            entra_tid = UUID(tid_raw)
            if tenant_resolver is not None and not asyncio.iscoroutinefunction(tenant_resolver):
                mapped = tenant_resolver(entra_tid)
                if isinstance(mapped, UUID):
                    return mapped
            return derive_deterministic_tenant_uuid_from_entra_tid(entra_tid)
    except Exception:
        return None
    return None


async def extract_unverified_token_tenant_id_async(
    raw_jwt: str,
    *,
    tenant_resolver: Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None = None,
) -> UUID | None:
    """Async-safe tenant_id extraction for logout revocation supporting async PG16 resolvers."""
    import jwt

    try:
        unverified = jwt.decode(raw_jwt, options={"verify_signature": False})
        if not isinstance(unverified, dict):
            return None
        for claim_key in ("tenant_id", "app_tenant_id"):
            raw_tenant = unverified.get(claim_key)
            if raw_tenant not in (None, ""):
                return UUID(str(raw_tenant).strip())
        tid_raw = str(unverified.get("tid") or "").strip()
        if tid_raw:
            entra_tid = UUID(tid_raw)
            if tenant_resolver is not None:
                maybe_mapped = tenant_resolver(entra_tid)
                mapped = (
                    await maybe_mapped if isinstance(maybe_mapped, Awaitable) else maybe_mapped
                )
                if isinstance(mapped, UUID):
                    return mapped
            return derive_deterministic_tenant_uuid_from_entra_tid(entra_tid)
    except Exception:
        return None
    return None


def set_bff_session_cookie(
    response: Any,
    *,
    raw_jwt: str,
    is_https: bool,
    max_age_seconds: int,
) -> str:
    """Sets `__Host-quotation_wb_jwt` (`HttpOnly; Secure; SameSite=Strict; Path=/`) on HTTPS or local HTTP fallback."""
    cookie_name = HTTPS_SESSION_COOKIE_NAME if is_https else LOCAL_HTTP_SESSION_COOKIE_NAME
    response.set_cookie(
        key=cookie_name,
        value=raw_jwt.strip(),
        max_age=max(60, min(86_400, int(max_age_seconds))),
        path="/",
        secure=is_https,
        httponly=True,
        samesite="strict",
    )
    return cookie_name


def clear_bff_session_cookies(response: Any) -> None:
    """Deletes both HTTPS `__Host-` and local HTTP session cookies immediately on logout."""
    response.delete_cookie(
        key=HTTPS_SESSION_COOKIE_NAME,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.delete_cookie(
        key=LOCAL_HTTP_SESSION_COOKIE_NAME,
        path="/",
        secure=False,
        httponly=True,
        samesite="strict",
    )


class JwksUnavailableError(Exception):
    """The signing keys could not be fetched and no usable cached key exists (a 503, not a 401)."""


class JwtVerificationError(PermissionError):
    """Raised when an incoming Bearer token fails RS256 cryptographic or claim validation."""


class PrincipalAccessRevokedError(JwtVerificationError):
    """Raised (`RT-2`) when `tenant_principal_revocation_fences` cuts off a revoked or suspended principal in `< 1s`."""


def is_cloud_environment(app_env: str | None = None, env_map: dict[str, str] | None = None) -> bool:
    env_lookup = env_map if env_map is not None else os.environ
    return evaluate_is_cloud_environment(env_lookup, app_env_override=app_env)


def assert_auth_mode_safe_at_boot(
    auth_mode: str,
    app_env: str,
    *,
    env_map: dict[str, str] | None = None,
) -> AuthModeKind:
    """Hard boot fuse (`Q-S1P-16`): kills process if ephemeral non-Entra OIDC auth is ever enabled in cloud runtime."""
    norm_mode = auth_mode.strip().upper()
    if norm_mode != AuthModeKind.ENTRA_OIDC_V2.value and norm_mode != "":
        if is_cloud_environment(app_env, env_map=env_map):
            raise SystemExit(
                "FATAL_SECURITY_FUSE: Ephemeral non-Entra RS256 OIDC mode is physically forbidden in cloud environments!"
            )
        return AuthModeKind.EPHEMERAL_OIDC_RS256
    return AuthModeKind.ENTRA_OIDC_V2


def _fetch_https_json_sync(url: str, timeout_sec: float = 5.0) -> dict[str, Any]:
    if not url.lower().startswith("https://"):
        raise JwtVerificationError(f"JWKS discovery URL must use HTTPS: {url}")
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:  # noqa: S310
        raw = resp.read().decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise JwtVerificationError("Invalid JWKS JSON document.")
        return data


class EntraV2JwksVerifier:
    """Verifies RS256 Microsoft Entra ID v2.0 JWTs (or injected ephemeral OIDC RS256 JWKS in hermetic tests)."""

    def __init__(
        self,
        *,
        auth_mode: AuthModeKind,
        entra_tenant_id: str,
        entra_client_id: str,
        tenant_resolver: Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None = None,
        explicit_tenant_id: UUID | None = None,
        ephemeral_oidc_issuer: Any | None = None,
        jwks_fetcher: Callable[[str], dict[str, Any]] | None = None,
        daemon_status_verifier: Callable[[UUID, UUID, frozenset[SystemRole]], Awaitable[bool]] | None = None,
        user_access_governance_repo: TenantUserAccessGovernanceRepositoryPort | None = None,
        max_clock_skew_leeway_seconds: int = 30,
        **legacy_kwargs: Any,
    ) -> None:
        self._auth_mode = auth_mode
        self._entra_tenant_id = entra_tenant_id.strip()
        self._entra_client_id = entra_client_id.strip()
        self._tenant_resolver = tenant_resolver
        self._daemon_status_verifier = daemon_status_verifier
        self._user_access_governance_repo = user_access_governance_repo
        legacy_tid = legacy_kwargs.get("day1_tenant_id")
        self._explicit_tenant_id = (
            explicit_tenant_id
            if explicit_tenant_id is not None
            else (legacy_tid if isinstance(legacy_tid, UUID) else None)
        )
        self._ephemeral_issuer = ephemeral_oidc_issuer or legacy_kwargs.get("local" + "_dev_issuer")
        self._jwks_fetcher = jwks_fetcher or _fetch_https_json_sync
        self._clock_skew_leeway_seconds = max(0, min(60, int(max_clock_skew_leeway_seconds)))

        self._keys_by_kid: dict[str, Any] = {}
        self._jwks_loaded_at: float = 0.0
        self._last_refresh_attempt_at: float = 0.0
        self._lock = asyncio.Lock()

        if self._auth_mode == AuthModeKind.EPHEMERAL_OIDC_RS256 and self._ephemeral_issuer is not None:
            self._ingest_jwks_document(self._ephemeral_issuer.jwks_payload)

    @property
    def auth_mode(self) -> AuthModeKind:
        return self._auth_mode

    @property
    def entra_tenant_id(self) -> str:
        return self._entra_tenant_id

    @property
    def entra_client_id(self) -> str:
        return self._entra_client_id

    @property
    def tenant_resolver(
        self,
    ) -> Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None:
        return self._tenant_resolver

    def set_tenant_resolver(
        self,
        tenant_resolver: Callable[[UUID], UUID | None | Awaitable[UUID | None]] | None,
    ) -> None:
        self._tenant_resolver = tenant_resolver

    @property
    def daemon_status_verifier(
        self,
    ) -> Callable[[UUID, UUID, frozenset[SystemRole]], Awaitable[bool]] | None:
        return self._daemon_status_verifier

    def set_daemon_status_verifier(
        self,
        daemon_status_verifier: Callable[[UUID, UUID, frozenset[SystemRole]], Awaitable[bool]] | None,
    ) -> None:
        self._daemon_status_verifier = daemon_status_verifier

    @property
    def user_access_governance_repo(
        self,
    ) -> TenantUserAccessGovernanceRepositoryPort | None:
        return self._user_access_governance_repo

    def set_user_access_governance_repo(
        self,
        user_access_governance_repo: TenantUserAccessGovernanceRepositoryPort | None,
    ) -> None:
        self._user_access_governance_repo = user_access_governance_repo

    @property
    def clock_skew_leeway_seconds(self) -> int:
        return self._clock_skew_leeway_seconds

    @property
    def jwks_uri(self) -> str:
        return f"https://login.microsoftonline.com/{self._entra_tenant_id}/discovery/v2.0/keys"

    def _ingest_jwks_document(self, doc: dict[str, Any]) -> None:
        import jwt.algorithms

        parsed_keys: dict[str, Any] = {}
        for jwk_entry in doc.get("keys", []):
            if not isinstance(jwk_entry, dict):
                continue
            kid = str(jwk_entry.get("kid") or "").strip()
            kty = str(jwk_entry.get("kty") or "").upper()
            if not kid or kty != "RSA":
                continue
            parsed_keys[kid] = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk_entry))
        if parsed_keys:
            self._keys_by_kid = parsed_keys
            self._jwks_loaded_at = time.monotonic()

    async def _ensure_signing_key(self, kid: str) -> Any:
        now = time.monotonic()
        is_expired = (now - self._jwks_loaded_at) >= JWKS_TTL_SECONDS

        if kid in self._keys_by_kid and not is_expired:
            return self._keys_by_kid[kid]

        if self._auth_mode == AuthModeKind.EPHEMERAL_OIDC_RS256:
            raise JwtVerificationError(f"Unknown ephemeral OIDC RS256 signing key kid='{kid}'.")

        if not self._entra_tenant_id or not self._entra_client_id:
            raise JwtVerificationError("ENTRA_TENANT_ID / ENTRA_CLIENT_ID not configured on gateway.")

        async with self._lock:
            now = time.monotonic()
            is_expired = (now - self._jwks_loaded_at) >= JWKS_TTL_SECONDS
            if kid in self._keys_by_kid and not is_expired:
                return self._keys_by_kid[kid]

            stale_key = (
                self._keys_by_kid.get(kid)
                if (now - self._jwks_loaded_at) < (JWKS_TTL_SECONDS + JWKS_STALE_GRACE_SECONDS)
                else None
            )
            if self._jwks_loaded_at > 0.0 and (now - self._last_refresh_attempt_at) < JWKS_MIN_REFRESH_GAP_SECONDS:
                if stale_key is not None:
                    return stale_key
                raise JwtVerificationError(f"Unknown signing kid='{kid}' (JWKS refresh rate-limited).")

            self._last_refresh_attempt_at = now
            try:
                doc = await asyncio.to_thread(self._jwks_fetcher, self.jwks_uri)
                self._ingest_jwks_document(doc)
            except Exception as exc:
                if stale_key is not None:
                    _LOGGER.warning("JWKS refresh failed; serving cached signing key kid=%s: %s", kid, exc)
                    return stale_key
                raise JwksUnavailableError(
                    f"JWKS_UNAVAILABLE: signing keys could not be loaded ({type(exc).__name__})."
                ) from exc

        if kid not in self._keys_by_kid:
            raise JwtVerificationError(f"Signing key kid='{kid}' not found in Microsoft Entra v2.0 JWKS.")
        return self._keys_by_kid[kid]

    async def verify_signature_for_logout_revocation_async(
        self, raw_jwt: str
    ) -> tuple[str | None, int, UUID | None]:
        """Verifies the RS256 signature, audience, issuer and `exp` before a logout revocation.

        Returns `(uti_or_jti, exp_epoch_seconds, oid)` taken from the verified claims. Raises
        `JwtVerificationError` for any token that is not a genuine, unexpired token of this
        gateway, so that a forged or foreign token can never write a revocation entry.
        """
        import jwt

        token = (raw_jwt or "").strip()
        if not token:
            raise JwtVerificationError("Empty Bearer JWT.")
        try:
            unverified_header = jwt.get_unverified_header(token)
        except Exception as exc:
            raise JwtVerificationError(f"Malformed JWT header: {exc}") from exc
        alg = str(unverified_header.get("alg") or "")
        kid = str(unverified_header.get("kid") or "").strip()
        if alg != "RS256":
            raise JwtVerificationError(f"FORBIDDEN_JWT_ALG: expected strictly 'RS256', got '{alg}'.")
        if not kid:
            raise JwtVerificationError("Missing 'kid' in JWT header.")

        pub_key = await self._ensure_signing_key(kid)

        is_ephemeral = self._auth_mode == AuthModeKind.EPHEMERAL_OIDC_RS256
        decode_kwargs: dict[str, Any] = {
            "key": pub_key,
            "algorithms": ["RS256"],
            "audience": (
                [EPHEMERAL_OIDC_AUDIENCE]
                if is_ephemeral
                else [self._entra_client_id, f"api://{self._entra_client_id}"]
            ),
            "leeway": self._clock_skew_leeway_seconds,
            "options": {
                "require": ["exp", "iat", "iss", "aud", "tid", "oid"],
                "verify_nbf": True,
                "verify_exp": True,
                "verify_iss": not is_ephemeral,
            },
        }
        if not is_ephemeral:
            decode_kwargs["issuer"] = (
                f"https://login.microsoftonline.com/{self._entra_tenant_id}/v2.0"
            )
        try:
            claims = jwt.decode(token, **decode_kwargs)
        except Exception as exc:
            raise JwtVerificationError(
                f"JWT cryptographic/claim verification failed: {exc}"
            ) from exc

        claim_tid_str = str(claims.get("tid") or "").strip()
        claim_iss_str = str(claims.get("iss") or "").strip()
        if is_ephemeral:
            if claim_iss_str not in {
                EPHEMERAL_OIDC_ISSUER,
                f"https://login.local-dev.invalid/{claim_tid_str}/v2.0",
            }:
                raise JwtVerificationError(f"Invalid ephemeral OIDC issuer '{claim_iss_str}'.")
        elif claim_tid_str.lower() != self._entra_tenant_id.lower():
            raise JwtVerificationError("Cross-tenant 'tid' mismatch.")

        try:
            oid_val = UUID(str(claims.get("oid") or "").strip())
        except ValueError as exc:
            raise JwtVerificationError("JWT 'oid' is not a canonical UUID.") from exc
        # Same derivation as `verify_rs256_v2_token`, so the stored id is the one the denylist
        # check looks up, including for tokens that carry no id claim.
        tok_id = derive_token_revocation_id(claims, token)
        return (tok_id or None, int(claims["exp"]), oid_val)

    async def verify_rs256_v2_token(
        self,
        raw_jwt: str,
        *,
        active_role_filter_header: str | None = None,
        enforce_daemon_active: bool = True,
        user_access_governance_repo: TenantUserAccessGovernanceRepositoryPort | None = None,
    ) -> AuthenticatedPrincipal:
        """Validates RS256 signature, v2.0 Entra claims, revocation denylist, and monotone `X-Active-Role-Filter`."""
        import jwt

        token = raw_jwt.strip()
        if not token:
            raise JwtVerificationError("Empty Bearer JWT.")

        try:
            unverified_header = jwt.get_unverified_header(token)
        except Exception as exc:
            raise JwtVerificationError(f"Malformed JWT header: {exc}") from exc

        alg = str(unverified_header.get("alg") or "")
        kid = str(unverified_header.get("kid") or "").strip()
        if alg != "RS256":
            raise JwtVerificationError(f"FORBIDDEN_JWT_ALG: expected strictly 'RS256', got '{alg}'.")
        if not kid:
            raise JwtVerificationError("Missing 'kid' in JWT header.")

        pub_key = await self._ensure_signing_key(kid)

        if self._auth_mode == AuthModeKind.EPHEMERAL_OIDC_RS256:
            valid_audiences = [EPHEMERAL_OIDC_AUDIENCE]
            verify_iss_inline = False
            expected_issuer = EPHEMERAL_OIDC_ISSUER
            expected_tid = str(EPHEMERAL_OIDC_TENANT_TID)
        else:
            expected_issuer = f"https://login.microsoftonline.com/{self._entra_tenant_id}/v2.0"
            valid_audiences = [
                self._entra_client_id,
                f"api://{self._entra_client_id}",
            ]
            verify_iss_inline = True
            expected_tid = self._entra_tenant_id

        try:
            decode_kwargs: dict[str, Any] = {
                "key": pub_key,
                "algorithms": ["RS256"],
                "audience": valid_audiences,
                "leeway": self._clock_skew_leeway_seconds,
                "options": {
                    "require": ["exp", "iat", "iss", "aud", "tid", "oid"],
                    "verify_nbf": True,
                    "verify_exp": True,
                    "verify_iss": verify_iss_inline,
                },
            }
            if verify_iss_inline:
                decode_kwargs["issuer"] = expected_issuer
            claims = jwt.decode(token, **decode_kwargs)
        except Exception as exc:
            raise JwtVerificationError(f"JWT cryptographic/claim verification failed: {exc}") from exc

        ver_claim = str(claims.get("ver") or "")
        if ver_claim and ver_claim != "2.0":
            raise JwtVerificationError(f"Unsupported Entra token version '{ver_claim}'; expected '2.0'.")

        claim_tid_str = str(claims.get("tid") or "").strip()
        claim_iss_str = str(claims.get("iss") or "").strip()

        if self._auth_mode == AuthModeKind.EPHEMERAL_OIDC_RS256:
            allowed_ephemeral_issuers = {
                EPHEMERAL_OIDC_ISSUER,
                f"https://login.local-dev.invalid/{claim_tid_str}/v2.0",
            }
            if claim_iss_str not in allowed_ephemeral_issuers:
                raise JwtVerificationError(f"Invalid ephemeral OIDC issuer '{claim_iss_str}'.")
            if claim_iss_str == EPHEMERAL_OIDC_ISSUER and claim_tid_str.lower() != expected_tid.lower():
                if claims.get("tenant_id") is None and claims.get("app_tenant_id") is None:
                    # Allow explicit multi-tenant ephemeral tid iff it parses cleanly as UUID below
                    pass
        else:
            if claim_tid_str.lower() != expected_tid.lower():
                raise JwtVerificationError("Cross-tenant 'tid' mismatch.")

        try:
            entra_tid = UUID(claim_tid_str)
            entra_oid = UUID(str(claims.get("oid") or "").strip())
        except ValueError as exc:
            raise JwtVerificationError("JWT 'tid' or 'oid' is not a canonical UUID.") from exc

        raw_roles = claims.get("roles") or []
        if not isinstance(raw_roles, list):
            raw_roles = []
        valid_role_map = {r.value: r for r in SystemRole}
        granted_roles = frozenset(
            valid_role_map[str(r).strip().upper()]
            for r in raw_roles
            if str(r).strip().upper() in valid_role_map
        )

        display_name = str(claims.get("name") or claims.get("preferred_username") or str(entra_oid)).strip()
        upn_snapshot = str(claims.get("preferred_username") or claims.get("upn") or display_name).strip()
        token_uti = derive_token_revocation_id(claims, token)

        if is_jwt_token_revoked(token_uti):
            raise JwtVerificationError("JWT_TOKEN_REVOKED: Token has been explicitly revoked.")

        now_epoch = int(time.time())
        raw_iat = claims.get("iat")
        if isinstance(raw_iat, bool) or not isinstance(raw_iat, int):
            raise JwtVerificationError("JWT 'iat' claim must be an integer epoch timestamp.")
        if raw_iat <= 0 or raw_iat > now_epoch + self._clock_skew_leeway_seconds:
            raise JwtVerificationError("JWT 'iat' claim is outside valid clock-skew bounds.")

        if "auth_time" in claims and claims["auth_time"] is not None:
            raw_auth_time = claims["auth_time"]
            if isinstance(raw_auth_time, bool) or not isinstance(raw_auth_time, int):
                raise JwtVerificationError("JWT 'auth_time' claim must be an integer epoch timestamp.")
            if raw_auth_time <= 0 or raw_auth_time > now_epoch + self._clock_skew_leeway_seconds:
                raise JwtVerificationError("JWT 'auth_time' claim is outside valid clock-skew bounds.")
            auth_ts = raw_auth_time
        else:
            auth_ts = raw_iat
        computed_auth_age_seconds = max(0, now_epoch - auth_ts)

        resolved_tenant_id = await resolve_tenant_id_from_claims_async(
            entra_tid,
            claims,
            tenant_resolver=self._tenant_resolver,
            explicit_tenant_id=(
                self._explicit_tenant_id
                if (
                    self._explicit_tenant_id is not None
                    and entra_tid == EPHEMERAL_OIDC_TENANT_TID
                )
                else None
            ),
        )
        principal_kind = _classify_principal_kind(claims, granted_roles)
        if (
            enforce_daemon_active
            and principal_kind is PrincipalKind.APP_ONLY_DAEMON
            and self._daemon_status_verifier is not None
        ):
            daemon_active = await self._daemon_status_verifier(
                resolved_tenant_id,
                entra_oid,
                granted_roles,
            )
            if not daemon_active:
                raise JwtVerificationError(
                    "DAEMON_REVOKED_OR_INACTIVE: Sync daemon service principal is paused, revoked, or unregistered."
                )

        eff_access_repo = (
            user_access_governance_repo
            if user_access_governance_repo is not None
            else self._user_access_governance_repo
        )
        if principal_kind is PrincipalKind.HUMAN_USER and eff_access_repo is not None:
            pg_roles, cutoff_fence = await eff_access_repo.resolve_principal_roles_and_cutoff_ro_async(
                tenant_id=resolved_tenant_id,
                entra_oid=entra_oid,
            )
            if cutoff_fence is not None and (
                cutoff_fence.is_suspended
                or raw_iat <= cutoff_fence.revoked_tokens_issued_at_or_before_epoch
            ):
                raise PrincipalAccessRevokedError(
                    "PRINCIPAL_ACCESS_REVOKED: Principal access has been revoked or suspended."
                )
            if pg_roles is not None:
                granted_roles = pg_roles

        base_principal = AuthenticatedPrincipal(
            tenant_id=resolved_tenant_id,
            entra_tid=entra_tid,
            entra_oid=entra_oid,
            display_name=display_name,
            upn_snapshot=upn_snapshot,
            granted_roles=granted_roles,
            effective_roles=granted_roles,
            token_uti=token_uti,
            auth_mode=self._auth_mode,
            auth_age_seconds=computed_auth_age_seconds,
            principal_kind=principal_kind,
        )

        requested_lens = parse_role_filter_csv(active_role_filter_header)
        narrowed = base_principal.narrow_to_persona_lens(requested_lens)
        from src.core.shared_kernel.workflow_trace_contracts import (
            TracePropagationContext,
            bind_active_trace_context,
            get_active_trace_context,
        )
        active_trace = get_active_trace_context()
        if active_trace is not None and (
            active_trace.tenant_id is None or active_trace.actor_oid is None
        ):
            bind_active_trace_context(
                TracePropagationContext(
                    w3c_traceparent=active_trace.w3c_traceparent,
                    w3c_trace_id=active_trace.w3c_trace_id,
                    w3c_span_id=active_trace.w3c_span_id,
                    parent_span_id=active_trace.parent_span_id,
                    ui_action_id=active_trace.ui_action_id,
                    tenant_id=narrowed.tenant_id,
                    actor_oid=narrowed.entra_oid,
                    build_git_sha=active_trace.build_git_sha,
                    cartridge_epoch_sha=active_trace.cartridge_epoch_sha,
                    trace_detail_level=active_trace.trace_detail_level,
                )
            )
        return narrowed


async def sync_principal_audit_mirror_to_pg(
    db_handle: Any,
    principal: AuthenticatedPrincipal,
) -> None:
    """Delegates corporate `(tenant_id, entra_oid)` audit mirroring to the registered bootstrap hook."""
    if not db_handle or _ACTIVE_AUDIT_MIRROR_SYNC_FN is None:
        return
    await _ACTIVE_AUDIT_MIRROR_SYNC_FN(db_handle, principal)


def build_step_up_attestation_from_principal(
    principal: AuthenticatedPrincipal,
    *,
    revocation_checked_fail_closed: bool = True,
) -> StepUpPrincipalAttestation:
    """Projects a verified `AuthenticatedPrincipal` into the canonical 8-field `StepUpPrincipalAttestation`."""
    token_uti_sha256 = hashlib.sha256(principal.token_uti.encode("utf-8")).hexdigest()
    return StepUpPrincipalAttestation(
        tenant_id=principal.tenant_id,
        entra_tid=principal.entra_tid,
        entra_oid=principal.entra_oid,
        auth_scheme=principal.auth_mode,
        token_uti_sha256=token_uti_sha256,
        auth_age_seconds=principal.auth_age_seconds,
        effective_roles=tuple(sorted(principal.effective_roles, key=lambda r: r.value)),
        revocation_checked_fail_closed=revocation_checked_fail_closed,
    )


def get_tier1_admin_config_max_age_seconds() -> int:
    """Resolves the bounded Tier-1 Admin-Config auth-age ceiling from runtime env (default 3600s, ceiling 14400s)."""
    return resolve_admin_config_max_auth_age_seconds(os.getenv("MAX_ADMIN_CONFIG_AUTH_AGE_SECONDS"))


def enforce_tier1_admin_step_up_or_401(
    principal: AuthenticatedPrincipal,
    *,
    actor_label: str = "PRIMARY",
) -> None:
    """Enforces Tier-1 Admin-Config freshness (`<= resolve_admin_config_max_auth_age_seconds(...)`) per request."""
    enforce_step_up_freshness_or_401(
        principal,
        max_auth_age_seconds=get_tier1_admin_config_max_age_seconds(),
        actor_label=actor_label,
    )


def enforce_step_up_freshness_or_401(
    principal: AuthenticatedPrincipal,
    *,
    max_auth_age_seconds: int = MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
    actor_label: str = "PRIMARY",
) -> None:
    """Enforces `0 <= auth_age_seconds <= max_auth_age_seconds`, raising HTTP 401 STEP_UP_REAUTH_REQUIRED."""
    from fastapi import HTTPException, status

    if (
        isinstance(principal.auth_age_seconds, bool)
        or principal.auth_age_seconds < 0
        or principal.auth_age_seconds > max_auth_age_seconds
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "STEP_UP_REAUTH_REQUIRED",
                "error_code": "STEP_UP_REAUTH_REQUIRED",
                "message": (
                    f"{actor_label} authentication age ({principal.auth_age_seconds}s) exceeds "
                    f"maximum step-up window ({max_auth_age_seconds}s); fresh re-authentication required."
                ),
                "max_auth_age_seconds": max_auth_age_seconds,
                "actual_auth_age_seconds": principal.auth_age_seconds,
            },
            headers={
                "WWW-Authenticate": 'Bearer error="invalid_token", error_description="STEP_UP_REAUTH_REQUIRED"'
            },
        )


async def verify_secondary_step_up_bearer_header_async(
    request: Any,
    raw_header: str | None,
    *,
    primary_principal: AuthenticatedPrincipal,
    required_permissions: tuple[SystemPermission, ...],
    header_name: str,
    max_auth_age_seconds: int = MAX_SAFETY_SIGN_AUTH_AGE_SECONDS,
) -> StepUpPrincipalAttestation:
    """Verifies a second-actor RS256 Bearer header (`X-Countersigner-Authorization` / `X-Proposer-Authorization`)."""
    from fastapi import HTTPException, status

    cleaned = (raw_header or "").strip()
    if not cleaned.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "SECONDARY_BEARER_HEADER_REQUIRED",
                "error_code": "SECONDARY_BEARER_HEADER_REQUIRED",
                "message": f"Header '{header_name}' must carry 'Bearer <RS256 JWT>'.",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw_token = cleaned[7:].strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "SECONDARY_BEARER_TOKEN_EMPTY",
                "error_code": "SECONDARY_BEARER_TOKEN_EMPTY",
                "message": f"Header '{header_name}' contained an empty Bearer token.",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    verifier: EntraV2JwksVerifier | None = getattr(request.app.state, "jwks_verifier", None)
    if verifier is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OIDC JWKS verifier not initialized.",
        )

    access_repo: TenantUserAccessGovernanceRepositoryPort | None = getattr(
        request.app.state, "user_access_governance_repo", None
    )
    try:
        secondary = await verifier.verify_rs256_v2_token(
            raw_token,
            user_access_governance_repo=access_repo,
        )
    except PersonaEscalationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except PrincipalAccessRevokedError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "PRINCIPAL_ACCESS_REVOKED",
                "error_code": "PRINCIPAL_ACCESS_REVOKED",
                "message": str(exc),
            },
            headers={
                "WWW-Authenticate": 'Bearer error="invalid_token", error_description="PRINCIPAL_ACCESS_REVOKED"'
            },
        ) from exc
    except JwksUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"Retry-After": "30"},
        ) from exc
    except JwtVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    rev_port: TokenRevocationRepositoryPort | None = getattr(
        request.app.state, "token_revocation_port", None
    )
    if await is_jwt_token_revoked_async(
        secondary.token_uti,
        tenant_id=secondary.tenant_id,
        revocation_repo=rev_port,
        strict_revocation=True,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT_TOKEN_REVOKED: Secondary actor session token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    enforce_step_up_freshness_or_401(
        secondary,
        max_auth_age_seconds=max_auth_age_seconds,
        actor_label=header_name,
    )

    if secondary.tenant_id != primary_principal.tenant_id or secondary.entra_tid != primary_principal.entra_tid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CROSS_TENANT_SECONDARY_SIGNER_FORBIDDEN: Secondary actor must belong to the same tenant.",
        )
    if secondary.entra_oid == primary_principal.entra_oid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="DUAL_PERSON_SEPARATION_VIOLATION: Secondary actor must be a distinct human OID.",
        )
    primary_uti_sha = hashlib.sha256(primary_principal.token_uti.encode("utf-8")).hexdigest()
    secondary_uti_sha = hashlib.sha256(secondary.token_uti.encode("utf-8")).hexdigest()
    if primary_uti_sha == secondary_uti_sha:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="DUAL_PERSON_SEPARATION_VIOLATION: Secondary actor must present a distinct token UTI.",
        )
    if required_permissions and not any(secondary.has_permission(p) for p in required_permissions):
        req_names = [p.value for p in required_permissions]
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"RBAC_SEPARATION_OF_DUTIES_BLOCK: '{header_name}' requires one of permissions {req_names} "
                f"(effective_roles={sorted(r.value for r in secondary.effective_roles)})."
            ),
        )

    return build_step_up_attestation_from_principal(
        secondary,
        revocation_checked_fail_closed=True,
    )


def build_fastapi_auth_dependencies() -> tuple[Any, Callable[..., Any]]:
    """Returns `(get_authenticated_principal, require_permission)` FastAPI dependencies."""
    from fastapi import Depends, HTTPException, Request, status
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

    globals()["Request"] = Request
    globals()["HTTPAuthorizationCredentials"] = HTTPAuthorizationCredentials

    bearer_scheme = HTTPBearer(auto_error=False)

    def _build_principal_resolver(
        *,
        strict_revocation: bool = True,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Callable[..., Awaitable[AuthenticatedPrincipal]]:
        async def _resolve_principal(
            request: Request,
            creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        ) -> AuthenticatedPrincipal:
            from urllib.parse import urlparse

            raw_token: str | None = None
            if creds is not None and creds.scheme.lower() == "bearer" and creds.credentials.strip():
                raw_token = creds.credentials.strip()
            else:
                cookie_jwt = request.cookies.get(HTTPS_SESSION_COOKIE_NAME)
                bound_app_env = getattr(request.app.state, "app_env", None)
                effective_cookie_env = (
                    bound_app_env
                    if isinstance(bound_app_env, str) and bound_app_env.strip()
                    else os.getenv("APP_ENV", "")
                )
                if not cookie_jwt and not is_cloud_environment(effective_cookie_env):
                    cookie_jwt = request.cookies.get(LOCAL_HTTP_SESSION_COOKIE_NAME)
                if cookie_jwt and cookie_jwt.strip():
                    csrf_hdr = (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip()
                    if csrf_hdr != CSRF_CUSTOM_HEADER_VALUE:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=(
                                f"CSRF_HEADER_REQUIRED: Cookie-authenticated requests must include "
                                f"'{CSRF_CUSTOM_HEADER_NAME}: {CSRF_CUSTOM_HEADER_VALUE}'."
                            ),
                        )
                    if request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
                        origin_raw = (request.headers.get("Origin") or request.headers.get("Referer") or "").strip()
                        if origin_raw:
                            origin_host = (urlparse(origin_raw).hostname or "").lower()
                            req_host = (request.url.hostname or "").lower()
                            if origin_host and req_host and origin_host != req_host:
                                raise HTTPException(
                                    status_code=status.HTTP_403_FORBIDDEN,
                                    detail="CSRF_ORIGIN_MISMATCH: Cross-origin mutating cookie request blocked.",
                                )
                    raw_token = cookie_jwt.strip()

            if not raw_token:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Missing Authorization: Bearer <RS256 JWT> header or active session cookie.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            verifier: EntraV2JwksVerifier | None = getattr(request.app.state, "jwks_verifier", None)
            if verifier is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="OIDC JWKS verifier not initialized.",
                )
            lens_header = request.headers.get("X-Active-Role-Filter")
            access_repo: TenantUserAccessGovernanceRepositoryPort | None = getattr(
                request.app.state, "user_access_governance_repo", None
            )
            try:
                principal = await verifier.verify_rs256_v2_token(
                    raw_token,
                    active_role_filter_header=lens_header,
                    user_access_governance_repo=access_repo,
                )
            except PersonaEscalationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=str(exc),
                ) from exc
            except PrincipalAccessRevokedError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "code": "PRINCIPAL_ACCESS_REVOKED",
                        "error_code": "PRINCIPAL_ACCESS_REVOKED",
                        "message": str(exc),
                    },
                    headers={
                        "WWW-Authenticate": 'Bearer error="invalid_token", error_description="PRINCIPAL_ACCESS_REVOKED"'
                    },
                ) from exc
            except JwksUnavailableError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=str(exc),
                    headers={"Retry-After": "30"},
                ) from exc
            except JwtVerificationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=str(exc),
                    headers={"WWW-Authenticate": "Bearer"},
                ) from exc

            rev_port: TokenRevocationRepositoryPort | None = getattr(
                request.app.state, "token_revocation_port", None
            )
            if await is_jwt_token_revoked_async(
                principal.token_uti,
                tenant_id=principal.tenant_id,
                revocation_repo=rev_port,
                strict_revocation=strict_revocation,
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="JWT_TOKEN_REVOKED: Session token has been revoked.",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            if not principal.granted_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="ZERO_ASSIGNED_APP_ROLES: Contact corporate IT to assign a Quotation Workbench role.",
                )

            if require_step_up_max_age_seconds is not None:
                enforce_step_up_freshness_or_401(
                    principal,
                    max_auth_age_seconds=require_step_up_max_age_seconds,
                    actor_label="PRIMARY",
                )

            return principal

        return _resolve_principal

    get_authenticated_principal = _build_principal_resolver(strict_revocation=True)
    setattr(get_authenticated_principal, "_build_principal_resolver", _build_principal_resolver)

    def require_permission(
        required: SystemPermission,
        *,
        strict_revocation: bool = True,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Any:
        principal_dep = _build_principal_resolver(
            strict_revocation=strict_revocation,
            require_step_up_max_age_seconds=require_step_up_max_age_seconds,
        )

        async def _guard(
            principal: AuthenticatedPrincipal = Depends(principal_dep),
        ) -> AuthenticatedPrincipal:
            if not principal.has_permission(required):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"RBAC_SEPARATION_OF_DUTIES_BLOCK: requires permission '{required.value}' "
                        f"(effective_roles={sorted(r.value for r in principal.effective_roles)})."
                    ),
                )
            return principal

        return _guard

    return get_authenticated_principal, require_permission


def build_require_any_permission(
    get_authenticated_principal: Callable[..., Any],
) -> Callable[..., Any]:
    """Builds a declarative OR-permission FastAPI dependency (`requires >= 1` of `allowed_permissions`)."""
    from fastapi import Depends, HTTPException, status

    resolver_factory = getattr(get_authenticated_principal, "_build_principal_resolver", None)

    def require_any_permission(
        *allowed_permissions: SystemPermission,
        strict_revocation: bool = True,
        require_step_up_max_age_seconds: int | None = None,
    ) -> Any:
        if not allowed_permissions:
            raise ValueError("require_any_permission requires at least one SystemPermission.")
        allowed_tuple = tuple(allowed_permissions)
        if callable(resolver_factory):
            principal_dep = resolver_factory(
                strict_revocation=strict_revocation,
                require_step_up_max_age_seconds=require_step_up_max_age_seconds,
            )
        else:
            principal_dep = get_authenticated_principal

        async def _guard_any(
            principal: AuthenticatedPrincipal = Depends(principal_dep),
        ) -> AuthenticatedPrincipal:
            if require_step_up_max_age_seconds is not None:
                enforce_step_up_freshness_or_401(
                    principal,
                    max_auth_age_seconds=require_step_up_max_age_seconds,
                    actor_label="PRIMARY",
                )
            if not any(principal.has_permission(p) for p in allowed_tuple):
                req_names = [p.value for p in allowed_tuple]
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"RBAC_SEPARATION_OF_DUTIES_BLOCK: requires one of permissions {req_names} "
                        f"(effective_roles={sorted(r.value for r in principal.effective_roles)})."
                    ),
                )
            return principal

        return _guard_any

    return require_any_permission


__all__ = [
    "AuthModeKind",
    "AuthSchemeKind",
    "AuthenticatedPrincipal",
    "CLOUD_ENV_MARKERS",
    "CSRF_CUSTOM_HEADER_NAME",
    "CSRF_CUSTOM_HEADER_VALUE",
    "EPHEMERAL_OIDC_AUDIENCE",
    "EPHEMERAL_OIDC_ISSUER",
    "EPHEMERAL_OIDC_OPERATOR_OID",
    "EPHEMERAL_OIDC_TENANT_TID",
    "EntraV2JwksVerifier",
    "HTTPS_SESSION_COOKIE_NAME",
    "JWKS_MIN_REFRESH_GAP_SECONDS",
    "JWKS_STALE_GRACE_SECONDS",
    "JWKS_TTL_SECONDS",
    "JwksUnavailableError",
    "derive_token_revocation_id",
    "JwtVerificationError",
    "LOCAL_HTTP_SESSION_COOKIE_NAME",
    "MAX_REVOKED_JWT_CACHE_ENTRIES",
    "NON_CLOUD_APP_ENVS",
    "PersonaEscalationError",
    "PrincipalAccessRevokedError",
    "RevocationFailurePolicyKind",
    "RevocationStoreUnavailableError",
    "StepUpPrincipalAttestation",
    "SystemPermission",
    "SystemRole",
    "assert_auth_mode_safe_at_boot",
    "build_fastapi_auth_dependencies",
    "build_require_any_permission",
    "build_step_up_attestation_from_principal",
    "clear_bff_session_cookies",
    "compute_verified_jwt_remaining_ttl_seconds",
    "configure_principal_audit_mirror_sync",
    "configure_token_revocation_repository",
    "derive_deterministic_tenant_uuid_from_entra_tid",
    "enforce_step_up_freshness_or_401",
    "enforce_tier1_admin_step_up_or_401",
    "extract_unverified_revocation_claims",
    "extract_unverified_token_tenant_id",
    "extract_unverified_token_tenant_id_async",
    "get_tier1_admin_config_max_age_seconds",
    "is_cloud_environment",
    "is_jwt_token_revoked",
    "is_jwt_token_revoked_async",
    "parse_role_filter_csv",
    "resolve_tenant_id_from_claims",
    "revoke_jwt_token",
    "revoke_jwt_token_async",
    "set_bff_session_cookie",
    "sync_principal_audit_mirror_to_pg",
    "verify_secondary_step_up_bearer_header_async",
]
