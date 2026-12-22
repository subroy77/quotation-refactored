# CR-005 — Parse a spreadsheet formula

- **Kind:** capability
- **Proposed name:** Parse a spreadsheet formula
- **Goal:** Parse spreadsheet formulas into an AST and check them for taint (external references, unsafe functions) before any value is trusted from an uploaded workbook.
- **Non-goals:** Evaluating business formulas for pricing/engineering (that is CR-020, a separate pure-Decimal engine).
- **Observed input and output:** In: a cell formula string. Out: a parsed AST + a taint verdict. Pure Python, no evaluation of untrusted code.
- **Evidence:** `src/core/systems/excel_formula_ast.py` (919 lines) — `parse_excel_formula_ast`; used by `admit_buyer_packet_use_case.verify_spreadsheet_formulas_and_chiral_columns`.
- **Code quality verdict:** reuse — a self-contained, well-scoped safety primitive for untrusted workbook intake; keep as a shared-kernel parser with its own tests.
- **Nearest entry in CAPABILITY_MAP.md:** none exact; closest is document/02 (Extract text) intake hardening. Candidate for a new intake capability.
- **New terms:** formula taint check; formula AST. Not in LEXICON.
