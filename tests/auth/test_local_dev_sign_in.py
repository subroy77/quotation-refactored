"""Local sign-in: tokens from `LocalDevTokenIssuer` pass the real verifier and the real routes.

Needs the project's dependencies:

    python -m unittest discover -s tests/auth -v
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from src.adapters.driving.web_api.auth_entra_oidc import (  # noqa: E402
    EntraV2JwksVerifier,
    JwtVerificationError,
)
from src.adapters.driving.web_api.local_dev_token_issuer import (  # noqa: E402
    LOCAL_DEV_TOKEN_ROUTE,
    LocalDevTokenIssuer,
    build_local_dev_token_issuer,
)
from src.core.shared_kernel.identity_and_governance import AuthSchemeKind, SystemRole  # noqa: E402

CSRF = {"X-Requested-With": "QuotationWorkbench"}


class IssuerAndVerifier(unittest.TestCase):
    def setUp(self) -> None:
        self.issuer = LocalDevTokenIssuer()
        self.verifier = EntraV2JwksVerifier(
            auth_mode=AuthSchemeKind.EPHEMERAL_OIDC_RS256,
            entra_tenant_id="",
            entra_client_id="",
            ephemeral_oidc_issuer=self.issuer,
        )

    def verify(self, token: str):
        return asyncio.run(self.verifier.verify_rs256_v2_token(token, enforce_daemon_active=False))

    def test_each_persona_verifies_with_its_own_roles_and_id(self) -> None:
        for persona in self.issuer.personas:
            with self.subTest(persona=persona.persona_key):
                principal = self.verify(self.issuer.mint_access_token(persona.persona_key))
                self.assertEqual(principal.entra_oid, persona.entra_oid)
                self.assertEqual(principal.granted_roles, frozenset(persona.roles))
                self.assertFalse(principal.is_app_only_daemon)
                self.assertLessEqual(principal.auth_age_seconds, 5)

    def test_token_from_another_key_is_refused(self) -> None:
        other = LocalDevTokenIssuer().mint_access_token("engineer")
        with self.assertRaises(JwtVerificationError):
            self.verify(other)

    def test_expired_token_is_refused(self) -> None:
        old = self.issuer.mint_access_token("engineer", now_epoch=1_000_000_000)
        with self.assertRaises(JwtVerificationError):
            self.verify(old)

    def test_unknown_persona_is_refused(self) -> None:
        with self.assertRaises(KeyError):
            self.issuer.mint_access_token("nobody")


class WhenTheIssuerIsCreated(unittest.TestCase):
    def test_only_in_local_mode_outside_the_cloud(self) -> None:
        local = build_local_dev_token_issuer(auth_mode=AuthSchemeKind.EPHEMERAL_OIDC_RS256, app_env="local")
        self.assertIsInstance(local, LocalDevTokenIssuer)
        self.assertIsNone(build_local_dev_token_issuer(auth_mode=AuthSchemeKind.ENTRA_OIDC_V2, app_env="local"))
        self.assertIsNone(
            build_local_dev_token_issuer(auth_mode=AuthSchemeKind.EPHEMERAL_OIDC_RS256, app_env="production")
        )


class ThroughTheRoutes(unittest.TestCase):
    """Starts the real app (no database, no blob storage) and signs in over HTTP."""

    def make_client(self, auth_mode: str):
        from fastapi.testclient import TestClient

        from src.adapters.driving.web_api.app import create_app

        env = {"APP_ENV": "local", "AUTH_MODE": auth_mode, "DATABASE_POOL_DSN": ""}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        client = TestClient(create_app(), base_url="http://127.0.0.1")
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def test_sign_in_as_a_persona_and_read_the_profile(self) -> None:
        client = self.make_client("EPHEMERAL_OIDC_RS256")
        cfg = client.get("/api/v1/auth/config").json()
        self.assertEqual(cfg["auth_mode"], "EPHEMERAL_OIDC_RS256")
        keys = [p["persona_key"] for p in cfg["stage1_personas"]]
        self.assertIn("steward", keys)

        minted = client.post(LOCAL_DEV_TOKEN_ROUTE, json={"persona_key": "steward"}, headers=CSRF)
        self.assertEqual(minted.status_code, 200, minted.text)
        token = minted.json()["access_token"]

        session = client.post(
            "/api/v1/auth/session", headers={**CSRF, "Authorization": f"Bearer {token}"}
        )
        self.assertEqual(session.status_code, 200, session.text)

        me = client.get("/api/v1/auth/me", headers=CSRF)  # session cookie only
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["granted_roles"], [SystemRole.CATALOG_STEWARD.value])
        self.assertEqual(me.json()["display_name"], "Local Catalog Steward")

    def test_route_needs_the_csrf_header_and_a_known_persona(self) -> None:
        client = self.make_client("EPHEMERAL_OIDC_RS256")
        self.assertEqual(client.post(LOCAL_DEV_TOKEN_ROUTE, json={"persona_key": "steward"}).status_code, 403)
        unknown = client.post(LOCAL_DEV_TOKEN_ROUTE, json={"persona_key": "nobody"}, headers=CSRF)
        self.assertEqual(unknown.status_code, 404)

    def test_route_is_absent_in_entra_mode(self) -> None:
        client = self.make_client("ENTRA_OIDC_V2")
        resp = client.post(LOCAL_DEV_TOKEN_ROUTE, json={"persona_key": "steward"}, headers=CSRF)
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(client.get("/api/v1/auth/config").json()["stage1_personas"], [])


if __name__ == "__main__":
    unittest.main()
