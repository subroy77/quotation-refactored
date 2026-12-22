"""Ring 3A Driving Ports for Customer RFQ Intake & Engineering Quotation Workbench.

Pure Python 3.12 Typing Protocols and frozen DTOs (`0` external SDKs, `0` floats, `0` `Any`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Protocol, runtime_checkable

from src.core.contexts.proposal_closure.aggregates import (
    RenderedArtifactBundle,
    WholeQuoteAggregateState,
)
from src.core.shared_kernel.identity_and_governance import StepUpPrincipalAttestation
from src.core.shared_kernel.primitives import (
    ApprovalGrant,
    FrozenQuoteSnapshot,
    JsonObject,
)
from src.core.systems.quotation_evaluation_oracle import CaseUATScorecard
from src.core.systems.quotation_lifecycle_engine import LifecycleStage
from src.core.systems.skill_playbook_engine import ContractedSkillPlaybook
from src.core.systems.specification_compliance_engine import (
    CoupledVesselPhysicsEvaluation,
    DeonticComplianceVerdict,
    LineItemSpecificationCluster,
)


_EMPTY_SLOT_TOKENS: Mapping[str, str] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class DemandRfqLineInput:
    """Single customer technical RFQ line item submitted to the Quotation RFQ Intake Use Case."""

    line_id: str
    raw_specification: str
    family_id: str | None = None
    tag_numbers: tuple[str, ...] = ()
    quantity: int = 1
    fluid_name: str = ""
    wetted_material: str = ""
    operating_temp_c: Decimal | None = None
    operating_pressure_bar: Decimal | None = None
    fluid_sg: Decimal | None = None
    center_to_center_mm: Decimal | None = None
    requires_hazardous_exd: bool = False
    steam_service: bool = False
    unknown_proprietary_fluid: bool = False
    proposed_slot_tokens: Mapping[str, str] = _EMPTY_SLOT_TOKENS

    def __post_init__(self) -> None:
        if not isinstance(self.proposed_slot_tokens, MappingProxyType):
            object.__setattr__(
                self,
                "proposed_slot_tokens",
                MappingProxyType(dict(self.proposed_slot_tokens)),
            )


DemandRfqLineRequest = DemandRfqLineInput


@dataclass(frozen=True, slots=True)
class DemandRfqLineEvaluation:
    """Per-line synthesis, attention-frame, and coupled-physics trace."""

    line_id: str
    family_id: str
    selected_model_code: str
    attention_frame_sha256: str
    prefix_sha256: str
    coupled_physics: CoupledVesselPhysicsEvaluation
    cluster: LineItemSpecificationCluster
    verdict: DeonticComplianceVerdict


@dataclass(frozen=True, slots=True)
class DemandRfqTurnOutcome:
    """Complete multi-line Demand-Side RFQ turn outcome across Lifecycle Stages S1..S8."""

    quote_case_id: str
    revision_label: str
    lifecycle_stage: LifecycleStage
    visited_stages: tuple[LifecycleStage, ...]
    playbook_sha256: str
    commercial_scope_notice: str
    state: WholeQuoteAggregateState
    line_evaluations: tuple[DemandRfqLineEvaluation, ...]
    frozen_snapshot: FrozenQuoteSnapshot | None = None
    rendered_bundle: RenderedArtifactBundle | None = None


@runtime_checkable
class DemandRfqIntakeUseCasePort(Protocol):
    """Inbound Driving Port for multi-line customer RFQ synthesis & optional Stage S8 seal."""

    def execute_rfq_intake_turn(
        self,
        *,
        quote_case_id: str,
        lines: Sequence[DemandRfqLineInput],
        engineer_id: str = "ENG-RFQ-01",
        commit_stage8: bool = False,
        playbook: ContractedSkillPlaybook | None = None,
        approval_signer_fn: Callable[..., ApprovalGrant] | None = None,
        stepup_attestation: StepUpPrincipalAttestation | None = None,
    ) -> DemandRfqTurnOutcome: ...


@runtime_checkable
class QuotationWorkbenchUseCasePort(Protocol):
    """Inbound Driving Port for the Engineering Quotation Workbench & Calibration Suite."""

    def process_enquiry_case(
        self,
        canonical_case_id: str,
    ) -> WholeQuoteAggregateState: ...

    def apply_slot_override(
        self,
        canonical_case_id: str,
        cluster_id: str,
        slot_id: str,
        new_code_token: str,
        engineer_id: str = "",
        correction_scope: str = "SINGLE_QUOTE_OVERRIDE",
        rationale_note: str = "",
    ) -> WholeQuoteAggregateState: ...

    def ratify_holds_and_seal_proposal(
        self,
        canonical_case_id: str,
        engineer_id: str = "",
    ) -> tuple[FrozenQuoteSnapshot, RenderedArtifactBundle]: ...

    def evaluate_case_uat(
        self,
        canonical_case_id: str,
    ) -> CaseUATScorecard: ...

    def run_batch_uat_suite(
        self,
        partition_filter: str = "ALL_85",
    ) -> JsonObject: ...

    def serialize_case_for_ui(
        self,
        canonical_case_id: str,
    ) -> JsonObject: ...

    def get_case_commercial_valuation_dossier(
        self,
        canonical_case_id: str,
    ) -> JsonObject: ...

    def run_isotonic_calibration_audit(
        self,
        *,
        run_live_uat: bool = False,
    ) -> JsonObject: ...

    def evaluate_shadow_nursery_and_canary_promotion(
        self,
        *,
        run_live_uat: bool = False,
    ) -> JsonObject: ...

    def trigger_emergency_autonomy_downgrade(
        self,
        operator_id: str = "ENG-STEWARD-01",
        reason: str = "Manual operator kill-switch",
        reset_to_normal: bool = False,
    ) -> JsonObject: ...

    def get_system_operations_and_finops_summary(self) -> JsonObject: ...

    def get_system_summary_json(self) -> JsonObject: ...


WorkbenchDrivingPort = QuotationWorkbenchUseCasePort
EngineeringWorkbenchDrivingPort = QuotationWorkbenchUseCasePort

__all__: tuple[str, ...] = (
    "DemandRfqIntakeUseCasePort",
    "DemandRfqLineEvaluation",
    "DemandRfqLineInput",
    "DemandRfqLineRequest",
    "DemandRfqTurnOutcome",
    "EngineeringWorkbenchDrivingPort",
    "QuotationWorkbenchUseCasePort",
    "WorkbenchDrivingPort",
)
