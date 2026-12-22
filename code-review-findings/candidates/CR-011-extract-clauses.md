# CR-011 — Extract clauses

- **Kind:** capability
- **Proposed name:** Extract clauses
- **Goal:** Partition a buyer's general terms / tender text into numbered clauses and route each to technical-compliance vs commercial-terms handling.
- **Non-goals:** Assessing compliance of a clause (CR-012); listing deviations (CR-013).
- **Observed input and output:** In: extracted general-terms text. Out: partitioned, numbered clauses tagged technical vs commercial.
- **Evidence:** `src/core/contexts/requirements_compliance/chiral_gtc_partitioner.py` ("Chiral General-Terms Clause Partitioner", Q-DS-07).
- **Code quality verdict:** adapt — the partition-and-route rule is reusable; "chiral" is invented jargon; align to Clause / GTC per LEXICON.
- **Nearest entry in CAPABILITY_MAP.md:** compliance/01 (Extract clauses) — proposed baseline.
- **New terms:** GTC partitioner. LEXICON has Clause, GTC.
