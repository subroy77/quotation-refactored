"""Ring 1 Deterministic Two-Pass Pre-Issuance Proposal Release Gate Engine (`Q-DS-22`, `P-53`).

Pure Python stdlib + `shared_kernel` verifier (`0` I/O, `0` floats, `0` `math`, `0` `Any`,
`0` tenant/country hardcodes, `0` upward imports into `contexts` or `ports`). Enforces all
7 deterministic Pre-Issuance Release Gate checks across pre-commit domain state and post-render
projected text bytes, including jurisdiction-neutral tax-ID checksums (`MOD36_WEIGHTED_ALPHANUM`,
`MOD97_IBAN_STYLE`, `LUHN_NUMERIC`, `REGEX_STRICT`) and `RS485`/`RS-485`/`RS232`/`RS422`-safe
Wall-1 currency leak scanning (`P-53`).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import hashlib
import re
from uuid import UUID

from src.core.shared_kernel.proposal_release_contracts import (
    BilateralDeviationEntry,
    PreIssuanceReleaseGateReport,
    ReleaseGateCheckCode,
    ReleaseGateFinding,
    ReleaseGateSeverity,
    SoRKycProfile,
    TaxIdAlgorithmKind,
    TaxIdValidationRule,
    TaxRegimeDetermination,
    WarrantyClauseSelection,
)
from src.core.shared_kernel.wall1_commercial_scrubber import (
    WALL1_FORBIDDEN_COMMERCIAL_PATTERN,
    WALL1_FORBIDDEN_COMMERCIAL_RE,
)
from src.core.shared_kernel.worm_ledger import canonicalize_jcs_bytes

BASE36_ALPHABET: str = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

WALL_ONE_CURRENCY_REGEX: str = WALL1_FORBIDDEN_COMMERCIAL_PATTERN

_WALL_ONE_CURRENCY_RE = WALL1_FORBIDDEN_COMMERCIAL_RE

_EXPLICIT_REV_HEADER_RE = re.compile(
    r"\bRev(?:ision)?\.?\s*[:#-]?\s*(R\d+)\b",
    re.IGNORECASE | re.ASCII,
)

_EXEMPT_WARRANTY_DISPOSITIONS: frozenset[str] = frozenset({"OUT_OF_SCOPE_REGRET"})


def _compute_report_sha256(
    *,
    quote_case_uuid: UUID,
    revision_label: str,
    phase_label: str,
    findings: tuple[ReleaseGateFinding, ...],
) -> str:
    payload = {
        "quote_case_uuid": str(quote_case_uuid),
        "revision_label": revision_label,
        "phase_label": phase_label,
        "findings": [
            {
                "check_code": f.check_code.value,
                "severity": f.severity.value,
                "rule_id": f.rule_id,
                "message": f.message,
                "evidence_pointer": f.evidence_pointer,
            }
            for f in findings
        ],
    }
    return hashlib.sha256(canonicalize_jcs_bytes(payload)).hexdigest()


def compute_mod36_weighted_check_char(payload_without_check: str) -> str:
    """Compute base-36 alternating (1, 2) weighted mod-36 check character without country hardcodes."""
    total = 0
    for idx, ch in enumerate(payload_without_check.upper()):
        value = BASE36_ALPHABET.find(ch)
        if value < 0:
            raise ValueError(f"INVALID_BASE36_CHAR:{ch}")
        weight = 1 if (idx % 2 == 0) else 2
        product = value * weight
        total += (product // 36) + (product % 36)
    check_index = (36 - (total % 36)) % 36
    return BASE36_ALPHABET[check_index]


def verify_mod97_iban_style_checksum(identifier: str) -> bool:
    """Verify pure-integer ISO-7064 Mod-97-10 alphanumeric checksum (rearranged prefix, remainder == 1)."""
    normalized = identifier.strip().upper()
    if len(normalized) < 5 or not normalized.isascii() or not normalized.isalnum():
        return False
    rearranged = normalized[4:] + normalized[:4]
    remainder = 0
    for ch in rearranged:
        if ch.isdigit():
            remainder = (remainder * 10 + (ord(ch) - ord("0"))) % 97
        else:
            code = ord(ch) - ord("A") + 10
            remainder = (remainder * 100 + code) % 97
    return remainder == 1


def verify_luhn_numeric_checksum(identifier: str) -> bool:
    """Verify pure-integer Mod-10 Luhn checksum over ASCII digit identifiers."""
    normalized = identifier.strip()
    if len(normalized) < 2 or not normalized.isascii() or not normalized.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(normalized)):
        digit = ord(ch) - ord("0")
        if idx % 2 == 1:
            doubled = digit * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += digit
    return (total % 10) == 0


def validate_sor_tax_registrations(
    kyc_profile: SoRKycProfile,
    validation_rules: tuple[TaxIdValidationRule, ...],
) -> tuple[ReleaseGateFinding, ...]:
    """Validate SoR KYC tax registrations strictly from declarative normative-pack rules (fail-closed)."""
    rule_by_code = {rule.schema_code: rule for rule in validation_rules}
    value_by_code = {
        entry.schema_code: entry.identifier_value.strip().upper()
        for entry in kyc_profile.tax_registrations
    }
    findings: list[ReleaseGateFinding] = []
    for entry in kyc_profile.tax_registrations:
        value = entry.identifier_value.strip().upper()
        rule = rule_by_code.get(entry.schema_code)
        if rule is None:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="KYC-UNKNOWN-SCHEMA",
                    message=f"No normative validation rule registered for {entry.schema_code}.",
                    evidence_pointer=entry.schema_code,
                )
            )
            continue
        if len(value) != rule.exact_length or re.fullmatch(rule.regex_pattern, value) is None:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"KYC-FORMAT-{rule.schema_code}",
                    message=f"Registration {rule.schema_code} failed length/regex validation.",
                    evidence_pointer=value,
                )
            )
            continue
        if rule.algorithm_kind is TaxIdAlgorithmKind.REGEX_STRICT:
            pass
        elif rule.algorithm_kind is TaxIdAlgorithmKind.MOD36_WEIGHTED_ALPHANUM:
            expected_check = compute_mod36_weighted_check_char(value[:-1])
            if value[-1] != expected_check:
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id=f"KYC-CHECKSUM-{rule.schema_code}",
                        message=(
                            f"Registration {rule.schema_code} check character mismatch: "
                            f"actual={value[-1]} expected={expected_check}."
                        ),
                        evidence_pointer=value,
                    )
                )
        elif rule.algorithm_kind is TaxIdAlgorithmKind.MOD97_IBAN_STYLE:
            if not verify_mod97_iban_style_checksum(value):
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id=f"KYC-CHECKSUM-{rule.schema_code}",
                        message=f"Registration {rule.schema_code} failed MOD97_IBAN_STYLE checksum.",
                        evidence_pointer=value,
                    )
                )
        elif rule.algorithm_kind is TaxIdAlgorithmKind.LUHN_NUMERIC:
            if not verify_luhn_numeric_checksum(value):
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id=f"KYC-CHECKSUM-{rule.schema_code}",
                        message=f"Registration {rule.schema_code} failed LUHN_NUMERIC checksum.",
                        evidence_pointer=value,
                    )
                )
        else:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"KYC-UNSUPPORTED-ALGORITHM-{rule.schema_code}",
                    message=f"Unsupported tax-ID validation algorithm: {rule.algorithm_kind}.",
                    evidence_pointer=value,
                )
            )
        if rule.embedded_parent_schema_code is not None:
            parent_val = value_by_code.get(rule.embedded_parent_schema_code)
            embedded_slice = value[rule.embedded_slice_start : rule.embedded_slice_end]
            if parent_val is None or embedded_slice != parent_val:
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id=f"KYC-CROSSFIELD-{rule.schema_code}",
                        message=(
                            f"Registration {rule.schema_code} embedded parent slice "
                            f"does not match {rule.embedded_parent_schema_code}."
                        ),
                        evidence_pointer=value,
                    )
                )
    return tuple(findings)


def _aggregate_tag_quantities(
    pairs: tuple[tuple[str, Decimal], ...],
) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for raw_tag, qty in pairs:
        if not isinstance(qty, Decimal) or not qty.is_finite():
            raise ValueError(f"RELEASE_GATE_NON_FINITE_TAG_QUANTITY:{raw_tag!r}={qty!r}")
        totals[raw_tag.strip().upper()] += qty
    return dict(totals)


def _compare_tag_quantity_bijection(
    *,
    expected_tag_quantities: tuple[tuple[str, Decimal], ...],
    actual_tag_quantities: tuple[tuple[str, Decimal], ...],
    rule_id_prefix: str,
) -> list[ReleaseGateFinding]:
    expected_map = _aggregate_tag_quantities(expected_tag_quantities)
    actual_map = _aggregate_tag_quantities(actual_tag_quantities)
    findings: list[ReleaseGateFinding] = []

    for tag_key in sorted(expected_map):
        exp_qty = expected_map[tag_key]
        if tag_key not in actual_map:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"{rule_id_prefix}-MISSING-TAG",
                    message=f"Expected tag '{tag_key}' (qty={exp_qty}) missing from proposal schedule.",
                    evidence_pointer=tag_key,
                )
            )
        elif actual_map[tag_key] != exp_qty:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"{rule_id_prefix}-QTY-MISMATCH",
                    message=(
                        f"Tag '{tag_key}' quantity mismatch: "
                        f"actual={actual_map[tag_key]} expected={exp_qty}."
                    ),
                    evidence_pointer=tag_key,
                )
            )

    for tag_key in sorted(actual_map):
        if tag_key not in expected_map:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"{rule_id_prefix}-UNEXPECTED-TAG",
                    message=f"Unexpected tag '{tag_key}' (qty={actual_map[tag_key]}) found outside input set.",
                    evidence_pointer=tag_key,
                )
            )

    return findings


def evaluate_pre_commit_release_gate(
    *,
    quote_case_uuid: UUID,
    revision_label: str,
    deviations: tuple[BilateralDeviationEntry, ...],
    require_explicit_deviation_table_copy: bool,
    buyer_schedule_mirrored_deviation_ids: frozenset[str],
    line_scope_dispositions: frozenset[str],
    warranty_selections: tuple[WarrantyClauseSelection, ...],
    tax_regime: TaxRegimeDetermination,
    suppress_local_agent_footer: bool,
    local_agent_footer_scheduled: bool,
    kyc_profile: SoRKycProfile,
    tax_validation_rules: tuple[TaxIdValidationRule, ...],
    expected_tag_quantities: tuple[tuple[str, Decimal], ...],
    compiled_tag_quantities: tuple[tuple[str, Decimal], ...],
) -> PreIssuanceReleaseGateReport:
    """Executes deterministic Pre-Commit domain checks prior to WORM snapshot sealing."""
    findings: list[ReleaseGateFinding] = []

    # Check 1: Bilateral Deviation & Void-Elsewhere Mirror Parity
    for dev in deviations:
        must_mirror = require_explicit_deviation_table_copy or dev.requires_buyer_schedule_copy
        if must_mirror and dev.deviation_id not in buyer_schedule_mirrored_deviation_ids:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILATERAL_DEVIATION_AND_VOID_ELSEWHERE,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="DEV-VOID-ELSEWHERE-MISSING-COPY",
                    message=(
                        f"Deviation '{dev.deviation_id}' requires buyer deviation-schedule mirror "
                        f"but is absent from buyer_schedule_mirrored_deviation_ids."
                    ),
                    evidence_pointer=dev.deviation_id,
                )
            )

    # Check 2: Scope-Tailored Warranty & Certificate Parity
    warranty_by_scope: dict[str, WarrantyClauseSelection] = {
        w.scope_disposition_code.strip().upper(): w for w in warranty_selections
    }
    required_scopes = {
        s.strip().upper()
        for s in line_scope_dispositions
        if s.strip() and s.strip().upper() not in _EXEMPT_WARRANTY_DISPOSITIONS
    }
    for scope_code in sorted(required_scopes):
        sel = warranty_by_scope.get(scope_code)
        if sel is None:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SCOPE_TAILORED_WARRANTY_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"WARRANTY-MISSING-SCOPE-{scope_code}",
                    message=f"No scope-tailored warranty selection provided for scope '{scope_code}'.",
                    evidence_pointer=scope_code,
                )
            )
            continue
        if (
            isinstance(sel.warranty_duration_days, bool)
            or not isinstance(sel.warranty_duration_days, int)
            or sel.warranty_duration_days < 0
            or not sel.rendered_clause_text.strip()
        ):
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SCOPE_TAILORED_WARRANTY_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id=f"WARRANTY-INVALID-CLAUSE-{scope_code}",
                    message=f"Warranty clause for scope '{scope_code}' has invalid duration or blank text.",
                    evidence_pointer=sel.warranty_clause_code,
                )
            )
        if scope_code == "FOREIGN_RMA_REPAIR" and not sel.return_to_base_required:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.SCOPE_TAILORED_WARRANTY_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="WARRANTY-RMA-RTB-REQUIRED",
                    message="Foreign RMA repair scope requires Return-To-Base (RTB) warranty terms.",
                    evidence_pointer=sel.warranty_clause_code,
                )
            )

    # Check 3: Jurisdiction-Neutral ORDERING_BILL_TO Tax Regime Parity
    seller_country = tax_regime.seller_country_iso2.strip().upper()
    bill_to_country = tax_regime.bill_to_country_iso2.strip().upper()
    seller_subdiv = tax_regime.seller_subdivision_code.strip().upper()
    bill_to_subdiv = tax_regime.bill_to_subdivision_code.strip().upper()
    regime_code = tax_regime.routed_regime_code.strip().upper()

    if not seller_country or not bill_to_country or not regime_code or not tax_regime.rendered_tax_clause_text.strip():
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.BILL_TO_TAX_REGIME_PARITY,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="TAX-BILLTO-INCOMPLETE",
                message="TaxRegimeDetermination requires non-empty seller/bill-to country, regime code, and clause text.",
                evidence_pointer=tax_regime.routed_regime_code,
            )
        )
    else:
        same_country = seller_country == bill_to_country
        same_subdiv = same_country and bool(seller_subdiv) and seller_subdiv == bill_to_subdiv
        if not same_country and ("INTRA" in regime_code or "INTER_SUBDIVISION" in regime_code):
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILL_TO_TAX_REGIME_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="TAX-BILLTO-EXPORT-MISMATCH",
                    message=(
                        f"Cross-border ORDERING_BILL_TO ({seller_country}->{bill_to_country}) "
                        f"incompatible with domestic regime '{regime_code}'."
                    ),
                    evidence_pointer=regime_code,
                )
            )
        elif same_country and "EXPORT" in regime_code:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILL_TO_TAX_REGIME_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="TAX-BILLTO-DOMESTIC-EXPORT-MISMATCH",
                    message=(
                        f"Domestic ORDERING_BILL_TO ({seller_country}=={bill_to_country}) "
                        f"incompatible with export regime '{regime_code}'."
                    ),
                    evidence_pointer=regime_code,
                )
            )
        elif same_subdiv and "INTER" in regime_code and "INTRA" not in regime_code:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILL_TO_TAX_REGIME_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="TAX-BILLTO-INTRA-SUBDIVISION-MISMATCH",
                    message=(
                        f"Same-subdivision ORDERING_BILL_TO ({seller_subdiv}=={bill_to_subdiv}) "
                        f"routed to inter-subdivision regime '{regime_code}'."
                    ),
                    evidence_pointer=regime_code,
                )
            )
        elif same_country and bool(seller_subdiv) and bool(bill_to_subdiv) and not same_subdiv and "INTRA" in regime_code:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILL_TO_TAX_REGIME_PARITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="TAX-BILLTO-INTER-SUBDIVISION-MISMATCH",
                    message=(
                        f"Cross-subdivision ORDERING_BILL_TO ({seller_subdiv}!={bill_to_subdiv}) "
                        f"routed to intra-subdivision regime '{regime_code}'."
                    ),
                    evidence_pointer=regime_code,
                )
            )

    # Check 4: Anti-Intermediary Local Agent Footer Suppression
    if suppress_local_agent_footer and local_agent_footer_scheduled:
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.LOCAL_AGENT_FOOTER_SUPPRESSION,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="AGENT-FOOTER-SUPPRESSION-VIOLATED",
                message="Local agent contact footer is scheduled despite active anti-intermediary suppression clause.",
                evidence_pointer="local_agent_footer_scheduled=True",
            )
        )

    # Check 5: SoR KYC & Tax-ID Checksum Validation
    if not kyc_profile.legal_entity_name.strip():
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="KYC-LEGAL-ENTITY-EMPTY",
                message="SoRKycProfile.legal_entity_name must be non-empty.",
                evidence_pointer="legal_entity_name",
            )
        )
    findings.extend(validate_sor_tax_registrations(kyc_profile, tax_validation_rules))

    # Check 7: Structural Tag & Quantity Bijection
    findings.extend(
        _compare_tag_quantity_bijection(
            expected_tag_quantities=expected_tag_quantities,
            actual_tag_quantities=compiled_tag_quantities,
            rule_id_prefix="TAG-PRECOMMIT",
        )
    )

    findings_tuple = tuple(findings)
    phase_label = "PRE_COMMIT_DOMAIN_GATE"
    report_sha = _compute_report_sha256(
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        phase_label=phase_label,
        findings=findings_tuple,
    )
    return PreIssuanceReleaseGateReport(
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        phase_label=phase_label,
        findings=findings_tuple,
        report_sha256=report_sha,
    )


def evaluate_post_render_byte_release_gate(
    *,
    quote_case_uuid: UUID,
    revision_label: str,
    quote_reference_no: str,
    projected_text_surfaces: tuple[tuple[str, str], ...],
    suppress_local_agent_footer: bool,
    local_agent_forbidden_tokens: tuple[str, ...],
    kyc_profile: SoRKycProfile,
    tax_validation_rules: tuple[TaxIdValidationRule, ...],
    forbidden_internal_leak_tokens: tuple[str, ...],
    currency_family_patterns: tuple[tuple[str, str], ...],
    pricing_in_scope: bool,
    expected_tag_quantities: tuple[tuple[str, Decimal], ...],
    extracted_rendered_tag_quantities: tuple[tuple[str, Decimal], ...],
    deviations: tuple[BilateralDeviationEntry, ...],
    require_explicit_deviation_table_copy: bool,
    rendered_deviation_sheet_ids: frozenset[str],
) -> PreIssuanceReleaseGateReport:
    """Executes deterministic Post-Render byte/text surface checks prior to WORM upload."""
    findings: list[ReleaseGateFinding] = []

    # Check 1: Post-Render Bilateral Deviation & Void-Elsewhere Verification
    for dev in deviations:
        must_mirror = require_explicit_deviation_table_copy or dev.requires_buyer_schedule_copy
        if must_mirror and dev.deviation_id not in rendered_deviation_sheet_ids:
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.BILATERAL_DEVIATION_AND_VOID_ELSEWHERE,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="DEV-POSTRENDER-MISSING-COPY",
                    message=(
                        f"Deviation '{dev.deviation_id}' missing from rendered buyer deviation sheet."
                    ),
                    evidence_pointer=dev.deviation_id,
                )
            )

    # Check 4: Negative Post-Render Scan for Suppressed Local Agent Tokens
    if suppress_local_agent_footer:
        clean_agent_tokens = tuple(t.strip() for t in local_agent_forbidden_tokens if t.strip())
        for surface_name, surface_text in projected_text_surfaces:
            lower_text = surface_text.lower()
            for tok in clean_agent_tokens:
                if tok.lower() in lower_text:
                    findings.append(
                        ReleaseGateFinding(
                            check_code=ReleaseGateCheckCode.LOCAL_AGENT_FOOTER_SUPPRESSION,
                            severity=ReleaseGateSeverity.RED_BLOCKER,
                            rule_id="AGENT-FOOTER-TOKEN-LEAK",
                            message=(
                                f"Suppressed local-agent token '{tok}' leaked into rendered surface '{surface_name}'."
                            ),
                            evidence_pointer=f"{surface_name}:{tok}",
                        )
                    )

    # Check 5: Re-Verify SoR KYC & Tax-ID Checksums Independently
    if not kyc_profile.legal_entity_name.strip():
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.SOR_KYC_AND_TAX_ID_CHECKSUM,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="KYC-LEGAL-ENTITY-EMPTY",
                message="SoRKycProfile.legal_entity_name must be non-empty.",
                evidence_pointer="legal_entity_name",
            )
        )
    findings.extend(validate_sor_tax_registrations(kyc_profile, tax_validation_rules))

    # Check 6: Wall-1 Zero-Price Leak (P-53 RS485-Safe) & v2 Single-Currency Homogeneity
    compiled_families: list[tuple[str, re.Pattern[str]]] = [
        (fam_code.strip().upper(), re.compile(pat, re.IGNORECASE | re.ASCII))
        for fam_code, pat in currency_family_patterns
        if fam_code.strip() and pat.strip()
    ]
    if not pricing_in_scope:
        for surface_name, surface_text in projected_text_surfaces:
            default_match = _WALL_ONE_CURRENCY_RE.search(surface_text)
            if default_match is not None:
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.WALL1_PRICE_AND_CURRENCY_HOMOGENEITY,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id="WALL1-CURRENCY-LEAK",
                        message=(
                            f"Wall-1 forbidden commercial/currency token '{default_match.group(0)}' "
                            f"detected in surface '{surface_name}'."
                        ),
                        evidence_pointer=f"{surface_name}:{default_match.group(0)}",
                    )
                )
                continue
            for fam_code, fam_re in compiled_families:
                fam_match = fam_re.search(surface_text)
                if fam_match is not None:
                    findings.append(
                        ReleaseGateFinding(
                            check_code=ReleaseGateCheckCode.WALL1_PRICE_AND_CURRENCY_HOMOGENEITY,
                            severity=ReleaseGateSeverity.RED_BLOCKER,
                            rule_id=f"WALL1-CURRENCY-FAMILY-{fam_code}",
                            message=(
                                f"Wall-1 forbidden currency token '{fam_match.group(0)}' "
                                f"({fam_code}) detected in surface '{surface_name}'."
                            ),
                            evidence_pointer=f"{surface_name}:{fam_match.group(0)}",
                        )
                    )
                    break
    else:
        matched_families: set[str] = set()
        for _surface_name, surface_text in projected_text_surfaces:
            for fam_code, fam_re in compiled_families:
                if fam_re.search(surface_text) is not None:
                    matched_families.add(fam_code)
        if len(matched_families) > 1:
            ordered_fams = ",".join(sorted(matched_families))
            findings.append(
                ReleaseGateFinding(
                    check_code=ReleaseGateCheckCode.WALL1_PRICE_AND_CURRENCY_HOMOGENEITY,
                    severity=ReleaseGateSeverity.RED_BLOCKER,
                    rule_id="V2-MULTI-CURRENCY-CONTAMINATION",
                    message=(
                        f"Multiple incompatible currency families detected in rendered proposal: {ordered_fams}."
                    ),
                    evidence_pointer=ordered_fams,
                )
            )

    # Check 7: Forbidden Internal Tokens, Revision Header Parity & Rendered Tag/Qty Bijection
    clean_internal_tokens = tuple(t.strip() for t in forbidden_internal_leak_tokens if t.strip())
    expected_rev_u = revision_label.strip().upper()
    ref_rev_re = (
        re.compile(
            re.escape(quote_reference_no.strip()) + r"[-/\s]+(R\d+)\b",
            re.IGNORECASE | re.ASCII,
        )
        if quote_reference_no.strip()
        else None
    )
    expected_rev_seen_anywhere = not expected_rev_u

    for surface_name, surface_text in projected_text_surfaces:
        lower_text = surface_text.lower()
        for tok in clean_internal_tokens:
            if tok.lower() in lower_text:
                findings.append(
                    ReleaseGateFinding(
                        check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                        severity=ReleaseGateSeverity.RED_BLOCKER,
                        rule_id="INTERNAL-LEAK-TOKEN",
                        message=(
                            f"Forbidden internal token '{tok}' leaked into rendered surface '{surface_name}'."
                        ),
                        evidence_pointer=f"{surface_name}:{tok}",
                    )
                )

        if expected_rev_u:
            if re.search(
                r"(?<![A-Z0-9])" + re.escape(expected_rev_u) + r"(?![A-Z0-9])",
                surface_text.upper(),
                re.ASCII,
            ):
                expected_rev_seen_anywhere = True

            for rev_match in _EXPLICIT_REV_HEADER_RE.finditer(surface_text):
                found_rev = rev_match.group(1).upper()
                if found_rev != expected_rev_u:
                    findings.append(
                        ReleaseGateFinding(
                            check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                            severity=ReleaseGateSeverity.RED_BLOCKER,
                            rule_id="REVISION-HEADER-DRIFT",
                            message=(
                                f"Stale revision header '{found_rev}' != expected '{expected_rev_u}' "
                                f"on surface '{surface_name}'."
                            ),
                            evidence_pointer=f"{surface_name}:{found_rev}",
                        )
                    )
            if ref_rev_re is not None:
                for ref_match in ref_rev_re.finditer(surface_text):
                    found_rev = ref_match.group(1).upper()
                    if found_rev != expected_rev_u:
                        findings.append(
                            ReleaseGateFinding(
                                check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                                severity=ReleaseGateSeverity.RED_BLOCKER,
                                rule_id="REVISION-REF-HEADER-DRIFT",
                                message=(
                                    f"Stale quote reference revision '{found_rev}' != expected "
                                    f"'{expected_rev_u}' on surface '{surface_name}'."
                                ),
                                evidence_pointer=f"{surface_name}:{found_rev}",
                            )
                        )

    if projected_text_surfaces and expected_rev_u and not expected_rev_seen_anywhere:
        findings.append(
            ReleaseGateFinding(
                check_code=ReleaseGateCheckCode.INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION,
                severity=ReleaseGateSeverity.RED_BLOCKER,
                rule_id="REVISION-HEADER-MISSING",
                message=(
                    f"Expected revision label '{expected_rev_u}' not present on any rendered surface."
                ),
                evidence_pointer=expected_rev_u,
            )
        )

    findings.extend(
        _compare_tag_quantity_bijection(
            expected_tag_quantities=expected_tag_quantities,
            actual_tag_quantities=extracted_rendered_tag_quantities,
            rule_id_prefix="TAG-POSTRENDER",
        )
    )

    findings_tuple = tuple(findings)
    phase_label = "POST_RENDER_BYTE_GATE"
    report_sha = _compute_report_sha256(
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        phase_label=phase_label,
        findings=findings_tuple,
    )
    return PreIssuanceReleaseGateReport(
        quote_case_uuid=quote_case_uuid,
        revision_label=revision_label,
        phase_label=phase_label,
        findings=findings_tuple,
        report_sha256=report_sha,
    )


__all__: tuple[str, ...] = (
    "BASE36_ALPHABET",
    "WALL_ONE_CURRENCY_REGEX",
    "compute_mod36_weighted_check_char",
    "evaluate_post_render_byte_release_gate",
    "evaluate_pre_commit_release_gate",
    "validate_sor_tax_registrations",
    "verify_luhn_numeric_checksum",
    "verify_mod97_iban_style_checksum",
)
