"""Ring 3A Driven Ports for Deontic Compliance Policies, Persistence & Wall-1-Fenced Semantic Lifting (`Q-DS-06`).

Pure Python 3.12 Protocols and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`, `0` mutable fields).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from src.core.contexts.intake_triage.aggregates import (
    AirlockDisposition,
    PostOcrVerificationState,
    SourceSpanAnchor,
)
from src.core.contexts.requirements_compliance.deontic_compliance_guards import (
    DeonticComplianceEvaluationResult,
    MissingFactPolicyProfile,
    ToxicInputAnomalyCard,
    ToxicInputGuardPolicyProfile,
)
# Downward promotion shim: Wall1QuarantineBypassError lives in shared_kernel/constitutional_walls.py
from src.core.shared_kernel.constitutional_walls import (
    Wall1QuarantineBypassError as Wall1QuarantineBypassError,
)

ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS: frozenset[AirlockDisposition] = frozenset({
    AirlockDisposition.ADMIT_TECHNICAL_EVIDENCE,
    AirlockDisposition.ADMIT_BUYER_ANNOTATED_REVISION,
    AirlockDisposition.CHIRAL_TURNAROUND_SCHEDULE,  # Post-redaction sanitized copy ONLY!
})
ALLOWED_POST_OCR_STATES: frozenset[PostOcrVerificationState] = frozenset({
    PostOcrVerificationState.NOT_REQUIRED,
    PostOcrVerificationState.VERIFIED_ADMITTED,
})


@dataclass(frozen=True, slots=True)
class AdmittedBuyerSpanBatch:
    """Post-Gate-0 Wall-1 input envelope (0 QUARANTINE_* / PENDING_POST_OCR / sub-vendor bytes)."""

    artifact_id: str
    airlock_disposition: AirlockDisposition
    post_ocr_state: PostOcrVerificationState
    sanitized_blob_uri: str  # Strictly demand-rfq-sanitized/{tenant_id}/...
    spans: tuple[SourceSpanAnchor, ...]


@dataclass(frozen=True, slots=True)
class LiftedRequirementSlotProposal:
    """Single lifted buyer requirement slot proposal with integer bps confidence."""

    line_uuid: str
    attribute_key: str
    normalized_value: str
    unit_code: str | None
    confidence_bps: int
    source_span_ids: tuple[str, ...]


@runtime_checkable
class DeonticCompliancePolicyRepositoryPort(Protocol):
    """Single-mode read-only Driven Port (executes inside tenant_scoped_read_tx / SET LOCAL TRANSACTION READ ONLY)."""

    async def load_missing_fact_policy(
        self,
        *,
        tenant_id: UUID,
        pinned_epoch_sha256: str,
    ) -> MissingFactPolicyProfile: ...

    async def load_toxic_input_guard_policy(
        self,
        *,
        tenant_id: UUID,
        pinned_epoch_sha256: str,
    ) -> ToxicInputGuardPolicyProfile: ...


@runtime_checkable
class DeonticCompliancePersistencePort(Protocol):
    """Single-mode PG16 FORCE RLS Driven Port for migrations/033 (reads use SET LOCAL TRANSACTION READ ONLY)."""

    async def persist_compliance_evaluation(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_compliance: int,
        result: DeonticComplianceEvaluationResult,
    ) -> None: ...

    async def load_compliance_evaluation(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        revision_label: str,
        v_compliance: int,
    ) -> DeonticComplianceEvaluationResult | None: ...


@runtime_checkable
class AsyncSemanticSlotLifterPort(Protocol):
    """Async Driven Port (upgrading sync quotation_driven_ports.py:154-162 SemanticSlotLifterPort).

    Precondition: Every AdmittedBuyerSpanBatch MUST satisfy airlock_disposition in
    ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS and post_ocr_state in ALLOWED_POST_OCR_STATES
    else raise Wall1QuarantineBypassError before any foundryDemandLive invocation.
    Executes strictly outside PG16 DB transactions.
    """

    async def lift_admitted_buyer_spans(
        self,
        *,
        tenant_id: UUID,
        quote_case_uuid: UUID,
        pinned_epoch_sha256: str,
        batches: tuple[AdmittedBuyerSpanBatch, ...],
        guard_policy: ToxicInputGuardPolicyProfile,
    ) -> tuple[tuple[LiftedRequirementSlotProposal, ...], tuple[ToxicInputAnomalyCard, ...]]: ...


__all__: tuple[str, ...] = (
    "ALLOWED_COMPLIANCE_AIRLOCK_DISPOSITIONS",
    "ALLOWED_POST_OCR_STATES",
    "AdmittedBuyerSpanBatch",
    "AsyncSemanticSlotLifterPort",
    "DeonticCompliancePersistencePort",
    "DeonticCompliancePolicyRepositoryPort",
    "LiftedRequirementSlotProposal",
    "Wall1QuarantineBypassError",
)
