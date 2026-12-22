"""Ring 2 Bounded Context: Chiral General-Terms Clause Partitioner (`Q-DS-07`).

Partitions extracted general tender clauses into technical compliance clauses,
commercial handoff pointers (committed exclusively to `v_terms` by `commercial_terms_risk`),
and calibrated abstention review clauses (`< 9500 bps`), guaranteeing zero silent drops.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid5

from src.core.shared_kernel.compliance_precedence_contracts import (
    CommercialHandoffClausePointer,
    GtcClauseChannel,
)

GTC_CLASSIFICATION_CONF_FLOOR_BPS: int = 9500

_VALID_RISK_SEVERITIES: frozenset[str] = frozenset({"HIGH", "MEDIUM", "INFO"})


def _validate_bps(field_name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 10_000):
        raise ValueError(f"INVALID_BPS_VALUE:{field_name}={value!r}")


@dataclass(frozen=True, slots=True)
class RawGtcClauseInput:
    """Immutable pre-partition general tender clause input."""

    clause_ref: str
    clause_category: str
    proposed_channel: GtcClauseChannel
    classification_conf_bps: int
    summary_text: str
    risk_severity: str = "MEDIUM"
    require_explicit_deviation_table_copy: bool = False
    suppress_local_agent_footer: bool = False
    source_anchor_id: UUID | None = None
    handoff_item_id: UUID | None = None

    def __post_init__(self) -> None:
        if not self.clause_ref.strip():
            raise ValueError("GTC_CLAUSE_REF_REQUIRED")
        _validate_bps("classification_conf_bps", self.classification_conf_bps)
        if self.risk_severity not in _VALID_RISK_SEVERITIES:
            raise ValueError(f"GTC_INVALID_RISK_SEVERITY:{self.risk_severity!r}")


@dataclass(frozen=True, slots=True)
class GtcPartitionResult:
    """Lossless three-way chiral partition of general tender clauses."""

    technical_clause_refs: tuple[str, ...]
    commercial_handoff_pointers: tuple[CommercialHandoffClausePointer, ...]
    ambiguous_review_clause_refs: tuple[str, ...]


def partition_gtc_clauses(
    clauses: tuple[RawGtcClauseInput, ...],
    *,
    confidence_floor_bps: int = GTC_CLASSIFICATION_CONF_FLOOR_BPS,
) -> GtcPartitionResult:
    """Partition general tender clauses with calibrated abstention below `confidence_floor_bps`."""
    _validate_bps("confidence_floor_bps", confidence_floor_bps)

    technical_refs: list[str] = []
    commercial_pointers: list[CommercialHandoffClausePointer] = []
    ambiguous_refs: list[str] = []

    for clause in clauses:
        if (
            clause.classification_conf_bps < confidence_floor_bps
            or clause.proposed_channel is GtcClauseChannel.AMBIGUOUS_ABSTAINED_REVIEW
        ):
            ambiguous_refs.append(clause.clause_ref)
        elif clause.proposed_channel is GtcClauseChannel.COMMERCIAL_HANDOFF_TRAY:
            item_id = clause.handoff_item_id or uuid5(
                NAMESPACE_URL,
                f"commercial-handoff:{clause.clause_ref}:{clause.clause_category}",
            )
            commercial_pointers.append(
                CommercialHandoffClausePointer(
                    handoff_item_id=item_id,
                    clause_ref=clause.clause_ref,
                    clause_category=clause.clause_category,
                    risk_severity=clause.risk_severity,
                    summary_text=clause.summary_text,
                    require_explicit_deviation_table_copy=clause.require_explicit_deviation_table_copy,
                    suppress_local_agent_footer=clause.suppress_local_agent_footer,
                    source_anchor_id=clause.source_anchor_id,
                    classification_conf_bps=clause.classification_conf_bps,
                )
            )
        else:
            technical_refs.append(clause.clause_ref)

    return GtcPartitionResult(
        technical_clause_refs=tuple(technical_refs),
        commercial_handoff_pointers=tuple(commercial_pointers),
        ambiguous_review_clause_refs=tuple(ambiguous_refs),
    )


__all__: tuple[str, ...] = (
    "GTC_CLASSIFICATION_CONF_FLOOR_BPS",
    "GtcPartitionResult",
    "RawGtcClauseInput",
    "partition_gtc_clauses",
)
