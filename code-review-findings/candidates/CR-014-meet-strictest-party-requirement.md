# CR-014 — Meet the strictest party requirement

- **Kind:** capability
- **Proposed name:** Meet the strictest party requirement
- **Goal:** Across a multi-party chain (buyer / end user / consultant / EPC), compute the strictest applicable safety requirement and validate certificate validity against an injected clock.
- **Non-goals:** Registering parties/projects; the full engineering checks (CR-023..026).
- **Observed input and output:** In: per-party required values + certificate dates + a clock. Out: the meet (strictest) requirement set + certificate-expiry verdicts. Monotone safety-meet algebra.
- **Evidence:** `src/core/contexts/requirements_compliance/epc_party_meet.py` ("Four-Party EPC Strictest-Safety Meet & Dual-Date Cert Validity", Q-DS-07).
- **Code quality verdict:** adapt — the monotone meet algebra and injected-clock expiry are a clean, testable core; the four-party shape may be Techtrol-specific and should be confirmed with the product owner.
- **Nearest entry in CAPABILITY_MAP.md:** reference/03 (Resolve the strictest requirement) — proposed baseline; also touches party.
- **New terms:** safety meet (lattice meet / greatest-lower-bound of requirements); EPC chain. Not in LEXICON.
