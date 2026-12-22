# CR-006 — Extract requirements

- **Kind:** capability
- **Proposed name:** Extract requirements
- **Goal:** Turn a multi-line buyer technical RFQ into structured requirements (line items with attributes, process conditions, tags) selected against a product family.
- **Non-goals:** Missing-data detection (CR-008), clause/compliance extraction (CR-011/012), configuration (CR-017). The reference also bundles a "coupled physics solver" and a "cone synthesizer" here — those are engineering-check and configuration concerns, not extraction.
- **Observed input and output:** In: `DemandRfqLineInput` lines + applicable families. Out: a requirement-intake turn result bound to a `FamilyOntologySchema`. Line→family and line→material resolution.
- **Evidence:** `src/core/use_cases/quotation/demand_rfq_intake.py` — `DemandRfqIntakeUseCase.execute_rfq_intake_turn`, `_select_family_for_line`, `_resolve_line_material`, `submit_rfq_intake`.
- **Code quality verdict:** adapt — line/family/material resolution is reusable; the `SideACoupledPhysicsSolver` / `HermeticCegarSynthesizer` bundled into "intake" break the one-verb rule and must be split to CR-017/CR-023.
- **Nearest entry in CAPABILITY_MAP.md:** requirements/01 (Extract requirements) — proposed baseline.
- **New terms:** attention frame / prompt-cache frame; coupled physics solver. Not in LEXICON.
