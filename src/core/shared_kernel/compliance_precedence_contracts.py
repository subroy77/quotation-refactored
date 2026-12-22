"""Ring 0 Shared Kernel Compliance Precedence, Party Graph & Certificate Contracts (`Q-DS-07`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum, StrEnum
from uuid import UUID


class AuthorityTier(IntEnum):  # Lower integer = higher authority (SQL CHECK & TS enum lockstep)
    T1_BUYER_RFI_OR_ADDENDUM = 1
    T2_LINE_DATASHEET_OR_EMAIL = 2
    T3A_PROJECT_SPEC_BOQ_GAD = 3
    T3B_REF_PRIOR_PO_OR_COMPETITOR = 4
    T4_GENERAL_TENDER_GTC = 5
    T5_INDUSTRY_BASELINE_CODE = 6


class CasePartyRole(StrEnum):
    ORDERING_BILL_TO = "ORDERING_BILL_TO"
    CONSIGNEE_DELIVER_TO = "CONSIGNEE_DELIVER_TO"
    END_USER_OWNER = "END_USER_OWNER"
    CONSULTANT_PMC = "CONSULTANT_PMC"


class GtcClauseChannel(StrEnum):
    TECHNICAL_COMPLIANCE = "TECHNICAL_COMPLIANCE"
    COMMERCIAL_HANDOFF_TRAY = "COMMERCIAL_HANDOFF_TRAY"
    AMBIGUOUS_ABSTAINED_REVIEW = "AMBIGUOUS_ABSTAINED_REVIEW"  # Calibrated abstention (< 9500 bps)


class BrandPolarityKind(StrEnum):  # Exact canonical Q-SS-03 values (SQL CHECK lockstep)
    INBOUND_RESOLD_OEM = "INBOUND_RESOLD_OEM"
    OUTBOUND_CHANNEL_PARTNER = "OUTBOUND_CHANNEL_PARTNER"
    COMPETITOR_EQUIVALENT_SPEC = "COMPETITOR_EQUIVALENT_SPEC"


class OriginClassification(StrEnum):
    DIRECT_OEM_MANUFACTURER = "DIRECT_OEM_MANUFACTURER"
    AUTHORIZED_DISTRIBUTOR_DOMESTIC = "AUTHORIZED_DISTRIBUTOR_DOMESTIC"
    AUTHORIZED_DISTRIBUTOR_FOREIGN = "AUTHORIZED_DISTRIBUTOR_FOREIGN"
    TRADED_RESELLER_UNVERIFIED = "TRADED_RESELLER_UNVERIFIED"


class CertificateSpeciesKind(StrEnum):  # Domain-agnostic C7/INV-2.5 (scheme_code carries MII/etc.)
    STATUTORY_SAFETY_APPROVAL = "STATUTORY_SAFETY_APPROVAL"
    OEM_DISTRIBUTOR_AUTHORIZATION = "OEM_DISTRIBUTOR_AUTHORIZATION"
    LOCAL_CONTENT_ORIGIN_DECLARATION = "LOCAL_CONTENT_ORIGIN_DECLARATION"


class CertificateValidityStatus(StrEnum):
    GREEN_ACTIVE_CLEAR = "GREEN_ACTIVE_CLEAR"
    AMBER_EXPIRING_SOON = "AMBER_EXPIRING_SOON"
    RED_EXPIRES_BEFORE_QUOTE_VALIDITY = "RED_EXPIRES_BEFORE_QUOTE_VALIDITY"
    RED_EXPIRED_OR_MISSING = "RED_EXPIRED_OR_MISSING"


@dataclass(frozen=True, slots=True)
class AuthoritySupersessionReceipt:
    receipt_id: UUID
    attribute_key: str
    winning_tier: AuthorityTier
    superseded_tier: AuthorityTier
    winning_clause_ref: str
    superseded_clause_ref: str
    waiver_code: str  # e.g. "BINDING_PRECEDENCE_ASSUMPTION_WAIVER" or "DOMINATING_NARROWING"
    winning_value_canonical: str
    superseded_value_canonical: str
    created_at_utc: datetime


@dataclass(frozen=True, slots=True)
class PrecedenceConflictAssistCard:
    conflict_id: UUID
    attribute_key: str
    authority_tier: AuthorityTier
    unsat_core_clause_refs: tuple[str, ...]  # Minimal Tarjan SCC / UNSAT_CORE (>= 2 refs)
    recommended_strictest_meet_summary: str | None
    numeric_bounds_decimal: tuple[tuple[str, Decimal | None, Decimal | None], ...]  # Exact Decimal
    requires_engineer_pick: bool = True


@dataclass(frozen=True, slots=True)
class ConflictResolutionDecision:
    conflict_id: UUID
    selected_clause_ref: str
    rationale_note: str
    resolved_by_entra_oid: UUID  # Derived solely from AuthenticatedPrincipal at inbound auth boundary
    resolved_token_uti: str
    resolved_at_utc: datetime


@dataclass(frozen=True, slots=True)
class CasePartyNode:
    party_id: UUID
    party_role: CasePartyRole
    legal_name: str
    country_iso2: str
    tax_jurisdiction_subdivision_code: str | None  # e.g. 2-digit state/province code (Track-2 rules)
    tax_registration_id: str | None                # Jurisdiction-neutral (GSTIN/VAT/EIN)
    partner_profile_id: UUID | None                # FK -> supply_partner_spec_profiles (029.sql)


@dataclass(frozen=True, slots=True)
class CasePartyGraph:
    tenant_id: UUID
    quote_case_uuid: UUID
    parties: tuple[CasePartyNode, ...]


@dataclass(frozen=True, slots=True)
class CommercialHandoffClausePointer:  # Emitted by requirements_compliance; committed to v_terms by commercial_terms_risk
    handoff_item_id: UUID
    clause_ref: str
    clause_category: str
    risk_severity: str  # "HIGH" | "MEDIUM" | "INFO"
    summary_text: str
    require_explicit_deviation_table_copy: bool
    suppress_local_agent_footer: bool
    source_anchor_id: UUID | None
    classification_conf_bps: int  # [0..10000] integer bps; < 9500 routes to AMBIGUOUS_ABSTAINED_REVIEW


@dataclass(frozen=True, slots=True)
class OemOriginProjection:
    oem_row_id: UUID
    oem_brand_name: str
    oem_model_code: str
    brand_polarity: BrandPolarityKind
    country_of_origin_iso2: str | None
    origin_classification: OriginClassification


@dataclass(frozen=True, slots=True)
class CertificateMetadataProjection:
    """Read-only Supply->Demand certificate projection decoupling requirements_compliance from catalog_stewardship."""

    cert_id: UUID
    certificate_species: CertificateSpeciesKind
    scheme_code: str | None
    lifecycle_status: str
    valid_from_date: date
    valid_until_date: date | None
    covered_families: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CertificateValidityCheckResult:
    cert_id: UUID | None
    certificate_species: CertificateSpeciesKind
    scheme_code: str | None
    status: CertificateValidityStatus
    days_remaining_from_evaluation: int | None
    days_margin_past_quote_validity: int | None


__all__: tuple[str, ...] = (
    "AuthoritySupersessionReceipt",
    "AuthorityTier",
    "BrandPolarityKind",
    "CasePartyGraph",
    "CasePartyNode",
    "CasePartyRole",
    "CertificateMetadataProjection",
    "CertificateSpeciesKind",
    "CertificateValidityCheckResult",
    "CertificateValidityStatus",
    "CommercialHandoffClausePointer",
    "ConflictResolutionDecision",
    "GtcClauseChannel",
    "OemOriginProjection",
    "OriginClassification",
    "PrecedenceConflictAssistCard",
)
