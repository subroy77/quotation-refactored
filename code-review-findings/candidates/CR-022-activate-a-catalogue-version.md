# CR-022 — Activate a catalogue version

- **Kind:** capability
- **Proposed name:** Activate a catalogue version
- **Goal:** Seal a built catalogue state into an immutable, versioned epoch and make it the active one, with bitemporal switchover and a warm rollback path.
- **Non-goals:** Assembling the bundle artifact (CR-047); proposing edits (CR-021).
- **Observed input and output:** In: a verified candidate build + preference packs. Out: a sealed active epoch header, with rollback to a prior epoch. WORM-notarised.
- **Evidence:** `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py` (2,238 lines) — `get_active_epoch_header`, `verify_candidate_build`, `get_release_overview`; `contexts/catalog_stewardship/epoch_release/bitemporal_epoch_switchgear.py`, `warm_epoch_rollback.py`, `release_rollout_gate.py`.
- **Code quality verdict:** adapt — the bitemporal epoch + warm rollback + rollout gate are a strong versioning model matching "every entity versioned"; the use case is oversized and jargon-heavy ("switchgear", "crucible") and should be trimmed to the activate verb.
- **Nearest entry in CAPABILITY_MAP.md:** catalogue/03 (Activate a catalogue version) — proposed baseline; also config/02 (Activate a configuration version).
- **New terms:** epoch (an immutable versioned catalogue state); bitemporal switchgear; warm rollback. LEXICON has Catalogue version, Configuration version.
