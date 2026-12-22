"""Ring 2 Bounded Context: Bilateral Technical Deviation Schedule Compiler (`Q-DS-22`).

Pure sub-compiler inside sole `v_proposal` writer `proposal_closure` assembling sequential
`DEV-001..` entries from engineer overrides, non-`SATISFIED` compliance verdicts, and
disclosure-required verbal assertions (`0` floats, `0` `Any`, `0` lateral imports).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.shared_kernel.override_and_epoch_governance import (
    QuoteOverrideReasonKind,
    render_protective_offer_deviation_clause,
)
from src.core.shared_kernel.proposal_release_contracts import BilateralDeviationEntry
from src.core.shared_kernel.schedule_quotient_models import (
    VerbalAssertionStatus,
    VerbalSalesAssertionReceipt,
)
from src.core.systems.specification_compliance_engine import (
    DeonticComplianceVerdict,
    VerdictState,
)


@dataclass(frozen=True, slots=True)
class EngineerOverrideDeviationInput:
    """Immutable engineer override record transformed into a bilateral deviation entry."""

    buyer_clause_reference: str
    buyer_requirement_summary: str
    offered_value_summary: str
    reason_kind: QuoteOverrideReasonKind
    affected_tag_labels: tuple[str, ...] = ()
    rationale_note: str = ""


def _compose_override_statement(inp: EngineerOverrideDeviationInput) -> str:
    parts: list[str] = []
    if inp.offered_value_summary.strip():
        parts.append(inp.offered_value_summary.strip())
    if inp.rationale_note.strip():
        parts.append(inp.rationale_note.strip())
    protective = render_protective_offer_deviation_clause(inp.reason_kind)
    if protective is not None and protective not in parts:
        parts.append(protective)
    return " ".join(parts) if parts else inp.reason_kind.value


def compile_bilateral_deviation_schedule(
    *,
    override_inputs: tuple[EngineerOverrideDeviationInput, ...],
    compliance_verdicts: tuple[DeonticComplianceVerdict, ...],
    verbal_assertions: tuple[VerbalSalesAssertionReceipt, ...] = (),
    require_buyer_schedule_copy: bool = False,
) -> tuple[BilateralDeviationEntry, ...]:
    """Compile ordered sequential `DEV-001..` bilateral deviation entries for offer & buyer schedules."""
    entries: list[BilateralDeviationEntry] = []
    seq = 1

    # 1. Engineer manual overrides with mandatory protective clauses where applicable.
    for inp in override_inputs:
        entries.append(
            BilateralDeviationEntry(
                deviation_id=f"DEV-{seq:03d}",
                source_origin=f"ENGINEER_OVERRIDE:{inp.reason_kind.value}",
                buyer_clause_reference=inp.buyer_clause_reference.strip() or "BUYER_SPEC",
                buyer_requirement_summary=inp.buyer_requirement_summary.strip(),
                offered_deviation_statement=_compose_override_statement(inp),
                affected_tag_labels=tuple(sorted(set(inp.affected_tag_labels))),
                requires_buyer_schedule_copy=require_buyer_schedule_copy,
            )
        )
        seq += 1

    # 2. Non-SATISFIED deontic compliance verdicts.
    for verdict in compliance_verdicts:
        if verdict.verdict_state is VerdictState.SATISFIED:
            continue
        detail_parts = [verdict.summary_text.strip()]
        if verdict.counterexample_detail and verdict.counterexample_detail.strip():
            detail_parts.append(verdict.counterexample_detail.strip())
        statement = " — ".join(p for p in detail_parts if p) or verdict.verdict_state.value
        entries.append(
            BilateralDeviationEntry(
                deviation_id=f"DEV-{seq:03d}",
                source_origin=f"COMPLIANCE_VERDICT:{verdict.verdict_state.value}",
                buyer_clause_reference=verdict.verdict_id,
                buyer_requirement_summary=verdict.clause_domain,
                offered_deviation_statement=statement,
                affected_tag_labels=verdict.source_span_ids,
                requires_buyer_schedule_copy=require_buyer_schedule_copy,
            )
        )
        seq += 1

    # 3. Disclosure-required verbal assertions not rejected/superseded.
    for assertion in verbal_assertions:
        if (
            not assertion.requires_offer_disclosure
            or assertion.status is VerbalAssertionStatus.REJECTED_SUPERSEDED
        ):
            continue
        entries.append(
            BilateralDeviationEntry(
                deviation_id=f"DEV-{seq:03d}",
                source_origin=f"VERBAL_ASSERTION:{assertion.status.value}",
                buyer_clause_reference=assertion.speaker_or_email_ref,
                buyer_requirement_summary=f"{assertion.asserted_field}: {assertion.asserted_value}",
                offered_deviation_statement=(
                    f"Quoted basis per verbal assertion ({assertion.speaker_or_email_ref}); "
                    "subject to written buyer confirmation prior to purchase order."
                ),
                affected_tag_labels=(),
                requires_buyer_schedule_copy=require_buyer_schedule_copy,
            )
        )
        seq += 1

    return tuple(entries)


__all__: tuple[str, ...] = (
    "EngineerOverrideDeviationInput",
    "compile_bilateral_deviation_schedule",
)
