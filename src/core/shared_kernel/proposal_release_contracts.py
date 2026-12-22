"""Ring 0 Shared Kernel Proposal Release, Turnaround Schedule & Pre-Issuance Gate Contracts (`Q-DS-20`, `Q-DS-21`, `Q-DS-22`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

type TurnaroundCellScalar = str | int | Decimal | bool | None


class ProposalEnvelopeMode(StrEnum):
    """Two-envelope separation mode enforced under Wall 1."""

    TECHNICAL_ONLY_UNPRICED = "TECHNICAL_ONLY_UNPRICED"
    TECHNICAL_AND_COMMERCIAL_SEPARATE = "TECHNICAL_AND_COMMERCIAL_SEPARATE"


@dataclass(frozen=True, slots=True)
class ResolvedChannelStationeryBinding:
    """Reconciled tri-way channel lens, template binding, and Band-B stationery overlay."""

    tenant_id: UUID
    canonical_channel_code: str
    template_pack_binding_code: str
    band_b_theme_sha256: str
    required_whitelist_scope_tag: str | None
    excluded_scope_tags: frozenset[str]
    default_unqualified_ex_jurisdiction: str
    auto_promote_boiler_jurisdiction: str | None
    partner_rebrand_prefix_pairs: tuple[tuple[str, str], ...]
    legacy_scope_alias_used: str | None = None


@dataclass(frozen=True, slots=True)
class RenderedProposalBytesBundle:
    """Pure in-memory projected bytes returned by synchronous proposal bundle projectors."""

    quote_reference_no: str
    revision_label: str
    envelope_mode: ProposalEnvelopeMode
    template_pack_sha256: str
    channel_binding_code: str
    docx_bytes: bytes
    docx_sha256: str
    pdf_bytes: bytes
    pdf_sha256: str
    xlsx_bytes: bytes
    xlsx_sha256: str
    qap_annexure_docx_bytes: bytes | None = None
    qap_annexure_sha256: str | None = None
    regret_schedule_docx_bytes: bytes | None = None
    regret_schedule_sha256: str | None = None
    check_c8_verified: bool = True


class PortalTurnaroundFormatKind(StrEnum):
    """Jurisdiction- and vendor-neutral portal turnaround mechanics."""

    STRUCTURED_WORKBOOK_META_PRESERVING = "STRUCTURED_WORKBOOK_META_PRESERVING"
    LEGACY_BIFF8_COMPANION_WORKBOOK = "LEGACY_BIFF8_COMPANION_WORKBOOK"
    DELIMITED_SCHEDULE_CSV = "DELIMITED_SCHEDULE_CSV"
    MULTI_ROUND_DEVIATION_WORKBOOK = "MULTI_ROUND_DEVIATION_WORKBOOK"


class TurnaroundCellRole(StrEnum):
    """Semantic role controlling Wall-1 blanking and OWASP formula neutralization."""

    TECHNICAL_SPEC_VALUE = "TECHNICAL_SPEC_VALUE"
    COMMERCIAL_RATE_OR_PRICE = "COMMERCIAL_RATE_OR_PRICE"
    COMMERCIAL_REMARK_TEXT = "COMMERCIAL_REMARK_TEXT"
    DEVIATION_RESPONSE_TEXT = "DEVIATION_RESPONSE_TEXT"
    QUANTITY_VALUE = "QUANTITY_VALUE"


@dataclass(frozen=True, slots=True)
class TurnaroundCellWriteSpec:
    """Strictly typed cell write command replacing legacy object-typed mapping (0 float)."""

    sheet_name: str
    cell_coordinate: str
    cell_role: TurnaroundCellRole
    value: TurnaroundCellScalar
    source_tag_label: str = ""


@dataclass(frozen=True, slots=True)
class TurnaroundFillReceipt:
    """Immutable receipt and structural conservation proof for a rendered buyer turnaround file."""

    format_kind: PortalTurnaroundFormatKind
    source_artifact_id: UUID
    source_sanitized_blob_uri: str
    redacted_projection_blob_uri: str | None
    output_filename: str
    output_media_type: str
    output_bytes: bytes
    output_sha256: str
    filled_cells_count: int
    preserved_formula_cells_count: int
    owasp_escaped_cells_count: int
    hidden_sheets_verified_intact: bool
    wall1_zero_price_verified: bool
    companion_notice_code: str | None
    cell_audit_entries: tuple[tuple[str, str, str, str], ...]


class ReleaseGateCheckCode(StrEnum):
    """Canonical deterministic Pre-Issuance Release Gate check identifiers."""

    BILATERAL_DEVIATION_AND_VOID_ELSEWHERE = "BILATERAL_DEVIATION_AND_VOID_ELSEWHERE"
    SCOPE_TAILORED_WARRANTY_PARITY = "SCOPE_TAILORED_WARRANTY_PARITY"
    BILL_TO_TAX_REGIME_PARITY = "BILL_TO_TAX_REGIME_PARITY"
    LOCAL_AGENT_FOOTER_SUPPRESSION = "LOCAL_AGENT_FOOTER_SUPPRESSION"
    SOR_KYC_AND_TAX_ID_CHECKSUM = "SOR_KYC_AND_TAX_ID_CHECKSUM"
    WALL1_PRICE_AND_CURRENCY_HOMOGENEITY = "WALL1_PRICE_AND_CURRENCY_HOMOGENEITY"
    INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION = (
        "INTERNAL_TOKEN_REVISION_AND_TAG_CONSERVATION"
    )


class ReleaseGateSeverity(StrEnum):
    """Blocking versus advisory release gate severity."""

    GREEN = "GREEN"
    AMBER = "AMBER"
    RED_BLOCKER = "RED_BLOCKER"


class TaxIdAlgorithmKind(StrEnum):
    """Pluggable deterministic pure-Python identifier validation algorithms."""

    REGEX_STRICT = "REGEX_STRICT"
    MOD36_WEIGHTED_ALPHANUM = "MOD36_WEIGHTED_ALPHANUM"
    MOD97_IBAN_STYLE = "MOD97_IBAN_STYLE"
    LUHN_NUMERIC = "LUHN_NUMERIC"


@dataclass(frozen=True, slots=True)
class TaxRegistrationEntry:
    """Single authoritative tax or statutory registration identifier."""

    schema_code: str
    identifier_value: str


@dataclass(frozen=True, slots=True)
class TaxIdValidationRule:
    """Declarative validation rule loaded from normative packs (zero country hardcodes in core)."""

    schema_code: str
    country_iso2: str
    exact_length: int
    regex_pattern: str
    algorithm_kind: TaxIdAlgorithmKind
    embedded_parent_schema_code: str | None = None
    embedded_slice_start: int = 0
    embedded_slice_end: int = 0


@dataclass(frozen=True, slots=True)
class SoRKycProfile:
    """Authoritative tenant KYC block loaded from Cartridge or Band-B System of Record."""

    legal_entity_name: str
    registered_address_lines: tuple[str, ...]
    home_country_iso2: str
    home_subdivision_code: str
    tax_registrations: tuple[TaxRegistrationEntry, ...]
    bank_mandate_reference: str
    statutory_cert_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BilateralDeviationEntry:
    """Deterministic technical or commercial deviation item compiled for offer and buyer schedule."""

    deviation_id: str
    source_origin: str
    buyer_clause_reference: str
    buyer_requirement_summary: str
    offered_deviation_statement: str
    affected_tag_labels: tuple[str, ...]
    requires_buyer_schedule_copy: bool


@dataclass(frozen=True, slots=True)
class WarrantyClauseSelection:
    """Scope-tailored warranty output owned by commercial_terms_risk (v_terms)."""

    scope_disposition_code: str
    warranty_clause_code: str
    warranty_duration_days: int
    return_to_base_required: bool
    rendered_clause_text: str
    aligned_certificate_clause_text: str


@dataclass(frozen=True, slots=True)
class TaxRegimeDetermination:
    """Jurisdiction-neutral ORDERING_BILL_TO tax routing output owned by commercial_terms_risk."""

    seller_country_iso2: str
    seller_subdivision_code: str
    bill_to_country_iso2: str
    bill_to_subdivision_code: str
    routed_regime_code: str
    rendered_tax_clause_text: str


@dataclass(frozen=True, slots=True)
class ReleaseGateFinding:
    """Single deterministic check result emitted by the Pre-Issuance Release Gate."""

    check_code: ReleaseGateCheckCode
    severity: ReleaseGateSeverity
    rule_id: str
    message: str
    evidence_pointer: str = ""


@dataclass(frozen=True, slots=True)
class PreIssuanceReleaseGateReport:
    """Aggregate deterministic pass/fail verdict blocking issuance seal and WORM upload."""

    quote_case_uuid: UUID
    revision_label: str
    phase_label: str
    findings: tuple[ReleaseGateFinding, ...]
    report_sha256: str

    @property
    def is_issuable(self) -> bool:
        return all(
            finding.severity != ReleaseGateSeverity.RED_BLOCKER
            for finding in self.findings
        )


__all__: tuple[str, ...] = (
    "BilateralDeviationEntry",
    "PortalTurnaroundFormatKind",
    "PreIssuanceReleaseGateReport",
    "ProposalEnvelopeMode",
    "ReleaseGateCheckCode",
    "ReleaseGateFinding",
    "ReleaseGateSeverity",
    "RenderedProposalBytesBundle",
    "ResolvedChannelStationeryBinding",
    "SoRKycProfile",
    "TaxIdAlgorithmKind",
    "TaxIdValidationRule",
    "TaxRegimeDetermination",
    "TaxRegistrationEntry",
    "TurnaroundCellRole",
    "TurnaroundCellScalar",
    "TurnaroundCellWriteSpec",
    "TurnaroundFillReceipt",
    "WarrantyClauseSelection",
)
