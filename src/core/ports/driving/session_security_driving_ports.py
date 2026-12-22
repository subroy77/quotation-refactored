"""Ring 3A Driving Port for Session Token Revocation (`POST /api/v1/auth/logout` & JWKS Gate).

Pure Python 3.12 Typing Protocol (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.shared_kernel.identity_and_governance import AuthenticatedPrincipal


@runtime_checkable
class TokenRevocationUseCasePort(Protocol):
    """Inbound Driving Port for JWT `uti` session revocation and verification."""

    async def revoke_principal_token(
        self,
        principal: AuthenticatedPrincipal,
        *,
        expires_at_epoch_seconds: int,
        reason_code: str = "USER_SIGN_OUT",
    ) -> None: ...

    async def is_token_revoked(
        self,
        *,
        tenant_id: UUID,
        token_uti: str,
    ) -> bool: ...

    async def purge_expired_revocations(
        self,
        *,
        now_epoch_seconds: int,
    ) -> int: ...


__all__ = [
    "TokenRevocationUseCasePort",
]
