# CR-020 — Evaluate a formula

- **Kind:** capability
- **Proposed name:** Evaluate a formula
- **Goal:** Evaluate a verified `Decimal` formula expression with SI dimensional checking, so engineering/commercial arithmetic is exact and unit-safe.
- **Non-goals:** Parsing untrusted spreadsheet formulas (CR-005); selecting values (CR-019).
- **Observed input and output:** In: a formula AST + typed `Decimal` inputs with units. Out: an exact `Decimal` result or a `FormulaDimensionalMismatchError`. Zero binary floats.
- **Evidence:** `src/core/systems/formula_expression_engine.py` (655 lines) — `FormulaOperatorKind`, `ComparisonOperatorKind`, `FormulaVerificationError`, `FormulaDimensionalMismatchError`.
- **Code quality verdict:** reuse — a disciplined exact-Decimal + dimensional-analysis engine; exactly the deterministic-arithmetic foundation the project wants. Keep as shared kernel with golden tests.
- **Nearest entry in CAPABILITY_MAP.md:** none exact; underpins pricing/01 and checks/*. Candidate shared-kernel capability.
- **New terms:** SI dimensional prover; dimensional mismatch. Not in LEXICON.

## RFI (11 Dec) — callers, real data, fixtures
1. **Callers (path + function):** `src/core/systems/catalog_ontology_engine.py` (L192-197) calls `evaluate_formula_decimal(self.formula_spec, vars_map)` when resolving an ontology concept that carries a formula. `src/core/use_cases/catalog_stewardship/tenant_governance_and_finops_use_case.py` → `register_or_escalate_formula_expression` (L1288) builds a `FormulaExpressionSpec` (a steward registers a formula through a governance gate; web route `tenant_governance_router.py` L612, `RegisterFormulaExpressionRequest`). Also `cad_fabrication_formulas.py` (canonical fabrication formulas) and `shared_kernel/supply_track_c1_intake_and_safety_contracts.py` L1701 `evaluate_commercial_formula_ast_policy`.
2. **Real Techtrol formula — yes.** The process_instrumentation pack declares `declarative_formulas[0]` = **`process_instrumentation.billable_length_steps`** ("Billable Span Increment Formula"): input `span_mm` (SI length exponent set), output `billable_steps`, with SI dimensional exponents and min/max bounds (`cartridges/normative_packs/process_instrumentation/pack_manifest.json`).
3. **Fixtures/tests — none.** No `test_*.py` and no pytest config. The formula ships in the pack fully specified (SI exponents + bounds), so it is defined and dimensionally typed, but nothing executes it as a golden fixture.

## RFI (11 Dec) — source of the formula
- **Techtrol commercial rule, not a standard — yes.** `process_instrumentation.billable_length_steps` is `DIV(span_mm, CONST "100")` with `quantize_step "1"`, output `billable_steps` — i.e. chargeable length increments = measured span (mm) ÷ 100, quantized to whole steps. It carries **no** source/standard/clause citation; a scan of the formula block finds zero standard references. It is a **Techtrol pricing/billing rule**, not an engineering standard.
- **Note:** its one input `span_mm` is SI-typed (length exponent `[0,1,0,0,0]`), so the engine dimension-checks the input, but the rule itself is commercial.
