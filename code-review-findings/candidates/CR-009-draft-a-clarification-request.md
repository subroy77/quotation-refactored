# CR-009 — Draft a clarification request

- **Kind:** capability
- **Proposed name:** Draft a clarification request
- **Goal:** Consolidate detected missing data into one buyer-facing clarification (RFI) pack, grouped and de-duplicated, ready to send.
- **Non-goals:** Detecting the gaps (CR-008); recording replies (CR-010); sending.
- **Observed input and output:** In: missing-data facts + case context. Out: a consolidated RFI pack (question set) with the gaps it unblocks. Pure Layer-3 domain logic, no port/sibling imports.
- **Evidence:** `src/core/contexts/proposal_closure/rfi_pack_synthesizer.py` ("Consolidated Buyer RFI Pack Synthesizer & Trickle-Reply Unblocker", Q-DS-37).
- **Code quality verdict:** adapt — consolidation/grouping logic is reusable and cleanly isolated; note it lives under `proposal_closure` (the quote writer) when it belongs to a Clarification context.
- **Nearest entry in CAPABILITY_MAP.md:** clarification/01 (Draft a clarification request) — proposed baseline.
- **New terms:** RFI pack; trickle-reply. LEXICON has Clarification request (RFI).
