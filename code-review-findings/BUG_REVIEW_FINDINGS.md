# Bug review findings

Source: automated code review passes over `src`, `sidecars`, `clients`, `infra` and `web/src`.

- Findings are **not independently re-verified**; confirm each against the code before fixing.
- Each pass sampled its area rather than reading every line, so absence of a finding is not a clean bill.
- Line numbers refer to the snapshot reviewed (no git history in this folder).
- Within each area: security findings first, then other bugs, then minor ones.

## Summary

| Area | Findings | Security |
|---|---|---|
| Web API, auth, workers and bootstrap | 12 | 3 |
| Core use cases | 26 | 9 |
| Core engines and domain contexts | 20 | 3 |
| Shared kernel | 21 | 10 |
| Driven adapters: state, security, governance, observability | 25 | 7 |
| Driven adapters: catalog, cartridges and normative packs | 25 | 3 |
| Driven adapters: document intake, OCR, blob vault, rendering | 10 | 2 |
| Sync client | 7 | 0 |
| Infrastructure | 2 | 0 |
| Web frontend | 44 | 4 |
| **Total** | **192** | **41** |

## Web API, auth, workers and bootstrap

### API-01 — `src/adapters/driving/web_api/app.py:416`  (security)

- [x] Fixed (compiles; not run) — logout without a Bearer header always requires the `X-Requested-With` header, cookie or not. The web client sends it on every request.

**Problem:** A third-party page can force-log-out a user. The logout CSRF check only runs when a session cookie is present on the request, but SameSite=Strict strips the cookie on cross-site POSTs, so the check is skipped and the response still sends the cookie-deleting `Set-Cookie` headers.

**Failure scenario:** evil.example auto-submits a form to `https://workbench/api/v1/auth/logout`. No cookie is sent, `cookie_token` is empty, no CSRF header is required, and the top-level navigation response deletes `__Host-quotation_wb_jwt` in the victim's browser.

**Suggested fix:** require the `X-Requested-With` header on logout unconditionally (or whenever no Bearer header is present).

### API-02 — `src/adapters/driving/web_api/app.py:433`  (security)

- [x] Fixed — logout now verifies the token signature before revoking.

**Problem:** Anyone can revoke another user's session through `POST /api/v1/auth/logout` without authenticating. The handler takes `uti`/`jti`, `exp`, `oid` and tenant from `extract_unverified_revocation_claims` / `extract_unverified_token_tenant_id_async` (signature not verified) and persists them through `revoke_jwt_token_async`.

**Failure scenario:** An attacker sends `Authorization: Bearer <self-signed JWT>` with the victim's `uti`, `tenant_id` and a far-future `exp`. The revocation is written to the store and the in-memory denylist, so the victim gets JWT_TOKEN_REVOKED on every request. Repeating with random ids fills the revocation table and evicts real entries from the 16,384-entry cache.

**Suggested fix:** verify the token with `verifier.verify_rs256_v2_token` before revoking, and only clear cookies when verification fails.

### API-03 — `src/adapters/driving/web_api/auth_entra_oidc.py:820`  (security)

- [x] Fixed — one helper derives the id everywhere: `uti`/`jti`/`rh` cut to 128 chars, else `tokhash-` plus a SHA-256 of the token. Helper tested; verification and logout wiring only compile.

**Problem:** Logout does not revoke tokens that lack `uti`/`jti`/`rh`, and long token ids never match the denylist. Verification substitutes the shared sentinel `"no-uti"` and truncates ids to 128 chars, while logout and the revoke helpers skip empty ids and truncate to 256.

**Failure scenario:** A token without `uti`/`jti` logs out: `extract_unverified_revocation_claims` returns `None`, the response says `token_revoked: false`, and the bearer token stays valid until `exp`. A token whose `jti` is 200 chars is revoked under the 200-char key but checked under its 128-char prefix, so it is never seen as revoked.

**Suggested fix:** reject tokens without `uti`/`jti` during verification, or derive the id from a hash of the token, and use one truncation length everywhere.

### API-04 — `src/adapters/driving/web_api/auth_entra_oidc.py:707`

- [x] Fixed — a cached key is served for up to 24 h past its TTL when refresh is rate-limited or fails; with no usable key a `JwksUnavailableError` becomes HTTP 503 with `Retry-After`. Key loader tested before/after with a fake verifier; the HTTP mapping only compiles.

**Problem:** All users can be locked out for five minutes when the cached JWKS passes its 24h TTL. In `_ensure_signing_key`, an expired cache bypasses the cached-key return, and the refresh rate limit then raises 'Unknown signing kid' even though the key is still cached. A failed fetch also escapes as a raw urllib error (HTTP 500) after `_last_refresh_attempt_at` is already set.

**Failure scenario:** The JWKS was loaded 24h ago. The first request after expiry hits a transient network error fetching Entra keys and returns 500. For the next 300 seconds every request with a valid, known `kid` gets 401 'JWKS refresh rate-limited'.

**Suggested fix:** serve the stale cached key when refresh is rate-limited or fails, and wrap fetch errors.

### API-05 — `src/adapters/driving/web_api/ops_user_access_router.py:720`

- [x] Mitigated (compiles; not run) — same `NOT_APPLIED` follow-up pin on grant, propose, countersign, revoke and the normative pack seal. Steps after the pack seal (binding persist) are not covered.

**Problem:** The tamper-evident WORM ledger can record access grants and revocations that never happened. The signed pin is appended in its own step before the repository mutation, which can still be rejected (409 state conflict, 403 self-countersign, last-admin lockout). This happens in countersign (line 720), 1-touch grant (567), propose (611) and revoke (846); the seal endpoint in `normative_pack_studio_router.py` (~line 1133) has the same ordering.

**Failure scenario:** Two approvers countersign the same proposal concurrently. Both pass the read-only pre-check and both append `USER_ACCESS_2TOUCH_RATIFIED` pins. The second `countersign_access_proposal_async` raises `UserAccessProposalStateError` (409), leaving a signed ratification event for a grant that was not made.

**Suggested fix:** write the pin in the same transaction as the mutation, or append it after the mutation commits.

### API-06 — `src/adapters/driving/web_api/server.py:112`

- [x] Fixed — invalid JSON or a non-object body returns 400, and the override route requires `cluster_id`, `slot_id`, `new_code_token` and `engineer_id`. Tested before/after.

**Problem:** A malformed or empty POST body on the local workbench server silently applies a real slot override with hard-coded defaults. In `dispatch_workbench_http_request`, JSON parse errors become `{}`, and `/api/cases/{id}/override` then fills in `SC-1` / `wetted_material` / `S` with an empty `engineer_id`.

**Failure scenario:** `POST /api/cases/CASE1/override` with body `{bad` returns 200 and has changed SC-1's wetted material to `S`. A body of `[]` raises `AttributeError` and returns a 500 that echoes the exception text.

**Suggested fix:** return 400 on invalid JSON or a non-object body, and require `cluster_id`, `slot_id`, `new_code_token` and `engineer_id`.

### API-07 — `src/adapters/driving/workers/catalog_compiler_worker.py:118`

- [x] Fixed (compiles; not run) — a malformed row is marked failed and the queue keeps draining; any exception during a run now marks it failed.

**Problem:** One malformed guild re-analysis row crashes the compiler job on every run. `UUID(str(meta["slice_id"]))` and the other claim parsing at lines 115-120 run before the `try`, so a bad row is never marked failed. The `except` tuple at line 185 also omits database errors and `TypeError`, with the same effect.

**Failure scenario:** A reanalysis row has `meta` without `slice_id`. `KeyError` escapes `_run_compiler_cli_async` and the job exits non-zero before `run_salsa_compiler_drain` runs for this or any later tenant. The row stays leased, is re-claimed after lease expiry, and crashes the next execution the same way.

**Suggested fix:** move the parsing inside the `try` and catch `Exception` so `complete_guild_reanalysis_async(succeeded=False)` always runs.

### API-08 — `src/adapters/driving/web_api/app.py:872`  (minor)

- [x] Fixed (compiles; not run) — `PersonaEscalationError` returns 403.

**Problem:** `POST /api/v1/auth/session` returns 500 for an invalid or escalating `X-Active-Role-Filter` header. The handler only catches `JwtVerificationError`, but `verify_rs256_v2_token` raises `PersonaEscalationError`, a plain `PermissionError`.

**Failure scenario:** A session request with a valid token and `X-Active-Role-Filter: NOT_A_ROLE` (or a role the user lacks) falls through to the generic handler and returns `INTERNAL_SERVER_ERROR` 500 instead of 403.

**Suggested fix:** catch `PersonaEscalationError` and return 403, as `_resolve_principal` does.

### API-09 — `src/adapters/driving/web_api/manual_draft_bridge_router.py:131`  (minor)

- [x] Fixed (compiles; not run) — the fallback is chosen by whether the fenced method exists, not by catching `AttributeError`.

**Problem:** The drafts list silently drops its read-your-writes fence when anything inside the async path raises `AttributeError`. `get_quote_drafts_endpoint` wraps the whole `list_quote_drafts_async` call in `except AttributeError` and falls back to `list_quote_drafts` without `min_wal_lsn`.

**Failure scenario:** A bug inside `list_quote_drafts_async` (for example an attribute access on a `None` row) raises `AttributeError`. The handler calls the legacy method, returns 200 with drafts that may predate the caller's `X-Min-Wal-Lsn`, and the real error is never surfaced.

**Suggested fix:** pick the method with `getattr` before calling it, so only a missing method triggers the fallback.

### API-10 — `src/adapters/driving/web_api/spa_static_mount.py:185`  (minor)

- [x] Fixed — reserved names match the first path segment or the whole file name; `/api` alone is now blocked. Rule tested; the route only compiles.

**Problem:** Client-side routes whose path merely starts with a reserved word get a 404 instead of the SPA shell. `serve_spa_shell` uses bare prefix checks for `docs`, `redoc`, `healthz`, `openapi.json` and the favicon names, with no path-segment boundary, while `api` without a trailing slash is not blocked at all.

**Failure scenario:** A deep link or refresh on `/docs-library` or `/docstore/123` returns `{"detail": "Route not found."}` instead of `index.html`, so the SPA route cannot be opened directly.

**Suggested fix:** compare the first path segment exactly (or the whole path for file names).

### API-11 — `src/adapters/driving/workers/catalog_compiler_worker.py:286`  (minor)

- [x] Fixed (compiles; not run) — `--no-bootstrap-if-empty` turns it off; the default stays on.

**Problem:** The compiler worker's `--bootstrap-if-empty` flag cannot be turned off. It is declared with `action="store_true"` and `default=True`, so the value is always true whether or not the flag is passed.

**Failure scenario:** An operator runs the worker without the flag expecting no bootstrap, and `run_salsa_compiler_drain` still receives `bootstrap_from_active_slices_if_empty=True` and seeds unextracted ACTIVE slices into the rolling build.

**Suggested fix:** use `argparse.BooleanOptionalAction` (giving `--no-bootstrap-if-empty`) or default it to false.

### API-12 — `src/bootstrap/port_trace_interceptor.py:63`  (minor)

- [x] Fixed — classified by exception type or an integer `status_code` attribute; cancellation and generator close are recorded as `OK`. Tested before/after.

**Problem:** Trace spans are mislabelled because exception status is inferred by substring matching. `_classify_exception_status` treats any exception whose message contains `409` or `429` as a conflict or rate limit, and the wrappers catch `BaseException`, so `CancelledError` and `GeneratorExit` from an early-closed stream are recorded as `ERROR`.

**Failure scenario:** A `ValueError("row 4291 not found")` is recorded as `RATE_LIMITED`, and a client that stops reading a streamed port call leaves an `ERROR` span with `error_code=GeneratorExit`, which then counts as a failure in the trace X-Ray error filters.

**Suggested fix:** classify by exception type or an explicit status attribute, and treat cancellation and generator close as non-errors.

## Core use cases

### UC-01 — `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py:1598`  (security)

- [x] Fixed — every seal needs a sign-in no older than 900 s, and a hotfix seal needs a justification of at least 20 characters that is not the default text. The hotfix path still lets one safety approver seal alone. Entry gates tested before/after.

**Problem:** Sealing an epoch has no step-up freshness check, and the emergency path lets one person seal alone. `seal_baseline_epoch` never looks at `principal.auth_age_seconds`, and with `is_emergency_hotfix=True` a SAFETY_APPROVER skips the steward permission, the distinct co-sign and the embedding requirement.

**Failure scenario:** A safety approver's hours-old session token is reused to call `seal_baseline_epoch(is_emergency_hotfix=True)`. The static linker passes, no co-sign or re-authentication is required, and a new active epoch is committed by a single stale session.

**Suggested fix:** enforce `MAX_SAFETY_SIGN_AUTH_AGE_SECONDS` on every seal and require a second signer or a recorded justification for hotfix seals.

### UC-02 — `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py:1612`  (security)

- [x] Fixed — the co-sign stores the candidate Merkle root and the real sign-in age; the seal and the readiness check accept a co-sign only for the same root. `migrations/073_safety_cosign_candidate_merkle_root.sql` adds the column and must be applied first; co-signs recorded before it no longer count. Matching rule tested, migration run on Postgres 16 with a stand-in table; the adapter SQL compiles only. Re-co-signing now updates the existing row, which fails if that table forbids updates.

**Problem:** A safety co-sign stays valid after the build it approved has changed. `record_safety_approver_cosign` stores the co-sign against the rolling build id only (and never passes the principal's auth age, so it is recorded as 0), and `seal_baseline_epoch` looks it up by build id without comparing the Merkle root that was reviewed.

**Failure scenario:** A safety approver co-signs rolling build X. A steward then promotes more families or edits safety tables in the same copy-on-write build and calls `seal_baseline_epoch`. The co-sign row for build X is found, the distinct-approver check passes, and content the approver never saw is sealed as a safety-co-signed epoch.

**Suggested fix:** record the candidate Merkle root in the co-sign and require it to equal `report.merkle_digests.merkle_root_sha256()` at seal time.

### UC-03 — `src/core/use_cases/quotation/admit_buyer_packet_use_case.py:765`  (security)

- [x] Fixed — the URI must be canonical under the tenant's staging prefix (no `..`, `.`, empty segments, backslashes, percent-encoding, whitespace, query or fragment). Not bound to the case id: SAS uploads use `staging/<tenant>/<upload>-<sha>.bin`, which has no case segment.

**Problem:** The cross-tenant guard on quarantine URIs is a bare prefix check. `admit_buyer_packet_async` only tests `desc.quarantine_blob_uri.startswith(tenant_prefix)`; unlike the staging paths it does not reject `..`, and it does not bind the URI to `quote_case_uuid`.

**Failure scenario:** A caller submits a descriptor with `quarantine_blob_uri=blob://demand-rfq-quarantine/staging/<own-tenant>/../<other-tenant>/<case>/<sha>/file.pdf`, or a URI under another case of the same tenant. The prefix check passes and the URI is handed to the airlock and chiral ports, which may resolve it to bytes the caller should not reach.

**Suggested fix:** reject `..` and whitespace, parse the URI with the strict blob regex, and require the `staging/<tenant>/<quote_case_uuid>/` prefix.

### UC-04 — `src/core/use_cases/quotation/admit_buyer_packet_use_case.py:862`  (security)

- [x] Fixed (compiles; not run) — admission raises `AIRLOCK_POLICY_REQUIRED_FOR_PACKET_ADMISSION` when no policy is in effect. Production wiring supplies one.

**Problem:** Buyer packets are admitted without any airlock classification when no airlock policy is configured. In `admit_buyer_packet_async`, if both the `airlock_policy` argument and `_default_airlock_policy` are None, the spreadsheet/chiral branch is skipped and every artifact gets `ADMIT_TECHNICAL_EVIDENCE` with `post_ocr_state=NOT_REQUIRED`.

**Failure scenario:** The use case is wired without `default_airlock_policy` and a caller omits `airlock_policy`. An uploaded internal costing .xlsx is classified `ADMIT_TECHNICAL_EVIDENCE` with diagnostic `ADMITTED_WITHOUT_CUSTOM_POLICY_OVERRIDE`, counted as admitted, and enqueued for lifting with its raw sanitized URI, bypassing Wall-1.

**Suggested fix:** fail closed (raise or quarantine) when no effective airlock policy exists.

### UC-05 — `src/core/use_cases/quotation/demand_governance_use_case.py:802`  (security)

- [x] Fixed — the holdout check ignores whitespace and case and compares the container name. Tested against the old check.

**Problem:** The blind-holdout vault guard can be bypassed with leading whitespace. `fit_isotonic_calibration_map_async` checks `startswith("blob://eval-blind-holdout-vault/")` on the unstripped URI, then strips it before the regex match and blob read; the same unstripped check is in `propose_dev55_safety_overlay_async` (line 927).

**Failure scenario:** A caller passes `" blob://eval-blind-holdout-vault/<tenant-id>/manifest.json"`. The `startswith` check is False, `_BLOB_URI_RE.fullmatch(uri.strip())` succeeds, the tenant-prefix check passes, and holdout samples are read and fitted into a signed calibration map, contaminating the blind holdout.

**Suggested fix:** strip and normalise the URI once, parse the container name, and compare that against a container allowlist.

### UC-06 — `src/core/use_cases/quotation/demand_rfq_intake.py:167`  (security)

- [x] Fixed — a stage-8 commit requires a fresh, revocation-checked step-up by a quotation engineer, and the signer id comes from it.

**Problem:** RFQ intake can seal an S8 frozen proposal with the step-up attestation thrown away. `execute_rfq_intake_turn` does `del stepup_attestation` and, when `commit_stage8=True`, calls `ratify_holds_and_commit_proposal` under `engineer_id`, which defaults to the hard-coded `ENG-RFQ-01`.

**Failure scenario:** `submit_rfq_intake(..., commit_stage8=True)` is called with no `approval_signer_fn` and a stale or absent `stepup_attestation`. The mediator falls back to `notary.sign_engineer_approval_grant` for `ENG-RFQ-01`, ratifies all conditional holds and commits a frozen snapshot with no step-up check and no real signer identity.

**Suggested fix:** validate the attestation (auth age, revocation, role) before the S8 commit and derive the engineer id from it; check whether `approval_signer_fn` is always supplied and enforces this.

### UC-07 — `src/core/use_cases/quotation/demand_rfq_intake.py:516`  (security)

- [x] Fixed — a tenant-scoped read returns a draft only when the draft names that tenant. Local runtime only; drafts stamped `DEFAULT_TENANT` are no longer returned to tenant-scoped reads.

**Problem:** Reading an RFQ turn falls back to a lookup that is not tenant-scoped. `get_rfq_intake_turn` first asks the tenant-scoped commit port, and when that returns None it returns `self._mediator.load_quote_state(quote_case_id)`, which takes only the case id.

**Failure scenario:** Tenant B calls `get_rfq_intake_turn(quote_case_id="00042", tenant_id=B)` for a case id that belongs to tenant A. The tenant-scoped query returns None, and the fallback returns tenant A's full `WholeQuoteAggregateState` draft from the shared state repository.

**Suggested fix:** do not fall back when a `tenant_id` was given, or make the draft lookup tenant-scoped.

### UC-08 — `src/core/use_cases/quotation/execute_copilot_turn_use_case.py:2680`  (security)

- [x] Fixed — formats that cannot be redacted here (PDF, .doc/.xls, .xlsx without the redaction port) are refused instead of byte-masked.

**Problem:** PO uploads that are PDFs, legacy .doc/.xls, or .xlsx without the chiral redaction port are stored as sanitized without being redacted, and are often corrupted. `_redact_po_bytes_lossless` falls back to running `_WALL1_BINARY_ASCII_RE` over the raw container bytes, where the real text sits in Flate/deflate streams the regex cannot see, while 2-3 byte patterns such as `\$\s*[0-9]`, `\xc2\xa3` and `\bUSD\b` hit random compressed bytes and get overwritten with `*`.

**Failure scenario:** Upload a normal 5 MiB PO PDF with FlateDecode content streams containing 'USD 12,500'. The price stays compressed and unredacted, random `$7`-like byte pairs inside image/content streams are replaced with `**` so pages fail to decode, and the result is written to the sanitized container as ADMIT_TECHNICAL_EVIDENCE with a misleading hit count.

**Suggested fix:** decode the container (PDF text extraction, per-entry zip rewrite as the .docx branch does) or reject unsupported binary formats instead of masking raw bytes.

### UC-09 — `src/core/use_cases/quotation/issue_frozen_quote_use_case.py:403`  (security)

- [x] Fixed — a countersigner is inferred only from a safety/statutory pin kind with a recorded step-up age. Tested against the previous commit.

**Problem:** Issuance fabricates a SAFETY_APPROVER countersigner from any ratified pin. In `issue_frozen_quote_async`, any `RATIFIED_ACTIVE` pin with a `countersigner_oid` different from the proposer yields an attestation with `effective_roles=(SystemRole.SAFETY_APPROVER,)`, and a missing `countersigner_auth_age_seconds` becomes 0 (fresh).

**Failure scenario:** Engineer B, holding only AUTHOR_AND_REVIEW_QUOTATIONS, countersigns a non-safety pin (`countersign_authority_pin_async` allows this). Engineer A then issues a quote with a blocking radar item or T0 pin: the synthesized attestation gives B SAFETY_APPROVER with auth age 0, so `compute_effective_authority_vector_v1` can meet the safety-escalated or statutory-waiver authority without any real safety approver.

**Suggested fix:** load the countersigner's real roles and auth age, fail closed when they are missing, and derive it only from safety/statutory pins.

### UC-10 — `src/core/use_cases/catalog_stewardship/cross_slice_join_lifecycle_use_case.py:237`

- [x] Mitigated — the pin is still written first (the state change stores its event id), but a rejected change now appends a signed `NOT_APPLIED:<reason>` pin naming the first. Applied to join confirm, join revoke and authority-pin countersign. Helper tested; a same-transaction write would be the full fix.

**Problem:** An immutable WORM governance event is written before the guarded state change it describes. `confirm_cross_slice_join_async` appends `CROSS_SLICE_JOIN_CONFIRMED` and only then calls the atomic CAS confirm; `revoke_cross_slice_join_async` (line 319) and `countersign_authority_pin_async` in `execute_copilot_turn_use_case.py` (line 2535) do the same.

**Failure scenario:** Two stewards confirm the same join edge at once. Both pass the status pre-check and both append a signed `GOVERNANCE_PIN_VERIFIED` event; the second `confirm_cross_slice_join_edge_atomic_async` then fails its CAS, leaving a permanent audit record of a confirmation that was rejected.

**Suggested fix:** append the WORM event inside the same transaction as the state change, or after it succeeds.

### UC-11 — `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py:1677`

- [ ] Not fixed — the family-tag rule chosen on 2026-12-17 is in place for retrieval (see CAT-06), but the seal-time check still receives one default lens. It needs the tenant's active lenses, the promoted family codes and the known regime codes loaded at seal time. Seals that sign a bundle are currently refused anyway (UC-13).

**Problem:** The C10 market-channel lens gate at seal time cannot fail. `seal_baseline_epoch` calls `verify_check_c10_market_channel_lens_closure` with one hard-coded `ALL_MARKETS` wildcard lens, an empty set of promoted families and an empty set of statutory regimes, instead of the tenant's real lenses and families.

**Failure scenario:** A tenant has a market lens that references a family that was never promoted. The seal-time C10 check evaluates only the synthetic default lens against no families, passes, and the epoch is sealed with the dangling lens.

**Suggested fix:** pass the tenant's configured lenses, the promoted family codes and the known regime codes.

### UC-12 — `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py:1729`

- [x] Fixed (compiles; not run) — the seal stops with `SEAL_BLOCKED:STATIC_LINKER_15_GATE_REPORT_MISSING` when the linker report has no 15-gate result.

**Problem:** When the linker report has no 15-gate DTO, the seal invents a passing result for every gate. `seal_baseline_epoch` builds a `StaticLinkerGateOutcomeDto` with `passed=report.all_passed` for each `StaticLinkerGateCode` and pads counts with `max(1, ...)`, then signs that report into the bundle.

**Failure scenario:** `verify_candidate_build` returns a report with `all_passed=True` (C1..C11) and `linker_dto=None`. The seal skips the `all_gates_c1_to_c15_passed` check, records C12..C15 as PASS with one evaluated item each, and the signed bundle attests to gates that never ran.

**Suggested fix:** refuse to assemble the bundle when `report.linker_dto` is None, or run the real gates.

### UC-13 — `src/core/use_cases/catalog_stewardship/epoch_release_use_case.py:1764`

- [x] Fixed by blocking (decided 2026-12-17) — a seal that would sign a bundle is refused with `SEAL_BLOCKED:CARTRIDGE_BUNDLE_INPUTS_ARE_PLACEHOLDERS` while any input in `SEAL_BUNDLE_PLACEHOLDER_INPUTS` is a placeholder. Operator override: `QUOTATION_ALLOW_PLACEHOLDER_BUNDLE_SEAL=1`. Wiring the real inputs is still to do. Tested before/after.

**Problem:** The signed WORM cartridge bundle is assembled from placeholder payloads, not the catalog content. `seal_baseline_epoch` builds the ontology leaf from `{epoch_code, build_id, chunk_count}`, hard-codes `{"joins": []}`, `{"lenses": ["ALL_MARKETS"]}` and an empty split manifest, and passes empty vectors and skills.

**Failure scenario:** A tenant with confirmed cross-slice joins and several market lenses seals an epoch. The persisted `.tar.zst` under `supply-worm-templates` contains no family ontology, no joins and one synthetic lens, so a runtime that mounts or verifies the bundle sees content that does not match the sealed Merkle leaves.

**Suggested fix:** feed the real ontology, joins, lenses, policies and vectors into `CanonicalAssemblyInput`, or fail the seal when they are unavailable.

### UC-14 — `src/core/use_cases/quotation/admit_buyer_packet_use_case.py:773`

- [x] Fixed (compiles; not run) — a missing case or revision raises `QUOTE_REVISION_NOT_FOUND`.

**Problem:** Packets are admitted for a case or revision that does not exist. `admit_buyer_packet_async` treats `snap is None` as normal: it falls back to the UUID as the enquiry code, records the admission, and because `is_parked_pre_e0` is False it also enqueues the lift job.

**Failure scenario:** A client sends `revision_label="R7"` for a case that only has R0. `snap` is None, the classifier runs with `active_enquiry_code=<uuid>` (so cross-case misfile detection has nothing to compare against), `record_packet_admission_async` writes rows for R7, and a `DEMAND_RFQ_ADMISSION` batch is enqueued for a revision that does not exist.

**Suggested fix:** raise `LookupError` when `load_case_for_turn_async` returns None.

### UC-15 — `src/core/use_cases/quotation/demand_governance_use_case.py:477`

- [x] Fixed (compiles; not run) — the repository now takes the untouched part of the posture from the row it reads under its own lock: a QoS update keeps the stored kill switch, tier and stage, and a kill-switch or tier change keeps the stored QoS policy.

**Problem:** A QoS policy update can silently undo a concurrent emergency kill switch. `update_demand_qos_policy_async` reads the current state and writes back its `emergency_kill_switch_engaged`, tier and nursery stage with no version check; `mutate_demand_kill_switch_or_tier_async` does the mirror image with `qos_policy` (line 370).

**Failure scenario:** A FinOps admin submits a QoS update and reads state with the kill switch off. A safety operator then engages the kill switch. The QoS write lands with `emergency_kill_switch_engaged=False` from the stale read, releasing the brake under a QOS_POLICY_UPDATED audit event.

**Suggested fix:** have the repository mutate only the changed fields, or pass an expected version/etag and reject on mismatch.

### UC-16 — `src/core/use_cases/quotation/demand_governance_use_case.py:997`

- [x] Fixed in part (compiles; not run) — the overlay's permission, repository, notary-scope and proposer checks now run before the proposal is marked resolved. The two writes are still separate, so a database or signing failure between them can still leave the proposal ratified without an overlay.

**Problem:** A DEV-55 overlay proposal can end up RATIFIED_ACTIVE with no overlay record and no way to retry. `adjudicate_dev55_safety_overlay_async` resolves the proposal first and only then calls `ratify_dev55_safety_overlay_async`, which has stricter preconditions: it requires RATIFY_STATUTORY_CERT_OR_SAFETY_REVOKE (adjudicate also accepts COSIGN_EPOCH_SAFETY_SEAL), a non-None `_overlay_repo`, and the workbench notary scope.

**Failure scenario:** A principal with only COSIGN_EPOCH_SAFETY_SEAL adjudicates RATIFY_ACTIVE. The proposal row is updated to RATIFIED_ACTIVE, then ratify raises `DEV55_OVERLAY_REQUIRES_SAFETY_APPROVER`. No signed overlay is written, and any retry fails with `DEV55_OVERLAY_PROPOSAL_ALREADY_RESOLVED`.

**Suggested fix:** run all ratify preconditions and the WORM append before, or atomically with, the status change, and align the permission checks.

### UC-17 — `src/core/use_cases/quotation/fork_quote_revision_use_case.py:434`

- [x] Fixed — a case with no epoch pin now raises `PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL` in both fork regimes and in the mediator turn.

**Problem:** In-flight preemption crashes on cases that have no epoch pin yet. `fork_quote_revision_async` dereferences `snap.epoch_pin.pinned_epoch_sha256` without a None check, although `issue_frozen_quote_async` treats `epoch_pin is None` as a valid pre-E0 state. The same unguarded dereference is in `turn_mediator.py` line 535 (`snapshot.epoch_pin.leaf_ont_sha256`).

**Failure scenario:** A case imported before the first epoch seal sits at S2 with `epoch_pin=None`. The user uploads an addendum and forks: `AttributeError: 'NoneType' object has no attribute 'pinned_epoch_sha256'` surfaces as a 500 instead of a typed permission error.

**Suggested fix:** raise `PRE_E0_CASE_AWAITING_INITIAL_EPOCH_SEAL` when `epoch_pin` is None, as issuance does.

### UC-18 — `src/core/use_cases/quotation/issue_frozen_quote_use_case.py:348`

- [x] Fixed — a retry (with or without an idempotency key) returns the original receipt when the revision's frozen snapshot was sealed from exactly the state the request expected; otherwise it gets the conflict as before. A second person issuing from the same state also gets that receipt. Tested with fakes before/after; the lookup SQL compiles only and reuses the two reads the commit already makes.

**Problem:** Retrying an issuance with the same idempotency key fails instead of returning the original receipt. `issue_frozen_quote_async` runs the `v_live`/`turn_seq` OCC check (and later the lifecycle transition check) against the already-advanced snapshot before the key ever reaches `commit_frozen_quote_issuance_async`.

**Failure scenario:** The first call commits and seals the quote but the HTTP response is lost. The client retries with the same `idempotency_key` and `expected_v_live`; the snapshot now has `v_proposal` bumped and `turn_seq+1`, so the call raises `OCC_VERSION_OR_TURN_MISMATCH_ON_ISSUANCE` and the client cannot tell the quote was issued.

**Suggested fix:** look up the idempotency key first and return the stored receipt, or let the repository decide the OCC outcome for replayed keys.

### UC-19 — `src/core/use_cases/quotation/issue_frozen_quote_use_case.py:519`

- [x] Fixed — issuance is blocked when the KYC profile or tax regime is missing. Issuance is also blocked when the KYC home country is the `ZZ` placeholder. Open: the Postgres release-context adapter still fills a synthetic bank mandate when tenant settings are empty, and `demand_rfq_worker.py:1039` still renders with placeholder defaults.

**Problem:** A legally binding offer can be sealed with placeholder KYC and tax data. When `release_ctx.kyc_profile` or `tax_regime` is missing, or `_release_context_port` is None, issuance substitutes `_default_kyc_profile()` (`TENANT_LEGAL_ENTITY_SOR`, country `ZZ`) and `_default_tax_regime()`, runs the release gate on them, and signs the result.

**Failure scenario:** A tenant's system-of-record KYC row is missing, so `load_issuance_release_context_ro_async` returns `kyc_profile=None, tax_regime=None`. The gate evaluates the placeholders, passes, and the WORM envelope is sealed with `tax_regime_code=DOMESTIC_INTRA_SUBDIVISION` even for an export quote; the render outbox is then enqueued.

**Suggested fix:** fail closed with a release-gate blocker when the KYC profile or tax regime is absent.

### UC-20 — `src/core/use_cases/quotation/resolve_engineer_assist_use_case.py:764`

- [x] Closed by decision (decided 2026-12-17) — deferred actions stay refused with the clear error added earlier; they are not built.

**Problem:** An engineer action that is deferred to the async worker is never stored. `submit_engineer_turn_action_async` enqueues a job whose only content is a label and a hash of the idempotency key, with `claim_check_uri=None`, and `_enqueue_deferred_batch_turn_async` returns None without enqueuing when `_job_queue` is None.

**Failure scenario:** An override touching enough groups makes `evaluate_instant_drain_admission` return `use_instant_drain=False`. The caller gets `committed=False, turn_status=QUEUED`; the worker receives an item labelled `APPLY_SLOT_OVERRIDE_CEGAR:<reason>` with no slot id or override value, so the override is never applied. With no job queue wired, nothing is enqueued at all but the reply still says QUEUED.

**Suggested fix:** persist the action command (for example as a claim-check blob referenced by the job) and return an error when no queue is configured.

### UC-21 — `src/core/use_cases/quotation/turn_mediator.py:435`

- [x] Fixed — the mediator now seals through the sync state repository when the commit adapter is async-only (affects the local, non-cloud runtime only). Not run: the snapshot has no sync state repository implementation.

**Problem:** Sealing a proposal always fails when the app runs against PostgreSQL. `ratify_holds_and_commit_proposal` calls the synchronous `commit_port.commit_verified_quote_turn(...)`, and the container (`_resolve_quote_state_and_commit_ports`, container.py:877) wires `PostgresVerifiedQuoteTurnCommitAdapter`, whose sync method unconditionally ends in `raise TypeError("ASYNC_PG_POOL_REQUIRES_AWAIT_COMMIT_VERIFIED_QUOTE_TURN_ASYNC")` (transactional_quote_repo.py:267).

**Failure scenario:** With a database runtime, `DemandRfqIntakeUseCase` runs with `commit_stage8=True` (demand_rfq_intake.py:401) or the workbench calls `ratify_holds_and_seal_proposal`. The notary issues a commit grant, then the commit raises TypeError, so no snapshot is frozen, no bundle is rendered and the caller gets a 500.

**Suggested fix:** give the mediator an async ratify/commit path that awaits `commit_verified_quote_turn_async`, or do not pass the PG adapter as the sync commit port.

### UC-22 — `src/core/use_cases/quotation/turn_mediator.py:567`

- [x] Fixed — a candidate the governor does not admit is committed as AWAITING_ENGINEER_ASSIST, not READY_FOR_REVIEW. The turn is still recorded and its version slots still bump; dropping the turn entirely would be a design change. Tested against the previous commit.

**Problem:** A turn the Lyapunov governor rejected is still committed. `execute_copilot_turn_async` only looks at `escalate_to_pareto_assist` and never at `lyap_decision.admitted`.

**Failure scenario:** The candidate signature is in `active_tombstone_signatures` and `c_fuel_remaining=1`. The governor returns `admitted=False, escalate_to_pareto_assist=False, rejection_reason=CANDIDATE_ALREADY_TOMBSTONED`; the mediator keeps READY_FOR_REVIEW, bumps `v_live` and CAS-commits the tombstoned candidate, so the loop is not bounded.

**Suggested fix:** when `admitted` is False, do not commit the candidate (raise, or return a non-committing outcome), whatever the escalate flag says.

### UC-23 — `src/core/use_cases/quotation/verify_offline_replay_use_case.py:225`

- [x] Fixed — the report recomputes the stored row hash from predecessor, payload hash and signature, and requires the predecessor to be genesis or a real ledger row of the case. With no replay function the replay is reported as not exact. Use case tested with fakes; the adapter query (two extra columns, one lookup) compiles but was not run.

**Problem:** The offline replay report says the WORM chain is valid without checking the chain. `worm_chain_valid` is just `key_valid and signature_valid` plus a 64-hex format check on `prev_worm_chain_sha256`; nothing recomputes the row hash or compares it with the predecessor. The `_verify_json_jcs_replay_purity` fallback at line 207 likewise returns True for any non-JSON bytes, so `deterministic_cpu_replay_exact` can be True with no replay.

**Failure scenario:** A snapshot row is re-linked so that `prev_worm_chain_sha256` holds an arbitrary but well-formed 64-hex value. The report still shows `worm_chain_valid=True` and `legal_compliance_as_of_issuance=True`, and a `REPLAY_AUDIT_VERIFIED` audit event is written.

**Suggested fix:** recompute `compute_sql_060_worm_row_chain_sha256` against the stored chain and predecessor, and report False when no replay function is injected.

### UC-24 — `src/core/use_cases/quotation/fork_quote_revision_use_case.py:268`  (minor)

- [x] Fixed — the preview resolves staged addendum ids to their filenames and uses them for the carry-over; an unknown id gives 404. Carry-over tested before/after; the lookup in the copilot use case compiles only.

**Problem:** The typed fork preview ignores the staged addenda and so reports the wrong carry-over. `preview_quote_revision_fork_ro_async` discards `staged_addendum_ids` and calls the preview with `addendum_artifacts=()`; in `_derive_addendum_group_partition` an empty artifact list invalidates every known group.

**Failure scenario:** A user stages one addendum that names group SG-2 and opens the fork preview. The preview shows all groups invalidated and nothing carried forward, while the real `fork_quote_revision_async` with that addendum invalidates only SG-2 and carries the rest.

**Suggested fix:** resolve the staged addendum ids to descriptors and pass them through.

### UC-25 — `src/core/use_cases/quotation/issue_frozen_quote_use_case.py:945`  (minor)

- [x] Fixed — PO reconciliation is recorded as `PO_RECONCILIATION_RECORDED` and buyer-evidence page reads (manifest, anchors, page image) as `BUYER_EVIDENCE_PAGE_READ`. `migrations/072_read_audit_action_codes_po_and_evidence_page.sql` adds both to the database constraint and must be applied before this code is deployed; renumber it if 072 is taken. Migration run against Postgres 16 in Docker with a stand-in table, since the real schema is not in this snapshot.

**Problem:** Two read-audit events are logged under the wrong action code. `reconcile_won_po_async` records PO reconciliation as `REPLAY_AUDIT_VERIFIED`, and `resolve_authorized_page_png_blob_ro_async` in `admit_buyer_packet_use_case.py` (line 1189) records a page-image read as `OFFER_EXPORT_DOWNLOADED`.

**Failure scenario:** An auditor filters the read-audit trail for `REPLAY_AUDIT_VERIFIED` to count offline replay verifications and gets every PO reconciliation as well; a filter on `OFFER_EXPORT_DOWNLOADED` returns every page thumbnail view.

**Suggested fix:** use dedicated action codes for PO reconciliation and page-image reads, adding them to the notary's allowlist.

### UC-26 — `src/core/use_cases/quotation/resolve_engineer_assist_use_case.py:1002`  (minor)

- [x] Fixed (compiles; not run) — an unknown target prompt raises `ENGINEER_ASSIST_PROMPT_NOT_FOUND` before anything is signed. A retry after the prompt was already resolved now gets this error too.

**Problem:** A turn is committed as having resolved an assist prompt that does not exist. In `submit_engineer_turn_action_async`, when `target_assist_prompt_id` matches no card, `resolved_card` stays None but the summary line `Resolved engineer assist prompt ...` is still added and the turn is signed and committed.

**Failure scenario:** A client replays an action for a prompt that an earlier turn already removed, with a fresh idempotency key. No card changes, yet `v_bom` is bumped and a signed `ENGINEER_ASSIST_TURN_COMMIT` WORM entry records that the prompt was resolved with selection `CONFIRMED`.

**Suggested fix:** raise `LookupError` (or return a conflict receipt) when the target prompt is not among the current cards.

## Core engines and domain contexts

### ENG-01 — `src/core/contexts/intake_triage/chiral_redaction.py:92`  (security)

- [x] Fixed — a single-decimal fraction such as `0.3` is now fully masked.

**Problem:** The wire-safe masker returns single-decimal fractions below 1 completely unmasked. In `mask_ambiguous_cell_shape`, the `digits_only == "0" and dec_part` branch keeps the leading 0 and the first decimal digit and only bullets the rest, so a value with one decimal place has nothing left to mask.

**Failure scenario:** A redacted discount or margin column holds `0.3` or `0.5`; the masked sample sent to the client in `masked_shape_samples` is `0.3` / `0.5`, the exact commercial value the Wall-1 redaction is meant to hide.

**Suggested fix:** mask the first decimal digit too when `len(dec_part) == 2`, or always bullet every decimal digit in this branch.

### ENG-02 — `src/core/contexts/platform_operations/user_access_governance.py:55`  (security)

- [x] Closed by decision (decided 2026-12-17) — single-admin grants are kept. No code change.

**Problem:** A single FINOPS_ADMIN can grant SAFETY_APPROVER, CATALOG_STEWARD and FINOPS_ADMIN immediately, with no peer countersign. `ONE_TOUCH_GOVERNABLE_ROLES` holds all four roles and `TWO_TOUCH_GOVERNABLE_ROLES` is an empty frozenset, so `evaluate_role_grant_command` always returns `ONE_TOUCH_IMMEDIATE`, contradicting the module's stated 2-touch rule.

**Failure scenario:** A compromised or rogue FINOPS_ADMIN calls the grant with `requested_role=SAFETY_APPROVER` for an accomplice; the decision comes back `ONE_TOUCH_IMMEDIATE`, so the role is granted without any SAFETY_APPROVER countersignature and the separation-of-duties control is bypassed.

**Suggested fix:** move the three privileged roles into `TWO_TOUCH_GOVERNABLE_ROLES` and keep only QUOTATION_ENGINEER one-touch, or confirm the relaxation is intended and update the docstring.

### ENG-03 — `src/core/contexts/platform_operations/user_access_governance.py:345`  (security)

- [x] Fixed (decided 2026-12-17) — the grant request carries `target_entra_tid` from the directory search and a mismatch is refused. Without it the grant is allowed only for a person this tenant already has a binding or proposal for; otherwise `TARGET_DIRECTORY_TENANT_UNVERIFIED`. The id comes from the browser, as accepted. Core rule tested before/after; route compiles only.

**Problem:** The cross-tenant guard on role grants is skipped whenever the caller does not supply the target's tenant id. `evaluate_role_grant_command` only raises `CrossTenantAccessMutationForbiddenError` when `target_entra_tid is not None`, so a missing value fails open; the countersign and revocation gates have no tenant check at all.

**Failure scenario:** The directory lookup returns no tenant id for a foreign-directory user (or the adapter omits the argument); the grant decision is issued for an OID in another Entra tenant, which the RT-4 rule is meant to block.

**Suggested fix:** make `target_entra_tid` required, or raise when it is None.

### ENG-04 — `src/core/contexts/commercial_terms_risk/terms_policy_evaluator.py:110`

- [x] Fixed (compiles; not run) — a bill-to country that is not a two-letter code raises `MISSING_BILL_TO_COUNTRY`.

**Problem:** A bill-to party with a blank or unknown country is routed to the export zero-rated tax regime instead of failing closed. `route_bill_to_tax_regime` only compares `bill_to_country != seller_country`, and `CasePartyNode` does not validate `country_iso2`, so an empty string counts as foreign.

**Failure scenario:** Intake extracts an ORDERING_BILL_TO party with `country_iso2=''` for a domestic buyer; the function returns `export_zero_rated_regime_code` and its clause text, so a domestic proposal is issued with a zero-rated export tax clause.

**Suggested fix:** raise (e.g. `MISSING_BILL_TO_COUNTRY`) when the stripped bill-to country is not a 2-character code before comparing.

### ENG-05 — `src/core/contexts/platform_operations/user_access_governance.py:535`

- [x] Fixed (compiles; not run) — with no roles named and no suspension requested the call raises `REVOCATION_SCOPE_REQUIRED`; the default is no longer suspend-all. The API route already chose suspension explicitly when no roles were sent, so its behaviour is unchanged.

**Problem:** A revocation call with `suspend_all_access=False` and no explicit roles still revokes every role the target holds. In `evaluate_user_revocation_command` the condition `suspend_all_access or not explicit_roles` sends the empty-roles case into the revoke-everything branch, and the default `suspend_all_access=True` likewise overrides any explicit role list.

**Failure scenario:** The router passes `eff_suspend=False` with an empty parsed role list (roles filtered out or omitted); the decision returns all of the target's roles in `role_codes_to_revoke` with `suspend_all_access=False`, and the caller removes roles nobody asked to revoke.

**Suggested fix:** raise a validation error when suspend is False and no roles are given, and default `suspend_all_access` to False.

### ENG-06 — `src/core/contexts/proposal_closure/rfi_pack_synthesizer.py:115`

- [x] Fixed — the code is derived from the question's key (for example `RFI-30C56F`), so it does not move when other gaps appear. Tested before/after. Buyer-facing codes are no longer `RFI-001` style.

**Problem:** RFI codes are positional, so re-synthesizing after the gap set changes renumbers existing questions. `synthesize_consolidated_rfi_questions` assigns `RFI-{seq:03d}` by sorted key order, and `evaluate_trickle_reply_unblocking` matches buyer answers purely by that code.

**Failure scenario:** RFI-001 (group G2, material) is sent to the buyer. A new gap for group G1 appears and synthesis reruns: G1 becomes RFI-001 and the G2 question becomes RFI-002. The buyer's reply to RFI-001 now marks the G1 question answered and unblocks G1, while G2 stays blocked.

**Suggested fix:** derive the code from a stable key (or persist the issued code per `(spec_group_id, topic_code, slot_id)`) so issued codes never move.

### ENG-07 — `src/core/contexts/requirements_compliance/authority_precedence.py:228`

- [x] Fixed (compiles; not run) — only a decision recorded for the exact conflict applies; the clause-reference fallback is removed. If the set of conflicting clauses changes, the engineer is asked again.

**Problem:** An engineer's conflict pick for one attribute can silently resolve a different attribute's conflict. When no prior resolution matches the computed `conflict_id`, `resolve_authority_precedence` falls back to any `prior_resolutions` entry whose `selected_clause_ref` is in the current conflict core, and `ConflictResolutionDecision` carries no attribute key.

**Failure scenario:** Clauses `3.2` and `4.1` conflict on both `design_pressure` and `wetted_material`. The engineer picks `3.2` for `design_pressure`; on the next evaluation the `wetted_material` conflict also finds that resolution via the fallback, selects `3.2` and emits an `ENGINEER_CONFLICT_RESOLUTION` receipt for a decision nobody made, with no conflict card shown.

**Suggested fix:** drop the fallback, or scope it by attribute key and authority tier.

### ENG-08 — `src/core/contexts/sourcing_costing/technical_sourcing_resolver.py:157`

- [x] Fixed in part (compiles; not run) — the result carries `schedule_collision_unresolved` when the date is missed and no retry is left. Nothing reads the flag yet, and the Postgres sourcing adapter that builds the same result does not set it.

**Problem:** Once Loop A fuel is exhausted, a schedule collision produces no signal at all. `resolve_group_sourcing` only emits `ScheduleCollisionBacktrackDirective` when `loop_a_fuel_remaining > 0`, and `GroupSourcingResolution` has no other collision field, so the result looks the same as a group that meets the buyer's date.

**Failure scenario:** Buyer needs delivery in 6 weeks, the governing tier is `EXOTIC_8_12_WKS` and both backtrack cycles are spent. The call with `loop_a_fuel_remaining=0` returns `loop_a_directive=None` with `governing_min_weeks=8`, and a caller that keys on the directive proceeds as if the schedule were feasible.

**Suggested fix:** return an explicit unresolved-collision marker (or a directive with zero fuel / an escalation code) when fuel is 0.

### ENG-09 — `src/core/systems/bitemporal_epoch_switchgear.py:167`

- [x] Fixed (decided 2026-12-17) — a quote pinned to a revoked epoch is blocked on every line, whatever the recall selectors say. Selectors still narrow a recall on a live epoch. Tested before/after.

**Problem:** A quote pinned to an emergency-revoked epoch can still commit when any recall selector is present but matches none of its lines. In `evaluate_hybrid_quote_commit_epoch_fence` the blanket `PINNED_EPOCH_EMERGENCY_REVOKED` lock only runs when `not has_any_recall_selector`; otherwise control falls to the per-line loop, where unmatched lines get `PINNED_CONTINUE_SEAMLESS`.

**Failure scenario:** The pinned epoch is revoked and the tenant has an unrelated active recall on family `LG`; a quote with only `TW` lines is evaluated with `recalled_families={'LG'}`. No line is blocked, `http_error_code` is None and `export_commit_allowed=True`, so the frozen offer is issued from the revoked epoch.

**Suggested fix:** when `pinned_epoch_is_revoked` is true, block every line that no selector exempts, or never return `export_commit_allowed=True` for a revoked pin.

### ENG-10 — `src/core/systems/cad_fabrication_formulas.py:277`

- [x] Fixed (compiles; not run) — when no combination keeps the nipples within the limit the result is `NIPPLE_EXTENSION_LIMIT_EXCEEDED_ESCALATE`, not optimal.

**Problem:** The glass-pad tiler can return `OPTIMAL_SINGLE_GAUGE` with end nipples longer than the spec's maximum. When no section/module combination fits within `max_nipple_extension_each_mm`, `solve_uniform_glass_pad_tiling` runs a fallback loop that drops the nipple limit and still reports the result as optimal.

**Failure scenario:** One module of 300 mm glass, 50 mm web, 50 mm valve offset, 20 mm max nipple, `cc_mm=600`: one section needs 100 mm nipples (rejected) and two sections need a 750 mm body (too long). The fallback picks one section and returns `OPTIMAL_SINGLE_GAUGE` with `each_end_nipple_mm=100`, five times the allowed extension.

**Suggested fix:** return a distinct veto/escalation status (or the staggered path) when the constrained search finds nothing.

### ENG-11 — `src/core/systems/commercial_valuation_engine.py:277`

- [x] Fixed — duplicate cluster ids in the waterfall inputs are rejected.

**Problem:** Two waterfall inputs with the same `cluster_id` are priced with the last one's cost. `evaluate_quote_waterfall` stores `direct_costs` (and the pool allocations) in dicts keyed by `cluster_id`, so a duplicate overwrites the earlier entry and both result lines read the same values; with zero pools `penny_conservation_verified` stays True.

**Failure scenario:** Inputs contain `SC-1` twice (qty 10 at 1,000 and qty 2 at 5,000, e.g. a split line). Both result lines use unit cost 5,000 and extended cost 10,000, so the first line's 10 units are valued at 10,000 instead of 10,000 for 10 x 1,000 by coincidence only when numbers line up; in general its cost, price and margin are wrong and nothing flags it.

**Suggested fix:** reject duplicate `cluster_id` values up front, or key the working maps by input index.

### ENG-12 — `src/core/systems/commercial_valuation_engine.py:310`

- [x] Fixed — a quantity below 1 is rejected when the line input is built, with a named error instead of a Decimal division error.

**Problem:** A line with quantity 0 crashes the whole quote waterfall with a Decimal division error. `evaluate_quote_waterfall` divides `raw_ext_net / Decimal(item.quantity)` with no guard, and `evaluate_partial_po` does the same at line 505 with `Decimal(po_qty) / Decimal(line.quantity)`; `ParametricLineItemCostInput` never validates quantity.

**Failure scenario:** A cluster arrives with `quantity=0` (optional or price-on-request line) and no PIN_NET_PRICE override; `evaluate_quote_waterfall` raises `decimal.DivisionByZero` (or `InvalidOperation` when the cost basis is also 0) and no line of the quote is valued.

**Suggested fix:** reject `quantity <= 0` in `ParametricLineItemCostInput.__post_init__`, or skip/zero such lines explicitly.

### ENG-13 — `src/core/systems/commercial_valuation_engine.py:538`

- [x] Fixed — the unrecovered NRE is split once across the ordered lines by ordered direct cost. Tested against the previous commit.

**Problem:** Partial-PO counter-offer prices over-recover the unrecovered NRE once per ordered line. In `PartialPoSeverabilityShield.evaluate_partial_po` the full `unrecovered_nre` is divided by each line's own `po_qty` and added to that line's unit price, so every ordered line recovers the whole shortfall.

**Failure scenario:** Quote has 3 lines with a 9,000 INR NRE pool; the PO orders lines A (qty 10) and B (qty 5) and drops C, leaving 3,000 unrecovered. Counter-offer adds 300/unit to A and 600/unit to B, recovering 6,000 instead of 3,000, so the buyer is overcharged by a factor equal to the number of ordered lines.

**Suggested fix:** apportion `unrecovered_nre` across the ordered lines first (e.g. via `LargestRemainderPoolAllocator`), then divide each line's share by its `po_qty`.

### ENG-14 — `src/core/systems/decision_table_engine.py:186`

- [x] Fixed — an out-of-range veto axis, a veto token outside the axis, incomplete veto arguments, or a veto on a COLLECT_SET table raises. The shipped safety tables still verify (268 states). Tested before/after.

**Problem:** The safety-veto proof in the decision-table verifier can be skipped without any error. `verify_decision_table_completeness_and_safety` silently ignores an out-of-range `safety_veto_axis_index` because the bounds test is part of the veto condition, and for `COLLECT_SET` tables it returns 0 before the veto loop is reached.

**Failure scenario:** A table gains an input axis and the caller still passes `safety_veto_axis_index=3` for a 3-axis table (valid indices 0..2). Verification returns the full state count as if the RED non-compensation proof had passed, while a rule that downgrades the veto state to GREEN goes undetected.

**Suggested fix:** raise `DecisionTableVerificationError` for an out-of-range index or a veto token outside the axis domain, and run the veto check for COLLECT tables too (or reject veto arguments for them).

### ENG-15 — `src/core/systems/model_string_normalizer.py:211`

- [x] Fixed — the longest prefix across active, legacy and synonym lists wins; source order only breaks ties. Tested before/after.

**Problem:** A short active-family prefix wins over a longer, more specific legacy or synonym prefix. `normalize_model_string_tier0` does longest-prefix matching only inside each list and returns on the first active hit before looking at `legacy_entries` or `synonym_entries`.

**Failure scenario:** Active family prefix `LG` and legacy prefix `LGX` (mapped to modern family `MLG`) are both loaded. Model string `LGX-100` matches `LG` first and returns `ACTIVE_FAMILY_ONTOLOGY` at 10,000 bps with `is_legacy_prefix=False`, so the obsolescence mapping to `MLG` never runs.

**Suggested fix:** collect the best hit from all three lists for a candidate and pick the longest compact prefix, using source order only as a tie-break.

### ENG-16 — `src/core/systems/multiplicative_uat_gate.py:48`

- [x] Fixed (compiles; not run) — only a ratified overlay supersedes another.

**Problem:** An overlay that is not ratified can still remove a ratified overlay from the DEV_55 bundle hash. `compute_dev55_overlay_bundle_sha256` adds every `supersedes_overlay_id` to `superseded_ids` regardless of the superseding overlay's `adjudication_status`, then drops those ids from the active set.

**Failure scenario:** Overlay A is RATIFIED_ACTIVE; a pending or rejected overlay B is filed with `supersedes_overlay_id=A`. A is excluded and B is not active, so the bundle hash covers neither and the ratified safety exception silently drops out of the hash that `evaluate_multiplicative_uat_gate` records.

**Suggested fix:** only record a supersession when the superseding overlay is itself `RATIFIED_ACTIVE`.

### ENG-17 — `src/core/systems/open_world_escape_drg.py:122`

- [x] Fixed (compiles; not run) — no matching rule returns `NO_MATCHING_CONSULT_FACTORY_RULE` for every hit policy.

**Problem:** For an escape table whose hit policy is not COLLECT_SET, a state with no matching rule raises instead of returning `NO_MATCHING_CONSULT_FACTORY_RULE`. The non-COLLECT branch calls `evaluate_decision_table_collect`, which delegates to `evaluate_decision_table` and raises `DecisionTableVerificationError` on zero matches, so the `if not matched_rows` branch below is unreachable for those tables.

**Failure scenario:** A brochure escape DRG is compiled with `hit_policy=FIRST` and covers only some input combinations; facts inside the axis domains but matching no row make `evaluate_open_world_consult_factory_drg` throw, failing the turn rather than reporting the escape as not admissible.

**Suggested fix:** catch `DecisionTableVerificationError` here, or filter rules with `r.matches(vec)` for every hit policy and apply the policy to the result.

### ENG-18 — `src/core/systems/quotation_lifecycle_engine.py:321`

- [x] Fixed — an unparseable prior label raises `UNPARSEABLE_PRIOR_REVISION_LABEL` in both fork functions. Tested before/after.

**Problem:** Forking a revision whose label does not match `<prefix><digits>` exactly resets the new label to `R1`. `fork_revision_slot_bound` (and the legacy `fork_revision` at line 396) fall back to `next_num = 1` when the regex does not match, which can duplicate or regress an existing revision label.

**Failure scenario:** Prior revision label is `Rev 3` or `R3-A` with the default prefix `R`; the fork returns `new_revision_label='R1'`, colliding with the original R1 instead of advancing to R4.

**Suggested fix:** raise on an unparseable prior label, or parse the trailing number more tolerantly.

### ENG-19 — `src/core/contexts/platform_operations/model_routing_policy.py:144`  (minor)

- [x] Fixed (compiles; not run) — MINI and NANO are matched as whole tokens, and Tier 1 needs the critic's vendor to differ from both extractors.

**Problem:** The frontier-only slot check rejects any model lineage containing the letters MINI, which includes every GEMINI lineage. `enforce_india_residency_and_pool_isolation` does a raw substring test on the upper-cased `model_family_lineage`. Separately, `verify_orthogonal_extractor_and_critic_bindings` (line 180) reports `CROSS_VENDOR_TIER1` after comparing the critic's vendor only with `vision_primary`, not `compiler_primary`.

**Failure scenario:** A binding with `model_family_lineage='GOOGLE_GEMINI_2_5_PRO'` on `SLOT_2_FRONTIER_VISION_PRIMARY` raises `ValueError` claiming mini/nano weights. With critic and compiler on the same vendor but vision on another, the diversity tier is reported as cross-vendor Tier 1.

**Suggested fix:** match `MINI`/`NANO` as delimited tokens, and require the critic vendor to differ from both extractors for Tier 1.

### ENG-20 — `src/core/systems/formula_expression_engine.py:500`  (minor)

- [x] Fixed (compiles; not run) — exponent 0 gives the dimensionless constant 1 in both the verifier and the evaluator.

**Problem:** Verifying a formula with `POW_INT` exponent 0 over a variable whose domain touches zero crashes with a raw Decimal error. `_check_node_dim_and_interval` computes `iv0[0] ** exp` on the interval endpoints, and `Decimal(0) ** 0` raises `decimal.InvalidOperation`, which is not a `FormulaVerificationError`; `_eval_node_decimal` has the same problem at runtime.

**Failure scenario:** A cartridge formula contains `POW_INT` with `int_exponent=0` on a variable declared with `min_domain_value=0`. `verify_formula_dimensional_and_domain_safety` raises `InvalidOperation`, which callers catching `FormulaVerificationError` do not handle, aborting the compile step instead of reporting a formula diagnostic.

**Suggested fix:** special-case `exp == 0` (reject it, or return the constant 1 with a dimensionless vector) before exponentiating.

## Shared kernel

### KER-01 — `src/core/shared_kernel/identity_and_governance.py:449`  (security)

- [x] Fixed — a profile that overrode a red safety ticket or touched a safety-banned legacy mapping is never Lane 3; it falls to Lane 2. Tested before/after.

**Problem:** A safety-loosening change can be classified into the solo Lane 3 emergency lane. `classify_required_governance_lane` returns Lane 3 whenever `is_emergency_revocation_or_hotfix` and `is_monotone_safety_tightening_only` are both set, without checking contradicting flags such as `overrode_red_safety_ticket` or `touched_safety_banned_legacy_mapping`.

**Failure scenario:** A profile has is_emergency_revocation_or_hotfix=True, is_monotone_safety_tightening_only=True and overrode_red_safety_ticket=True. `verify_three_lane_promotion_signatures` then passes with one SAFETY_APPROVER signature, with no proposer and no distinct-OID check.

**Suggested fix:** require those flags to be False for Lane 3 and fall back to Lane 2 otherwise.

### KER-02 — `src/core/shared_kernel/identity_and_governance.py:596`  (security)

- [x] Fixed (compiles; not run) — every issuance needs a QUOTATION_ENGINEER proposer. The issuance use case already required a permission only that role holds, so this closes the gap in the kernel function itself.

**Problem:** A proposer without the QUOTATION_ENGINEER role can meet the standard issuance authority. With `requires_safety_escalation=False`, `compute_effective_authority_vector_v1` projects a lone SAFETY_APPROVER proposer to (3,0,2), which dominates the (1,0,0) that `issue_frozen_quote_use_case.py` requires.

**Failure scenario:** A principal whose effective roles are only SAFETY_APPROVER calls issue-frozen-quote on a case with no safety escalation and no countersigner. The authority check passes and the quote is issued by someone without AUTHOR_AND_REVIEW_QUOTATIONS.

**Suggested fix:** require QUOTATION_ENGINEER on the proposer for every issuance, or confirm that a permission check upstream already does.

### KER-03 — `src/core/shared_kernel/nda_pii_scrubber.py:24`  (security)

- [x] Fixed — quoted values and `key: value` / JSON forms are now redacted. The colon form applies only to unambiguous secret keys, so prose like `error code: 404` is untouched.

**Problem:** Quoted or colon-separated secrets are not redacted. `_SECRET_KV_RE` requires `=` followed by at least one character that is not a quote, so `password="..."`, `client_secret='...'`, `api_key: ...` and JSON `"password":"..."` never match.

**Failure scenario:** scrub_nda_and_pii_text('login failed password="hunter2" api_key: sk_live_abc') returns the string unchanged, so the password and API key go into Flight Recorder span summaries and advisory prompts.

**Suggested fix:** accept `:` as well as `=`, allow an optional opening quote, and redact up to the closing quote.

### KER-04 — `src/core/shared_kernel/nda_pii_scrubber.py:164`  (security)

- [x] Fixed — keys are scrubbed and capped like values, and the oversize fallback is shrunk by dropping keys, so it is always valid JSON. Tested before/after.

**Problem:** `redact_structural_summary_json` can emit unscrubbed PII and invalid JSON. Mapping keys are copied verbatim (line 132, and `_keys` in the oversize fallback) and never pass through the scrubber, and the fallback is cut with `fallback[:max_bytes]`.

**Failure scenario:** A payload keyed by buyer email, e.g. {'jane.doe@acme.com': {...}}, is written to the trace span with the address intact. An oversize payload with long keys and a small max_bytes returns a JSON string cut mid-token that the consumer cannot parse.

**Suggested fix:** scrub and length-cap keys like values, and shrink the fallback structurally instead of slicing the encoded string.

### KER-05 — `src/core/shared_kernel/pdf_pathology.py:437`  (security)

- [x] Fixed — a page that cannot fit under the pixel cap at the minimum scale raises `RASTER_PAGE_TOO_LARGE_FOR_SAFE_PIXEL_CAP`. Tested before/after.

**Problem:** The raster pixel ceiling can be exceeded for very large pages. `compute_safe_raster_scale_micros_and_dpi` computes a scale that respects `max_safe_pixels`, then raises it back to at least 100_000 micros (0.1x) and 10 DPI.

**Failure scenario:** A hostile PDF declares a 600000 x 600000 pt MediaBox. The capped scale is about 0.01, the floor lifts it to 0.1, and the caller rasterises about 3.6e9 pixels against a 36_000_000 limit, exhausting worker memory.

**Suggested fix:** reject pages whose area cannot fit under the cap at the minimum scale, instead of applying a floor after the cap.

### KER-06 — `src/core/shared_kernel/wall1_commercial_scrubber.py:17`  (security)

- [x] Closed by decision (decided 2026-12-17) — the narrow pattern is kept, and the scrubber already implements it: `Rs 4500`, `Rs. 4,500`, `INR 4500` and `₹4500` are flagged; `RS256`, `RS100`, `RS 485` and FinOps field names are not. `Rs4500` (no space) and field names such as `unit_price_inr` still pass, as accepted. No code change.

**Problem:** Common price forms pass the Wall-1 leak gate. The pattern needs `Rs.` or `Rs` plus whitespace before a digit, and under `re.ASCII` the `\b` anchors treat `_` as a word character, so `Rs500`, `unit_price_inr`, `total_price_usd` and `currency_code` do not match.

**Failure scenario:** contains_wall1_commercial_leak('Rs500 per unit; unit_price_inr=1200') returns False, so `assert_wall1_commercial_free` accepts the text and the price reaches a Wall-1 v1 technical-only surface.

**Suggested fix:** allow `Rs\s*` before a digit with the 485/232/422 lookahead kept, and replace the `\b` anchors with lookarounds that treat `_` as a separator.

### KER-07 — `src/core/shared_kernel/wall1_commercial_scrubber.py:73`  (security)

- [x] Fixed — redaction now removes the whole amount.

**Problem:** Scrubbed text still shows the price. `scrub_wall1_commercial_text` and `redact_wall1_commercial_tokens` substitute only the regex match, which ends at the currency marker or the first digit (`\u20b9`, `\$\s*[0-9]`, `Rs\.\s*[0-9]`), so the rest of the amount survives.

**Failure scenario:** scrub_wall1_commercial_text('Quoted ₹1500 or Rs. 2,50,000') returns 'Quoted [WALL1_COMMERCIAL_REDACTED]1500 or [WALL1_COMMERCIAL_REDACTED],50,000', so the amounts stay readable in spans and prompts that are meant to be commercial-free.

**Suggested fix:** extend the redaction patterns to consume the full numeric amount (digits, commas, decimals, `/-`), or redact with a separate amount-aware pattern.

### KER-08 — `src/core/shared_kernel/worm_ledger.py:268`  (security)

- [x] Fixed — a row is rejected when its notary key belongs to another tenant. No role-scope check: the Postgres adapter does not load `key_role_scope`, and more than one scope signs rows in this ledger. The adapter already filters keys by tenant, so this is defence in depth.

**Problem:** The WORM chain verifier accepts a row signed by any non-compromised key in the map. `verify_worm_ledger_chain_and_signatures` looks the key up by `notary_key_id` and never compares `key_rec.tenant_id` with `row.tenant_id` or checks `key_role_scope`.

**Failure scenario:** `public_keys_by_id` holds a key registered for another tenant, or one with a non-WORKBENCH_GOVERNANCE role scope. A ledger row for tenant A signed with that key verifies, and the report says chain_valid=True.

**Suggested fix:** reject the row when the key's tenant differs from the row's tenant or its scope is not the governance scope; check what `keys_by_id` holds in `pg_worm_notary_adapter.py`.

### KER-09 — `src/core/shared_kernel/optical_metrology_policy.py:537`

- [x] Fixed — the hash is always computed and a declared value that differs is refused. The shipped Techtrol policy still loads. Tested before/after.

**Problem:** A policy block can carry a `policy_sha256` that does not match its contents. `parse_optical_policy_from_dict` takes any non-empty explicit value as-is and only computes the hash when the key is absent.

**Failure scenario:** An operator edits `gibberish_threshold_bps` in a stored policy block and leaves the old `policy_sha256`. The profile loads, and `version_tag` and every provenance record that cites `policy_sha256` name the previous policy while the new thresholds are in force.

**Suggested fix:** always recompute with `compute_optical_policy_sha256(base_kwargs)` and raise when an explicit value differs.

### KER-10 — `src/core/shared_kernel/override_and_epoch_governance.py:204`

- [x] Fixed (compiles; not run) — one-off customer or price concessions no longer count toward the radar, matching the episodic filter. This is a behaviour change worth confirming with the domain owner.

**Problem:** One-off customer or price concessions count toward the K >= 3 radar that nominates catalog rules. `is_observation_eligible_for_implicit_radar` excludes the stock-workaround and brownfield chips but not `ONE_OFF_CUSTOMER_OR_PRICE_CONCESSION`, which the sibling `ADMITTED_EPISODIC_REASON_CHIPS` filter does exclude.

**Failure scenario:** Three settled quotes on different projects by two engineers each carry a one-off concession override. `evaluate_project_deduped_k3_radar` returns admissible_to_steward_inbox=True and the concession is nominated as a reusable catalog rule.

**Suggested fix:** exclude the one-off chip here too, or confirm with the domain owner that repeated one-offs are meant to count.

### KER-11 — `src/core/shared_kernel/pdf_pathology.py:335`

- [x] Fixed — an empty page gives ratio 0 instead of dividing by zero (compiles; not run), and the policy parser refuses a threshold below 1 (tested).

**Problem:** `probe_text_gibberish_signals` divides by zero on an empty page when the policy sets `min_non_ws_chars_signal1` to 0 or below. The sparse-glyph early return is then skipped and `(bad * 10_000) // total` runs with `total == 0`; `parse_optical_policy_from_dict` applies no range check to the field.

**Failure scenario:** A tenant policy has min_non_ws_chars_signal1=0 and a page has a blank or whitespace-only text layer. The call raises ZeroDivisionError and aborts ingestion for the document.

**Suggested fix:** return early when `total == 0`, and validate that the policy value is at least 1.

### KER-12 — `src/core/shared_kernel/primitives.py:508`

- [x] Fixed — keys above 9999 are length-prefixed so they sort in numeric order; four-digit keys are unchanged. Tested before/after.

**Problem:** `LexoRank.from_index` produces keys that sort out of order once the value passes four digits. It formats `(idx + 1) * step` with `:04d`, and keys are compared as strings.

**Failure scenario:** With the default step of 10, from_index(998) gives '9990' and from_index(999) gives '10000'; '10000' < '9990' lexicographically, so line 1000 of a large enquiry sorts before line 2.

**Suggested fix:** pad to a width that covers the maximum line count, or encode the length in the key.

### KER-13 — `src/core/shared_kernel/primitives.py:517`

- [x] Fixed — `between` returns a key strictly between its arguments and raises when none exists. Tested before/after.

**Problem:** `LexoRank.between` can return a key equal to or greater than `right`. When `left.key + '.A'` is not below `right`, it returns `left.key + '.01'` without checking it against `right`.

**Failure scenario:** LexoRank.between(LexoRank('0010'), LexoRank('0010.01')) returns LexoRank('0010.01'), a duplicate of `right`; with right='0010.00' it returns a key greater than `right`. The third insertion at the same position therefore breaks the strict slot ordering.

**Suggested fix:** compute a true midpoint key, or at least assert `left < result < right` and extend the suffix until it holds.

### KER-14 — `src/core/shared_kernel/sourcing_and_valuation_models.py:113`

- [x] Fixed — uses the canonical Wall-1 pattern, so `RS 485` is accepted and `total_price` / `GBP` / `AED` are rejected.

**Problem:** Valid technical notes that mention RS 485 are rejected as currency. `_WALL_ONE_CURRENCY_RE` is a private copy of the Wall-1 regex with `\bRs\s+[0-9]` and no 485/232/422 exemption; it also omits `total_price`, `GBP` and `AED`.

**Failure scenario:** A subvendor offer projection with technical_notes=('Output: RS 485 Modbus RTU',) raises ValueError WALL1_CURRENCY_LITERAL_FORBIDDEN_IN_SUBVENDOR_NOTES, while a note containing 'total_price 4500 GBP' is accepted.

**Suggested fix:** delete the copy and call `assert_wall1_commercial_free` from `wall1_commercial_scrubber`.

### KER-15 — `src/core/shared_kernel/worm_ledger.py:167`

- [x] Fixed in part — keys are ordered by UTF-16 code unit as RFC 8785 requires. Output is byte-identical to before for 27 repo JSON files and 20,000 random structures; only keys mixing characters above U+FFFF with U+E000..U+FFFF order differently. Integers above 2^53 are still written exactly, now documented as a deliberate difference: rejecting them could break payloads already signed.

**Problem:** `canonicalize_jcs_bytes` is not RFC 8785 for all inputs, although signatures and chain digests depend on it matching other implementations. `json.dumps(sort_keys=True)` orders keys by code point, while JCS orders by UTF-16 code unit, and integers above 2^53 are written exactly instead of as ECMAScript numbers.

**Failure scenario:** A decision payload has the keys '\ue000' and '\U00010000'. Python emits '\ue000' first, a conforming JCS library in the browser or verifier emits the surrogate-pair key first, the two SHA-256 digests differ, and the row is reported as PAYLOAD_JCS_TAMPERED.

**Suggested fix:** sort keys by their UTF-16-BE encoding and reject integers outside the safe range.

### KER-16 — `src/core/shared_kernel/identity_and_governance.py:229`  (security, minor)

- [x] Fixed — `auth_age_seconds` must be passed; omitting it raises `AUTH_AGE_SECONDS_REQUIRED`. Both existing constructors already pass it. Tested before/after.

**Problem:** `AuthenticatedPrincipal` treats a missing auth age as a login that happened just now. `auth_age_seconds` defaults to 0, so a caller that omits it produces a principal that passes every `auth_age <= 900` step-up check. The two current constructors pass it explicitly; fix: make the argument required.

**Failure scenario:** A new adapter builds a principal from a token with no `auth_time` claim and omits `auth_age_seconds`. The principal's age is 0 and it can sign Lane 2 and Lane 3 safety seals without re-authentication.

### KER-17 — `src/core/shared_kernel/nda_pii_scrubber.py:67`  (minor)

- [x] Fixed — the URI scrubber runs only on values that look like a URI, and it keeps the fragment (redacting token pairs in it). Tested before/after.

**Problem:** Trace summaries lose text after a `#` in ordinary prose. `_sanitize_value` passes every string through `scrub_uri_query_secrets`, which treats anything containing `?` as a URI and discards the fragment.

**Failure scenario:** The value 'Is the flange OK? see item #3 for details' is recorded as 'Is the flange OK? see item ', so the reference the engineer wrote is gone from the span.

**Suggested fix:** apply the URI scrubber only to values that parse as a URI with a scheme, and keep the fragment after scrubbing it.

### KER-18 — `src/core/shared_kernel/nda_pii_scrubber.py:134`  (security, minor)

- [x] Fixed — a sensitive key's value is replaced by `{"redacted": true}` with no length or digest. Tested before/after.

**Problem:** Redacted secrets are replaced by their exact length and an unsalted SHA-256. `_sanitize_value` writes `bytes` and `sha256` of `str(v)` for every sensitive key, which allows an offline guess-and-compare for short values.

**Failure scenario:** A span input holds {'password': 'hunter2'}. The stored summary carries bytes=7 and sha256('hunter2'), and anyone with trace read access recovers the password from a wordlist.

**Suggested fix:** drop the digest and length for sensitive keys, or use a keyed HMAC with a per-deployment secret.

### KER-19 — `src/core/shared_kernel/nda_pii_scrubber.py:144`  (minor)

- [x] Fixed — set members are sorted before the cap. Tested before/after.

**Problem:** The summary JSON is not deterministic for set values. `_sanitize_value` turns a `set` or `frozenset` into a list in iteration order, which varies between processes for strings, and the 25-item cap then keeps a different subset.

**Failure scenario:** Two workers summarise the same payload containing a set of 30 role names. They emit different lists and different retained members, so span summaries for identical input do not compare equal.

**Suggested fix:** sort set members before capping.

### KER-20 — `src/core/shared_kernel/override_and_epoch_governance.py:343`  (minor)

- [x] Fixed (decided 2026-12-17) — new verdict `REJECTED_PO_GTC_CLAUSE_MISALIGNED` in the kernel, the API enum and the web types. Migration `074_po_reconciliation_gtc_verdict.sql` widens a CHECK constraint or enum on the stored column where one exists. Verdict tested before/after; migration tested on Postgres 16 against five table shapes.

**Problem:** A purchase order rejected for misaligned GTC clauses is reported as technical drift. In `evaluate_po_reconciliation_hyperedges` the `not p3_passed` branch returns `REJECTED_PO_TECHNICAL_DRIFT_REQUIRES_ADDENDUM_FORK`, the same verdict as a P1 failure.

**Failure scenario:** A PO matches the quote technically but changes a GTC clause. The receipt tells the engineer to fork a technical addendum; only the `p3_gtc_and_zero_holds_passed=False` flag shows the real cause.

**Suggested fix:** add a GTC-specific verdict to `PoReconciliationVerdictKind` and return it here.

### KER-21 — `src/core/shared_kernel/telemetry_context.py:13`  (minor)

- [x] Fixed — only version `00` is accepted and only the sampled flag bit is passed on. Tested before/after. Unlike the strict parser, a header with extra flag bits is normalised, not dropped.

**Problem:** `parse_or_mint_w3c_trace_ids` accepts traceparent headers that the W3C spec and the stricter parser in `workflow_trace_contracts.py` reject. Its regex allows any two-hex version, including `ff`, and any flags byte, then re-emits the header as version `00` with the foreign flags.

**Failure scenario:** A client sends 'ff-<32hex>-<16hex>-ff'. This function adopts the trace ID and returns '00-...-ff', while the flight-recorder parser treats the same header as invalid and mints a new trace, so one request is recorded under two trace IDs.

**Suggested fix:** reuse `parse_w3c_traceparent` from `workflow_trace_contracts` so there is one parser.

## Driven adapters: state, security, governance, observability

### DB-01 — `src/adapters/driven/observability/finops_retail_calibrator.py:590`  (security)

- [x] Fixed (compiles; not run) — the probe passes the real `pgaudit.log` value through, in both the probe-function path and the fallback query, so an empty setting fails the check.

**Problem:** The security posture probe reports pgaudit coverage as passing when the extension is installed but logging is not configured. In `probe_live_pg_runtime_security_posture` an empty `pgaudit.log` setting is replaced with `"ddl,role"` whenever the extension exists (same substitution at line 630 in the fallback query).

**Failure scenario:** `CREATE EXTENSION pgaudit` has been run but `pgaudit.log` is unset. The probe returns an empty setting, the adapter substitutes `ddl,role`, and `/api/v1/admin/migrations` shows `passed: true` while no DDL or role changes are audited.

**Suggested fix:** pass the real setting through and let an empty value fail the check.

### DB-02 — `src/adapters/driven/security/microsoft_graph_directory_adapter.py:82`  (security)

- [x] Fixed — an undecodable payload, a missing `tid`, a missing `oid` (when an actor is expected), a missing `scp` or any non-empty `roles` claim is refused. Tested before/after.

**Problem:** The delegated Graph token fences pass when the claim they check is absent, despite the docstring promising rejection. In `validate_delegated_graph_token_claims` an undecodable payload returns early, and missing `tid`, `oid` or `scp` claims skip their checks; `roles` is only rejected when it is a non-empty list.

**Failure scenario:** A token whose payload carries `roles` and no `scp`/`oid` in a shape the checks skip (or any token with a non-JSON middle segment) passes validation and is forwarded to Graph as the bearer, so the actor-mismatch and app-only fences never fire.

**Suggested fix:** fail closed — require a decodable payload, a `tid`, an `oid` when `expected_actor_oid` is given, and an `scp` containing `User.ReadBasic.All`.

### DB-03 — `src/adapters/driven/security/microsoft_graph_directory_adapter.py:296`  (security)

- [x] Fixed (decided 2026-12-17) — `account_enabled` is now true/false/unknown. The directory search reports unknown (null) unless Graph returned the flag, and the grant screen shows "Account status not checked". Type-checks and compiles; not run against Graph.

**Problem:** Disabled directory accounts are returned as enabled and can be offered for role grants. `search_enabled_directory_users_async` does not request or filter on `accountEnabled` (the comment says Graph rejects it under `User.ReadBasic.All`), so `item.get("accountEnabled") is False` never matches and every candidate is built with `account_enabled=True`.

**Failure scenario:** A FINOPS_ADMIN searches for a leaver whose Entra account is disabled. Graph returns the user without `accountEnabled`, the adapter emits the candidate with `account_enabled=True`, and the workbench lets the admin grant a role to a disabled account.

**Suggested fix:** obtain the flag with a permission that allows it, or report the value as unknown rather than hard-coding True.

### DB-04 — `src/adapters/driven/security/pg_principal_and_posture_adapter.py:110`  (security)

- [x] Fixed (compiles; not run) — a suspended principal is not mirrored; a role whose governance binding is not ACTIVE is not re-created; token-sourced rows for roles no longer in the token are deleted; governance-granted rows keep their source label.

**Problem:** The audit mirror re-creates role grants that access governance has revoked, and never removes roles dropped from the token. `sync_principal_audit_mirror` upserts one `user_role_grants` row per JWT role and deletes nothing, whereas `revoke_user_access_async` deletes those rows and sets `users.is_active = FALSE`.

**Failure scenario:** User X is suspended in the workbench, which deletes X's `user_role_grants` rows. X still holds an Entra app role, so the next request that reaches the mirror re-inserts the grant; queries that join `user_role_grants` (tenant governance, catalog studio) list X as a role holder again.

**Suggested fix:** skip the mirror for suspended or fenced principals, and delete `ENTRA_APP_ROLE_JWT` rows for roles no longer present.

### DB-05 — `src/adapters/driven/security/pg_user_access_governance_repository.py:365`  (security)

- [x] Fixed — every cache hit checks the fence row's timestamp in the database (one primary-key read per authenticated request), and a result read before an invalidation is not stored after it. Two-replica scenario tested with a stand-in database before/after.

**Problem:** A revoked or suspended user can keep their roles for up to 60 seconds after revocation. `resolve_principal_roles_and_cutoff_ro_async` caches roles and the revocation fence in a per-process dict, and `invalidate_principal_cache` only clears the replica that ran the revoke; a resolve that read the DB just before the revoke also stores its stale result after the invalidation.

**Failure scenario:** Replica A handles `revoke_user_access_async` for user X and clears its own cache. Replica B still holds X's entry with ACTIVE roles and no fence, so X's requests routed to B are authorised for up to 60 s (up to 300 s if `cache_ttl_seconds` is raised).

**Suggested fix:** skip the cache for the fence read (or check a DB version/LSN on each hit), and do not store a result fetched before a concurrent invalidation.

### DB-06 — `src/adapters/driven/security/weasyprint_ssrf_guard.py:136`  (security)

- [x] Fixed — all start-of-frame markers are checked and a JPEG with no frame header is blocked. Tested before/after.

**Problem:** The JPEG pixel-bomb check can be bypassed, so an oversized image reaches the renderer. In `deny_external_and_file_url_fetcher` only SOF markers 0xC0-0xC3 are inspected, and if the scan loop ends without finding any SOF the payload is accepted.

**Failure scenario:** A `data:image/jpeg;base64,` URI under 2 MiB carries an arithmetic-coded or differential frame (e.g. SOF9, 0xC9) declaring 65535x65535. The loop skips the segment, no exception is raised, and WeasyPrint/Pillow tries to decode about 4.3 gigapixels and exhausts memory in the render process.

**Suggested fix:** treat 0xC5-0xC7, 0xC9-0xCB and 0xCD-0xCF as SOF as well, and raise when no SOF segment is found.

### DB-07 — `src/adapters/driven/state_store/transactional_quote_repo.py:137`  (security)

- [x] Fixed — grant-based commits require a bound notary signature verifier and the full version-vector check. The legacy snapshot branch (no grant) is unchanged.

**Problem:** The WORM commit accepts any 128-hex string as a valid notary signature. `commit_verified_quote_turn_async` only checks the hex shape and that the two halves differ; nothing verifies the Ed25519 signature against the notary public key, and the sidecar's `verify_commit_grant_signature` has no caller anywhere in `src`. The async path also skips the full `state.v_live == commit_grant.expected_v_live` check that the sync method does.

**Failure scenario:** Any in-process caller builds a `GuardrailCommitGrant` with `ed25519_signature_hex='ab'*32 + 'cd'*32`, a matching `snapshot_sha256` and its own `next_v_live`. The adapter writes an S8 frozen turn to the ledger although the notary never checked authority, safety veto or ratified holds.

**Suggested fix:** verify the grant with the notary public key (and the full version vector) before calling `public.commit_verified_quote_turn`.

### DB-08 — `src/adapters/driven/observability/finops_retail_calibrator.py:371`

- [x] Fixed — every page is followed through `NextPageLink` and merged; the fetch stops with an error after 200 pages or on a link to another host. Tested before/after with a fake three-page API.

**Problem:** Rate-card calibration sees only the first page of Azure retail prices. `fetch_azure_retail_prices_inr` issues a single GET and never follows `NextPageLink`, while the three-service filter matches far more meters than one page holds.

**Failure scenario:** The gpt-4.1 or Document Intelligence meters fall on page 2 of the response. `parse_azure_retail_prices_to_rate_cards` finds no match for them, so calibration silently keeps stale rate cards or produces an incomplete set.

**Suggested fix:** loop on `NextPageLink` (with a page cap) and merge `Items` before returning.

### DB-09 — `src/adapters/driven/observability/pg_demand_finops_and_control_room_repository.py:694`

- [x] Fixed (compiles; not run) — a lease reclaimed after its TTL can still be settled, which records its usage event; releasing a reclaimed lease is a no-op. SETTLED and RELEASED still raise.

**Problem:** Settling a tranche lease after its TTL fails, so real spend is never linked to the lease. Any later `acquire_finops_tranche_lease` for the tenant marks overdue leases `EXPIRED_RECLAIMED`, and `settle_or_release_tranche_lease` raises `FINOPS_TRANCHE_LEASE_ALREADY_FINALIZED` for anything not `ACTIVE_LEASED`.

**Failure scenario:** A model call outlasts `tranche_lease_ttl_seconds`. Another request for the same tenant reclaims the lease; when the first call returns and settles, the adapter raises RuntimeError, `settled_usage_event_id` stays NULL, and the caller's turn fails after the paid call has already completed.

**Suggested fix:** allow SETTLED from `EXPIRED_RECLAIMED` (recording the usage event), and reserve the error for SETTLED/RELEASED.

### DB-10 — `src/adapters/driven/observability/pg_workflow_trace_recorder.py:286`

- [x] Fixed — a trace with any ERROR span lists as ERROR; otherwise the non-OK status is shown. The SQL expression was run on Postgres 16 before/after.

**Problem:** Traces that contain a failed span are listed with status OK. `list_traces_ro_async` aggregates with `MAX(CASE WHEN s.status_code <> 'OK' THEN s.status_code ELSE 'OK' END)`, a text MAX, and 'OK' sorts above 'ERROR', 'CONFLICT_409' and 'ABSTAINED'.

**Failure scenario:** A trace has five OK spans and one ERROR span. The CASE yields 'OK' and 'ERROR', MAX returns 'OK', and the diagnostics list shows `root_status_code='OK'` while `error_code` is populated; only RATE_LIMITED ever outranks OK.

**Suggested fix:** aggregate by severity, e.g. `COALESCE(MAX(s.status_code) FILTER (WHERE s.status_code <> 'OK'), 'OK')`.

### DB-11 — `src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:422`

- [x] Fixed (compiles; not run) — the daemon row is locked before the hourly count, so parallel calls are counted one at a time.

**Problem:** The sync-daemon hourly file limit can be exceeded under concurrency. `check_and_increment_daemon_rate_bucket_async` reads the 60-minute SUM and then upserts the bucket in a READ COMMITTED transaction with no row or advisory lock, so parallel calls all see the same count.

**Failure scenario:** A daemon at 499 of 500 files sends ten uploads in parallel. Each transaction reads 499, passes `cur_cnt + delta > hourly_limit`, and increments; the bucket ends at 509 and all ten are allowed.

**Suggested fix:** take `SELECT ... FOR UPDATE` on the `platform_sync_daemons` row (or an advisory xact lock per daemon) before the SUM.

### DB-12 — `src/adapters/driven/platform_ops/pg_platform_ops_and_daemon_repository.py:1152`

- [x] Fixed (compiles; not run) — the request is locked and must exist, belong to the case and be PENDING; the extension uses the request's revision. The router returns 404, 422 or 409. The audit pin is still written before these checks, so a refused approval leaves a pin behind.

**Problem:** Approving a case FinOps extension never checks the request it claims to approve. `approve_case_finops_extension_async` inserts the extension and then sets `request_status = 'APPROVED'` by `request_id` alone, without requiring PENDING status or a matching `quote_case_uuid`, and it attaches the extension to the newest revision instead of the request's `revision_label`.

**Failure scenario:** The approval POST is retried (or sent twice) with the same `request_id`. Two rows land in `demand_case_finops_extensions`, so the case cap rises by twice the approved delta; a rejected request, or one for a different case, is likewise flipped to APPROVED.

**Suggested fix:** lock the request row, require PENDING and the same case, reuse its revision label, and reject a repeat. The router at `ops_platform_router.py:876` adds no such check.

### DB-13 — `src/adapters/driven/security/pg_user_access_governance_repository.py:243`

- [x] Fixed (compiles; not run) — the WAL position is read in a separate transaction after the write has committed, in all four places.

**Problem:** The WAL LSN returned from grant, countersign and revoke is taken before the transaction commits, so it is lower than the commit record's LSN. `_read_committed_wal_lsn_in_cur` runs `pg_current_wal_lsn()` inside the still-open `tenant_scoped_tx`.

**Failure scenario:** The caller passes the returned LSN to `wait_for_wal_lsn_fence` on a replica. The replica has replayed up to that LSN but not the commit record, the fence returns True, and the follow-up read does not see the new binding or revocation.

**Suggested fix:** read the LSN after the transaction block exits, or have the caller fence on an LSN captured post-commit.

### DB-14 — `src/adapters/driven/state_store/pg_proposal_issuance_repository.py:424`

- [x] Fixed (compiles; not run) — the exports pack requires a frozen snapshot row for that revision, instead of the proposal version counter or the stage.

**Problem:** The frozen-snapshot gate on the exports pack only blocks when both conditions fail. `load_rendered_exports_pack_ro_async` raises `OFFER_EXPORTS_REQUIRE_FROZEN_S8_SNAPSHOT` only if `v_prop < 1` and the stage is not S8/S10, so a revision at any earlier stage passes once `v_proposal >= 1`.

**Failure scenario:** A revision has `v_proposal = 1` from an earlier issuance and has since moved back to a pre-S8 stage. The check passes and the latest rendered PDF/DOCX/XLSX are zipped and returned as the offer exports for a revision that is not currently frozen.

**Suggested fix:** check whether the intent is `or`; if `v_proposal >= 1` is meant to imply a frozen snapshot, say so, otherwise require the stage as well.

### DB-15 — `src/adapters/driven/state_store/postgres_demand_calibration_repository.py:269`

- [x] Fixed by refusing (decided 2026-12-17) — the repository no longer returns whole-pipeline run scores as calibration samples; it raises `CALIBRATION_SAMPLES_NOT_SLOT_SPECIFIC`. The fit now uses a cohort manifest when one is given, before trying the samples port. Per-slot sample storage does not exist yet. Tested before/after.

**Problem:** Every model slot is calibrated on the same samples. `load_exogenous_calibration_samples_ro_async` discards `model_slot_name`, `model_weight_epoch`, `cohort_provenance_kind` and the manifest URI and returns the tenant's latest 200 `demand_uat_evaluation_runs` rows as `(dev55_weighted_3warrant_bps, gate_passed)` pairs.

**Failure scenario:** A PAVA map is fitted for slot B at a new weight epoch. The repository returns UAT aggregate scores produced under slot A and older epochs, the fit passes its ECE gate on unrelated data, and the signed map is then applied to slot B's confidences.

**Suggested fix:** filter by the requested slot, epoch and cohort (or load the cohort manifest), or fail when they cannot be honoured.

### DB-16 — `src/adapters/driven/state_store/postgres_demand_job_queue_adapter.py:1410`

- [x] Fixed (compiles; not run) — one definition remains. Running jobs of an older epoch become SUPERSEDED_IN_FLIGHT with a progress event; queued and retry-pending ones are CANCELLED as before.

**Problem:** Older-epoch RUNNING demand jobs are never superseded on an addendum, and no JOB_SUPERSEDED_IN_FLIGHT progress events are written. `supersede_in_flight_jobs_async` is defined twice in `PostgresDemandJobQueueAdapter` (lines 935 and 1410); the second silently replaces the first and only cancels QUEUED/FAILED_RETRYABLE rows with no event.

**Failure scenario:** An addendum bumps preemption_epoch while a job from the old epoch is RUNNING. `fork_quote_revision_use_case` calls the method with `min_active_preemption_epoch=`, which reaches the second definition; the RUNNING job keeps its lease, finishes and completes against stale input, and clients polling progress never see a supersession event. Any caller using the first signature's `new_preemption_epoch=` keyword gets a TypeError.

**Suggested fix:** delete or rename one definition and make the surviving one cover RUNNING rows and emit the progress event.

### DB-17 — `src/adapters/driven/state_store/postgres_demand_uat_airlock_repository.py:294`

- [x] Fixed in part (compiles; not run) — the scorecard write locks the request and requires it to be still running, so only the first worker to finish records a result. Still open: there is no heartbeat or reclaim cap, so a run over 15 minutes is still started a second time.

**Problem:** A UAT evaluation that runs longer than 15 minutes is handed to a second worker, and both can write a scorecard. `claim_next_queued_demand_uat_request_async` reclaims `RUNNING_IN_AIRLOCK` rows after 900 s with no heartbeat, lease token or attempt cap, and `record_airlocked_uat_scorecard_worm_async` inserts the run and overwrites the request status without checking `worker_execution_id` or current status.

**Failure scenario:** Worker A claims a request and takes 20 minutes. At minute 15 worker B reclaims it. Both finish and call `record_airlocked_uat_scorecard_worm_async`: two WORM runs exist for one request (or B fails on a unique key after doing the paid work), and the request status is whichever wrote last, e.g. COMPLETED_PASS over COMPLETED_GATE_BLOCKED.

**Suggested fix:** add a heartbeat or lease token, fence the scorecard write on the claiming worker, and cap reclaims.

### DB-18 — `src/adapters/driven/state_store/postgres_technical_sourcing_adapter.py:288`

- [x] Fixed — `IBR` must be a whole token (and not `NON-IBR`), and a blank clause value no longer counts as set. Helper tested in isolation; the adapter itself needs a database.

**Problem:** Quotes get two extra weeks of statutory witness lead time for clauses that have nothing to do with witnessing. `resolve_technical_sourcing_async` treats any deontic clause whose key contains the substring "IBR" as an IBR witness clause, and "CALIBRATION" contains "IBR"; an empty clause value also counts as true.

**Failure scenario:** An RFQ carries a clause with key `CALIBRATION_CERTIFICATE_REQUIRED = YES`. `"IBR" in key_up` is true, `global_witness_adder_weeks` becomes 2, every group's governing min/max weeks rise by 2, and a buyer delivery cap can then trigger a spurious Loop A backtrack.

**Suggested fix:** match IBR as a whole token (or only via `_WITNESS_CLAUSE_KEYS`) and treat blank values as not set.

### DB-19 — `src/adapters/driven/state_store/postgres_technical_sourcing_adapter.py:346`

- [x] Fixed — no warning while another ACTIVE certificate has more than the warning window left. Helper tested in isolation.

**Problem:** A family with a valid certificate can still be flagged with a certificate warning. The loop over `certs_by_family` stops at the first certificate that is not ACTIVE or is near expiry, in whatever order the query returned rows, without checking whether another ACTIVE, in-date certificate covers the family.

**Failure scenario:** Family X has a superseded 2023 certificate with status EXPIRED and its 2026 replacement with status ACTIVE. The EXPIRED row comes back first, `oem_cert_expiry_warning` is set to "status is EXPIRED", and the warning is carried into the sourcing resolution for the quote.

**Suggested fix:** warn only when no ACTIVE certificate with enough validity exists for the family (and add an ORDER BY).

### DB-20 — `src/adapters/driven/state_store/transactional_quote_repo.py:133`

- [x] Fixed in part (compiles; not run) — the legacy branch raises when no WAL position comes back and applies the signature format rule to the snapshot's signature. It has no commit grant, so there is no payload hash to compare.

**Problem:** The legacy branch of `commit_verified_quote_turn_async` reports success with LSN `0/0` when the commit function returned nothing, and it skips the grant checks the main branch enforces. When `commit_grant` is None and a snapshot is supplied, the Ed25519 signature format check and the payload SHA-256 comparison are never run, and `str(lsn or "0/0")` hides a None from `persist_verified_rfq_turn_to_database`.

**Failure scenario:** `public.commit_verified_quote_turn` returns NULL (for example an OCC no-op). The adapter returns `"0/0"`, the caller treats the turn as committed, and a later `wait_for_wal_lsn_fence` with `0/0` passes immediately and reads the previous turn.

**Suggested fix:** raise when the LSN is empty, and apply the same signature and hash validation on this path.

### DB-21 — `src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:213`

- [x] Fixed (compiles; not run) — the debounce is stamped only after a successful start request, and the call returns False when no request was made.

**Problem:** A failed job wakeup suppresses its own retry, and a wakeup that was never sent is reported as sent. `request_debounced_job_start_async` (and the sync twin at line 265) records `_last_kick_by_key` before the ARM POST, so an exception leaves the debounce armed; both return True when no resource id or credentials are configured and nothing was posted.

**Failure scenario:** ARM returns 429 on `jobs/start`. `raise_for_status` raises after the timestamp is stored, so a retry inside the 10 s debounce window returns False without calling ARM and the queued jobs wait for some later, unrelated kick.

**Suggested fix:** stamp the debounce only after a successful POST and return False when no request was made.

### DB-22 — `src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1465`

- [x] Fixed (compiles; not run) — matched by UUID or epoch code, and the recall fails if no epoch is revoked. Open: the ledger upsert still replaces the family's previous recall payload.

**Problem:** A safety recall can be recorded without revoking the bad epoch. `record_family_safety_recall` only runs the `EMERGENCY_SAFETY_REVOKED` update when `bad_epoch_id` is exactly 36 characters, so an epoch code (which the rollback method in the same class accepts) is skipped silently; the ledger upsert also overwrites the previous recall payload for the family.

**Failure scenario:** A safety approver recalls family FT-200 passing the epoch code of the bad epoch. The policy row is written, the UPDATE is skipped, and the epoch keeps `revocation_mode` unset. A later recall of the same family for another epoch replaces the first payload, so the first bad epoch is no longer recorded.

**Suggested fix:** resolve epoch codes as well as UUIDs, raise when no epoch row is updated, and append rather than replace recall entries.

### DB-23 — `src/adapters/driven/tenant_governance/pg_tenant_governance_repository.py:1513`

- [x] Fixed (compiles; not run) — the target is resolved and locked first; an unknown or safety-revoked target leaves the live epoch untouched and returns `rollback_applied: false` with a `rollback_blocked_reason`.

**Problem:** A rollback to an unknown epoch leaves the tenant with no active cartridge epoch, and a rollback to a safety-revoked epoch silently un-revokes it. `execute_warm_ring_epoch_rollback` first deactivates every active epoch, then activates the target; when the second UPDATE matches no row the transaction still commits and only `rollback_applied: false` is returned, and the activation sets `revocation_mode = NULL` unconditionally.

**Failure scenario:** A steward submits `target_epoch_id` with a typo in the epoch code. The first UPDATE marks the live epoch inactive and `ROLLED_BACK`, the second updates 0 rows, the transaction commits, and every reader of the active epoch for that tenant finds none.

**Suggested fix:** look up and lock the target first, raise if it is missing or `EMERGENCY_SAFETY_REVOKED`, and only then swap the flags.

### DB-24 — `src/adapters/driven/observability/pg_finops_ledger_adapter.py:261`  (minor)

- [x] Fixed (compiles; not run) — a replay returns the stored row's event id.

**Problem:** On an idempotent replay the returned ledger record carries the wrong event id. `record_usage_pulse_autocommit` reads the existing row's `usage_event_id` on conflict but discards it and returns `pulse.usage_event_id`, which was never stored.

**Failure scenario:** A worker retries a call with the same `idempotency_call_key` and a fresh `usage_event_id`. The returned record names the new id, and a caller that passes it on (for example as `settled_usage_event_id`) references a ledger row that does not exist.

**Suggested fix:** return `existing[0]` when the insert was a no-op.

### DB-25 — `src/adapters/driven/security/pg_token_revocation_repository.py:111`  (minor)

- [x] Fixed — the tenant purge is bounded by the batch limit. The DELETE was run on Postgres 16.

**Problem:** `batch_limit` is ignored when purging one tenant's expired revocations. `purge_expired_revocations` applies `eff_limit` only on the all-tenant path; the tenant path deletes and returns every expired row in a single statement.

**Failure scenario:** A tenant has several hundred thousand expired rows and the sweeper calls with `batch_limit=5000`. The DELETE removes and RETURNs all of them in one transaction and can run into the transaction's statement timeout, so nothing is purged.

**Suggested fix:** bound the tenant DELETE with the same limit (for example via a `ctid IN (SELECT ... LIMIT %s)` subquery).

## Driven adapters: catalog, cartridges and normative packs

### CAT-01 — `src/adapters/driven/cartridge_store/postgres_tenant_cartridge_registry_adapter.py:595`  (security)

- [ ] Partly fixed (decided 2026-12-17) — the single-tenant fallback now logs `CARTRIDGE_REGISTRY_UNBOUND_TENANT_FALLBACK` with the caller, once per call site. Still open: fix the callers the logs show, then remove the fallback. Tested before/after.

**Problem:** With no tenant execution context bound, the registry serves whichever single tenant happens to be cached. `_active_snapshot` returns `next(iter(self._snapshots_by_tenant.values()))` when exactly one snapshot exists, despite the class promising zero cross-tenant bleed.

**Failure scenario:** Only tenant A has been hydrated since startup. A background job for tenant B runs without a bound context and calls `get_all_families()` or `get_runtime_policies()`, receiving tenant A's catalog and policies. Once a second tenant hydrates, the same call starts raising `KeyError`.

**Suggested fix:** raise when `get_current_tenant_execution_context()` is `None`, and make callers use `for_tenant()`.

### CAT-02 — `src/adapters/driven/catalog_ingestion/sandbox_runner.py:204`  (security)

- [x] Fixed — on Linux the parser child exits with code 98 before reading the file when the syscall filter is not active, and the parent reports `SECCOMP_NOT_ENFORCED_CHILD_REFUSED_TO_PARSE`. A host that cannot have the filter (for example ARM) must set `QUOTATION_SANDBOX_ALLOW_NO_SECCOMP=1` to parse without it. Gate logic tested; not run on a Linux host.

**Problem:** The parser child runs with no syscall filter whenever seccomp cannot be installed, and nothing stops it. `install_unprivileged_seccomp_no_net_no_exec_filter` returns False on non-x86_64 Linux, on a missing libc or on a failed `prctl`, and the child goes on to parse the untrusted file. The parent copies `seccomp_enforced` into its result, but no code in `src` ever checks it.

**Failure scenario:** The service is deployed on arm64 Linux nodes. Every hostile PDF is parsed by a child that can open sockets and exec, and all results are accepted as if sandboxed.

**Suggested fix:** have the child exit non-zero on Linux when the filter is not active, or have the parent reject results where `seccomp_enforced` is False.

### CAT-03 — `src/adapters/driven/catalog_ingestion/sandbox_runner.py:431`  (security)

- [x] Fixed — every file name from the child's manifest is resolved inside the output directory; absolute paths, `..` and symlinks raise `SandboxOutputEscapeError`. Tested before/after.

**Problem:** The parent process trusts file names written by the sandboxed parser child into manifest.json and reads them with no containment check, so a compromised child can make the unsandboxed parent read arbitrary host files. It happens in `_read_envelope_outputs` (`unlocked_pdf_file`), and again at lines 504 and 508 (`png_file`, `fontless_raster_pdf_file`), 668-669 (carved images, email attachments) and 1300 (`pdf_file`).

**Failure scenario:** A hostile PDF exploits pdfium inside the child and writes manifest.json with `"unlocked_pdf_file": "/proc/self/environ"` or `"../../../app/.env"`. The parent, which holds the credentials the sandbox was meant to withhold, reads that file and returns it as `unlocked_pdf_bytes` or page PNG bytes, which are then persisted or sent downstream.

**Suggested fix:** resolve each path and reject it unless it is inside `out_dir` (reject absolute paths, `..` and symlinks) before reading.

### CAT-04 — `src/adapters/driven/cartridge_store/bundle_archive_adapter.py:1135`

- [x] Fixed — a slot rebuilt from database rows has no bundle files, so no local retriever is returned for it (the caller already handles that). Rollback to such a slot is still allowed: in the database-backed deployment every slot is of this kind. Tested before/after.

**Problem:** `get_active_retriever_for_tenant` crashes with `KeyError` for any warm-ring slot that was hydrated from PG rows instead of mounted from a bundle. `hydrate_warm_ring_from_sealed_epochs` creates slots with `extracted_entries={}` (line 1072) and marks one active, and `LocalMmapBundleRetrievalAdapter.__init__` then indexes `extracted_entries["families_ontology.json"]`. `rollback_to_warm_epoch` can also point the active epoch at such an empty slot.

**Failure scenario:** The process restarts and the warm ring is hydrated from `supply_cartridge_epochs` rows. `tenant_governance_and_finops_use_case.py:1804` calls `get_active_retriever_for_tenant(tenant_id)` and gets `KeyError: 'families_ontology.json'` instead of a retriever or `None`.

**Suggested fix:** return `None` or lazily remount from WORM when `extracted_entries` is empty, and refuse rollback to an unmounted slot.

### CAT-05 — `src/adapters/driven/cartridge_store/pg_partition_retrieval_adapter.py:340`

- [x] Fixed — the embedding adapter raises `EmbeddingRateLimitError` on 429 and `EmbeddingTransportUnavailableError` on transport errors and 500/502/503/504, so retrieval falls back to lexical search. Other statuses (401, 404) still fail loudly. The two error types moved to the port module. Tested before/after.

**Problem:** The dense-embedding fallback to lexical-only retrieval never triggers on rate limits or network failures. `retrieve_candidates` catches only `TimeoutError`, `EmbeddingRateLimitError` and `EmbeddingTransportUnavailableError`, but nothing in `src` raises the two custom errors: `AzureFoundryEmbeddingBatchAdapter` raises plain `RuntimeError` for any non-200 (`azure_foundry_embedding_adapter.py:216`) and lets httpx exceptions propagate.

**Failure scenario:** Azure returns HTTP 429 during a live quote retrieval. The adapter raises `RuntimeError("AZURE_FOUNDRY_EMBEDDING_HTTP_ERROR:429")`, it is not caught, and the whole retrieval request fails instead of degrading to the lexical/graph profile with a `fallback_reason`.

**Suggested fix:** have the embedding adapter map 429 and httpx transport/timeout errors to these exception types, or widen the except clause.

### CAT-06 — `src/adapters/driven/cartridge_store/pg_partition_retrieval_adapter.py:424`

- [x] Fixed (decided 2026-12-17) — a lens row no longer puts scope tags into the family allowlist. A family carries the market scope tags of its active source slices and is shown when at least one tag is accepted by the lens (not excluded, and equal to the required tag or `GLOBAL_ALL`). Rule and SQL lookup tested; the full retrieval call was not run. The in-memory bundle retrieval path does not apply scope tags.

**Problem:** A market-channel lens loaded from the database puts its scope tag into the family-code allowlist. `allowed_family_codes=frozenset({req_tag})` and `excluded_family_codes=frozenset(excl_tags)` hold scope tags, but `is_family_visible_under_market_lens` compares them against family codes. Every other constructor in the repo passes `{"*"}` or real family codes.

**Failure scenario:** A query arrives with `market_channel_code="EXPORT"`, the lens is not preloaded, and its DB row has `required_whitelist_scope_tag='EXPORT_GLOBAL'`. `allowed_fams` becomes empty because no family is named `EXPORT_GLOBAL`, so `fuse_family_grouped_rrf` returns zero candidates for every query on that channel.

**Suggested fix:** use `frozenset({"*"})` here and apply the scope-tag filter through the scope-tag fields.

### CAT-07 — `src/adapters/driven/cartridge_store/postgres_tenant_cartridge_registry_adapter.py:492`

- [x] Fixed (compiles; not run) — the material-wide limit is the highest limit among the material's fluid bands, or none when any band has no limit. It no longer depends on which fluid sorts first. This is still derived from fluid data; a real material table would be better.

**Problem:** A material's maximum operating temperature is taken from whichever chemical species sorts first. While hydrating isocorrosion bands ordered by `species_id`, the first band seen for a material sets `MaterialPropertyNode.max_operating_temp_c` to that band's fluid-specific `t_max_c`, and later bands are ignored.

**Failure scenario:** SS316 has bands for `ACETIC_ACID` (t_max 60) and `WATER` (t_max 400). The material node gets `max_operating_temp_c = 60`, so any consumer of `get_material_nodes()` rejects SS316 above 60 °C for every fluid, or accepts too high a limit when the first species is a benign one.

**Suggested fix:** do not derive a material-wide limit from a fluid-specific band, or source it from a material table.

### CAT-08 — `src/adapters/driven/cartridge_store/postgres_tenant_cartridge_registry_adapter.py:533`

- [x] Fixed — one policy per domain: the `ALL_MARKETS` row wins, otherwise the most recently updated scoped row. Ordering run on PostgreSQL 16. Market-specific policies are still not applied per market by this snapshot.

**Problem:** Runtime policy hydration keys the result by `policy_domain` only, while the table is unique on `(tenant_id, policy_domain, market_profile_scope)` (see the upserts in `pg_supply_governance_and_brake_repository.py:589`). Rows are read `ORDER BY updated_at_utc DESC` and each later row overwrites the earlier one, so the least recently updated scope wins and all other scopes are dropped.

**Failure scenario:** A tenant has `VERTICAL_PACK_RUNTIME_BINDINGS` rows for slugs `boiler` (updated today) and `marine` (updated last year). `get_runtime_policies()` returns only the stale `marine` payload for that domain, so the newly ratified boiler binding, or one of two `SAFETY_RECALL_LEDGER` family entries, is invisible to quoting.

**Suggested fix:** key by `(domain, scope)` or merge per scope, and make precedence explicit.

### CAT-09 — `src/adapters/driven/catalog_compiler/pg_epoch_release_repository.py:1028`

- [x] Fixed (compiles; not run) — the seal requires the build to be `DRAFT_ROLLING` and raises `EPOCH_SEAL_BUILD_NOT_ROLLING_DRAFT` before the active epoch is touched.

**Problem:** Sealing an epoch does not check that the build exists or is still the rolling draft. `commit_sealed_catalog_epoch` updates `supply_compilation_builds` with no rowcount or `build_state = 'DRAFT_ROLLING'` guard, then deactivates the current epoch and inserts the new active one regardless.

**Failure scenario:** A retry or a stale client passes a `build_id` that was already promoted, or one that does not exist for the tenant. With a missing build, the active epoch now points at a build with no grammars and the clone `INSERT ... SELECT` creates no new `DRAFT_ROLLING` build, so the tenant has no draft workspace. With an already-sealed build, a second `DRAFT_ROLLING` clone appears and the many `LIMIT 1` draft lookups pick one arbitrarily.

**Suggested fix:** add the state predicate, check `cur.rowcount == 1`, and raise before touching `supply_cartridge_epochs`.

### CAT-10 — `src/adapters/driven/catalog_compiler/pg_epoch_release_repository.py:1390`

- [x] Fixed — each coupling follows its own matrix row to that row's copy (rows paired by position in the same content order). Run on PostgreSQL 16: one clone instead of two for a model code shared by an active and an inactive row.

**Problem:** Cloning barrier couplings into the next rolling build can duplicate or cross-attach them. The clone joins the new OEM matrix rows on `(family_code, variant_partition_key, oem_model_code)` only, and matrix rows are copied including inactive ones, so several rows can share one model code.

**Failure scenario:** A family has an active and an inactive matrix row for model `X100`. After sealing, each `X100` coupling is inserted twice in the new build, once per matching matrix row, and the count doubles again on each further seal.

**Suggested fix:** map old to new `oem_row_id` one-to-one, for example by joining through the source row and `row_sha256`.

### CAT-11 — `src/adapters/driven/catalog_compiler/pg_rule_graph_adapter.py:382`

- [x] Fixed (compiles; not run) — the outbox key uses the upsert's ledger event id, so every recorded change emits one event, and the stored `cert_id` is read back with `RETURNING` and used in the event.

**Problem:** Certificate changes can silently fail to emit `STATUTORY_CERT_CHANGED`. The outbox idempotency key is `sha256(tenant|cert_uuid|lifecycle_status)` with `ON CONFLICT DO NOTHING`, so any later upsert of the same certificate with the same status is dropped. When the caller's `cert_id` is not 36 characters, a fresh `uuid4()` is signed into the WORM pin and the key, while the `ON CONFLICT` update keeps the stored row's original `cert_id`.

**Failure scenario:** An ACTIVE certificate is renewed with a new `valid_until_date`, or its `covered_families` are narrowed. The key equals the one from the first ACTIVE upsert, the outbox insert is skipped, and downstream consumers never re-evaluate the affected families. A second revoke after re-activation is dropped the same way.

**Suggested fix:** include the WORM event id or a hash of the changed fields in the key, and read the real `cert_id` back with `RETURNING`.

### CAT-12 — `src/adapters/driven/catalog_guild/pg_guild_checkpoint_repository.py:284`

- [x] Fixed — a completed run keeps its status. Run on PostgreSQL 16.

**Problem:** A completed guild run can be flipped back to `IN_PROGRESS`. The upsert into `supply_slice_guild_runs` in `stamp_step_checkpoint` sets `run_status = EXCLUDED.run_status` unconditionally, and the checkpoint fence allows an equal lease token.

**Failure scenario:** After `S4_CRITIC_AGENT_5` marks the run `COMPLETED_COMMITTED_REGIME_1`, an at-least-once redelivery re-stamps an earlier step with the same lease token. The run row becomes `IN_PROGRESS` while `completed_at_utc` stays set, and anything polling `run_status` treats the slice as unfinished.

**Suggested fix:** keep the completed status once set, for example with a `CASE` on the existing `run_status`.

### CAT-13 — `src/adapters/driven/catalog_guild/pg_guild_checkpoint_repository.py:392`

- [x] Fixed (compiles; not run) — the stored `edge_id` is returned, and an unknown link mode raises `UNKNOWN_CROSS_SLICE_LINK_MODE`.

**Problem:** Confirming a cross-slice join edge can return an `edge_id` that does not exist. `save_confirmed_cross_slice_join_edge` generates a new UUID, but on conflict the existing row is updated and keeps its own id, and the function still returns the new one. An unrecognised `link_mode` is also silently replaced with `G2_ARCHETYPE_B_SYSTEM_JOIN` at line 344.

**Failure scenario:** A steward re-confirms an existing host/target edge. The response carries a fresh `edge_id`, and a follow-up `get_cross_slice_join_edge_by_id_async` or revoke with that id finds no row. A typo in `link_mode` creates a confirmed system-join edge that nobody asked for.

**Suggested fix:** add `RETURNING edge_id` and reject unknown link modes.

### CAT-14 — `src/adapters/driven/catalog_guild/pg_guild_checkpoint_repository.py:453`

- [x] Fixed (compiles; not run) — raises `NO_DRAFT_ROLLING_BUILD_FOR_SAFETY_ENVELOPE_COSIGN` when there is no rolling build, and stores the variant key upper-cased (`ROOT` when blank) as the readers expect.

**Problem:** A family safety-envelope cosign can be signed and stored where no reader will find it. When the tenant has no `DRAFT_ROLLING` build, `build_uuid = uuid4()` invents a build id that is notarised and inserted. `variant_partition_key` is also stored exactly as given, while `get_family_escape_envelope_meta_async` and `has_custom_engineering_signoff_async` look it up with `.strip().upper()`.

**Failure scenario:** A safety approver cosigns family `LG-200` with variant `root` right after an epoch seal that left no draft build. The row is written with a random `build_id` and variant `root`. The lookup for `ROOT` returns nothing, so the cosign appears missing, or the insert fails on a foreign key after the notary key row was already written.

**Suggested fix:** raise when no rolling build exists and normalise the variant key on write.

### CAT-15 — `src/adapters/driven/catalog_guild/pg_guild_checkpoint_repository.py:534`

- [x] Fixed in part (compiles; not run) — the reader now recognises the row the signoff writes (`TIER_2_CUSTOM_ENGINEERING_HOLD_SIGNED`, active), and the stored `feature_id` is returned. The signing user is still not persisted: the table's columns are not defined in this repository, so no column was guessed.

**Problem:** A saved custom-engineering hold signoff is never recognised as a signoff. `save_custom_engineering_hold_signoff` inserts into `supply_invited_custom_features` without setting `critic_verified`, and no Python code in `src` ever sets it, while `has_custom_engineering_signoff_async` (line 708) requires `critic_verified = TRUE`. The insert also uses `ON CONFLICT DO NOTHING`, yet returns a new `feature_id` and the actor as if the row was written, and `actor_oid` is not persisted.

**Failure scenario:** A steward signs a custom-engineering hold for `LG-200`. The API returns success with a `feature_id`, but `has_custom_engineering_signoff_async` still returns False, unless an unrelated safety-envelope approval exists for that family, in which case it returns True without any signoff.

**Suggested fix:** write the flag the reader expects, persist the actor, and return the stored row via `RETURNING`.

### CAT-16 — `src/adapters/driven/catalog_guild/pg_guild_checkpoint_repository.py:594`

- [x] Fixed in part (compiles; not run) — check results are written only as the caller reports them under `verification_by_family`, default not passed, and no `GENERIC` family row is invented. The only caller (`guild_compilation_use_case.py`, E2 backfill) reports nothing and also passes a hard-coded all-clear promotion gate, so it now writes no verification rows; wiring real check results there is still open.

**Problem:** Guild artifact persistence records verification results that were never computed. `persist_guild_compilation_artifacts` writes `check_c4_reachable_pass`, `check_c8_type_drg_pass` and `verified_c3_c8` as literal TRUE, with a payload of `{"verified_c4_c8": true}`, for every family, and defaults to a family named `GENERIC` and `cad_simulation = {"verified": true}` when the payload is empty. `guild_slice_extractor_adapter.py:107` hardcodes the same flag.

**Failure scenario:** A guild run fails before the C4/C8 checks, or the payload has no `family_codes`. The repository still upserts DRG and CAD rows marked as passed, including a `GENERIC` row, and a later promotion gate that reads these columns sees a verified family.

**Suggested fix:** take the check outcomes from the caller's payload and refuse to write when they are absent.

### CAT-17 — `src/adapters/driven/catalog_ingestion/sandbox_runner.py:362`

- [x] Fixed — on cancellation the child is killed and the scratch directory removed. Tested before/after.

**Problem:** Cancelling a sandboxed parse leaves the child process running and the scratch directory, which holds the customer's document, on disk. `_exec_async_child` kills the child only on `TimeoutError`, and `scratch_dir` reaches the callers' `finally` cleanup only through the return value of `_spawn_child_command`. A spawn failure after `mkdtemp` leaks the directory the same way.

**Failure scenario:** An HTTP client disconnects while `render_pdf_units_isolated` is awaiting `proc.communicate()`. `CancelledError` propagates, the callers' `scratch_dir` is still `None`, and `/tmp/qbox_*/input_ro.pdf` plus the child stay behind. Repeated cancellations fill `/tmp` and pile up CPU-bound orphan parsers.

**Suggested fix:** wrap the body in `try/finally` (or catch `BaseException`) that kills the process and removes the scratch directory.

### CAT-18 — `src/adapters/driven/catalog_stewardship/pg_supply_governance_and_brake_repository.py:617`

- [x] Fixed (compiles; not run, needs a database) — the bad epoch is matched by UUID or epoch code and the ratification fails if no epoch is revoked. The safety-delta check now recognises `EMERGENCY_SAFETY_REVOKED`.

**Problem:** A ratified safety recall can leave the bad epoch active. The epoch is revoked only when `bad_epoch_id` is exactly 36 characters, and the UPDATE's rowcount is never checked, so an epoch code or a wrong UUID records the recall ledger entry and ratifies the proposal without revoking anything. Separately, line 934 checks `revocation_mode == "SAFETY_RECALLED_HARD_STOP"`, a value nothing in the repo writes (the writers use `EMERGENCY_SAFETY_REVOKED`).

**Failure scenario:** A safety approver countersigns a recall whose `bad_epoch_id` is the epoch code `E7-2026-11`. The proposal becomes RATIFIED, but `supply_cartridge_epochs.revocation_mode` is unchanged and the registry keeps hydrating and quoting from the recalled epoch.

**Suggested fix:** resolve the epoch by id or code, fail the transaction when no row is updated, and align the mode constant.

### CAT-19 — `src/adapters/driven/catalog_stewardship/pg_supply_governance_and_brake_repository.py:793`

- [x] Fixed (compiles; not run) — selects `source_build_id`, the column every other reader and the INSERT use. No schema file exists to confirm against.

**Problem:** The epoch safety-delta query selects a column `build_id` from `supply_cartridge_epochs`, but every other reader and the only INSERT (`pg_epoch_release_repository.py:1047`) use `source_build_id`. `compute_epoch_safety_delta_ro_async` will therefore fail with an undefined-column error on every call.

**Failure scenario:** Any caller asks for the safety delta between two epochs. PostgreSQL raises `column "build_id" does not exist`, the read transaction aborts, and the safety-delta report is never produced.

**Suggested fix:** select `source_build_id`; no schema file is in the repo, so confirm against the migration.

### CAT-20 — `src/adapters/driven/ground_truth_parser/reference_offer_docx_parser.py:207`

- [x] Fixed — the first reference in the document is kept. Tested before/after.

**Problem:** The offer reference code is overwritten by any later slash-separated token in the document. The pattern `[A-Z]{2,8}/[A-Za-z0-9/\-]+` is applied to every paragraph and every table cell (line 226), and each hit replaces `ref_code`.

**Failure scenario:** A reference offer starts with `SBEM/Q/1234-A` and a later table cell reads `IBR/NON-IBR` or `BSP/NPT`. The parsed ground truth carries `IBR/NON-IBR` as its reference code.

**Suggested fix:** keep the first match only, or anchor the pattern to the reference line.

### CAT-21 — `src/adapters/driven/normative_packs/pg_layered_normative_pack_adapter.py:1293`

- [x] Fixed — with a release repository only slugs with an active, ledger-verified PostgreSQL binding resolve; ledger-only resolution remains for callers without a repository. Tested before/after. A tenant whose bindings exist only in the ledger gets no pins until the binding rows exist.

**Problem:** A tenant's pack binding can resolve to a version that PostgreSQL no longer has active. After matching active PG bindings against WORM events, `query_verified_tenant_pack_specs_ro_async` adds the first WORM binding seen for every slug not yet resolved, so a slug with no active PG binding, or whose active binding's WORM id is not in the returned rows, still gets a pin.

**Failure scenario:** A tenant's `marine` binding is superseded with no replacement. `list_active_pack_bindings_in_pg_ro_async` returns nothing for `marine`, but the fallback loop re-adds the last ratified `marine` binding from WORM history, and the tenant keeps loading that pack.

**Suggested fix:** when `release_repo` is given, resolve only slugs with a verified active PG binding, and check the row order that 'first seen' relies on.

### CAT-22 — `src/adapters/driven/normative_packs/pg_layered_normative_pack_adapter.py:1359`

- [x] Fixed in part (compiles; not run) — a failed or timed-out read and an unverifiable pin raise `TenantPackPinsUnresolvedError` (the loader lets it through). On the owner event loop the function still cannot wait: it now serves the last resolved pins and refreshes in the background, but the first call for a tenant in a process still gets no pins (logged). A full fix resolves pins before entering synchronous code.

**Problem:** Tenant pack pin resolution fails open to "no pins", so the loader silently uses the unpinned default pack version. `_resolve_for_tenant` returns `()` when called on the owner event loop, on any exception and on the 5 s timeout; line 1347 drops any pin whose pack fails verification; and `pack_loader_adapter.py:591` swallows resolver errors the same way.

**Failure scenario:** A tenant is pinned to `boiler@1.0.0` and the on-disk default is `1.1.0`. A quote runs in a coroutine on the owner loop, or the PG pool is slow for 5 s. `_resolve_tenant_bound_semver` gets no pins, `_resolve_pack_directory` returns the slug root, and the quote is computed with 1.1.0 safety and standards tables with no error.

**Suggested fix:** distinguish "no pins" from "could not resolve" and raise in the second case, or resolve pins asynchronously before entering sync code.

### CAT-23 — `src/adapters/driven/cartridge_store/bundle_archive_adapter.py:355`  (minor)

- [x] Fixed — the first definition is removed; the live one validates the URI on the local path. With a vault bound the blob name is derived from the tenant and bundle hash. Tested before/after.

**Problem:** `persist_worm_bundle_to_blob_vault_async` is defined twice in `CartridgeBundleArchiveAdapter`, and the second definition at line 611 silently replaces the first. The first one's URI validation and tenant-isolation check never run, and the live version ignores `blob_uri` when a vault is bound.

**Failure scenario:** A caller passes `blob_uri='blob://other-container/../x'`. The validation that would raise `INVALID_WORM_BUNDLE_BLOB_URI` is dead code, the bundle is stored under a derived name, and the returned URI differs from the `worm_bundle_blob_uri` already written into the lockfile by `build_bundle_from_cartridge_dir`.

**Suggested fix:** delete one definition and keep the validation that is intended.

### CAT-24 — `src/adapters/driven/catalog_guild/foundry_model_router_adapter.py:399`  (minor)

- [x] Fixed — a missing slot raises `LookupError` naming the slot. Tested before/after.

**Problem:** The residency overview crashes with an opaque error when a tenant's bindings lack one of the expected slots. `get_residency_and_quota_overview` and the self-test use `next(...)` with no default for the supply and demand slot lookups, and a `StopIteration` inside a coroutine surfaces as `RuntimeError`.

**Failure scenario:** A tenant has DB bindings but no active `SLOT_4_PROACTIVE_REASONING_COMPILER` row in the supply pool. The Control-Room overview call fails with `RuntimeError: coroutine raised StopIteration` and gives no hint which slot is missing.

**Suggested fix:** use `next(..., None)` and raise a named `LookupError` for the missing slot.

### CAT-25 — `src/adapters/driven/catalog_ingestion/llm_triage_adapter.py:504`  (minor)

- [x] Fixed (compiles; not run) — all seven quarantine returns that lacked them now pass the deployment name and trace id.

**Problem:** Most quarantine results from the LLM triage call lose their trace id and deployment name. Inside the retry loop in `propose_triage`, the `_quarantined_llm_proposal` calls for transport errors, HTTP errors, malformed envelopes, truncation, refusal and failed repairs omit `model_deployment_name` and `w3c_trace_id`, while the auth-failure and final fall-through paths pass them.

**Failure scenario:** The Foundry endpoint returns HTTP 429. The quarantined proposal is stored with no trace id, so the triage failure cannot be correlated with the request that carried the `traceparent` header.

**Suggested fix:** pass both arguments on every quarantine return.

## Driven adapters: document intake, OCR, blob vault, rendering

### DOC-01 — `src/adapters/driven/document_intake/document_intake_airlock.py:251`  (security)

- [x] Fixed — hidden and very-hidden sheets are scanned for commercial headers; any hit quarantines the workbook as `WALL1_INTERNAL_COSTING_HIDDEN_SHEET`, because neither promotion nor chiral redaction touches hidden sheets. Detection tested on generated workbooks; the BIFF8 (.xls) branch and the quarantine branch itself only compile.

**Problem:** Workbooks that keep prices on a hidden sheet pass the Wall-1 costing check and are promoted unredacted. `_inspect_spreadsheet_columns` skips every sheet whose `sheet_state != 'visible'` (and line 269 for XLS), so commercial headers there never count toward `comm_cols`.

**Failure scenario:** An .xlsx with a visible technical schedule and a hidden 'Costing' sheet with 'Unit Price'/'Margin' columns yields `comm_cols=0`, falls through to step 9, and the full raw bytes are written to `demand-rfq-sanitized` as `ADMITTED_CLEAN_TECHNICAL`. The chiral redactor also preserves hidden sheets intact (chiral_spreadsheet_parser.py:234).

**Suggested fix:** scan hidden sheets for commercial headers too, and quarantine (or redact) when they are found.

### DOC-02 — `src/adapters/driven/document_intake/document_intake_airlock.py:537`  (security)

- [x] Fixed — the internal-costing text check runs before the annotated-revision admit, and only reviewer markup subtypes count as buyer markup (form widgets and popups no longer do). Counter tested on generated PDFs; the reordered branch only compiles. A costing PDF with a real sticky note and no ERP marker in its text is still admitted.

**Problem:** Any PDF with a single non-link annotation is admitted before the internal-costing text check runs. The `buyer_markup_annots >= 1` branch promotes and returns at line 537, ahead of the `erp_markers in pdf_sample_text` quarantine at line 552, and the counter includes every non-`/Link` subtype (form widgets, popups, sticky notes).

**Failure scenario:** An internal ERP costing export saved as PDF with one sticky note or form field (and no costing token in its filename) is returned as `ADMIT_BUYER_ANNOTATED_REVISION` and copied to the sanitized container, never reaching `WALL1_INTERNAL_COSTING_PDF_TEXT`.

**Suggested fix:** run the ERP/costing text check before the annotated-revision admit, and count only real markup subtypes.

### DOC-03 — `src/adapters/driven/blob_vault/azure_blob_vault_adapter.py:170`

- [x] Fixed — "already exists" and "not found" answers pass straight through the breaker with no retry and no failure count. Tested before/after on the extracted breaker with stand-in exception classes.

**Problem:** Duplicate content-addressed writes are treated as transport failures by the blob circuit breaker. `BlobCircuitBreaker.call` does not exclude azure `ResourceExistsError`, so `put_claim_check_blob`'s `upload_blob(overwrite=False)` is retried three times with backoff and adds three consecutive failures per duplicate.

**Failure scenario:** Two workers store the same already-existing blob concurrently. The shared failure counter reaches 4, the breaker raises BlobCircuitOpenError instead of the handled ResourceExistsError, and all breaker-guarded blob writes fail for 20 seconds. Even a single duplicate re-sends the full payload three times.

**Suggested fix:** re-raise ResourceExistsError (and ResourceNotFoundError) without retrying or counting.

### DOC-04 — `src/adapters/driven/blob_vault/azure_blob_vault_adapter.py:516`

- [x] Fixed — same change as DOC-03.

**Problem:** Re-uploading content that already exists is retried and counted as a transport failure, and can trip the circuit breaker. `put_claim_check_blob` relies on catching `ResourceExistsError` for idempotency, but `BlobCircuitBreaker.call` does not list it among deterministic errors, so each duplicate upload makes three attempts with back-off and adds three consecutive failures.

**Failure scenario:** Two concurrent calls store the same already-present blob; their interleaved failures reach `failure_threshold=4`, the breaker raises `BlobCircuitOpenError` (not caught by `except ResourceExistsError`), and all blob I/O on that adapter is refused for 20 s.

**Suggested fix:** add `ResourceExistsError` (or all 4xx `HttpResponseError`s) to the breaker's pass-through exceptions.

### DOC-05 — `src/adapters/driven/blob_vault/azure_blob_vault_adapter.py:938`

- [x] Fixed (compiles; not run, needs Azure storage) — the staging blob is deleted only when the upload itself is bad (digest mismatch, empty, oversize, rejected content). Transient failures leave it for a retry; staging blobs from abandoned commits are left to the 24-hour quarantine lifecycle rule in `infra/azure/container-apps.bicep`.

**Problem:** A transient storage error during SAS commit destroys the client's uploaded file. `stream_rehash_and_promote_quarantine_sas_blob` deletes the staging blob in a blanket `except Exception`, which also covers download timeouts, throttling, user-delegation-key fetch failures and a failed `set_http_headers` after a successful copy.

**Failure scenario:** A daemon uploads a 240 MiB catalog via SAS and calls sas-commit. `upload_blob_from_url` returns 503 ServerBusy, the staging blob is deleted, and retrying the commit fails with blob-not-found, so the whole file must be uploaded again.

**Suggested fix:** delete staging only for BlobDigestIntegrityError / BlobOversizeStreamError and leave it in place for retryable errors.

### DOC-06 — `src/adapters/driven/blob_vault/claim_check_vault.py:76`

- [x] Fixed (compiles; not run) — every path returns `(claim_check_uri, sha256_hex)`; the fallback branch and the airlock caller were the two that disagreed. The port now documents the order.

**Problem:** `store_claim_check_artifact` returns its two strings in a different order depending on the injected vault. The delegated path returns the Azure adapter's `(claim_check_uri, sha256_hex)` (azure_blob_vault_adapter.py:1111), while the fallback path at line 96 returns `(sha256_hex, claim_check_uri)`; callers disagree too (`doc_sha256, claim_uri = ...` at document_intake_airlock.py:1091 vs `uri, _sha = ...` at technical_proposal_exporter.py:210).

**Failure scenario:** container.py wires `ClaimCheckArtifactVaultAdapter(blob_vault=<AzureBlobClaimCheckVaultAdapter>)` into `DocumentIntakeAirlockAdapter`. The airlock then gets `doc_sha256='blob://demand-rfq-sanitized/...'` and `claim_uri='<64 hex>'`, so artifact IDs, SHA dedup and `claim_check_blob_uri` are all swapped; with a vault lacking the sync method, the proposal exporter instead stores a SHA as the document URI.

**Suggested fix:** pick one order in `ArtifactBlobVaultPort`, make both branches and the Azure bridge return it, and align every caller.

### DOC-07 — `src/adapters/driven/document_intake/document_intake_airlock.py:150`

- [x] Fixed — default PO/WO and QTN patterns need a word boundary after the keyword and a digit in the reference. Tested before/after. Tenants whose cartridge supplies its own patterns (techtrol does) are unaffected by the defaults.

**Problem:** The default PO/WO title-block regex matches ordinary English words, so almost any document is treated as a prior-order repeat and skips offer sealing. `\b(?:P\.?O\.?|W\.?O\.?|...)\s*...([A-Z0-9/_-]{3,32})` under IGNORECASE matches 'Power', 'would', 'working', 'point'; the same default is duplicated at line 870, and the default QTN regex at lines 147/861 likewise matches 'quotation for'.

**Failure scenario:** A tenant's own offer PDF containing 'Power supply 24V' sets `has_po_wo_repeat=True` (line 603), so QTN title sealing and offer-marker sealing are skipped and the current quote is admitted as `ADMIT_TECHNICAL_EVIDENCE`. Post-OCR, line 719 returns `VERIFIED_ADMITTED` for a scanned drawing whose title block reads 'QTN NO 1234 ... POWER'.

**Suggested fix:** require a separator or a digit-bearing reference after the PO/WO/QTN keyword (and a word boundary after it).

### DOC-08 — `src/adapters/driven/document_intake/document_intake_airlock.py:1043`

- [x] Fixed — ISO dates are tried first and both patterns are digit-anchored. Tested before/after.

**Problem:** ISO dates in filenames are parsed as the wrong date. `_extract_effective_timestamp` tries the DMY regex `(\d{2})[._-](\d{2})[._-](\d{2,4})` first with `re.search`, which matches inside `2026-08-15` as `26-08-15`, so the ISO branch at line 1054 is never reached for such names.

**Failure scenario:** `RFQ_2026-08-15.pdf` yields `effective_timestamp_utc = 2015-08-26 12:00` instead of 2026-08-15; `2026-08-31` becomes 2031-08-26, so artifact recency/authority ordering is wrong.

**Suggested fix:** try the ISO pattern first, or anchor the DMY pattern with `(?<!\d)` / `(?!\d)`.

### DOC-09 — `src/adapters/driven/ocr/azure_doc_intelligence_adapter.py:162`

- [x] Fixed — the unit comes from the header that supplied the value (`x-ms-retry-after-ms` in ms, `Retry-After` in seconds). Tested before/after. The existing 15 s cap still applies, so `Retry-After: 60` waits 15 s per attempt.

**Problem:** Throttling back-off from Azure Document Intelligence is cut to a fraction of a second. `_parse_retry_after_seconds` decides the value is in milliseconds when the string 'ms' appears in any header name, and Azure responses always carry `x-ms-*` headers, so a `Retry-After` in seconds above 50 is divided by 1000.

**Failure scenario:** A 429 with `Retry-After: 60` and `x-ms-request-id` present gives `60/1000 = 0.06`, clamped to 0.2 s; the three attempts fire within about half a second, all get 429, and the batch fails.

**Suggested fix:** divide by 1000 only when the value was actually read from `x-ms-retry-after-ms`.

### DOC-10 — `src/adapters/driven/proposal_renderer/delimited_portal_turnaround_writer.py:131`

- [x] Fixed — `int` and `Decimal` values are written as-is; only strings are formula-escaped. Tested before/after on the extracted formatter.

**Problem:** Negative numbers written to a portal CSV come out as text with a leading apostrophe. `_format_csv_cell_value` stringifies `int`/`Decimal` values and then runs them through `escape_spreadsheet_formula_cell`, which prefixes anything starting with `-` or `+` with `'`.

**Failure scenario:** A write spec with `value=Decimal('-40')` (minimum temperature) or `-20` produces the cell `'-40` in the turnaround file; the buyer portal reads a string instead of a number, and `owasp_escaped_cells_count` is inflated.

**Suggested fix:** skip formula escaping for `int`/`Decimal` values (they cannot be formulas) and escape only `str` inputs.

## Sync client

### SYNC-01 — `clients/platform_sync/Install-QuotationDemandSyncTask.ps1:41`

- [x] Fixed (not run; no PowerShell here) — both installers trim trailing slashes from the watch folder and reject a bare drive root.

**Problem:** A watch directory given with a trailing backslash installs a scheduled task that fails on every run. The task argument string wraps `$WatchDir` in plain double quotes, so `C:\Sync\` becomes `"C:\Sync\"` and the C runtime reads `\"` as a literal quote, swallowing `--base-url` into the path. The same line is in `Install-QuotationSupplySyncTask.ps1`.

**Failure scenario:** Run the installer with `-WatchDir C:\Sync\` (what tab completion produces). The inline preflight passes because PowerShell passes the argument natively, but the registered task starts Python with watch-dir `C:\Sync" --base-url https://gw`, which exits 2 'Watch directory does not exist' every 2 minutes and never syncs.

**Suggested fix:** trim trailing backslashes from `$WatchDir` (or double them) before building `-Argument`.

### SYNC-02 — `clients/platform_sync/platform_sync.py:160`

- [x] Fixed — an unreadable file is skipped with a message and the scan continues. Tested end to end against a fake gateway, before/after.

**Problem:** A single unreadable file aborts the whole sync run with a traceback. `hash_file_fd_pinned` calls `os.open` with no OSError handling and `scan_watched_directory` does not catch it either, so a sharing violation or a file deleted between `os.walk` and open propagates out of `main`.

**Failure scenario:** On Windows a user has `watch\RFQ-9\bom.xlsx` open in Excel, or a virus scanner holds a lock. `os.open` raises PermissionError, the scheduled task exits non-zero, and no other file in the folder is synced until the lock is released.

**Suggested fix:** catch OSError around the open in the scan and skip that candidate; `read_file_bytes_verified` is already covered by the callers' `except Exception`.

### SYNC-03 — `clients/platform_sync/platform_sync.py:646`

- [x] Fixed — a non-JSON answer or a read error becomes a `RuntimeError`, so the batch is dead-lettered. Tested before/after.

**Problem:** A non-JSON 200 response or a read timeout crashes the run instead of dead-lettering the batch. `_http_json_request` only converts HTTPError/URLError to RuntimeError, so `json.loads` ValueError and TimeoutError/ConnectionResetError from `resp.read()` escape, and the preflight callers at lines 769 and 891 catch only RuntimeError.

**Failure scenario:** A proxy or WAF returns an HTML page with status 200 for the preflight POST. JSONDecodeError propagates through `_sync_demand_plane` and `main`, the process dies with a traceback, and the remaining packets are neither attempted nor dead-lettered.

**Suggested fix:** also wrap ValueError and OSError in `_http_json_request`.

### SYNC-04 — `clients/platform_sync/platform_sync.py:747`

- [x] Fixed — a named packet folder keys on watch-folder name plus packet-folder name, so it always maps to one case. Loose files in the watch root still key on content. Tested before/after. Two machines syncing same-named folders under one tenant now share a case.

**Problem:** One packet folder can produce a different idempotency key on each run or chunk, so it may be split across several quote cases. `packet_idempotency_key` is derived from the SHA list of the current pending chunk rather than from the folder identity, so it changes after a partial failure, when a file is added, or across 200-file chunks.

**Failure scenario:** Folder `RFQ-77` holds 3 files and one upload fails. On the next run only that file is pending, the key hash differs, and preflight returns or creates a different `quote_case_uuid`, so the late file lands in a second case titled `RFQ-77`.

**Suggested fix:** derive the key from a stable packet identity such as the folder name plus plane or root id; check how `daemon_preflight_packet_async` maps keys to cases.

### SYNC-05 — `clients/platform_sync/platform_sync.py:796`

- [x] Fixed — the stream upload sends `X-Relative-Path`, `X-Original-Filename` and the inferred MIME type; names that are not header-safe (non-ASCII) go through the SAS lane instead. Tested before/after.

**Problem:** Every demand file of 25 MiB or less uploaded by the sync daemon loses its filename, relative path and MIME type. The stream call sends only `Content-Type: application/octet-stream` and `X-Content-Sha256`, while `daemon_ingest_stream` (quotation_rfq_router.py:2367-2373) reads `X-Relative-Path` / `X-Original-Filename` and otherwise falls back to `packet-<sha12>.bin` under `daemon/`.

**Failure scenario:** The daemon syncs `RFQ-123/spec.pdf` (2 MiB). The server records it as `daemon/packet-ab12cd34ef56.bin` with type application/octet-stream, so extension- and MIME-based routing misclassifies it and engineers see anonymous .bin artifacts.

**Suggested fix:** send `X-Relative-Path`, `X-Original-Filename` and the inferred MIME type from the client.

### SYNC-06 — `clients/platform_sync/platform_sync.py:914`

- [x] Fixed — only `SKIP_ALREADY_COMMITTED` and `REPROCESS_SERVER_CACHED_NO_UPLOAD` are watermarked; blocked files are dead-lettered; in-flight, unknown and unlisted files stay pending. Tested before/after. Files wrongly watermarked by earlier runs are not un-marked.

**Problem:** The supply sync permanently marks files as synced that were never uploaded. Any disposition other than UPLOAD_REQUIRED (including ATTACH_IN_FLIGHT_JOB and BLOCKED_PREVIOUSLY_SECURITY_REJECTED) is recorded with `mark_synced`, and lines 977-980 do the same for every candidate the server response does not mention.

**Failure scenario:** Run 1: check-hashes creates a job for X.pdf and the SAS PUT fails. Run 2: check-hashes returns ATTACH_IN_FLIGHT_JOB for the orphaned job, the client watermarks X.pdf and never uploads it again. Likewise a 200 response with an empty body or no `decisions` watermarks the whole batch of up to 200 files.

**Suggested fix:** watermark only on SKIP_ALREADY_COMMITTED / REPROCESS_SERVER_CACHED_NO_UPLOAD, leave in-flight and unlisted files pending, and dead-letter blocked ones.

### SYNC-07 — `clients/platform_sync/Install-QuotationDemandSyncTask.ps1:36`  (minor)

- [x] Fixed — the CLI runs the connection test before the dry-run return, so the installers' preflight really tests the connection. Tested before/after.

**Problem:** The installer's connection check never runs. It calls the CLI with `--init-plane-lock --test-connection --dry-run`, but `main` in platform_sync.py returns at the `--dry-run` branch (line 1061) before it reaches `--test-connection` (line 1073). The same line is in `Install-QuotationSupplySyncTask.ps1`.

**Failure scenario:** The gateway URL is mistyped or the daemon credentials are missing. The installer prints DRY_RUN_OK and registers the task, and every scheduled run then exits 3 with nobody watching.

**Suggested fix:** drop `--dry-run` from the preflight call, or evaluate `--test-connection` before the dry-run return.

## Infrastructure

### INF-01 — `infra/azure/container-apps.bicep:81`

- [x] Fixed (not compiled; no Bicep CLI here) — the prod parameter file reads `ENTRA_CLIENT_ID` and `ALLOWED_SPA_CORS_ORIGIN` from the environment, so the deployment fails when they are unset.

**Problem:** A deployment using only `container-apps.prod.bicepparam` produces a gateway that cannot start. `entraClientId` and `allowedSpaCorsOrigin` default to `''` and the prod param file sets neither, but `validate_required_cloud_workload_env("workbenchGateway")` requires `ENTRA_CLIENT_ID` and `ALLOWED_SPA_CORS_ORIGIN` to be non-empty.

**Failure scenario:** `az deployment group create -p container-apps.prod.bicepparam` succeeds. The gateway then raises `FATAL_CLOUD_CONFIG_MISSING: workload=workbenchGateway missing required env vars: ALLOWED_SPA_CORS_ORIGIN, ENTRA_CLIENT_ID` in lifespan startup, fails the startup probe and crash-loops.

**Suggested fix:** add both to the prod bicepparam via `readEnvironmentVariable(...)`, or drop the defaults so the deployment fails instead of the container.

### INF-02 — `infra/azure/foundry-southindia.bicep:61`

- [x] Fixed as a documentation correction (decision 2026-12-17: global processing is acceptable) — the template header no longer claims Regional Standard and states which deployments may process data outside India; the `o4-mini` deployment name is kept, with a comment that it runs gpt-5-mini. Open follow-up: the model router still records every deployment as `REGIONAL_STANDARD` / `INDIA`, and bills this deployment on the o4-mini rate card and model version.

**Problem:** The Foundry template is documented as India 'Regional Standard' but deploys several models with the `GlobalStandard` SKU, which can process prompts outside India. This affects `dep-demand-live-gpt41-mini` (line 61), `dep-demand-live-gpt41` (78) and the three supply-batch GPT deployments. `dep-supply-batch-o4-mini-southindia` also deploys `gpt-5-mini`, not o4-mini.

**Failure scenario:** RFQ and buyer document content sent to the live demand deployments is inferenced in a non-India region, while the architecture header and the slot metadata (`azure_geography`) say processing stays in `southindia`.

**Suggested fix:** use the regional `Standard` or `DataZoneStandard` SKU if residency is required, otherwise correct the header and the deployment name.

### INF-03 — `src/adapters/driven/catalog_guild/foundry_model_router_adapter.py:135`

- [ ] Partly fixed (decided 2026-12-17) — the reasoning-escalation binding now records the real model (gpt-5-mini, 2025-08-07) and is costed at the full gpt-4.1 rate as a marked placeholder (`GPT5_MINI_PLACEHOLDER_RATE_CARD_ID`), so spend is over-counted, not under-counted. Still open: add the real gpt-5-mini rate card when prices are known; the five global deployments are still recorded as `REGIONAL_STANDARD` / `INDIA`.

**Problem:** The model router's bindings do not match what the Foundry template deploys. Every binding records `deployment_sku="REGIONAL_STANDARD"` and `azure_geography="INDIA"`, but five deployments use the `GlobalStandard` SKU. The `dep-supply-batch-o4-mini-southindia` binding also records lineage `OPENAI_O4_MINI`, version `2025-04-16` and the o4-mini rate card, while the deployed model is `gpt-5-mini` `2025-08-07`.

**Failure scenario:** The confidential-data routing policy (`ALLOWED_CONFIDENTIAL_SKUS` in `model_routing_policy.py`) accepts these slots because of the recorded label, although their prompts may be processed outside India. Usage on the reasoning-escalation slot is costed at o4-mini prices, so FinOps totals and budget checks for that slot are wrong.

**Suggested fix:** record the real SKU for the global deployments and decide whether the confidential-data policy allows it; add a gpt-5-mini rate card with the real prices and point the slot at it.

## Web frontend

### WEB-01 — `web/src/components/WorkflowTraceXRayDrawer.tsx:153`  (security)

- [x] Fixed — selecting a trace clears the shown detail, and a response for a trace that is no longer selected is dropped. Type-checks; not run in a browser.

**Problem:** The trace detail on screen can belong to a different trace than the one selected, so break-glass reveals and eval captures are sent to the wrong trace. `loadDetail` sets `selectedTraceId` immediately but has no stale-response guard and does not clear `detail` on failure, so a slower or failed fetch leaves the previous trace's witnesses displayed.

**Failure scenario:** Operator clicks trace A then trace B. B's detail returns first and A's arrives later (or B's fetch fails), so A's witnesses are shown under B. `Break-Glass Reveal Prompt` then posts to `/traces/B/raw-prompt-reveal` with a `witness_id` from A, writing the audited justification against the wrong trace.

**Suggested fix:** clear `detail` when selection changes and ignore responses whose trace id is no longer the selected one.

### WEB-02 — `web/src/screens/control_plane/ControlPlaneOperationsView.tsx:657`  (security)

- [x] Fixed — the revoke request sends exactly the ticked roles; with none ticked and suspension off the confirm button is disabled. Suspension is now its own explicit choice and revokes every role. Type-checks; not run in a browser.

**Problem:** Unchecking every role in the Revoke Access sheet revokes all of the user's roles and suspends them, instead of blocking the action. `effectiveRevokeRoles` falls back to `revokeTarget.roles` whenever `selectedRevokeRoles` is empty, so the `effectiveRevokeRoles.length === 0` disable check can never be true and `fullSuspend` becomes true.

**Failure scenario:** Target holds CATALOG_STEWARD and QUOTATION_ENGINEER. Admin unchecks both boxes while deciding, types a reason and clicks confirm: the request sends both role codes with `suspend_all_access: true`, so the user loses every role and all sessions.

**Suggested fix:** use `selectedRevokeRoles` directly for multi-role targets and disable the confirm button when it is empty.

### WEB-03 — `web/src/screens/control_plane/ControlPlaneOperationsView.tsx:3042`  (security)

- [x] Fixed — every guarded control-plane action stopped for identity verification is run again once the sign-in is fresh, so the revocation is no longer dropped. Type-checks; not run in a browser.

**Problem:** A revocation submitted with a stale sign-in is silently dropped, yet the admin is led through identity verification as if it would proceed. The revoke sheet closes itself right after calling `onRevokeUserAccess`, while `runWithStepUpGuard` in `ControlPlaneShell.tsx` (line 256) only opens the step-up sheet and returns without recording a pending action. The same pattern affects Queue Limits (2798), Edit Routing (2883), Connect Folder (3190) and the Spend ceiling and case-exception sheets.

**Failure scenario:** Admin signed in 20 minutes ago clicks `Revoke & Suspend Immediately` for a departing user: the sheet closes, `Verify Identity to Continue` appears, the admin verifies, and no POST to `/ops/users/{oid}/revoke` is ever sent. The user keeps access and the typed reason is lost, with no error shown.

**Suggested fix:** keep the sheet open until the guarded action resolves, or store the action in `pendingAfterStepUpRef` and replay it after re-auth.

### WEB-04 — `web/src/api/client.ts:822`

- [x] Fixed — `apiFetchJson` no longer accepts `ifNoneMatch` (no caller used it), and a successful response with no body returns null data instead of throwing. Type-checks; not run in a browser.

**Problem:** `apiFetchJson` can return `null` typed as `T`, and it rejects successful empty responses. It accepts `ifNoneMatch`, but on 304 `apiFetchJsonWithMeta` returns `data: null`, which is cast with `result.data as T`; separately, line 629 calls `response.json()` on every 2xx, so a 204 or empty body throws.

**Failure scenario:** A caller passes `ifNoneMatch` to `apiFetchJson`, the server answers 304, and the caller dereferences the result (`res.packs`) and crashes with a TypeError. A POST endpoint that answers 204 surfaces as a SyntaxError banner even though the server committed the change, inviting a duplicate retry.

**Suggested fix:** drop `ifNoneMatch` from `apiFetchJson` or throw on 304 there, and return null data for 204/empty bodies in the meta variant; check which endpoints return 204.

### WEB-05 — `web/src/api/client.ts:993`

- [x] Fixed — the batch progress request aborts after 20 s, so the poller's next tick is armed. Type-checks; not run in a browser.

**Problem:** One hung progress request freezes the batch poller. `fetchPlatformBatchProgressWithEtag` calls `fetch` directly with no timeout and without the cold-wake retry in `apiFetchJsonWithMeta`, and `executePollTick` only re-arms its timer after the request settles.

**Failure scenario:** The gateway scales to zero or a proxy holds the connection open during a poll. The promise never settles, no timer is armed, no error is shown, and the strip stays on GEAR_1 with stale counts until a visibility/online event aborts and restarts it.

**Suggested fix:** route it through `apiFetchJsonWithMeta` (as the demand poller does) or add an abort timeout.

### WEB-06 — `web/src/api/client.ts:2008`

- [x] Fixed — the file name is percent-encoded and the template upload route decodes it (`header_text_codec.py`). Decoder tested; upload not run end to end.

**Problem:** Uploading a corporate template whose filename contains non-Latin-1 characters fails before any request is sent. `postUploadCorporateTemplate` puts `params.file.name` straight into the `X-Original-Filename` header, and `fetch` throws a TypeError for header values outside ISO-8859-1. The sibling upload at line 1068 already encodes its path header.

**Failure scenario:** Steward uploads `प्रस्ताव_टेम्पलेट.docx` or a name containing an en dash or curly quote: `fetch` throws that the value cannot be converted to a ByteString, and the Stationery Studio shows a generic `UPLOAD_ERROR` card for a valid file.

**Suggested fix:** send `encodeURIComponent(params.file.name)` and decode it on the server.

### WEB-07 — `web/src/api/demandRfqApi.ts:349`

- [x] Fixed — the relative path (per segment) and file name are percent-encoded; the stream route decodes them and validates the decoded path, rejecting encoded and double-encoded traversal. Decoder tested; upload not run end to end. The sync client and the daemon and PO upload routes are unchanged.

**Problem:** Demand RFQ files whose name or folder path contains non-Latin-1 characters cannot be uploaded through the gateway lane. `postDemandStreamArtifact` puts `params.relativePath` and `params.file.name` raw into `X-Relative-Path` and `X-Original-Filename`, and `fetch` rejects header values outside ISO-8859-1 with a TypeError. The supply uploader at `client.ts:1068` encodes the same header with `encodeURIComponent`.

**Failure scenario:** An engineer drops `टेंडर दस्तावेज़.pdf` or `Spec – Rev “B”.pdf` (en dash, curly quotes) on Screen 1, or uploads it as an RFI reply on Screen 3. `fetch` throws before any request is sent, the item is marked FAILED with a cryptic 'Failed to execute fetch ... non ISO-8859-1 code point' message, and on Screen 3 the remaining files in the loop are skipped.

**Suggested fix:** percent-encode both headers here and decode on the server (check the server contract).

### WEB-08 — `web/src/auth/pkceOidcClient.ts:281`

- [x] Fixed — a callback tab that holds the matching PKCE state in its own sessionStorage is treated as the redirect sign-in, not as the popup, even when it has an opener. Type-checks; not run in a browser.

**Problem:** Redirect sign-in can close the user's tab instead of signing them in. `handlePopupAuthCallbackIfPopup` treats any `/auth/callback` load with a non-null `window.opener` as the step-up popup, so it posts the code to the opener and calls `window.close()`, and `main.tsx:315` then skips `initializeWorkbenchApp`.

**Failure scenario:** The workbench is opened from a link that keeps an opener (window.open or target=_blank without noopener, e.g. from another workbench tab or a portal). The user clicks Sign In, Entra redirects back to /auth/callback?code=..., hasOpener is true, the opener ignores the message (no pending popup state, or cross-origin), the tab closes or sits blank at '/', and the code is never exchanged.

**Suggested fix:** identify the popup only by `window.name === STEPUP_POPUP_WINDOW_NAME`, and fall through to the redirect flow when the sessionStorage PKCE state/verifier are present.

### WEB-09 — `web/src/components/AdaptiveBatchPoller.tsx:314`

- [x] Fixed — the batch poller restarts with a full sweep when the session goes from expired to restored. Type-checks; not run in a browser.

**Problem:** Progress pollers stay dead after the user re-authenticates in place. On an expired session or a 401 the tick returns without arming a timer, and nothing subscribes to `sessionExpiredSignal` clearing, so only a visibilitychange/online event restarts polling. The same pattern is in `DemandProgressPoller.tsx:122` and `GlobalActivityPill.tsx:151`.

**Failure scenario:** A batch is in flight, the token expires, a poll gets 401 and the poller halts at GEAR_3. The user completes popup step-up (`main.tsx:432` clears the notice), the tab was visible throughout so no visibilitychange fires, and the progress strip is frozen with 'Batch In Flight...' and disabled buttons until the tab is hidden and re-shown or reloaded.

**Suggested fix:** watch `sessionExpiredSignal` (effect or dependency) and re-run a forced full tick when it goes from expired to cleared.

### WEB-10 — `web/src/components/AdaptiveBatchPoller.tsx:433`

- [x] Fixed — a follower arms a takeover timer on every in-flight sync and when the leader resigns. Type-checks; not run in a browser.

**Problem:** A follower tab can get stuck on an in-flight batch when the leader tab goes away. A tab that was idle has no timer; a non-quiescent `BATCH_SYNC` updates its state but arms no takeover timer, and the `LEADER_RESIGN` handler at line 429 only clears the holder.

**Failure scenario:** Two windows are open and idle. Window A starts a batch, window B receives BATCH_SYNC with quiescent=false and locks its controls. Window A is closed (tab close sends no resign) or its component unmounts. B never polls, shows stale progress and keeps 'Batch In Flight...' disabled indefinitely unless its visibility toggles.

**Suggested fix:** on a non-quiescent `BATCH_SYNC` and on `LEADER_RESIGN`, schedule `executePollTick` after `LEADER_LEASE_TTL_MS + 250` (clearing any existing timer).

### WEB-11 — `web/src/components/BpsCanvasViewport.tsx:1676`

- [x] Fixed — a page fetched by an earlier effect run is kept when the page is still wanted. Type-checks; not run in a browser.

**Problem:** A page can stay blank in the document viewer until the user scrolls again. When `wantedKey` changes while a PNG fetch is in flight, the effect cleanup sets `alive = false` and the result is closed and discarded, but the new effect run skips that page because its key is still in `inflightShasRef`. Nothing re-triggers the effect afterwards. The anchor hydration effect at line 1735 has the same flaw and can also leave `hydratingPageIdx` stuck.

**Failure scenario:** Page 2 is being fetched with `wantedKey` `1,2`. The user scrolls slightly, the key becomes `2,1,3`, the new run skips page 2 as in flight, the old fetch resolves with `alive === false` and calls `decoded.close()`. Page 2 is never put in the pool and shows a spinner until the next scroll.

**Suggested fix:** store the decoded bitmap in the pool whenever the page is still wanted, or key in-flight tracking per effect run so the new run refetches.

### WEB-12 — `web/src/components/ConfigurationAndPhysicsWorkbench.tsx:91`

- [x] Fixed — only the newest solve request updates the result. Type-checks; not run in a browser.

**Problem:** The reference-desk result on screen may not match the toggles currently shown. `runSolve` is re-run by an effect on every toggle change and each response calls `setSolveResult` with no check that it is the latest request. The stale result can then be copied as a reference note or sent on to a draft.

**Failure scenario:** Engineer switches Hazardous Area on and then Steam/Boiler on in quick succession. The second request returns first and the first one last, so the displayed model reflects hazardous-only settings while both toggles show on.

**Suggested fix:** tag each request with a sequence number or abort the previous one, and ignore out-of-date responses.

### WEB-13 — `web/src/components/GlobalActivityPill.tsx:261`

- [x] Fixed — the pill uses a renewing 25 s lease: the polling tab renews it on every poll, followers take over when it expires, and simultaneous claims are settled by tab id. Type-checks; not run in a browser.

**Problem:** Single-leader coordination for the activity pill does not work. Each tab broadcasts `LEADER_CLAIM` once on mount, the tab with the smaller random id demotes itself permanently, and existing tabs never answer a newcomer's claim.

**Failure scenario:** Tab A (larger id) is open and tab B (smaller id) opens: A ignores B's claim, B never hears from A, and both poll `/progress` at full rate. In the reverse order A demotes itself; when B is closed mid-batch A has isLeaderRef=false, pollTick always stops, and the pill is frozen on stale in-progress rows.

**Suggested fix:** use a renewing lease/heartbeat as the other pollers do, and re-claim when the leader's lease expires.

### WEB-14 — `web/src/components/Screen5ADiscoveryTray.tsx:177`

- [x] Fixed — ready files are pre-selected only when a list is first shown; a refresh of the same list keeps the steward's ticks and applies the default only to files that are new. Type-checks; not run in a browser.

**Problem:** Files the steward deliberately unchecked get re-selected and admitted. Every `refreshTray` call runs `seedSelectionFromTray`, which replaces `selectedIds` with all `READY_FOR_STEWARD_ADMIT` candidates, and refresh runs after dismiss, connector pause/resume, folder save and Scan Now.

**Failure scenario:** Steward unchecks 5 of 20 ready files, then dismisses one unrelated candidate. The tray refreshes and all 19 remaining ready files are checked again, so `Admit Selected` ingests the 5 that were excluded.

**Suggested fix:** seed the selection only on first load or page/filter change, and otherwise keep existing choices for candidates still present.

### WEB-15 — `web/src/components/Screen5ADiscoveryTray.tsx:353`

- [x] Fixed — a failed wave reports how many files were already admitted, notifies the parent for the batch that started, and reloads the list. Type-checks; not run in a browser.

**Problem:** When a multi-wave admit fails part-way, the tray shows only an error and still lists the already admitted files as selected. `handleAdmitSelected` sends waves of 25, but a failure jumps to the catch block, which skips the success toast, `onCandidatesAdmitted` and `refreshTray`.

**Failure scenario:** Steward admits 60 files: waves 1 and 2 succeed and wave 3 returns 409. The banner shows only the error, the 50 admitted files remain checked as ready, and the parent is never told a batch started. Retrying re-submits the 50 already admitted ids.

**Suggested fix:** on failure report how many files were admitted, notify the parent for the batch that started, and refresh the tray.

### WEB-16 — `web/src/components/Screen5ASourceDropDrawer.tsx:523`

- [x] Fixed (decided 2026-12-17) — the file-check API accepts `append_to_batch_id`; the drop drawer sends the first batch id on later chunks, so one drop is one batch. Tested on Postgres 16 with a minimal schema; not run in a browser.

**Problem:** For drops of more than 500 files the activity pill only tracks the first server batch. Preflight creates one batch per 500-file chunk and collects them in `createdBatchIds`, but only `createdBatchIds[0]` is passed to `notifySupplyBatchActivityStarted`.

**Failure scenario:** A steward drops a 1,200-PDF folder. Three batches are created; the pill follows batch 1, shows 'Batch Complete' once its 500 jobs finish and hides, while the other 700 files are still uploading and being processed with no progress shown outside the drawer.

**Suggested fix:** send all files of one drop under a single batch id, or notify (and have the pill follow) each created batch.

### WEB-17 — `web/src/components/Screen5ATriageStudio.tsx:656`

- [x] Fixed — a refresh keeps the steward's choices for cards still in the queue, seeds only new cards, and drops cards that left. Type-checks; not run in a browser.

**Problem:** Approving or saving one triage card discards the steward's unsaved choices on every other card. `refreshQueue` always calls `seedInteractiveState`, which overwrites `selectedModeByCluster`, `primaryJobByCluster`, `partitionByJob`, `cousinFamilyByJob` and `singleSlicesDraft` with server defaults. It runs after every resolve, save and manual refresh.

**Failure scenario:** Steward changes cluster B's mode from the recommended one, picks a different primary file and edits page ranges on a single-file card, then approves cluster A. The queue refreshes and B is back on the recommended mode and top candidate, and the single card's slices are reset. Approving B next commits the defaults.

**Suggested fix:** seed only keys that have no local value yet, and drop entries for cards that left the queue.

### WEB-18 — `web/src/main.tsx:228`

- [x] Fixed — each refresh is numbered and only the newest writes its results. Type-checks; not run in a browser.

**Problem:** Quickly switching persona lens can leave the screen showing data for the wrong lens. `refreshAuthenticatedViews` has no sequencing or cancellation, so overlapping calls from `handleSelectPersonaLens`, the epoch effect and the safety-fence subscription each write the principal, migrations, FinOps and WORM signals when they finish.

**Failure scenario:** The user switches lens A to B to A within a second. The B request resolves last, so principalSignal, finopsSignal and wormPinsSignal hold lens-B data while personaLensSignal says A; the role-filtered panels and permission checks then reflect the wrong persona until the next refresh.

**Suggested fix:** take a request sequence number (or AbortController) per call and discard results from superseded calls.

### WEB-19 — `web/src/screens/Screen5SupplyStudio/Screen5BCompilerShell.tsx:531`

- [x] Fixed — Stage 3 applies the same pack-binding filter as Stage 1. Type-checks; not run in a browser.

**Problem:** After visiting Stage 3, the Stage 1 list of pending pack-binding proposals shows unrelated governance proposals of every kind and status. Stage 3 loads `fetchSupplyGovernanceProposals` with no filter into the same `pendingPackProposals` state that Stage 1 fills with only `PENDING_PEER` and `VERTICAL_PACK_BINDING_MUTATION` entries. Stage payloads are cached per stage, so Stage 1 does not reload and correct it.

**Failure scenario:** Steward opens Stage 3 and returns to Stage 1: `SafetyAndStandardsPanel` lists already-ratified and rejected proposals, and non-pack kinds, under `Pending 2-Touch Pack Proposals` with countersign actions.

**Suggested fix:** keep a separate state for the Stage 3 inbox, or apply the same kind and status filter at line 531.

### WEB-20 — `web/src/screens/Screen5SupplyStudio/Screen5BCompilerShell.tsx:539`

- [x] Fixed — the recall preview loads in its own effect once the build and active epoch are known, and the seal button is disabled until it has loaded (with a retry). Type-checks; not run in a browser.

**Problem:** The pre-seal recall blast-radius acknowledgement can be skipped entirely when Stage 4 is opened from the URL or a page refresh. The stage effect fetches the recall preview only if `workspace?.build_id` and an active epoch are already known, then marks stage 4 as loaded in `loadedStagePayloadsRef`, so it never retries once the workspace arrives. `ReleaseAndEpochSealPanel` only gates sealing when a report exists, so a null report fails open.

**Failure scenario:** Steward reloads the page on `?stage=4` (the shell writes that parameter itself): the effect runs with `workspace` null, no recall preview is requested, `recallBlastRadiusReport` stays null, and the seal button is enabled without the impacted-quotes acknowledgement even when open quotes are affected.

**Suggested fix:** fetch the preview in an effect keyed on `workspace?.build_id` and the active epoch, and block sealing while the report is missing for an active epoch.

### WEB-21 — `web/src/screens/Screen5SupplyStudio/Screen5BCompilerShell.tsx:1736`

- [x] Fixed — the confirmed brake is engaged once the steward has verified (within 10 minutes), and a message says it is not engaged yet. Other actions in this shell that open the same sheet are still not replayed. Type-checks; not run in a browser.

**Problem:** An Emergency Safety Brake confirmed with a sign-in older than 15 minutes is never engaged, although the steward is taken through identity verification for it. `onEmergencySafetyBrake` opens the step-up sheet and returns, the confirm modal in `Stage5LiveOpsPanel.tsx` closes in its `.finally`, and the shell's `StepUpVerifySheet` only calls `onRequestStepUpReauth` with nothing recorded to replay. The Emergency Hotfix Fork (1713), warm-ring rollback (1777) and the countersign handlers follow the same path.

**Failure scenario:** Safety approver signed in 20 minutes ago types a rationale and clicks `Confirm Safety Brake`: the modal closes, a verify sheet labelled `Engage Emergency Safety Brake (Lane 3)` appears, they verify, and no `postMutateSupplyEmergencyBrake` call is made. No toast or error appears and the brake stays disengaged.

**Suggested fix:** keep the confirm modal open and replay the stored action once `authAgeSeconds` refreshes, or show an explicit message that the action must be repeated.

### WEB-22 — `web/src/screens/Screen5SupplyStudio/panels/NormativeStandardsAuthoringDrawer.tsx:225`

- [x] Fixed — rows whose DN or bolt count is not a whole number are rejected and their row numbers reported. Type-checks; not run in a browser.

**Problem:** Pasting flange rows whose DN or bolt count is not a bare number stages rows with invented values instead of rejecting them. The CSV import uses `Number(cols[2]) || 15` for `nominal_dn` and `Number(cols[7]) || 4` for `bolt_count`, and the status line still reports the rows as appended. The manual flange form (563, 568) does the same.

**Failure scenario:** Steward pastes a handbook row with `DN50` in the DN column and `8 holes` in the bolt column: the row is staged as DN 15 with 4 bolts. The prover checks geometry ordering, not these values, so the wrong drilling row can be proven and sealed into the standards pack.

**Suggested fix:** reject rows whose numeric columns do not parse and report the row numbers.

### WEB-23 — `web/src/screens/control_plane/ControlPlaneOperationsView.tsx:2792`

- [x] Fixed — 0 is saved as 0; the fallback applies only to an empty or non-numeric field. Type-checks; not run in a browser.

**Problem:** Reserved Fast-Lane Slots cannot be set to zero: entering 0 saves 1. The save handler uses `Number(limitFastSlots) || 1`, and 0 is falsy, although the input and the server contract (`ge=0`) both allow 0.

**Failure scenario:** Admin sets Reserved Fast-Lane Slots to 0 and saves: `fast_lane_reserved_slots: 1` is sent. If the tenant already has 0, editing only the max-active field and saving also raises the reservation to 1.

**Suggested fix:** parse the value, check `Number.isFinite`, and only fall back when the field is empty or not a number.

### WEB-24 — `web/src/screens/control_plane/ControlPlaneShell.tsx:783`

- [x] Fixed — the step-up guard reads the sign-in age from a ref updated every render, so a replay from an older render sees the fresh value. Type-checks; not run in a browser.

**Problem:** Granting a team member access with a stale sign-in asks the admin to verify identity twice and then still does not grant. The replay stored in `pendingAfterStepUpRef` calls the `runWithStepUpGuardAsync` closure of the render that created it, which still reads the old `principal.auth_age_seconds`. The replay therefore judges the session stale again, reopens the step-up sheet and, having no `onStepUpNeeded`, leaves nothing pending.

**Failure scenario:** Admin with a 20-minute-old session clicks Grant: the step-up sheet opens and they verify in the popup. The `[principal]` effect runs the stored closure, which sees the old age of 1200s and reopens `Verify Identity to Continue`. After a second verification nothing runs, so no grant POST is sent.

**Suggested fix:** have the replay call `executeGrant` directly, or read the auth age from a ref that is updated each render.

### WEB-25 — `web/src/screens/control_plane/ControlPlaneShell.tsx:992`

- [x] Fixed — the search is debounced by 250 ms and responses from older requests are ignored. Type-checks; not run in a browser.

**Problem:** The audit timeline can show results for an earlier search text than the one in the box. `onChangeWormSearch` starts `loadActivityComplianceSection` on every keystroke with no debounce and no sequence check, and each response calls `setWormAudit` unconditionally. Every keystroke also refetches the diagnostics strip.

**Failure scenario:** Admin types `revoke`: six requests go out. The response for `rev` arrives after the one for `revoke`, so the list shows the broader `rev` matches under the query `revoke` until the admin types again.

**Suggested fix:** debounce the search and ignore responses that are not from the latest request.

### WEB-26 — `web/src/screens/control_plane/ControlPlaneSpendView.tsx:140`

- [x] Fixed — the Active mark follows the server's preset; local state holds only an in-flight choice. Type-checks; not run in a browser.

**Problem:** The Spend view marks the wrong budget split as Active. `selectedPreset` is initialised once from `partition?.preset_code`, but `partition` is null on first render because it loads lazily, so it locks to the first preset and never follows the server value. It is also not reverted when the save fails or is deferred to step-up.

**Failure scenario:** Tenant is configured as `SUPPLY_HEAVY_55_35_10`. On opening Spend the partition arrives after first render, yet the `Balanced (60/30/10)` card stays highlighted as Active. Clicking another preset with stale auth highlights it even though nothing was saved.

**Suggested fix:** derive the active preset from `partition.preset_code`, or sync it in an effect, and use local state only for an in-flight optimistic choice.

### WEB-27 — `web/src/screens/control_plane/ControlPlaneSpendView.tsx:654`

- [x] Fixed — the parser's exception is caught and the validation message shown; bounds are passed explicitly. Type-checks; not run in a browser.

**Problem:** Typing an invalid or out-of-range amount in the Adjust Monthly Ceiling sheet does nothing: no validation message, no save. The click handler expects `parseInrStringToMicroInr` to return null, but it throws on malformed input and on amounts below its default Rs 1,000 minimum, so the `=== null` branch is dead and the exception escapes the handler.

**Failure scenario:** Admin types `50,000`, ` 50000`, `abc` or `500` and clicks Save Monthly Ceiling: `parseInrStringToMicroInr` throws `INR_DECIMAL_STRING_MALFORMED_OR_EXCESS_PRECISION` or `INR_MICRO_AMOUNT_OUT_OF_SAFE_BOUNDS`, the error is uncaught, the sheet stays open with no message and nothing is saved.

**Suggested fix:** wrap the call in try/catch and call `setCeilingValidationErr` in the catch, passing explicit min/max bounds.

### WEB-28 — `web/src/screens/control_plane/ControlPlaneSpendView.tsx:743`

- [x] Fixed — the approve button is disabled until the amount is a whole number of Rupees, 1 or more; no default is substituted. Type-checks; not run in a browser.

**Problem:** The Manual Case Exception sheet approves a Rs 100 budget extension when the amount field is empty, zero or not a number. `Math.max(1, Math.trunc(Number(caseDeltaInrInput) || 100))` substitutes 100 silently and the button is not disabled for a bad amount; fractions are truncated and negatives become Rs 1.

**Failure scenario:** FinOps admin clears the amount field to retype it, fills the case UUID and reason and clicks approve: `approvedDeltaMicroInr: 100000000` is sent and a Rs 100 extension is recorded that nobody entered.

**Suggested fix:** validate the amount, disable the button and show an error until it is a positive number.

### WEB-29 — `web/src/screens/demand/DemandProgressPoller.tsx:206`

- [x] Fixed — a follower tab calls `onProgressAdvanced` when a sync shows progress. Type-checks; not run in a browser.

**Problem:** Follower tabs never tell the parent that progress advanced. The `PROGRESS_SYNC` branch updates local state but never calls `onProgressAdvanced`, which only fires on the leader's own fetch at line 167.

**Failure scenario:** The same case/revision is open in two tabs. The worker finishes, the leader reloads its glassbox via `QuotationCopilotWorkspace.tsx:289`, and the follower shows 'Idle' in the poller strip while its glassbox stays at the pre-completion stage until a manual reload.

**Suggested fix:** call `onProgressAdvanced` from the `PROGRESS_SYNC` handler, broadcasting enough of the snapshot (or re-fetching once on quiescence) to do so.

### WEB-30 — `web/src/screens/demand/DemandProgressPoller.tsx:253`

- [x] Fixed — the poller calls the parent's current callback through a ref. Type-checks; not run in a browser.

**Problem:** The poller calls a stale `onProgressAdvanced` callback. The effect captures the prop from the render in which it started and its dependency list is `[personaLens, caseUuid, revisionLabel]`, while the parent passes a new inline closure each render.

**Failure scenario:** `QuotationCopilotWorkspace` passes `(snap) => loadGlassbox(occState.committedWalLsn)`. The engineer submits turns so `occState.committedWalLsn` advances, the worker goes quiescent, and the poller invokes the first-render closure, reloading the glassbox with the original (older or null) WAL LSN and a stale `loadGlassbox`, so the read can miss the just-committed turn.

**Suggested fix:** keep the latest callback in a ref updated every render and call `ref.current` from `tick`.

### WEB-31 — `web/src/screens/demand/EnquiryInboxWorkspace.tsx:199`

- [x] Fixed — artifacts and notes are cleared when the selection changes and when no data comes back. Type-checks; not run in a browser.

**Problem:** Selecting another enquiry can leave the previous case's airlock artifacts on screen. The effect only replaces `airlockItems` when the glassbox fetch returns data; while it is loading, on a 304/empty result, or when the fetch fails (caught and turned into null) the old list stays, though call notes are replaced.

**Failure scenario:** The user selects case A (three quarantined artifacts), then case B whose glassbox request fails or is slow. The airlock list still shows A's artifacts under B, and a misfile-override or OCR-overflow action from that list is sent with B's case UUID and A's artifact id.

**Suggested fix:** clear `airlockItems` when `selectedCaseUuid`/`selectedRev` changes and set it to `[]` when `gb?.data` is missing.

### WEB-32 — `web/src/screens/demand/ProposalReleaseGateWorkspace.tsx:107`

- [x] Fixed — receipt, replay report, PO result and banners are reset on every case or revision change. Type-checks; not run in a browser.

**Problem:** The Release Gate keeps showing the issuance receipt, offline-replay report and PO result of the previous case or revision. The effect clears `issuanceReceipt`, `replayReport` and `poResult` only when `caseUuid` becomes null; switching to another case or forking to a new revision (`onSelectRevision` at line 396) leaves them set.

**Failure scenario:** An engineer issues the frozen quote for R0, then forks to R1 from the same screen. The gate for R1 still renders R0's sealed-snapshot receipt and replay PASS, so the unissued R1 looks already sealed and verified.

**Suggested fix:** reset those three states (and status/step-up banners) at the top of the effect on every `caseUuid`/`revisionLabel` change.

### WEB-33 — `web/src/screens/demand/ProposalReleaseGateWorkspace.tsx:137`

- [x] Fixed — the reload after a 409 keeps the conflict message. Type-checks; not run in a browser.

**Problem:** The 409 conflict notice on the Release Gate is erased before the user can see it. `handleMutationError` sets the 'OCC version conflict' message and then calls `refreshGlassbox`, whose first statement is `setErrorMessage(null)`.

**Failure scenario:** Issue Frozen Quote, Reconcile PO or Fork Revision is rejected with 409 because another user advanced the revision. The screen silently reloads with no error or status text, and the engineer cannot tell the action failed or why.

**Suggested fix:** let `refreshGlassbox` take a flag to keep the existing message, or set the conflict message after the refresh resolves.

### WEB-34 — `web/src/screens/demand/QuotationCopilotWorkspace.tsx:132`

- [x] Fixed — both glassbox loaders ignore a response for a case, revision or lens that is no longer selected. Type-checks; not run in a browser.

**Problem:** Switching case, revision or lens while a glassbox request is in flight can show the wrong revision's state. `loadGlassbox` has no cancellation or staleness check before `setGlassbox`/`setOccState`, and `refreshGlassbox` in `ProposalReleaseGateWorkspace.tsx:81` has the same gap.

**Failure scenario:** The user opens case A (slow response), then quickly opens case B. B's glassbox arrives first, then A's overwrites it; the cockpit header says case B while the envelope, strong ETag and preemption epoch belong to A, so the next turn is submitted to B's URL with A's `If-Match` and fails with 409, or the engineer acts on A's data believing it is B's.

**Suggested fix:** capture the target case/revision (or a request counter) and ignore responses that no longer match, or pass an AbortSignal aborted in the effect cleanup.

### WEB-35 — `web/src/screens/demand/QuotationCopilotWorkspace.tsx:187`

- [x] Fixed — the automatic rebase count is carried through the recursive call, so the second conflict asks for a manual diff. Type-checks; not run in a browser.

**Problem:** The one-attempt limit on automatic OCC rebase never takes effect, so a turn can be resubmitted without bound. `submitTurnWithOcc` recurses from its own catch block and each level calls `evaluateOccTurnConflict(occState, ...)` with the `occState` captured by the original render, whose `rebaseAttempts` is still 0, so `state.rebaseAttempts < 1` is always true.

**Failure scenario:** Another engineer or the worker keeps committing disjoint turns on the same revision. Every submit returns 409 with `disjoint_rebase_eligible: true`; each pass reloads the glassbox and resubmits with the fresh ETag, looping indefinitely with `busy` set, instead of dropping to MANUAL_DIFF_REQUIRED after the first retry.

**Suggested fix:** carry the attempt count as a parameter (or a ref) through the recursive call and stop at 1.

### WEB-36 — `web/src/api/client.ts:1265`  (security, minor)

- [x] Fixed — both caches are cleared with the other client caches on sign-out. Type-checks; not run in a browser.

**Problem:** Brochure page images fetched by one user stay in memory after sign-out. `ramPagePngCache` and `ramReferencePackCache` are module globals that `clearWorkbenchClientRamCaches` does not clear, and `handleSignOutClick` in `main.tsx` clears only that and the demand PNG cache. `fetchCachedPagePngWithEtag` can return a cached blob before the signed-in check.

**Failure scenario:** On a shared workstation user A views catalog pages and signs out without reloading the tab. User B signs in and opens the same artifact page: the image is served from the cache A filled, with no authorised request made for B.

**Suggested fix:** clear both caches in `clearWorkbenchClientRamCaches`.

### WEB-37 — `web/src/components/AdaptiveBatchPoller.tsx:535`  (minor)

- [x] Fixed — the channel is always closed on cleanup. Type-checks; not run in a browser.

**Problem:** The BroadcastChannel is leaked whenever the poller unmounts or the lens changes before any batch exists. Cleanup closes the channel only inside `if (channelRef.current && stateRef.current.batchId)`, and the effect re-runs on every `personaLens` change.

**Failure scenario:** A user with no batch history switches persona lens several times: each switch opens a new channel and leaves the previous one open with a live `onmessage` handler, which keeps setting state for the component (including after unmount) on every cross-tab message.

**Suggested fix:** send the resign only when a batchId exists, but always close the channel and null the ref.

### WEB-38 — `web/src/components/GlobalActivityPill.tsx:335`  (minor)

- [x] Fixed — a failed cancel shows a message in the pill, and the batch state is re-read whether or not this tab is the polling tab. Type-checks; not run in a browser.

**Problem:** A failed 'cancel pending' from the activity pill gives the user no feedback. `handleCancelPending` has `try/finally` with no `catch`, so a rejected `postCancelSupplyBatchPending` becomes an unhandled promise rejection; in a follower tab the follow-up `pollTick(true)` also returns without fetching.

**Failure scenario:** The user clicks cancel while the role lens lacks the permission or the gateway returns 409/503. The button re-enables, nothing changes, no message is shown, and the batch keeps running.

**Suggested fix:** catch the error and surface it in the pill, and refresh the snapshot regardless of leader state.

### WEB-39 — `web/src/components/Screen5ASourceDropDrawer.tsx:514`  (minor)

- [x] Fixed in part — a drop cancelled during the file check now says so and releases the reserved batches. There is no budget-paused exit in this loop to report. Type-checks; not run in a browser.

**Problem:** The upload strip can report success for work that was cancelled or paused. If the user cancels during the multi-chunk preflight loop and no uploads were queued yet, the code falls into the `neededQueue.length === 0` branch and prints 'Complete — N/M already in Library' without cancelling the created batches; similarly `handleExtractAllPendingPdfs` (line 765) prints 'Extraction complete' after breaking out on `budget_paused_jobs_count > 0`.

**Failure scenario:** A steward drops 1,500 files and cancels after the first 500 fingerprints (all duplicates) are checked: the strip says 'Complete — 500/1500 already in Library' although 1,000 files were never checked. In the bulk-extract case the FinOps budget pauses the drain and the banner still says extraction is complete.

**Suggested fix:** check `ctrl.signal.aborted` before the early-return branch, and report a budget-paused status when the loop exits for that reason.

### WEB-40 — `web/src/main.tsx:158`  (minor)

- [x] Fixed — a key event with no `key` is tolerated. Type-checks; not run in a browser.

**Problem:** The global shortcut handler can throw on key events that carry no `key`. The window `keydown` listener calls `ev.key.toLowerCase()` whenever Ctrl or Meta is held, and browsers dispatch synthetic keydown events without `key` for autofill and some IME/extension input.

**Failure scenario:** A password manager or browser autofill fills a field and dispatches a keydown with `key` undefined and a modifier flag set; the listener throws 'Cannot read properties of undefined (reading toLowerCase)' on every such event, cluttering the console and error telemetry.

**Suggested fix:** read `(ev.key ?? "").toLowerCase()`.

### WEB-41 — `web/src/screens/control_plane/ControlPlaneShell.tsx:291`  (minor)

- [x] Fixed — `busy` is a counter, so one loader finishing does not re-enable buttons while another action is still saving. Type-checks; not run in a browser.

**Problem:** Buttons can become clickable again while a governed change is still being saved. One `busy` boolean is shared by every section loader and every action, and each of them sets it to false in its own `finally`. A loader that finishes first clears the flag for a mutation still in flight.

**Failure scenario:** Admin clicks Verify Audit Chain and then switches section while it runs. The section loader completes and sets `busy` to false, so action buttons are enabled and a second click submits another request while the first is still pending.

**Suggested fix:** use a counter or separate flags for loading and mutating.

### WEB-42 — `web/src/screens/control_plane/ControlPlaneShell.tsx:867`  (minor)

- [x] Fixed — the object URL is revoked after 30 s and the message says the download started. Type-checks; not run in a browser.

**Problem:** The sync-kit download can fail to start in some browsers while the page reports it as downloaded. The object URL is revoked in `finally` immediately after `a.click()`, before the browser has necessarily begun reading the blob. `OpsControlRoomShell.tsx` line 34 does the same, whereas the download helpers in `client.ts` defer the revoke by 5 seconds.

**Failure scenario:** Admin on Safari clicks Download Sync Kit: the URL is revoked in the same task as the click, no file is saved, and the status line still reads `Downloaded <filename>`.

**Suggested fix:** revoke the URL in a `setTimeout`, as `client.ts` does.

### WEB-43 — `web/src/screens/demand/ProposalReleaseGateWorkspace.tsx:280`  (minor)

- [x] Fixed — the object URL is revoked after 30 s. Type-checks; not run in a browser.

**Problem:** WORM export downloads can fail intermittently because the object URL is revoked in the same tick as the synthetic click. `handleDownloadExport` calls `URL.revokeObjectURL(url)` in a `finally` immediately after `anchor.click()`, before some browsers have started reading the blob.

**Failure scenario:** On Safari or Firefox a large OFFER_PDF export is requested; the status line reports 'Downloaded WORM export ...' but the browser shows a failed or zero-byte download because the blob URL was already revoked.

**Suggested fix:** revoke on a timer (for example `setTimeout(() => URL.revokeObjectURL(url), 30_000)`).

### WEB-44 — `web/src/screens/demand/QuotationCopilotWorkspace.tsx:80`  (minor)

- [x] Fixed — both sites use `makeClientUuidV4`, which builds a random v4 id from `crypto.getRandomValues` when `randomUUID` is missing. Helper tested (2,000 distinct valid ids).

**Problem:** Without `crypto.randomUUID` every engineer action gets the same `action_id`, and the Release Gate crashes instead. `makeUuidLike` falls back to the constant `00000000-0000-4000-8000-000000000001`, while `ProposalReleaseGateWorkspace.tsx:162` calls `crypto.randomUUID()` unguarded for the issuance idempotency key.

**Failure scenario:** The workbench is served from a non-secure origin (plain http on an internal hostname) where `randomUUID` is undefined. Every turn action carries the identical `action_id`, so the server can treat later actions as duplicates of the first, and clicking Issue Frozen Quote throws a TypeError shown as a raw error.

**Suggested fix:** build a random v4 UUID from `crypto.getRandomValues` in the fallback and use the same helper at both sites.
