# CR-056 — Calibrate a confidence score

- **Provenance (old code):**
  - Callers (path → function): `src/core/use_cases/quotation/demand_governance_use_case.py` → `fit_isotonic_calibration_map_async`, `list_calibration_maps_ro_async`; `quotation_workbench.py` → `run_isotonic_calibration_audit`; adapter `src/adapters/driven/calibration/isotonic_confidence_calibrator.py`; contracts `src/core/shared_kernel/demand_pava_calibration_contracts.py` (`compute_calibration_map_jcs_sha256`, `verify_offline_replay_calibration_map_pin`).
  - Real Techtrol data: fits against scored outcomes from `cartridges/techtrol/ground_truth_offers_ast.json`; no shipped example run.
  - Tests / fixtures: none (ground-truth offers exist as data, but no test harness executes the fit).
  - Source each rule cites: PAVA / isotonic regression (statistics), not a quoting standard.
- **Kind:** capability
- **Proposed name:** Calibrate a confidence score
- **Goal:** Fit a monotone (isotonic/PAVA) map from raw model confidence to calibrated reliability, pinned and replayable, so autonomy thresholds use trustworthy scores.
- **Non-goals:** Scoring a quotation (CR-040); granting autonomy (CR-058).
- **Observed input and output:** In: (raw confidence, observed-correct) pairs. Out: a pinned isotonic calibration map (pure-integer monotone), with a JCS-SHA256 pin for offline replay.
- **Evidence:** `src/adapters/driven/calibration/isotonic_confidence_calibrator.py`; `src/core/shared_kernel/demand_pava_calibration_contracts.py`.
- **Code quality verdict:** reuse — pure-integer monotone calibration with a replay pin is a strong, testable learning primitive; keep and add fixtures from the ground-truth corpus.
- **Nearest entry in CAPABILITY_MAP.md:** learning/02 (Measure accuracy) — calibration is the companion to scoring.
- **New terms:** isotonic calibration; PAVA; calibration map pin. LEXICON has Earned autonomy.
