"""Ring 0 Shared Kernel Multiplicative UAT Gate, Safety Exception Overlays & PPI Prose Contracts (`Q-DS-29`).

Pure Python stdlib frozen value objects and enums (`0` upward imports, `0` floats, `0` `Any`, `0` math).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
import re
from uuid import UUID

_HEX_64_RE = re.compile(r"\A[0-9a-f]{64}\Z", re.ASCII)

_HEX_128_RE = re.compile(r"\A[0-9a-f]{128}\Z", re.ASCII)

_BLOB_URI_RE = re.compile(
    r"\Ablob://[a-z0-9][a-z0-9-]{2,62}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/[^\s]+\Z",
    re.ASCII,
)

ALLOWED_OVERLAY_AUTH_MODES: frozenset[str] = frozenset(
    {"ENTRA_OIDC_V2", "EPHEMERAL_OIDC_RS256"}
)


class SafetyExceptionClass(StrEnum):
    SILENT_EX_DOWNGRADE_VETO = "SILENT_EX_DOWNGRADE_VETO"
    LAWFUL_IS_BARRIER_WP_EXEMPTION = "LAWFUL_IS_BARRIER_WP_EXEMPTION"
    FLUID_PHASE_MISMATCH_VETO = "FLUID_PHASE_MISMATCH_VETO"
    NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS = "NEGATIVE_PRESSURE_VACUUM_SIGN_LOSS"
    CROSS_SHEET_SG_OR_TAG_DROP = "CROSS_SHEET_SG_OR_TAG_DROP"
    SILENT_TEMP_OR_RANGE_DERATING = "SILENT_TEMP_OR_RANGE_DERATING"
    SILENT_WETTED_MOC_SUBSTITUTION = "SILENT_WETTED_MOC_SUBSTITUTION"
    QUANTITY_OR_SIZE_COLLAPSE = "QUANTITY_OR_SIZE_COLLAPSE"
    LEGAL_KYC_TAX_OR_WARRANTY_DRIFT = "LEGAL_KYC_TAX_OR_WARRANTY_DRIFT"
    TOXIC_CORRUPT_DATASHEET_ANOMALY = "TOXIC_CORRUPT_DATASHEET_ANOMALY"


class SafetyExceptionAdjudicationStatus(StrEnum):
    RATIFIED_ACTIVE = "RATIFIED_ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, slots=True)
class Dev55SafetyExceptionOverlayRecord:
    """1-to-1 lockstep DTO for 042 demand_uat_safety_exception_overlays (strictly DEV_55; 0 holdout waivers)."""

    overlay_id: UUID
    tenant_id: UUID
    eval_partition: str
    case_id: str
    item_tag_or_slot_key: str
    exception_class: SafetyExceptionClass
    historical_offer_defect_summary: str
    expected_safe_system_verdict: str
    buyer_clause_evidence_sha256: str
    buyer_clause_evidence_blob_uri: str | None
    adjudication_status: SafetyExceptionAdjudicationStatus
    supersedes_overlay_id: UUID | None
    proposer_entra_oid: UUID
    proposer_auth_mode: str
    proposer_token_uti_sha256: str
    proposer_auth_age_seconds: int
    approver_entra_oid: UUID
    approver_auth_mode: str
    approver_token_uti_sha256: str
    approver_auth_age_seconds: int
    notary_key_id: str
    notary_key_role_scope: str
    notary_ed25519_sig_hex: str
    created_at_utc: datetime

    def __post_init__(self) -> None:
        if self.eval_partition != "DEV_55":
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_FORBIDDEN_OUTSIDE_DEV_55")
        if not self.case_id.strip() or len(self.case_id) > 32:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_CASE_ID")
        if not self.item_tag_or_slot_key.strip() or len(self.item_tag_or_slot_key) > 128:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_ITEM_TAG_OR_SLOT_KEY")
        if not self.historical_offer_defect_summary.strip() or len(self.historical_offer_defect_summary) > 1024:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_DEFECT_SUMMARY")
        if not self.expected_safe_system_verdict.strip() or len(self.expected_safe_system_verdict) > 1024:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_EXPECTED_VERDICT")
        for label, digest in (
            ("buyer_clause_evidence_sha256", self.buyer_clause_evidence_sha256),
            ("proposer_token_uti_sha256", self.proposer_token_uti_sha256),
            ("approver_token_uti_sha256", self.approver_token_uti_sha256),
        ):
            if not _HEX_64_RE.fullmatch(digest):
                raise ValueError(f"SAFETY_EXCEPTION_OVERLAY_INVALID_SHA256:{label}")
        if self.supersedes_overlay_id == self.overlay_id:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_SELF_SUPERSESSION_FORBIDDEN")
        if (
            self.adjudication_status is not SafetyExceptionAdjudicationStatus.RATIFIED_ACTIVE
            and self.supersedes_overlay_id is None
        ):
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_NON_ACTIVE_ROW_MUST_SUPERSEDE_TARGET")
        if self.proposer_entra_oid == self.approver_entra_oid:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_REQUIRES_TWO_DISTINCT_HUMANS")
        if (
            self.proposer_auth_mode not in ALLOWED_OVERLAY_AUTH_MODES
            or self.approver_auth_mode not in ALLOWED_OVERLAY_AUTH_MODES
        ):
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_AUTH_MODE")
        if self.proposer_token_uti_sha256 == self.approver_token_uti_sha256:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_REQUIRES_DISTINCT_TOKEN_UTIS")
        if (
            isinstance(self.proposer_auth_age_seconds, bool)
            or isinstance(self.approver_auth_age_seconds, bool)
            or self.proposer_auth_age_seconds < 0
            or not (0 <= self.approver_auth_age_seconds <= 900)
        ):
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_STEP_UP_AUTH_EXPIRED")
        if not self.notary_key_id.strip():
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_EMPTY_NOTARY_KEY_ID")
        if self.notary_key_role_scope != "WORKBENCH_GOVERNANCE":
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_REQUIRES_WORKBENCH_GOVERNANCE_KEY")
        if (
            not _HEX_128_RE.fullmatch(self.notary_ed25519_sig_hex)
            or self.notary_ed25519_sig_hex[:64] == self.notary_ed25519_sig_hex[64:]
        ):
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_OR_FORGED_ED25519_SIG")
        if self.buyer_clause_evidence_blob_uri is not None:
            uri = self.buyer_clause_evidence_blob_uri
            if (
                len(uri) > 254
                or ".." in uri
                or not _BLOB_URI_RE.fullmatch(uri)
                or uri.startswith("blob://eval-blind-holdout-vault/")
                or uri.split("/", 4)[3] != str(self.tenant_id).lower()
            ):
                raise ValueError("SAFETY_EXCEPTION_OVERLAY_INVALID_EVIDENCE_BLOB_URI")
        if self.created_at_utc.tzinfo is None or self.created_at_utc.utcoffset() is None:
            raise ValueError("SAFETY_EXCEPTION_OVERLAY_CREATED_AT_MUST_BE_TZ_AWARE")


@dataclass(frozen=True, slots=True)
class PpiProseRectificationInput:
    generator_model_family: str
    judge_model_family: str
    unlabeled_judge_scores_bps: tuple[int, ...]
    gold_paired_scores_bps: tuple[tuple[int, int], ...]
    z_critical_decimal: Decimal = Decimal("1.96")
    min_lcb95_threshold_bps: int = 9500

    def __post_init__(self) -> None:
        if not isinstance(self.z_critical_decimal, Decimal) or not self.z_critical_decimal.is_finite():
            raise ValueError("PPI_Z_CRITICAL_MUST_BE_FINITE_DECIMAL")
        if (
            isinstance(self.min_lcb95_threshold_bps, bool)
            or not isinstance(self.min_lcb95_threshold_bps, int)
        ):
            raise ValueError("PPI_MIN_LCB95_THRESHOLD_MUST_BE_STRICT_INT")


@dataclass(frozen=True, slots=True)
class PpiProseRectificationVerdict:
    theta_ppi_bps: int
    rectifier_bps: int
    se_bps: int
    lcb95_bps: int
    unlabeled_count_n: int
    gold_count_n: int
    cross_family_isolated: bool
    prose_gate_passed: bool
    rejection_reason: str | None


@dataclass(frozen=True, slots=True)
class PassKReliabilitySummary:
    tier_a_deterministic_k_eff: int
    tier_b_trials_k: int
    pass_k_rate_bps: int
    wald_sprt_short_circuited: bool


@dataclass(frozen=True, slots=True)
class MultiplicativeUatGateVerdict:
    i_safe: bool
    i_prose: bool
    weighted_3warrant_bps: int
    delta_gen_bps: int
    gate_passed: bool
    blocking_reason_codes: tuple[str, ...]
    overlay_bundle_sha256: str


__all__: tuple[str, ...] = (
    "ALLOWED_OVERLAY_AUTH_MODES",
    "Dev55SafetyExceptionOverlayRecord",
    "MultiplicativeUatGateVerdict",
    "PassKReliabilitySummary",
    "PpiProseRectificationInput",
    "PpiProseRectificationVerdict",
    "SafetyExceptionAdjudicationStatus",
    "SafetyExceptionClass",
)
