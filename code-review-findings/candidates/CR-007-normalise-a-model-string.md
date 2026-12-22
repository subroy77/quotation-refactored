# CR-007 — Normalise a model string

- **Kind:** capability
- **Proposed name:** Normalise a model string
- **Goal:** Normalise a raw buyer-supplied model code to a canonical, family-matched token (NFKC, uppercase, delimiter strip, homoglyph and legacy-prefix handling) with a confidence score.
- **Non-goals:** Validating the code against the family grammar (CR-018); configuring a line (CR-017).
- **Observed input and output:** In: `raw_model_code: str`. Out: `ModelStringNormalizationResult(compact_normalized_code, matched_family_id, match_source, is_legacy_prefix, homoglyph_variant_used, evaluated_variants, confidence_bps)`. `confidence_bps` range-checked 0–10000, no floats.
- **Evidence:** `src/core/systems/model_string_normalizer.py` — `ModelStringNormalizationResult`, `strip_model_delimiters` (NFKC + delimiter strip), cartridge-driven prefix matching.
- **Code quality verdict:** reuse — clean, immutable, typed result with an invariant-checked confidence; exactly the shape of a well-formed capability. Add tests and expose as one tool.
- **Nearest entry in CAPABILITY_MAP.md:** requirements/02 (Normalise values) — proposed baseline.
- **New terms:** homoglyph variant; confidence in basis points (bps). Not in LEXICON.
