"""Local sign-in for development: signs workbench access tokens for a fixed set of test personas.

Used only when the gateway runs with `AUTH_MODE=EPHEMERAL_OIDC_RS256` outside the cloud. The
verifier in `auth_entra_oidc.py` already accepts tokens from this issuer (`EPHEMERAL_OIDC_ISSUER`,
audience `EPHEMERAL_OIDC_AUDIENCE`); this module supplies the missing half: a signing key whose
public half the verifier trusts, and a route the web app calls to get a token for a persona.

The RSA key is generated in memory when the process starts, so:
- tokens and session cookies stop working when the server restarts (sign in again);
- with several server processes each has its own key, so run one process locally.

`assert_auth_mode_safe_at_boot` already stops the process if this auth mode is configured in a
cloud environment; the builder and the route check again and do nothing there.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import secrets
import time
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from src.adapters.driving.web_api.auth_entra_oidc import (
    CSRF_CUSTOM_HEADER_NAME,
    CSRF_CUSTOM_HEADER_VALUE,
    EPHEMERAL_OIDC_AUDIENCE,
    EPHEMERAL_OIDC_ISSUER,
    EPHEMERAL_OIDC_OPERATOR_OID,
    EPHEMERAL_OIDC_TENANT_TID,
    is_cloud_environment,
)
from src.core.shared_kernel.identity_and_governance import AuthSchemeKind, SystemRole

LOCAL_DEV_TOKEN_ROUTE = "/api/v1/auth/local-dev/token"
LOCAL_DEV_TOKEN_TTL_SECONDS = 3600
LOCAL_DEV_EMAIL_DOMAIN = "local-dev.invalid"


@dataclass(frozen=True, slots=True)
class LocalDevPersona:
    persona_key: str
    display_name: str
    entra_oid: UUID
    roles: tuple[SystemRole, ...]
    organizational_title: str

    @property
    def username(self) -> str:
        return f"{self.persona_key}@{LOCAL_DEV_EMAIL_DOMAIN}"

    def as_public_dict(self) -> dict[str, Any]:
        """The shape `/api/v1/auth/config` lists under `stage1_personas`."""
        return {
            "persona_key": self.persona_key,
            "display_name": self.display_name,
            "entra_oid": str(self.entra_oid),
            "roles": [r.value for r in self.roles],
            "organizational_title": self.organizational_title,
        }


_HUMAN_ROLES: tuple[SystemRole, ...] = (
    SystemRole.QUOTATION_ENGINEER,
    SystemRole.CATALOG_STEWARD,
    SystemRole.SAFETY_APPROVER,
    SystemRole.FINOPS_ADMIN,
    SystemRole.PLATFORM_DIAGNOSTICS_DEV,
)

# Separate people per role so flows that need two different people (propose, then approve) can be
# tried: sign in as one, then as the other.
DEFAULT_LOCAL_DEV_PERSONAS: tuple[LocalDevPersona, ...] = (
    LocalDevPersona(
        "local-operator",
        "Local Operator (all roles)",
        EPHEMERAL_OIDC_OPERATOR_OID,
        _HUMAN_ROLES,
        "Local development, every role",
    ),
    LocalDevPersona(
        "engineer",
        "Local Quotation Engineer",
        UUID("00000000-0000-4000-8000-000000000101"),
        (SystemRole.QUOTATION_ENGINEER,),
        "Quotation engineer",
    ),
    LocalDevPersona(
        "steward",
        "Local Catalog Steward",
        UUID("00000000-0000-4000-8000-000000000102"),
        (SystemRole.CATALOG_STEWARD,),
        "Catalog steward",
    ),
    LocalDevPersona(
        "safety-approver",
        "Local Safety Approver",
        UUID("00000000-0000-4000-8000-000000000103"),
        (SystemRole.SAFETY_APPROVER,),
        "Safety approver",
    ),
    LocalDevPersona(
        "finops-admin",
        "Local FinOps Admin",
        UUID("00000000-0000-4000-8000-000000000104"),
        (SystemRole.FINOPS_ADMIN,),
        "FinOps administrator",
    ),
)


class LocalDevTokenIssuer:
    """Holds one in-memory RSA key and signs RS256 access tokens for the local personas."""

    def __init__(self, personas: Sequence[LocalDevPersona] = DEFAULT_LOCAL_DEV_PERSONAS) -> None:
        from cryptography.hazmat.primitives.asymmetric import rsa
        import jwt.algorithms

        keys = {p.persona_key for p in personas}
        if len(keys) != len(personas):
            raise ValueError("LOCAL_DEV_PERSONA_KEYS_NOT_UNIQUE")
        self._personas = {p.persona_key: p for p in personas}
        self._private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._kid = "local-dev-" + secrets.token_hex(8)
        public_jwk: dict[str, Any] = jwt.algorithms.RSAAlgorithm.to_jwk(
            self._private_key.public_key(), as_dict=True
        )
        public_jwk.update({"kid": self._kid, "use": "sig", "alg": "RS256"})
        self._jwks_payload: dict[str, Any] = {"keys": [public_jwk]}

    @property
    def jwks_payload(self) -> dict[str, Any]:
        """Public key set read by `EntraV2JwksVerifier` in local mode."""
        return self._jwks_payload

    @property
    def personas(self) -> tuple[LocalDevPersona, ...]:
        return tuple(self._personas.values())

    def public_persona_directory(self) -> tuple[dict[str, Any], ...]:
        return tuple(p.as_public_dict() for p in self._personas.values())

    def mint_access_token(self, persona_key: str, *, now_epoch: int | None = None) -> str:
        import jwt

        persona = self._personas.get(persona_key)
        if persona is None:
            raise KeyError(persona_key)
        now = int(time.time()) if now_epoch is None else int(now_epoch)
        claims: dict[str, Any] = {
            "iss": EPHEMERAL_OIDC_ISSUER,
            "aud": EPHEMERAL_OIDC_AUDIENCE,
            "ver": "2.0",
            "tid": str(EPHEMERAL_OIDC_TENANT_TID),
            "oid": str(persona.entra_oid),
            "sub": str(persona.entra_oid),
            "name": persona.display_name,
            "preferred_username": persona.username,
            "scp": "Workbench.Access",
            "roles": [r.value for r in persona.roles],
            "iat": now,
            "nbf": now,
            "auth_time": now,
            "exp": now + LOCAL_DEV_TOKEN_TTL_SECONDS,
            "uti": secrets.token_urlsafe(16),
        }
        return jwt.encode(claims, self._private_key, algorithm="RS256", headers={"kid": self._kid})


def build_local_dev_token_issuer(
    *,
    auth_mode: AuthSchemeKind,
    app_env: str,
) -> LocalDevTokenIssuer | None:
    """A new issuer when local sign-in is configured outside the cloud, else None."""
    if auth_mode != AuthSchemeKind.EPHEMERAL_OIDC_RS256 or is_cloud_environment(app_env):
        return None
    return LocalDevTokenIssuer()


def register_local_dev_token_route(app: FastAPI) -> None:
    """`POST /api/v1/auth/local-dev/token` with `{"persona_key": ...}` returns an access token.

    The web app then hands the token to `POST /api/v1/auth/session`, which verifies it like any
    other token and sets the session cookie. Answers 404 unless local sign-in is active.
    """

    @app.post(LOCAL_DEV_TOKEN_ROUTE, tags=["identity-rbac"], include_in_schema=False)
    async def mint_local_dev_access_token(request: Request) -> JSONResponse:
        issuer = getattr(request.app.state, "ephemeral_oidc_issuer", None)
        verifier = getattr(request.app.state, "jwks_verifier", None)
        app_env = str(getattr(request.app.state, "app_env", "") or "")
        local_mode = (
            isinstance(issuer, LocalDevTokenIssuer)
            and getattr(verifier, "auth_mode", None) == AuthSchemeKind.EPHEMERAL_OIDC_RS256
            and not is_cloud_environment(app_env or None)
        )
        if not local_mode:
            raise HTTPException(status_code=404, detail="Not Found")
        if (request.headers.get(CSRF_CUSTOM_HEADER_NAME) or "").strip() != CSRF_CUSTOM_HEADER_VALUE:
            raise HTTPException(
                status_code=403,
                detail=f"CSRF_HEADER_REQUIRED: Expected '{CSRF_CUSTOM_HEADER_NAME}: {CSRF_CUSTOM_HEADER_VALUE}'.",
            )
        try:
            body = await request.json()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc
        persona_key = str((body or {}).get("persona_key") or "").strip() if isinstance(body, dict) else ""
        try:
            token = issuer.mint_access_token(persona_key)
        except KeyError as exc:
            raise HTTPException(
                status_code=404, detail=f"LOCAL_DEV_PERSONA_UNKNOWN: '{persona_key}'"
            ) from exc
        resp = JSONResponse(
            status_code=200,
            content={
                "access_token": token,
                "token_type": "Bearer",
                "expires_in": LOCAL_DEV_TOKEN_TTL_SECONDS,
            },
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
