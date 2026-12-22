# CR-043 — Decide authority

- **Kind:** capability
- **Proposed name:** Decide authority
- **Goal:** Decide whether a principal may perform an action, enforcing separation of duties (e.g. the drafter cannot sign off their own discount).
- **Non-goals:** Authenticating the user; the information barrier between competing RFQs (a sibling verb).
- **Observed input and output:** In: principal + requested action + context. Out: an allow/deny authority decision with the governing rule. Pure access-governance kernel.
- **Evidence:** `src/core/contexts/platform_operations/user_access_governance.py` ("Access Governance & Separation-of-Duties Kernel", FR-01); adapter `src/adapters/driven/security/`; `src/adapters/driving/web_api/ops_user_access_router.py`.
- **Code quality verdict:** adapt — the separation-of-duties kernel is a clean, reusable policy core matching the governance-first intent; keep the kernel pure and move identity/OIDC (`auth_entra_oidc.py`) behind a port.
- **Nearest entry in CAPABILITY_MAP.md:** access/02 (Decide authority) + access/03 (Manage a grant) — proposed baselines.
- **New terms:** separation of duties. LEXICON has Grant, Authority decision, Principal.
