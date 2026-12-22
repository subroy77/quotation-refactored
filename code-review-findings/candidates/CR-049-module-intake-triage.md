# CR-049 — Module: Intake (reference context: intake_triage)

- **Kind:** module (bounded context)
- **Proposed name:** Intake
- **Goal:** The Gate-0 boundary that admits a buyer submission and makes its content safe and usable: admit, hash/dedupe, classify, redact, extract.
- **Non-goals:** Understanding requirements; configuring; pricing.
- **Observed input and output:** In: an inbound submission (mail PDF + attachments, portal export). Out: an admitted, classified, redacted, text-extracted intake dossier.
- **Evidence:** `src/core/contexts/intake_triage/` (`aggregates.py`, `airlock_classifier.py`, `chiral_redaction.py`) + the intake use cases (`admit_buyer_packet`, `intake_dossier_coordinator`).
- **Code quality verdict:** adapt — the context is close to the right size (≈4 capabilities: CR-001..004) and maps cleanly to Techtrol's `rfq` + `document` modules; the "airlock/chiral" naming should be dropped per LEXICON. A good example of a well-bounded context in this attempt.
- **Nearest entry in CAPABILITY_MAP.md:** subdomain Intake (rfq, document).
- **New terms:** Gate-0; intake dossier. Not in LEXICON.
