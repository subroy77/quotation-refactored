# CR-053 — Authenticate a user

- **Provenance (old code):**
  - Callers (path → function): `src/adapters/driving/web_api/auth_entra_oidc.py` → `verify_secondary_step_up_bearer_header_async` (RS256 JWKS verifier + JWT revocation denylist), wired across the web_api routers.
  - Real Techtrol data: bound to Microsoft Entra ID v2.0 (the deployment's IdP); no shipped example.
  - Tests / fixtures: none.
  - Source each rule cites: Microsoft Entra ID / OIDC + RS256 JWKS (industry auth standards), not a quoting standard.
- **Kind:** capability
- **Proposed name:** Authenticate a user
- **Goal:** Verify an inbound bearer token (signature via JWKS, claims, revocation denylist, step-up) and resolve the principal.
- **Non-goals:** Deciding authority (CR-043 / access/02); the information barrier.
- **Observed input and output:** In: a bearer header + JWKS. Out: a verified principal or a rejection. RS256, revocation denylist.
- **Evidence:** `src/adapters/driving/web_api/auth_entra_oidc.py` (1,407 lines).
- **Code quality verdict:** adapt — the JWKS/RS256 verification and revocation handling are sound but Entra-specific; keep as an adapter behind an authentication port so the IdP is a config switch (matches "infra is a config switch").
- **Nearest entry in CAPABILITY_MAP.md:** access/01 (Authenticate a user).
- **New terms:** JWKS; step-up bearer; revocation denylist. LEXICON has Principal.
