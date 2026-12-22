# CR-074 — Hand off to ERP

- **Provenance (old code):**
  - Callers (path → function): standalone client `clients/platform_sync/platform_sync.py` (a zero-dependency Windows sync daemon CLI) that syncs between the platform and the on-prem ERP.
  - Real Techtrol data: syncs won-RFQ / master data with Techtrol's ERP; no shipped example run.
  - Tests / fixtures: none.
  - Source each rule cites: ERP integration contract (Techtrol's ERP); no external standard.
- **Kind:** capability
- **Proposed name:** Hand off to ERP
- **Goal:** Publish a won RFQ (and sync reference/master data) to Techtrol's on-prem ERP via a standalone sync daemon that runs on the client's network.
- **Non-goals:** Reconciling the PO (CR-036); pricing/terms.
- **Observed input and output:** In: a won quote snapshot + ERP endpoint. Out: an ERP hand-off result/record. Standalone daemon, zero third-party deps.
- **Evidence:** `clients/platform_sync/platform_sync.py` (standalone Windows sync daemon CLI).
- **Code quality verdict:** adapt — a zero-dependency on-prem sync daemon fits the India/on-prem, single-tenant deployment; treat it as an integration adapter behind a port, driven by an issued/won quote snapshot. Confirm the ERP contract with the product owner.
- **Nearest entry in CAPABILITY_MAP.md:** integration/01 (Hand off to ERP).
- **New terms:** sync daemon; on-prem bridge. LEXICON has ERP hand-off.
